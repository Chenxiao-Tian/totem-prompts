"""Generate chronological action requests with opaque keys, or replay recorded actions."""
import json,random,sys
from pathlib import Path
from world import World,plain,load,dump,sha,COMMON
BASE=Path(__file__).resolve().parents[1]
def check_kit(kits,part):
    files=load(BASE/'kit.lock.json')
    for key,h in files.items():
        if key.startswith(part+'/') and sha((kits/key).read_bytes())!=h:
            raise ValueError(f'Unexpected kit version: {key}')
def iterate(kits,prompt,actions,seed=7201):
    check_kit(kits,'operator')
    root=kits/'operator'
    cases=load(root/'cases.json')['cases']
    worlds=[World(c,root) for c in cases]
    idx=[0]*len(worlds)
    rnd=random.Random(seed)
    turn=0
    while True:
        batch=[]
        for i,w in enumerate(worlds):
            while idx[i]<len(w.steps):
                step=w.steps[idx[i]]
                req=w.visible(step)
                if req is not None:
                    batch.append((i,req));break
                w.execute(step,'event');idx[i]+=1
        if not batch: break
        rnd.shuffle(batch)
        lookup={f'q{turn+1}{i+1:02}':item for i,item in enumerate(batch)}
        pending={k:v[1] for k,v in lookup.items()}
        digest=sha(plain([prompt,COMMON,pending]))
        if turn==len(actions):
            return dict(hash=digest,pending=pending,instructions=prompt+'\n'+COMMON),None
        block=actions[turn]
        if block['hash']!=digest:raise ValueError('Prompt, input or observation changed. Collect fresh decisions.')
        if set(block['actions'])!=set(lookup):raise ValueError('Unmatched keys')
        for key,(i,payload) in lookup.items():
            action=block['actions'][key]
            if not isinstance(action,str) or not action or len(action)>200 or '\n' in action:raise ValueError(key)
            w=worlds[i]
            w.execute(w.steps[idx[i]],action)
            idx[i]+=1
        turn+=1
    if len(actions)!=turn: raise ValueError('extra decisions')
    return None,worlds
