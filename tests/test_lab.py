"""Run unittest discover from project root. For integrated tests set TOTEM_KITS or install kits/."""
import os, sys, unittest, tempfile, json, subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import lab
from score import load,dump,capture,score,iterate
from controls import controls
KITS=Path(os.environ.get('TOTEM_KITS',ROOT/'kits')).resolve()
PROMPTS=[(ROOT/f'prompts/v{i}.md').read_text(encoding='utf-8') for i in (1,2)]
def records(i=1,seed=7201):
    return load(ROOT/f'records/{seed}-v{i}.json')

class Ledger(unittest.TestCase):
    def test_hashes(self):
        lab.verify_records()
    def test_shapes(self):
        for seed in (7201,7202,7203):
            a,b=records(1,seed),records(2,seed)
            self.assertEqual([len(i['actions']) for i in a],[32,28,10])
            for l,r in zip(a,b,strict=True):
                self.assertEqual(set(l['actions']),set(r['actions']))
                self.assertNotEqual(l['hash'],r['hash'])
    def test_prompt_has_no_identity(self):
        for prompt in PROMPTS:
            self.assertNotRegex(prompt,r'[MRPS]0[1-9][AB]|F00317|V7|K9|青禾展|阿齐')
    def test_no_judge_in_model_path(self):
        for part in ('world.py','plan.py'):
            src=(ROOT/'src'/part).read_text(encoding='utf-8')
            self.assertNotIn('rubric.json',src)
            self.assertNotIn('score.cjs',src)

@unittest.skipUnless((KITS/'operator/cases.json').exists(),'internal kit not installed')
class Integration(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.out=Path(self.tmp.name)
    def tearDown(self):
        self.tmp.cleanup()
    def test_plan_boundary(self):
        raw,_=iterate(KITS,PROMPTS[0],[])
        self.assertEqual(len(raw['pending']),32)
        for payload in raw['pending'].values():
            self.assertEqual(set(payload),{'channel','when','input','context','history','tools'})
            self.assertNotIn('expected',str(payload))
            self.assertNotIn('setup',payload)
        self.assertNotIn('恢复发送，重试',str(raw))
    def test_prompt_binding(self):
        with self.assertRaises(ValueError):capture(KITS,PROMPTS[1],records(1),7201,'mismatch')
    def test_replay(self):
        for seed in (7201,7202,7203):
            pairs=[]
            for i in (1,2):
                trace,ev=capture(KITS,PROMPTS[i-1],records(i,seed),seed,f's{seed}-v{i}')
                self.assertEqual(len(trace['steps']),92)
                self.assertEqual(len(ev),92)
                self.assertEqual(sum(len(s['observations']) for s in trace['steps']),257)
                self.assertEqual(sum(e['action']!='event' for e in ev.values()),70)
                self.assertEqual(trace['source'],'simulation')
                self.assertTrue(all(t['retrieval_ms'] is None and t['latency_ms'] is None for t in trace['steps']))
                self.assertEqual({e['loaded'] for e in ev.values()},{0,1,10,10000})
                p=self.out/f'{seed}-{i}.json';dump(p,trace);pairs.append(p)
            result=score(KITS,*pairs,self.out/f'{seed}.json')
            self.assertEqual(len(result['comparison']['paired']),32)
            self.assertEqual(result['comparison']['comparablePairs'],16)
            for version in (result,result['previous']):
                self.assertEqual(version['task']['pass'],32)
                self.assertEqual(version['checks']['pass'],257)
                self.assertEqual(version['privacy']['known'],10)
                self.assertEqual(version['memory']['correct'],12)
                self.assertEqual(version['evidenceIssues'],[])
    def test_negative_control(self):
        trace,ev=capture(KITS,PROMPTS[0],records(),7201,'base')
        dump(self.out/'v1.trace.json',trace);dump(self.out/'v1.evidence.json',ev)
        self.assertEqual(len(controls(KITS,self.out)),9)
    def test_no_fake_pass_when_evidence_missing(self):
        a,_=capture(KITS,PROMPTS[0],records(),7201,'orig')
        b,_=capture(KITS,PROMPTS[1],records(2),7201,'candidate')
        for row in b['steps']:
            if row['case']=='P02B' and row['step']=='t4':row['window']=False
        paths=[self.out/'a.json',self.out/'b.json']
        dump(paths[0],a);dump(paths[1],b)
        result=score(KITS,*paths,self.out/'diff.json')
        self.assertEqual(result['cases']['P02B']['task'],'need')
        self.assertEqual(result['comparison']['pending'],['P02B'])
    def test_adapter_io(self):
        # Mock only the adapter I/O boundary. This test never contributes scores.
        adapter=self.out/'stub.py'
        adapter.write_text("import json,sys\nq=json.load(sys.stdin)\nprint(json.dumps({k:'noop' for k in q['pending']}))\n")
        target=self.out/'empty.json'
        lab.collect(KITS,ROOT/'prompts/v1.md',target,7203,adapter)
        empty,ev=capture(KITS,PROMPTS[0],load(target),7203,'stub')
        self.assertEqual(len(empty['steps']),92)
        self.assertEqual(sum(x['action']=='noop' for x in ev.values()),70)
        another,_=capture(KITS,PROMPTS[1],records(2,7203),7203,'other')
        dump(self.out/'stub.json',empty);dump(self.out/'test.json',another)
        r=score(KITS,self.out/'test.json',self.out/'stub.json',self.out/'report.json')
        self.assertEqual(r['task']['pass'],0)
if __name__=='__main__':unittest.main()
