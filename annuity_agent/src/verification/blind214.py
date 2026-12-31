from .oracle214 import *
from .baseline import OUT,save
from .panel import *
from planning import coordinator
from planning.contracts import pack
from concurrent.futures import ThreadPoolExecutor,as_completed
from collections import Counter
from io import BytesIO
from presentation.render import Presentation
import time,random,sys,traceback

def deck(c,sid,i,dest,record=None):
    d=c.post('/api/decks',json=dict(session_id=sid,expected_revision=i,client_request_id=key())).get_json()
    if not d or not d.get('job_id'):return 'error'
    path='/api/decks/'+d['job_id'];tail='?session_id='+sid
    for _ in range(240):
        r=c.get(path+tail).get_json()
        if r['status'] in ('ready','failed'):break
        time.sleep(.5)
    if record is not None:
        record['deck_template']=r.get('template')
        record['events'].extend(r.get('events',[]))
    if r['status']=='ready':
        blob=c.get(path+'/download'+tail).data
        if len(Presentation(BytesIO(blob)).slides)!=r['pages']:return 'invalid'
        dest.write_bytes(blob)
    return r['status']

def run(folder,workers=4):
    f=folder/'fixed.json';assert digest(f)==(folder/'fixed.sha256').read_text()
    manifest=json.loads(f.read_text('utf8'))
    assert manifest['source']==code() and manifest['db']==digest(DB)
    cases=manifest['cases'];coordinator.LOG=folder/'traces.jsonl'
    app,_=application(ad.configured(True),True,planner_strategy='v3')
    core=app.extensions['planning'];core.inner.capture=True
    def one(job):
        j,rep=job;case=cases[j];sid=key()
        rs=[]
        with app.test_client() as c:
            for i,t in enumerate(case['turns']):
                row=dict(case=j+1,rep=rep,turn=i+1,category=case['category'],text=t['question'])
                r={};ai={};export=None
                try:
                    start=time.monotonic()
                    r=c.post('/api/ask',json=dict(session_id=sid,question=t['question'],expected_revision=i,client_request_id=key())).get_json()
                    tr=core.audit.get(r['request_id'],{})
                    row.update(ms=round((time.monotonic()-start)*1000),request=r['request_id'],status=r['status'],events=tr.get('events',[]),
                               actual=[g['filters'] for g in r.get('groups',[])],answer=r['answer'],plan=r.get('planning_summary'),materials=r.get('materials'),
                               rows=[[{k:x.get(k) for k in ('report_q','manager_id','record_id',g['filters']['metric'])} for x in g['rows']] for g in r.get('groups',[])])
                    if r.get('analysis',{}).get('eligible'):
                        start=time.monotonic()
                        ai=c.post('/api/insight',json=dict(session_id=sid,request_id=r['request_id'],data_version=r['data_version'],trigger='auto')).get_json()
                        row.update(insight=ai.get('analysis_status','error'),ai_ms=round((time.monotonic()-start)*1000),claims=ai.get('claims'))
                    if t.get('deck'):
                        start=time.monotonic();export=deck(c,sid,i+1,folder/f'case{j+1}-{rep}.pptx',row)
                        row.update(export=export,deck_ms=round((time.monotonic()-start)*1000))
                    grade(t,r,ai,export)
                    row['grade']='通过'
                except Block as e:row.update(grade='卡住',why=str(e))
                except Wrong as e:row.update(grade='偏差',why=str(e))
                except Exception as e:row.update(grade='故障',why=type(e).__name__,trace=traceback.format_exc()[-550:])
                rs.append(row)
        return rs
    jobs=[]
    for rep in range(1,4):
        order=list(range(len(cases)));random.Random(2718+rep).shuffle(order)
        jobs.extend((j,rep) for j in order)
    with (folder/'results.jsonl').open('x',encoding='utf8') as output,ThreadPoolExecutor(workers) as pool:
        for i,fut in enumerate(as_completed(pool.submit(one,p) for p in jobs)):
            for r in fut.result():output.write(pack(r)+'\n')
            output.flush()
            if i%5==4:print(i+1,len(jobs),flush=True)
    core.close()
    assert manifest['source']==code() and manifest['db']==digest(DB)
    rs=[json.loads(x) for x in (folder/'results.jsonl').read_text('utf8').splitlines()]
    print(Counter(r['grade'] for r in rs))
    print(Counter((r['case'],r['turn'],r['why']) for r in rs if 'why' in r))
if __name__=='__main__':
    folder=OUT/sys.argv[1]
    if len(sys.argv)>2:freeze(folder,int(sys.argv[2]))
    run(folder)
