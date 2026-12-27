def definition(worker):
    def task(op,params,result,nxt):
        return dict(Type='Task',Resource=worker,Parameters=dict(op=op,**{'key.$':'$.key',**params}),
                    ResultPath='$.'+result,Next=nxt,Retry=[dict(ErrorEquals=['Lambda.ServiceException',
                    'Lambda.TooManyRequestsException','Lambda.SdkClientException'],IntervalSeconds=2,
                    BackoffRate=2,MaxAttempts=3)])
    states = {
        'Extract':task('start',{'execution.$':'$$.Execution.Id'},'job','Wait 10s'),
        'Wait 10s':dict(Type='Wait',Seconds=10,Next='Read output'),
        'Read output':task('poll',{'arn.$':'$.job.arn'},'read','Job status'),
        'Job status':dict(Type='Choice',Choices=[
            dict(Variable='$.read.status',StringEquals='Success',Next='Compare order'),
            dict(Variable='$.read.status',StringEquals='InProgress',Next='Wait 10s'),
            dict(Variable='$.read.status',StringEquals='Created',Next='Wait 10s')],Default='Extraction failed'),
        'Extraction failed':dict(Type='Fail',Error='InspectBedrockJob'),
        'Compare order':task('validate',{'data.$':'$'},'validation','Matches order?'),
        'Matches order?':dict(Type='Choice',Choices=[
            dict(Variable='$.validation.reason',StringEquals='MATCH',Next='Post and audit')],Default='Human review'),
        'Human review':dict(Type='Task',Resource='arn:aws:states:::lambda:invoke.waitForTaskToken',
            Parameters={'FunctionName':worker,'Payload':{'op':'hold','token.$':'$$.Task.Token',
                'key.$':'$.key','reason.$':'$.validation.reason','execution.$':'$$.Execution.Id'}},
            ResultPath='$.review',TimeoutSeconds=3600,Next='Recheck and record'),
        'Recheck and record':task('finish',{'data.$':'$','execution.$':'$$.Execution.Name'},'result','Outcome'),
        'Post and audit':task('finish',{'data.$':'$','execution.$':'$$.Execution.Name'},'result','Outcome'),
        'Outcome':dict(Type='Pass',OutputPath='$.result',End=True)}
    return dict(StartAt='Extract',TimeoutSeconds=4200,States=states)
