"""Offline regression tests. The Lambda receives a one-page, one-blueprint output."""
import importlib.util
import io
import json
import os
import sys
import unittest
from unittest.mock import MagicMock, patch
from pathlib import Path
from code import rules
from code.flow import definition
from code.documents import pdf


class Exists(Exception):
    pass


class Workflow(unittest.TestCase):
    def setUp(self):
        sdk=MagicMock()
        with patch.dict(os.environ,{'LAB':'example'}), patch.dict(sys.modules,{'boto3':sdk,'rules':rules}):
            spec=importlib.util.spec_from_file_location('processor', Path(__file__).resolve().parents[1]/'code/worker.py')
            self.w=importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.w)
        self.w.table.meta.client.exceptions.ConditionalCheckFailedException=Exists
        self.w.table.get_item.return_value={'Item':dict(vendor_id='V101',cents=458000)}
        self.fields=dict(vendor_id='V101', invoice_id='INV-103', purchase_order='',
                         currency='BRL',total='4580.00')

    def test_metadata_path(self):
        runtime=MagicMock()
        self.w.runtime=runtime
        runtime.get_data_automation_status.return_value={'status':'Success',
            'outputConfiguration':{'s3Uri':'s3://example/results//job/job_metadata.json'}}
        self.w.storage=MagicMock()
        self.w.storage.get_object.return_value={'Body':io.BytesIO(json.dumps({'inference_result':self.fields,
            'explainability_info':[{'total':{'confidence':0.9}}]}).encode())}
        result=self.w.handler(dict(op='poll',arn='test',key='inbox/missing.pdf'),None)
        self.assertEqual(result['source'],'results//job/0/custom_output/0/result.json')
        self.assertEqual(result['confidence']['total'],0.9)
        self.assertEqual(result['fields'],self.fields)

    def finish(self,decision,order='PO-103'):
        data={'read':{'fields':self.fields,'source':'fixture'},
              'validation':{'reason':'MISSING_PO'},'review':dict(decision=decision,po=order)}
        return self.w.handler(dict(op='finish',data=data,key='inbox/missing.pdf',execution='demo'),None)

    def test_correct_rechecks_and_preserves_original(self):
        self.assertEqual(self.finish('CORRECT')['status'],'POSTED')
        post,audit=self.w.table.put_item.call_args_list
        self.assertEqual(post.kwargs['Item']['pk'],'ERP#V101#INV-103')
        self.assertEqual(post.kwargs['ConditionExpression'],'attribute_not_exists(pk)')
        self.assertEqual(audit.kwargs['Item']['original']['purchase_order'],'')
        self.assertEqual(audit.kwargs['Item']['finalFields']['purchase_order'],'PO-103')

    def test_rejected_invoice_only_writes_audit(self):
        self.assertEqual(self.finish('REJECT')['status'],'REJECTED')
        self.assertEqual(self.w.table.put_item.call_count,1)

    def test_correction_cannot_override_a_mismatch(self):
        self.fields['total']='4850.00'
        self.assertEqual(self.finish('CORRECT')['status'],'REJECTED')
        self.assertEqual(self.w.table.put_item.call_count,1)

    def test_second_write_is_duplicate(self):
        self.w.table.put_item.side_effect=[Exists(),None]
        self.assertEqual(self.finish('CORRECT')['status'],'DUPLICATE')

    def test_callbacks_and_links(self):
        spec=definition('function')
        states=spec['States']
        self.assertIn(spec['StartAt'],states)
        for state in states.values():
            for target in [state.get('Next'),state.get('Default')]+[x['Next'] for x in state.get('Choices',[])]:
                if target:
                    self.assertIn(target,states)
        self.assertTrue(states['Human review']['Resource'].endswith('.waitForTaskToken'))
        self.assertEqual(states['Human review']['TimeoutSeconds'],3600)
        self.assertEqual(states['Human review']['Next'],'Recheck and record')

    def test_supplier_fixture(self):
        doc=pdf('INV-103','','4580.00')
        self.assertNotIn(b'Purchase order:',doc)
        self.assertEqual(doc,pdf('INV-103','','4580.00'))
        self.assertTrue(doc[int(doc.split(b'startxref')[1].split()[0]):].startswith(b'xref'))
