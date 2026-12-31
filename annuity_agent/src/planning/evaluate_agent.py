"""Exercise actual local HTTP, recursively compare every visible value with the official database."""
from .webapp import application
from .coordinator import ad,LOG,key,pack
from .scenarios import A,R,S,item
from decimal import Decimal as D,ROUND_HALF_UP
from concurrent.futures import ThreadPoolExecutor,as_completed
import argparse,json,time,threading,logging,hashlib
import requests
C=ad.cat
OUT=LOG.parent
def rounded(n,d):return (n.quantize(D(1).scaleb(-d),rounding=ROUND_HALF_UP))
def verify_value(db,r,k):
    mid=r.get('manager_id');q=r['report_q']
    if not mid:
        ref=db.execute('select * from national_snapshot where report_q=?',(q,)).fetchone()
        return {x:ref[x] for x in (C.NAT if k=='overview' else [k])},ref['record_id']
    if 'return_kind' in r:
        args=(q,r['plan_type'],r['portfolio_type'],r['return_kind'])
        pool=list(db.execute('select * from performance where report_q=? and plan_type=? and portfolio_type=? and return_kind=?',args))
        ref=next(x for x in pool if x['manager_id']==mid)
        valid=[D(x['return_pct']) for x in pool if x['return_pct_status']=='VALID']
        rate=ref[R]
        return dict(return_pct=rate,return_pct_status=ref['return_pct_status'],rank=1+sum(x>D(rate) for x in valid) if rate!=None else None,valid_count=len(valid)),ref['record_id']
    pool=list(db.execute('select * from manager_scale where report_q=?',(q,)))
    ref=next(x for x in pool if x['manager_id']==mid)
    assets=D(ref[A]);total=sum(D(x[A]) for x in pool)
    v=dict(assets_wan=ref[A],portfolio_count=ref['portfolio_count'],rank=1+sum(D(x[A])>assets for x in pool),share_pct=rounded(100*assets/total,6),total_wan=total)
    if k=='assets_yi':v[k]=assets/10000
    if k in ('yoy_pct','yoy_wan','qoq_pct','delta_wan'):
        n=int(q[:4])*4+int(q[-1])-1-(4 if k.startswith('yoy') else 1)
        base=db.execute('select assets_wan from manager_scale where manager_id=? and report_q=?',(mid,f'{n//4}Q{n%4+1}')).fetchone()
        v[k]=None if not base else assets-D(base[0]) if k.endswith('wan') else rounded((assets-D(base[0]))*100/D(base[0]),4)
    return v,ref['record_id']
def grade(c,r,tr,a,stats):
    errors=[];oracle=[]
    def test(ok,k):
        if not ok:errors.append(k)
    test(c['status']==r['status'],'status:'+r['status'])
    if c.get('calls')!=None:test(c['calls']==tr['main_queries'],'queries')
    test(c.get('tool',False)==tr['attempted'],'retrieval')
    if c.get('tool'):test(tr.get('selected') in (c.get('metrics') or []),'candidate')
    if c.get('parallel'):test(tr.get('overlap'),'parallel')
    if c.get('dependency'):test(not tr.get('overlap') and len(tr.get('layers',[]))==2,'dependency')
    if c.get('metrics'):
        groups=r.get('groups',[])
        test([g['filters']['metric'] for g in groups]==c['metrics'],'tasks')
        with C.closing(C.ro()) as db:
            for j,g in enumerate(groups):
                p=g['filters'];rows=g['rows'];k=p['metric'];refs=g['sources']
                ids=c['ids'];q=c['quarter']
                if c.get('pairs'):mid,q=c['pairs'][j];ids=[mid]
                if c.get('start'):
                    test(p['start']==c['start'] and len(rows)==c['count'],'trend')
                if ids is not None:test([x['manager_id'] for x in rows if 'manager_id' in x]==ids,'actors')
                test(q==p['end'] and (c.get('start') or q)==p['start'],'date')
                if k==R:
                    for label,attr in [('cat','category'),('plan','plan'),('kind','kind')]:
                        if c.get(label):test(p[attr]==c[label],attr)
                test(bool(rows and refs),'evidence')
                for ref in refs:
                    origin=db.execute("select report_id,raw_text from field_trace where record_id=? and field_name=? and status='ACTIVE'",(ref['record_id'],ref['field_name'])).fetchone()
                    test(origin and list(origin)==[ref['report_id'],ref['raw_text']],'trace')
                values=[]
                for row in rows:
                    data,rid=verify_value(db,row,k)
                    oracle.append(dict(task=g['id'],q=row['report_q'],id=row.get('manager_id'),values={x:str(y) if type(y)==D else y for x,y in data.items()},record=rid))
                    test(row['record_id']==rid and any(x['record_id']==rid for x in refs),'record')
                    for field,val in data.items():
                        test(D(str(row[field]))==val if type(val)==D and row.get(field)!=None else val==row.get(field),field)
                    if data.get(k)!=None:values.append(D(str(data[k])))
                if len(values)==2 and len(ids or [])==2 and len(p['ids'])==2:
                    d=g.get('delta')
                    test(d and D(d['value'])==values[0]-values[1] and d['unit']==('个百分点' if C.LABELS[k][1]=='%' else C.LABELS[k][1]),'delta')
    else:test(not r.get('rows') and not tr['main_queries'],'unexpected_query')
    if a is not None:
        test(a.get('analysis_status')=='ready','analysis:'+a.get('analysis_status','missing'))
        if a.get('analysis_status')=='ready':
            test(all(x['evidence'] and all(e in a['evidence'] and all(k in a['extra_sources'] for k in a['evidence'][e]['source_keys']) for e in x['evidence']) for x in a['claims']),'citation')
            if len(r.get('groups',[]))>1:test(stats.get('calls')==1 and a.get('protocol')=='aggregate.v1','aggregate')
    return sorted(set(errors)),oracle
def evaluate(cases,name,live,workers=2):
    before=ad.cat.digest(C.DB)
    app,tag=application(ad.configured(live));s=app.extensions['planning'];s.inner.capture=True
    server=ad.evaluation.make_server('127.0.0.1',0,app,threaded=True)
    url=f'http://127.0.0.1:{server.server_port}'
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    def run(case):
        result=[];sid=key();rev=0
        with requests.Session() as http:
            http.trust_env=False
            for c in case['turns']:
                payload=dict(session_id=sid,client_request_id=key(),expected_revision=rev)
                if c.get('choice') and result and result[-1].get('clarification_id'):
                    last=result[-1];payload.update(clarification_id=last['clarification_id'],choice_id='share_pct',base_turn_id=last['base_turn_id'])
                else:payload.update(question=c['question'])
                start=time.monotonic()
                res=http.post(url+'/api/ask',json=payload,timeout=35);res.raise_for_status()
                r=res.json();rev=r['revision'];rid=r['request_id'];tr=s.audit[rid];a=None;stats={}
                first=round((time.monotonic()-start)*1000)
                if live and r.get('analysis',{}).get('eligible'):
                    rr=http.post(url+'/api/insight',json=dict(session_id=sid,request_id=rid,data_version=r['data_version'],trigger=r['analysis']['trigger']),timeout=18)
                    a=rr.json();stats=s.analysis.entries[rid].get('stats',{}).copy()
                    if a['analysis_status']!='ready' and rr.status_code!=429:
                        retry=http.post(url+'/api/insight',json=dict(session_id=sid,request_id=rid,data_version=r['data_version'],trigger='manual'),timeout=18)
                        a=retry.json();stats=dict(s.analysis.entries[rid].get('stats',{}),first_attempt=stats)
                elapsed=round((time.monotonic()-start)*1000)
                try:errors,oracle=grade(c,r,tr,a,stats)
                except Exception as e:errors,oracle=['oracle:'+type(e).__name__],[]
                if c.get('table_only') and (a or tr['events'] or any(b['events'] for b in tr['batches'])):errors.append('table_only')
                if live and c.get('parallel') and not c.get('table_only') and not a:errors.append('no_analysis')
                result.append(dict(expected=c,question=c['question'],answer=r['answer'],status=r['status'],turn=r['turn_id'],base_turn_id=r.get('base_turn_id'),clarification_id=r.get('clarification_id'),filters=r['filters'],warnings=r['warnings'],groups=r.get('groups',[]),trace=tr,analysis=a,stats=stats,errors=errors,oracle=oracle,first_ms=first,total_ms=elapsed))
        return dict(id=case['id'],category=case['category'],turns=result,ok=all(not t['errors'] for t in result))
    records={}
    try:
        with ThreadPoolExecutor(workers) as pool:
            jobs={pool.submit(run,c):c for c in cases}
            for f in as_completed(jobs):
                result=f.result()
                records[result['id']]=result
                if not result['ok']:
                    for t in result['turns']:
                        if t['errors']:print(result['id'],t['question'],t['errors'],t['answer'][:46],flush=True)
                if len(records)%10==0:print(len(records),'/',len(cases),flush=True)
                if live:(OUT/(name+'.partial')).write_text(pack(records),'utf8')
    finally:server.shutdown();server.server_close();thread.join();s.close()
    assert before==ad.cat.digest(C.DB)
    source_sha={str(p.name):ad.cat.digest(p) for p in LOG.parent.parent.joinpath('src/planning').glob('*.py')}
    data=dict(sources=source_sha,label=name,live=live,version=s.meta['version'],db=before,model=s.cfg['model'],scenarios=[records[c['id']] for c in cases])
    (OUT/(name+'.json')).write_text(pack(data),'utf8')
    (OUT/(name+'.partial')).unlink(missing_ok=True)
    print(name,sum(r['ok'] for r in records.values()),'/',len(records))
    return all(r['ok'] for r in records.values())
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('split',choices=['dev','reserved','all','demo'])
    p.add_argument('--live',action='store_true')
    p.add_argument('--workers',type=int,default=2)
    a=p.parse_args()
    cases=[]
    for split in (['dev','reserved'] if a.split=='all' else [a.split]):
        path=OUT/(split+'.json')
        raw=path.read_bytes()
        if split!='demo':
            assert hashlib.sha256(raw).hexdigest()==dict(dev='21809e45e50ba1b274cff0971c63c7b383beddaedd8b1d66b6cca8bf757fb2ad',reserved='b62b1f247d5b8e73010a5c6c2ccb7b216717dda1d071359c6b378df03145a205')[split]
        cases+=json.loads(raw)
    raise SystemExit(not evaluate(cases,('live-' if a.live else 'offline-')+a.split,a.live,a.workers))
