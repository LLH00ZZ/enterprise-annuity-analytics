"""Freeze case files, screen planners, run development and only then the locked holdouts."""
from .role_probe import OUT,save,DB,digest,process,readrows,screen_cases,pack
from .probe_cases import cases,PROMPTS
import sys,random,json,hashlib
def run(dest,stage):
    items=cases()
    obj=dict(db=digest(DB),cases=items,roles=PROMPTS,timeout=9,repeats=3)
    f=dest/'frozen.json'
    if not f.exists():save(f,obj)
    assert json.loads(f.read_text('utf8'))==json.loads(pack(obj))
    choices=json.loads((dest/'eligible.json').read_text('utf8'))
    if stage=='development':
        models=[r['model'] for r in readrows(dest/'preflight.jsonl') if r.get('http')==200 and r['role']=='plan']
        qs=screen_cases()['plan']
        p=PROMPTS['plan']+'\n这里有4个独立样例，按顺序放进一个JSON对象的answers数组，每个元素均为所要求的对象。'+pack([t[0] for t in qs])
        answers=process(dest/'retest.jsonl',[dict(model=m,role='plan',id=m,prompt=p,timeout=14) for m in models])
        scores={r['model']:sum(a==t[1] for a,t in zip(r.get('result',{}).get('answers',[]),qs)) for r in answers}
        choices['plan']=[m for m,s in scores.items() if s==max(scores.values())]
        print('clarified screening',scores,flush=True)
        save(dest/'candidates.json',choices)
    else:
        assert stage=='holdout'
        choices=json.loads((dest/'lock.json').read_text('utf8'))['finalists']
    jobs=[]
    for rep in range(3):
        one=[]
        for role,models in choices.items():
            cut=len(items[role])*2//3
            for idx,(question,_) in enumerate(items[role]):
                if (idx<cut)!=(stage=='development'):continue
                for model in models:
                    one.append(dict(id=f'{role}/{model}/{idx}/{rep}',model=model,idx=idx,rep=rep,role=role,
                            timeout=9,prompt=PROMPTS[role]+'\n用户材料 '+pack(question)))
        random.Random(2214+rep).shuffle(one)
        jobs.extend(one)
    print('jobs',len(jobs),choices,flush=True)
    rows=process(dest/(stage+'.jsonl'),jobs,6)
    print('completed',len(rows))
if __name__=='__main__':run(OUT/'probes'/sys.argv[1],sys.argv[2])
