import os, json, boto3, hashlib, re
from rules import check, cents

name = os.environ['LAB']
table = boto3.resource('dynamodb').Table(name)
runtime = boto3.client('bedrock-data-automation-runtime')
storage = boto3.client('s3')


def handler(event, context):
    op = event['op']
    key = event['key']
    if op == 'start':
        if not re.fullmatch(r'inbox/[a-z0-9-]+\.pdf',key):
            raise ValueError('Invalid lab input path')
        job = runtime.invoke_data_automation_async(
            clientToken=hashlib.sha256(event['execution'].encode()).hexdigest(),
            inputConfiguration={'s3Uri':f's3://{name}/{key}'},
            outputConfiguration={'s3Uri':f's3://{name}/results/'},
            dataAutomationConfiguration={'dataAutomationProjectArn':os.environ['PROJECT'],'stage':'LIVE'},
            dataAutomationProfileArn=os.environ['PROFILE'])
        return {'arn':job['invocationArn']}
    if op == 'poll':
        status = runtime.get_data_automation_status(invocationArn=event['arn'])
        if status['status'] != 'Success':
            return {'status':status['status']}
        folder = status['outputConfiguration']['s3Uri'].split('/',3)[3].rsplit('/',1)[0]
        result = folder+'/0/custom_output/0/result.json'
        raw = json.loads(storage.get_object(Bucket=name,Key=result)['Body'].read())
        fields = {k:str(v or '').strip() for k,v in raw['inference_result'].items()}
        scores = {k:v.get('confidence') for row in raw.get('explainability_info',[])
                  for k,v in row.items() if isinstance(v,dict)}
        return dict(status='Success',fields=fields,confidence=scores,source=result)
    if op == 'hold':
        table.put_item(Item=dict(pk='WAIT#'+key, token=event['token'],
                                 execution=event['execution']))
        boto3.client('sns').publish(TopicArn=os.environ['TOPIC'],
                                    Message='Review '+key+' '+event['reason'])
        return
    data = event['data']
    fields = data['read']['fields'].copy()
    decision = data.get('review',{}).get('decision','AUTO')
    if op == 'finish' and 'review' in data and decision not in ('REJECT','CORRECT'):
        raise ValueError('Invalid reviewer response')
    if decision=='CORRECT':
        fields['purchase_order']=data['review']['po']
    order = table.get_item(Key={'pk':'PO#'+fields.get('purchase_order','')},
                           ConsistentRead=True).get('Item')
    reason = check(fields, order)
    if op == 'validate':
        return dict(reason=reason,order_cents=int(order['cents']) if order else None,
                    invoice_cents=cents(fields.get('total')))
    state = 'REJECTED'
    if decision != 'REJECT' and reason == 'MATCH':
        pk = 'ERP#'+fields['vendor_id']+'#'+fields['invoice_id']
        try:
            table.put_item(Item=dict(pk=pk, supplier=fields['vendor_id'],
                reference=fields['invoice_id'],amountMinor=cents(fields['total']),
                orderNumber=fields['purchase_order'],currencyCode='BRL',file=key),
                ConditionExpression='attribute_not_exists(pk)')
            state='POSTED'
        except table.meta.client.exceptions.ConditionalCheckFailedException:
            state='DUPLICATE'
    audit = dict(pk='AUDIT#'+event['execution'],file=key,original=data['read']['fields'],
                 originalRule=data['validation']['reason'],decision=decision,finalRule=reason,
                 status=state,finalFields=fields,source=data['read']['source'])
    table.put_item(Item=audit)
    return dict(file=key,status=state,decision=decision,reason=reason)
