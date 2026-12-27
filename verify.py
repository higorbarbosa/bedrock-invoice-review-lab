"""Check a deleted lab. Only display counts. Never print the local state."""
from lab import (name, account, cfg, client, s3, fn, sf, db, logs, events,
                 sns, bda, iam, region)

if not name or client('sts').get_caller_identity()['Account'] != account:
    raise SystemExit('Check lab directory and account.')
if any(cfg.get(k) for k in ('bucket','machine','roles','bp','project','group','table','function','rule','topic')):
    raise SystemExit('Run python3 lab.py delete first.')


def find(api, action, section, field, expected, **kwargs):
    if api.can_paginate(action):
        pages = api.get_paginator(action).paginate(**kwargs)
    else:
        pages = [getattr(api, action)(**kwargs)]
    return sum((entry[field] if field else entry) == expected
               for page in pages for entry in page.get(section, []))


print('Region:',region,'| Lab:',name)
checks = {
    'S3 bucket':find(s3,'list_buckets','Buckets','Name',name,Prefix=name),
    'Function':find(fn,'list_functions','Functions','FunctionName',name),
    'State machine':find(sf,'list_state_machines','stateMachines','name',name),
    'Table':find(db.meta.client,'list_tables','TableNames',None,name),
    'Log groups':find(logs,'describe_log_groups','logGroups','logGroupName',
                      '/aws/lambda/'+name,logGroupNamePrefix='/aws/lambda/'+name),
    'EventBridge':find(events,'list_rules','Rules','Name',name,NamePrefix=name),
    'SNS':find(sns,'list_topics','Topics','TopicArn',f'arn:aws:sns:{region}:{account}:{name}'),
    'Projects':find(bda,'list_data_automation_projects','projects','projectName',name),
    'Blueprints':find(bda,'list_blueprints','blueprints','blueprintName',name,
                      blueprintStageFilter='DEVELOPMENT')
}
for suffix in ('worker','runner','target'):
    try:
        iam.get_role(RoleName=name+'-'+suffix)
        checks[suffix]=1
    except iam.exceptions.NoSuchEntityException:
        checks[suffix]=0
for label, count in checks.items():
    print(label,count)
remaining=sum(checks.values())
print('Remaining:',remaining)
raise SystemExit(int(remaining>0))
