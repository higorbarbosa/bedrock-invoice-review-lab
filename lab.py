import os, sys, json, time, uuid, pathlib, zipfile, io
import boto3
from botocore.exceptions import ClientError
from decimal import Decimal
from code.documents import pdf

region = 'us-east-1'
def client(name):
    return boto3.client(name,region_name=region)

s3, bda, sf, iam, events, sns, fn, logs = map(client, [
    's3','bedrock-data-automation','stepfunctions','iam','events','sns','lambda','logs'])
db = boto3.resource('dynamodb',region_name=region)
path = pathlib.Path('.invoice.json')
cfg = json.loads(path.read_text()) if path.exists() else {}
def save(**updates):
    cfg.update(updates)
    tmp = path.with_suffix('.tmp')
    with tmp.open('w') as handle:
        tmp.chmod(0o600)
        json.dump(cfg, handle)
    tmp.replace(path)

def setup():
    if cfg:
        raise SystemExit('Existing lab. Inspect or clean up first.')
    account = client('sts').get_caller_identity()['Account']
    name = 'bill-'+uuid.uuid4().hex[:10]
    save(name=name,account=account)
    s3.create_bucket(Bucket=name)
    save(bucket=name)
    s3.put_public_access_block(Bucket=name,PublicAccessBlockConfiguration=dict.fromkeys(
        ['BlockPublicAcls','IgnorePublicAcls','BlockPublicPolicy','RestrictPublicBuckets'], True))
    fields = dict(vendor_id='Vendor ID code printed after Vendor ID',invoice_id='Invoice ID',
                  purchase_order='Purchase order code. Leave empty if absent. Never infer from invoice ID.',
                  currency='Currency code',total='Total due as printed, e.g. 4580.00')
    schema = {'$schema':'http://json-schema.org/draft-07/schema#','class':'SupplierInvoice',
              'description':'Supplier invoice for refrigeration service','type':'object',
              'definitions':{},'properties':{k:dict(type='string',inferenceType='explicit',instruction=v)
                                            for k,v in fields.items()}}
    bp=bda.create_blueprint(blueprintName=name,type='DOCUMENT',blueprintStage='DEVELOPMENT',
                            schema=json.dumps(schema))['blueprint']
    save(bp=bp['blueprintArn'])
    project=bda.create_data_automation_project(projectName=name,projectStage='LIVE',standardOutputConfiguration={},
        customOutputConfiguration={'blueprints':[{'blueprintArn':cfg['bp'],'blueprintStage':'DEVELOPMENT'}]})
    save(project=project['projectArn'])
    print('Region',region,'| Lab',name)
    print('Private bucket  /  inbox/ and results/')
    print('Blueprint      / ', '  '.join(fields))
    print('Project        /  LIVE')


name=cfg.get("name")
account=cfg.get("account")

def role(suffix, service, entries):
    role_name=name+'-'+suffix
    trust=dict(Version='2012-10-17',Statement=[dict(Effect='Allow',Principal={'Service':service+'.amazonaws.com'},Action='sts:AssumeRole')])
    arn=iam.create_role(RoleName=role_name,AssumeRolePolicyDocument=json.dumps(trust))['Role']['Arn']
    save(roles=cfg.get('roles',[])+[role_name])
    statements=[dict(Effect='Allow',Action=acts,Resource=resources) for acts,resources in entries]
    iam.put_role_policy(RoleName=role_name,PolicyName='Lab',PolicyDocument=json.dumps(dict(Version='2012-10-17',Statement=statements)))
    return arn


def deploy():
    from code.flow import definition
    table=db.create_table(TableName=name,BillingMode='PAY_PER_REQUEST',
        KeySchema=[dict(AttributeName='pk',KeyType='HASH')],AttributeDefinitions=[dict(AttributeName='pk',AttributeType='S')])
    save(table=name)
    save(topic=sns.create_topic(Name=name)['TopicArn'])
    group='/aws/lambda/'+name
    logs.create_log_group(logGroupName=group)
    save(group=group)
    profile=f'arn:aws:bedrock:{region}:{account}:data-automation-profile/us.data-automation-v1'
    worker=role('worker','lambda',[
        (['logs:CreateLogStream','logs:PutLogEvents'],f'arn:aws:logs:{region}:{account}:log-group:{group}:*'),
        (['s3:GetObject','s3:PutObject'],[f'arn:aws:s3:::{name}/results/*']),
        ('s3:GetObject',f'arn:aws:s3:::{name}/inbox/*'),
        ('s3:ListBucket',f'arn:aws:s3:::{name}'),
        (['dynamodb:GetItem','dynamodb:PutItem'],table.table_arn),
        ('sns:Publish',cfg['topic']),
        (['bedrock:InvokeDataAutomationAsync','bedrock:GetDataAutomationStatus'],
         [cfg['project'],profile,cfg['bp'],f'arn:aws:bedrock:*:{account}:data-automation-invocation/*',
          f'arn:aws:bedrock:*:{account}:data-automation-profile/us.data-automation-v1',
          'arn:aws:bedrock:*:aws:data-automation-project/*'])])
    function=f'arn:aws:lambda:{region}:{account}:function:{name}'
    machine=f'arn:aws:states:{region}:{account}:stateMachine:{name}'
    runner=role('runner','states',[('lambda:InvokeFunction',function)])
    target=role('target','events',[('states:StartExecution',machine)])
    table.wait_until_exists()
    for i in range(1,4):
        table.put_item(Item=dict(pk=f'PO#PO-10{i}',vendor_id='V101',cents=458000))
    data=io.BytesIO()
    with zipfile.ZipFile(data,'w',zipfile.ZIP_DEFLATED) as z:
        for f in ['worker.py','rules.py']:
            z.write('code/'+f,f)
    time.sleep(12)
    fn.create_function(FunctionName=name,Role=worker,Runtime='python3.13',Handler='worker.handler',
        Code={'ZipFile':data.getvalue()},Timeout=60,MemorySize=256,
        Environment={'Variables':dict(LAB=name,PROJECT=cfg['project'],PROFILE=profile,TOPIC=cfg['topic'])})
    save(function=name)
    fn.get_waiter('function_active_v2').wait(FunctionName=name)
    res=sf.create_state_machine(name=name,roleArn=runner,type='STANDARD',definition=json.dumps(definition(function)))
    save(machine=res['stateMachineArn'])
    s3.put_bucket_notification_configuration(Bucket=name,NotificationConfiguration={'EventBridgeConfiguration':{}})
    pattern={'source':['aws.s3'],'detail-type':['Object Created'],'detail':{'bucket':{'name':[name]},
             'object':{'key':[{'prefix':'inbox/'}]}}}
    events.put_rule(Name=name,EventPattern=json.dumps(pattern),State='ENABLED')
    save(rule=name)
    r=events.put_targets(Rule=name,Targets=[dict(Id='lab',Arn=machine,RoleArn=target,
        InputTransformer=dict(InputPathsMap={'key':'$.detail.object.key'},InputTemplate='{"key":<key>}'),
        RetryPolicy=dict(MaximumEventAgeInSeconds=120,MaximumRetryAttempts=1))])
    if r['FailedEntryCount']:
        raise RuntimeError(r['FailedEntries'])
    save(ready=int(time.time())+310)
    print('Standard workflow:',name)
    print('Enabled S3 events. Allow 5 minutes for delivery to activate.')
    print('3 purchase orders seeded  |  V101  |  BRL 4580.00 each')


def upload(label):
    if time.time()<cfg['ready']:
        raise SystemExit('Retry in %d seconds'%(cfg['ready']-time.time()+1))
    samples={'match':('INV-101','PO-101','4580.00'),'over':('INV-102','PO-102','4850.00'),
             'missing':('INV-103','','4580.00'),'copy':('INV-101','PO-101','4580.00')}
    for case in (['match','over','missing'] if label=='batch' else [label]):
        if case not in samples:
            raise ValueError(case)
        key='inbox/'+case+'.pdf'
        s3.put_object(Bucket=name,Key=key,Body=pdf(*samples[case]),ContentType='application/pdf',
                      IfNoneMatch='*')
        print(key,*samples[case])


def runs():
    return sf.list_executions(stateMachineArn=cfg['machine'],maxResults=40)['executions']


def items():
    return db.Table(name).scan(ConsistentRead=True)['Items']


def show(mode):
    print('Invoice lab   |   us-east-1   |  ',name)
    if mode=='info':
        project=bda.get_data_automation_project(projectArn=cfg['project'],projectStage='LIVE')['project']
        print('Project:',project['status'])
        print('Blueprint fields:',', '.join(json.loads(bda.get_blueprint(blueprintArn=cfg['bp'],
            blueprintStage='DEVELOPMENT')['blueprint']['schema'])['properties']))
        print('Workflow:',sf.describe_state_machine(stateMachineArn=cfg['machine'])['status'])
        print('EventBridge:',events.describe_rule(Name=name)['State'])
        print('Alerts:',sns.get_topic_attributes(TopicArn=cfg['topic'])['Attributes']['SubscriptionsConfirmed'],'subscriptions')
        for i in sorted(items(),key=lambda x:x['pk']):
            if i['pk'].startswith('PO#'):
                print(i['pk'][3:],i['vendor_id'],'BRL',i['cents']/100)
        print('Seconds until upload:',max(0,cfg['ready']-int(time.time())))
    if mode=='status':
        for run in runs():
            detail=sf.describe_execution(executionArn=run['executionArn'])
            key=json.loads(detail['input'])['key']
            print(key,run['status'],run['name'])
            if 'output' in detail:
                print('   ',json.loads(detail['output']))
            if 'error' in detail:
                print('   ',detail['error'],detail.get('cause','')[:160])
    if mode in ('audit','erp'):
        for row in sorted(items(),key=lambda r:r['pk']):
            if row['pk'].startswith(mode.upper()+'#'):
                print(row['file'],row['originalRule'],row['decision'],row['status']) if mode=='audit' else print(
                    row['pk'],row['orderNumber'],row['currencyCode'],row['amountMinor']/100)
    if mode=='read':
        for run in runs():
            hist=sf.get_execution_history(executionArn=run['executionArn'],reverseOrder=True,maxResults=200)
            for e in hist['events']:
                data=e.get('stateEnteredEventDetails',{})
                if data.get('name')=='Matches order?':
                    d=json.loads(data['input'])
                    print(d['key'],d['read']['fields'])
                    print('   total confidence:',d['read']['confidence'].get('total'),d['validation'])
                    break


def review(label, action, po=None):
    if label not in ('over','missing','match','copy') or action not in ('reject','correct'):
        raise ValueError('Use a sample name and reject or correct')
    if action=='correct' and po not in ['PO-101','PO-102','PO-103']:
        raise ValueError('Enter a known purchase order')
    table=db.Table(name)
    key={'pk':'WAIT#inbox/'+label+'.pdf'}
    row=table.get_item(Key=key,ConsistentRead=True).get('Item')
    if not row:
        raise SystemExit('No callback waiting for this file. Check status and audit.')
    if sf.describe_execution(executionArn=row['execution'])['status'] != 'RUNNING':
        raise SystemExit('Execution is no longer waiting. Check the execution history.')
    result={'decision':action.upper()}
    if action=='correct':
        result['po']=po
    sf.send_task_success(taskToken=row['token'],output=json.dumps(result))
    table.delete_item(Key=key,ConditionExpression='#e = :id',ExpressionAttributeNames={'#e':'execution'},
                      ExpressionAttributeValues={':id':row['execution']})
    print('Callback accepted',label,result)


def cleanup():
    def remove(k, func, **params):
        if not cfg.get(k):
            return
        try:
            func(**params)
        except ClientError as e:
            if e.response['Error']['Code'] not in ('ResourceNotFoundException','NoSuchEntity','NoSuchBucket',
                'ResourceNotFound','ResourceNotFoundFault','StateMachineDoesNotExist','NotFoundException'):
                raise
        print('Removed',k)
        save(**{k:None})
    if not name or len(name) != len('bill-')+10 or not name.startswith('bill-') or any(c not in '0123456789abcdef' for c in name[len('bill-'):]):
        raise SystemExit('Check the lab inventory')
    if cfg.get('rule'):
        events.remove_targets(Rule=name,Ids=['lab'])
        remove('rule',events.delete_rule,Name=name)
    if cfg.get('machine'):
        for x in runs():
            if x['status']=='RUNNING':
                sf.stop_execution(executionArn=x['executionArn'])
        remove('machine',sf.delete_state_machine,stateMachineArn=cfg['machine'])
    remove('function',fn.delete_function,FunctionName=name)
    remove('topic',sns.delete_topic,TopicArn=cfg.get('topic'))
    remove('table',db.meta.client.delete_table,TableName=name)
    remove('group',logs.delete_log_group,logGroupName='/aws/lambda/'+name)
    remove('project',bda.delete_data_automation_project,projectArn=cfg.get('project'))
    remove('bp',bda.delete_blueprint,blueprintArn=cfg.get('bp'))
    for r in list(cfg.get('roles',[])):
        try:
            iam.delete_role_policy(RoleName=r,PolicyName='Lab')
        except iam.exceptions.NoSuchEntityException:
            pass
        iam.delete_role(RoleName=r)
        save(roles=[i for i in cfg['roles'] if i!=r])
        print('Removed',r)
    if cfg.get('bucket'):
        s3.head_bucket(Bucket=name,ExpectedBucketOwner=account)
        for page in s3.get_paginator('list_objects_v2').paginate(Bucket=name):
            keys=[dict(Key=x['Key']) for x in page.get('Contents',[])]
            if keys:
                if s3.delete_objects(Bucket=name,Delete=dict(Objects=keys)).get('Errors'):
                    raise RuntimeError('Check object deletion errors and repeat cleanup.')
        remove('bucket',s3.delete_bucket,Bucket=name)
    print('Cleanup requested for',name)


if __name__=='__main__':
    if len(sys.argv)<2:
        raise SystemExit('setup | deploy | info | upload | status | read | review | audit | erp | delete')
    cmd,*args=sys.argv[1:]
    if cmd=='setup':
        setup()
    else:
        if not cfg or client('sts').get_caller_identity()['Account']!=account:
            raise SystemExit('Check directory and lab account.')
        if cmd=='deploy':
            if not cfg.get('project') or cfg.get('deploying'):
                raise SystemExit('Check setup, then clean up before deploying twice.')
            save(deploying=True)
            deploy()
        elif cmd=='upload':
            upload(*args)
        elif cmd=='review':
            review(*args)
        elif cmd=='delete':
            cleanup()
        elif cmd in ['info','status','read','audit','erp']:
            show(cmd)
        else:
            raise SystemExit('Unknown command')
