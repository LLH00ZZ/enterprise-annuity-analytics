"""Paired first-response regression, real HTTP and SQLite. No model quota needed."""
from test_insight import ad,verified,service,OUT,threading,json,time
import evaluate as ev
import logging,requests,math,statistics
from collections import Counter
from contextlib import contextmanager

@contextmanager
def server(split,enabled):
    base=ad.Service(False,'enhanced',capture=True,replay=split)
    wrapped=service.Analysis(base,infer=verified)
    wrapped.enabled=enabled
    app=ev.create_app(wrapped)
    service.register(app,wrapped)
    srv=ev.make_server('127.0.0.1',0,app,threaded=True)
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    try:yield f'http://127.0.0.1:{srv.server_port}/api/',base
    finally:
        srv.shutdown()
        srv.server_close()
        wrapped.close()

def run():
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    OUT.mkdir(parents=True,exist_ok=True)
    status=Counter()
    result=[]
    with requests.Session() as client:
        client.trust_env=False
        for split in ('90','dev','sealed'):
            cases=ev.dataset(split)
            baseline={r['id']:r['digest'] for r in ad.load(ad.REPORT/(split+'-enhanced-offline.json'))['rows']}
            with server(split,False) as off,server(split,True) as on:
                for index,c in enumerate(cases):
                    rec=dict(split=split,id=c['id'])
                    compare=[]
                    for root,s in ([on,off] if index%2 else [off,on]):
                        t=time.perf_counter()
                        resp=client.post(root+'ask',json={'question':c['question'],'session_id':c['session']},timeout=30)
                        resp.raise_for_status()
                        r=resp.json()
                        rec['enabled_ms' if root==on[0] else 'baseline_ms']=round(1000*(time.perf_counter()-t),3)
                        assert not ev.grade(c,r,s.audit.pop(r['request_id'])),(split,c['id'])
                        assert ad.sha([r[k] for k in ('status','rows','columns','sources','comparisons')])==baseline[c['id']]
                        compare.append({k:v for k,v in r.items() if k not in ('request_id','analysis')})
                        if root==on[0]:target=r
                    assert compare[0]==compare[1],c['id']
                    flag=target.get('analysis',{})
                    if flag.get('eligible'):
                        payload={k:target[k] for k in ('request_id','data_version','session_id')}
                        d=client.post(on[0]+'insight',json=dict(payload,trigger='manual'),timeout=20).json()
                        rec['analysis']=d['analysis_status']
                        if rec['analysis']!='ready':
                            rec['reason']=d.get('message')
                        assert rec['analysis'] in ('ready','skipped'),rec
                    else:rec['analysis']=flag.get('reason_code','not_applicable')
                    status[rec['analysis']]+=1
                    result.append(rec)
            print(split,len(result),status,flush=True)
    def timing(k):
        t=sorted(x[k] for x in result)
        return dict(p50=statistics.median(t),p95=t[math.ceil(len(t)*.95)-1])
    summary=dict(pairs=len(result),analysis=status,baseline=timing('baseline_ms'),enabled=timing('enabled_ms'))
    print(summary)
    (OUT/'paired.json').write_text(json.dumps(dict(summary=summary,rows=result),ensure_ascii=False,indent=2),encoding='utf8')

if __name__=='__main__':run()
