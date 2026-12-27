import unittest
from code.rules import check, cents


class TestInvoices(unittest.TestCase):
    def test_rules(self):
        order = dict(vendor_id='ACME', cents=458000)
        fields = dict(vendor_id='ACME', invoice_id='INV-1', currency='BRL',
                      total='4580.00', purchase_order='PO-1')
        self.assertEqual(check(fields, order), 'MATCH')
        self.assertEqual(check(dict(fields, total='4850'), order), 'AMOUNT_MISMATCH')
        self.assertEqual(check(dict(fields, purchase_order=''), None), 'MISSING_PO')
        self.assertEqual(check(fields, None), 'UNKNOWN_PO')
        self.assertEqual(check(dict(fields, vendor_id='OTHER'), order), 'CHECK_IDENTITY')
        for bad in ['NaN', None, -1, '1.004', '4,580.00']:
            self.assertIsNone(cents(bad))
