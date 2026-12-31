"""Replay fixed paired cases without injecting expectations into the application."""
from .baseline import OUT,OLD,digest,DB,save,source
from planning import coordinator, adapter as ad
from planning.webapp import application
from planning.memory import key
from planning.contracts import pack
from concurrent.futures import ThreadPoolExecutor,as_completed
from collections import Counter
import json,sys,random,runpy,time,hashlib,logging,argparse
def parse(p):
    cases={}
    for line in p.read_text('utf8').splitlines():
        if line.startswith('# '):
            _,name,title=line.split(' ',2);cases[name]=[]
        elif line.strip():
            q,t=line.split('|')
            cases[name].append(dict(question=q,target=t,title=title))
    return cases
def code():
    return hashlib.sha256(pack(dict(sorted(source().items()))).encode()).hexdigest()
def grade(folder):
    argv=sys.argv
    try:
        sys.argv=['score.py',str(folder.resolve())]
        module=runpy.run_path(str(OLD/'score.py'))
        rs=module['load']()
        module['db'].close()
    finally:sys.argv=argv
    slim=[{k:v for k,v in r.items() if k not in ('groups','answer','events')} for r in rs]
    save(folder/'grades.json',slim)
    bad=[r for r in slim if r['grade']!='通过']
    print(len(rs),Counter(r['grade'] for r in rs))
    for r in bad:print(r['id'],r['rep'],r['reason'],r['actual'][:80],r['errors'])
    return rs
def run(a):
    dest=OUT/a.name
    if a.grade:return grade(dest)
    cases=parse(OLD/('direct.txt' if a.direct else 'cases.txt'))
    if a.groups:cases={k:cases[k] for k in a.groups.split(',')}
    dest.mkdir(parents=True,exist_ok=False)
    frozen=code()
    save(dest/'manifest.json',dict(code=frozen,db=digest(DB),repeats=a.n,strategy=a.strategy,cases=cases,insight=a.analysis))
    coordinator.LOG=dest/'traces.jsonl'
    app,_=application(ad.configured(True),a.analysis,planner_strategy=a.strategy)
    core=app.extensions['planning'];core.inner.capture=True
    def one(case,rep):
        result=[]
        sid=key()
        with app.test_client() as c:
            for i,item in enumerate(cases[case]):
                t=time.monotonic()
                try:
                    r=c.post('/api/ask',json=dict(question=item['question'],session_id=sid,client_request_id=key(),expected_revision=i)).get_json()
                    tr=core.audit.get(r['request_id'],{})
                    groups=[dict(filters=g['filters'],rows=g['rows'],status=g['status'],sources=sorted(set(x['record_id'] for x in g['sources'])),delta=g.get('delta')) for g in r.get('groups',[])]
                    entry=dict(status=r['status'],answer=r['answer'],overview=r.get('manager_overview'),groups=groups,request=r['request_id'],sql=tr.get('main_queries'),errors=tr.get('validation_errors'),events=tr.get('events'),anchor=tr.get('anchor'),committed=tr.get('commit'),timing=tr.get('elapsed_ms'))
                    entry['query_ms']=round((time.monotonic()-t)*1000)
                    entry['charts']=[dict(kind=v['kind'],field=v['field'],count=len(v['points'])) for v in r.get('charts',[])]
                    entry['route']=tr.get('route')
                    if a.analysis and r.get('analysis',{}).get('eligible'):
                        u=time.monotonic()
                        ai=c.post('/api/insight',json=dict(session_id=sid,request_id=r['request_id'],data_version=r['data_version'],trigger='auto')).get_json()
                        entry['insight']=ai.get('analysis_status')
                        entry['analysis_ms']=round((time.monotonic()-u)*1000)
                        entry['verified_claims']=all(any(f['id'] in x['evidence'] and f['text']==x['text'] for f in r.get('fact_set',{}).get('choices',[])) for x in ai.get('claims',[]))
                except Exception as e:entry=dict(status='exception',answer=type(e).__name__,groups=[])
                entry.update(item,case=case,turn=i+1,rep=rep,ms=round((time.monotonic()-t)*1000))
                result.append(entry)
        return result
    jobs=[]
    for rep in range(1,a.n+1):
        keys=list(cases);random.Random(888+rep).shuffle(keys);jobs.extend((k,rep) for k in keys)
    with (dest/'results.jsonl').open('x',encoding='utf8') as f,ThreadPoolExecutor(a.workers) as pool:
        for i,task in enumerate(as_completed(pool.submit(one,*job) for job in jobs)):
            for r in task.result():f.write(pack(r)+'\n')
            f.flush();print(i+1,'/',len(jobs),flush=True)
    core.close()
    assert frozen==code(),'application source changed during replay'
    grade(dest)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('name');p.add_argument('--groups');p.add_argument('--direct',action='store_true')
    p.add_argument('--strategy',default='v3');p.add_argument('--grade',action='store_true')
    p.add_argument('--analysis',action='store_true');p.add_argument('--workers',type=int,default=5)
    p.add_argument('-n',type=int,default=1)
    run(p.parse_args())
