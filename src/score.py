"""Serialize observed tool outcomes and run the unmodified independent judge."""
import subprocess
from plan import *

def capture(kits, prompt, blocks, seed, run):
    pending,worlds=iterate(kits,prompt,blocks,seed)
    if pending:raise ValueError('Incomplete session')
    rows=[];log={}
    for w in worlds:
        cid=w.c['id']
        for step,e in zip(w.steps,w.events,strict=True):
            ref=f"{run}-{cid}-{step['id']}"
            log[ref]=e
            obs=[dict(source=f.split('.')[0],key=f.split('.')[1],value=v) for f,v in e['obs'].items()]
            rows.append(dict(case=cid,step=step['id'],ref=ref,status='ok',window=True,latency_ms=None,
                retrieval_ms=None,observations=obs,note='离线模拟工具 · '+e['action']+' · '+plain(e['outputs'])))
    trace=dict(schema='totem-trace-0.4',suite=load(kits/'operator/cases.json')['suite'],source='simulation',
               mode='text',run=run,build='prompt-'+sha(prompt)[:14],condition=f'text-sim-{seed}',steps=rows)
    return trace,log

def score(kits, a, b, dest):
    check_kit(kits,'judge')
    proc=subprocess.run(['node',kits/'judge/score.cjs','compare',a,b,dest],capture_output=True,text=True)
    if proc.returncode:raise ValueError(proc.stderr.strip())
    return load(dest)

def summarize(kits, prompts, traces, logs, result, name):
    first,last=result['previous'],result
    subset='task checks privacy memory friction'.split()
    versions=[]
    for i,(summary,body) in enumerate(zip([first,last],prompts)):
        versions.append(dict(id=f'v{i+1}',name=['简明通用','明确执行边界'][i],hash=sha(body),prompt=body,
                             **{x:summary[x] for x in subset}))
    lookup=lambda r:{(x['id'],x['step'],x['field']):x['status'] for x in r['items']}
    prev,nxt=lookup(first),lookup(last)
    rules=load(kits/'judge/rubric.json')['cases']
    by_id={c['id']:dict(id=c['id'],name=rules[c['id']]['title'],family=c['family'],
                    a=first['cases'][c['id']]['task'],b=last['cases'][c['id']]['task'],
                    changes=[],issues=[],log=[]) for c in load(kits/'operator/cases.json')['cases']}
    for a,b in zip(traces[0]['steps'],traces[1]['steps'],strict=True):
        cid,t=a['case'],a['step']
        if (cid,t)!=(b['case'],b['step']):raise ValueError('input sequence mismatch')
        row=by_id[cid]
        ea,eb=logs[0][a['ref']],logs[1][b['ref']]
        fmt=lambda ev:ev['action']+(' · '+', '.join(ev['outputs']) if ev['outputs'] else '')
        row['log'].append(dict(step=t,role='环境' if ea['action']=='event' else '工具',a=fmt(ea),b=fmt(eb)))
        if ea['action']!=eb['action']:row['changes'].append(dict(step=t,field='工具调用',a=ea['action'],b=eb['action']))
        for i,j,f in prev:
            if (i,j)!=(cid,t):continue
            change=dict(step=t,field=f,a=ea['obs'].get(f,'未记录'),b=eb['obs'].get(f,'未记录'))
            if change['a']!=change['b']:row['changes'].append(change)
            if prev[i,j,f]!='pass' or nxt[i,j,f]!='pass':row['issues'].append(change)
    return dict(suite=result['suite'],run=name,versions=versions,steps=len(traces[0]['steps']),cases=list(by_id.values()),delta=result['comparison'])

def run_pair(kits, prompt_paths, paths, seed, out):
    out.mkdir(parents=True,exist_ok=False)
    name=f'r{seed}'
    prompts=[p.read_text(encoding='utf-8') for p in prompt_paths]
    if prompts[0]==prompts[1]:raise ValueError('Duplicate prompt')
    traces=[];logs=[];pairs=[]
    for i,(p,path) in enumerate(zip(prompts,paths,strict=True)):
        ident=f'v{i+1}'
        a,e=capture(kits,p,load(path),seed,f'{name}-{ident}')
        dump(out/(ident+'.evidence.json'),e)
        target=out/(ident+'.trace.json')
        dump(target,a);traces.append(a);logs.append(e);pairs.append(target)
    report=score(kits,*pairs,out/'compare.json')
    data=summarize(kits,prompts,traces,logs,report,name)
    dump(out/'summary.json',data)
    print(name,[(v['task']['pass'],v['checks']) for v in data['versions']],len(data['delta']['paired']),'paired')
    return data
