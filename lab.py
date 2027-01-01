"""Run from this directory with Python 3.11+ and Node 18+. No pip dependencies."""
import argparse,os,sys,tempfile,subprocess,platform
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'src'))
from controls import controls
from score import BASE,plain,dump,load,sha,iterate,run_pair

def render(out,runs,faults,method):
    template=(BASE/'view.html').read_text(encoding='utf-8')
    data=dict(rounds=runs,controls=faults,method=method)
    payload=plain(data).replace('<','\\u003c')
    (out/'index.html').write_text(template.replace('__PAYLOAD__',payload),encoding='utf-8')
    rows=[dict(seed=int(r['run'][1:]),passed=[v['task']['pass'] for v in r['versions']],
               checks=[v['checks']['pass'] for v in r['versions']],paired=len(r['delta']['paired']),
               fixed=r['delta']['fixed'],regressed=r['delta']['regressed'],
               different=[c['id'] for c in r['cases'] if c['changes']]) for r in runs]
    dump(out/'manifest.json',dict(method=method,source='simulation',suite=runs[0]['suite'],
        python=platform.python_version(),node=subprocess.check_output(['node','-v'],text=True).strip(),
        prompt_hashes=[v['hash'] for v in runs[0]['versions']],rounds=rows,controls=faults,
        files={p.relative_to(out).as_posix():sha(p.read_bytes()) for p in sorted(out.rglob('*')) if p.is_file()}))

def collect(kits,prompt_path,target,seed,adapter):
    """Trusted, stateless local plugin. For each batch read one envelope, print one JSON object."""
    import json
    blocks=[];prompt=prompt_path.read_text(encoding='utf-8')
    while True:
        req,_=iterate(kits,prompt,blocks,seed)
        if req is None:break
        with tempfile.TemporaryDirectory() as tmp:
            raw=subprocess.run([sys.executable,'-I','-B',adapter.resolve()],input=plain(req)+'\n',
                capture_output=True,encoding='utf-8',cwd=tmp,timeout=300,check=True).stdout
        def unique(pairs):
            if len(pairs)!=len(dict(pairs)):raise ValueError('duplicate output key')
            return dict(pairs)
        data=json.loads(raw,object_pairs_hook=unique)
        if not isinstance(data,dict):raise ValueError('return a JSON object')
        blocks.append(dict(hash=req['hash'],actions=data))
    dump(target,blocks)

def verify_records():
    manifest=load(BASE/'records.lock.json')
    for f,digest in manifest['files'].items():
        if sha((BASE/f).read_bytes())!=digest:raise ValueError('Frozen experiment changed: '+f+' — run live with fresh responses.')
    return manifest

def main():
    parser=argparse.ArgumentParser(description='Totem prompt lab · local simulation')
    parser.add_argument('mode',choices=['replay','live','verify'])
    parser.add_argument('--kits',type=Path,default=BASE/'kits')
    parser.add_argument('--out',type=Path,default=BASE/'runs/demo')
    parser.add_argument('--adapter',type=Path,help='trusted local Python JSON planner, live mode')
    parser.add_argument('--engine',help='model and build label, live mode')
    parser.add_argument('--baseline',type=Path,default=BASE/'prompts/v1.md')
    parser.add_argument('--candidate',type=Path,default=BASE/'prompts/v2.md')
    parser.add_argument('--seeds',type=int,nargs='+',default=[7201,7202,7203])
    args=parser.parse_args()
    replay=args.mode!='live'
    if replay:
        if args.adapter or args.engine or args.baseline!=BASE/'prompts/v1.md' or args.candidate!=BASE/'prompts/v2.md':
            parser.error('replay uses frozen versions only')
        info=verify_records()
        if args.mode=='verify':
            print('Verified frozen records and prompt hashes. No model or judge executed.');return
        method=info['method']
        if any(s not in info['seeds'] for s in args.seeds):parser.error('unknown frozen seed')
    else:
        if not args.adapter or not args.adapter.is_file() or not args.engine:parser.error('live needs --adapter and --engine')
        method='本地适配器 · '+args.engine
    if len(set(args.seeds))!=len(args.seeds):parser.error('duplicate seed')
    out=args.out.resolve()
    if out.exists():parser.error('choose a fresh output path')
    kits=args.kits.resolve()
    if not (kits/'operator/cases.json').is_file():parser.error('缺少内部题库。请使用授权的完整离线包，或按 README 放置执行包与评审包。')
    out.mkdir(parents=True)
    ps=[args.baseline,args.candidate]
    for i,p in enumerate(ps,1):(out/f'v{i}.md').write_bytes(p.read_bytes())
    runs=[]
    for seed in args.seeds:
        files=[]
        for i,p in enumerate(ps,1):
            target=out/f'{seed}-v{i}.json'
            if replay:target.write_bytes((BASE/'records'/target.name).read_bytes())
            else:collect(kits,p,target,seed,args.adapter)
            files.append(target)
        runs.append(run_pair(kits,ps,files,seed,out/f'r{seed}'))
    faults=controls(kits,out/f'r{args.seeds[0]}') if replay else []
    render(out,runs,faults,method)
    print('Report:',out/'index.html')
    if faults:print('Separate negative controls:',sum(o['caught'] for o in faults),'/',len(faults))
if __name__=='__main__':main()
