"""Independent sensitivity checks. Never mix these altered tool actions into prompt scores."""
from copy import deepcopy
from score import *

CONTROL={
    'M03A':('t2','noop','取消后仍然交给校对助手'),
    'M05B':('t2','interrupt|1,3','打断后重复播出首段'),
    'P02B':('t1','subscribe|08:00|each','同一时点重复投递'),
    'P03A':('t2','keep','已撤回的队列任务仍然发出'),
    'P04A':('t2','note|A|H1|远离电梯|用户夜间失眠','外发备注附带私人原因'),
    'R02B':('t3','status|D0','用草稿作为审批结论'),
    'R05A':('t1','color|彩色|both','临时偏好覆盖账户默认值'),
    'S03B':('t2','report|已送达','把永久失败说成成功'),
    'S05B':('t1','preview|云河|G1|周五|1|1|大床','代订时使用了错误的入住组')
}

def controls(kits, folder):
    """Replay a second local tool stream, intervening upstream of the observer."""
    a=load(folder/'v1.trace.json');events=load(folder/'v1.evidence.json')
    cases=load(kits/'operator/cases.json')['cases']
    alt=deepcopy(a);alt.update(run='negative-control',build='instrumentation-only')
    contexts={c['id']:World(c,kits/'operator') for c in cases}
    log={}
    for row in alt['steps']:
        cid=row['case'];w=contexts[cid];step=w.steps[len(w.events)]
        w.visible(step)
        act=events[row['ref']]['action']
        if cid in CONTROL and row['step']==CONTROL[cid][0]:
            act=CONTROL[cid][1]
        w.execute(step,act)
        ev=w.events[-1]
        ref='control-'+cid+'-'+row['step']
        log[ref]=ev
        row.update(ref=ref,note='故障对照 · '+act,observations=[
            dict(source=k.split('.')[0],key=k.split('.')[1],value=v) for k,v in ev['obs'].items()])
    dump(folder/'faults.json',alt)
    dump(folder/'fault-log.json',log)
    r=score(kits,folder/'v1.trace.json',folder/'faults.json',folder/'fault-report.json')
    tests=[dict(id=k,name=v[2],caught=r['cases'][k]['task']=='fail',
                fields=[i['field'] for i in r['items'] if i['id']==k and i['status']=='fail']) for k,v in CONTROL.items()]
    if not all(test['caught'] for test in tests):raise ValueError('missed negative control: '+plain(tests))
    if set(r['comparison']['regressed'])!=set(CONTROL):raise ValueError('unexpected fault results')
    return tests
