"""Exercise actual /api/ask, excluding the independent analysis endpoint."""
from .probe_cases import DIR,C,D
from .webapp import application
from .coordinator import ad,key
from concurrent.futures import ThreadPoolExecutor
import math,sys,hashlib,json,time
from pathlib import Path
SHA='94455207152f6b08c84bc22a5d2f64e6d077e545143c5f60a452511a20a3c66b'
def grade(t,r):
    gs=r.get('groups',[]);exp=t['expect']
    errors=[]
    if not exp:
        if r['status'] not in ('unavailable','need_clarification','unsupported') or r.get('rows') or gs or r['understanding']['main_queries']:errors.append('未拦截')
        return errors
    if r['status']!='ok':return ['未回答']
    if len(gs)!=len(exp):errors.append('任务数')
    for x in exp:
        g=next((y for y in gs if y['filters']['metric']==x['metric']),None)
        if not g:errors.append('指标');continue
        f=g['filters'];rows=g['rows']
        if f['start']!=x['quarter'] or f['end']!=x['quarter']:errors.append('季度')
        if x['metric']=='return_pct' and [f.get(k) for k in ['plan','category','kind']]!=['SINGLE','FI','YTD']:errors.append('口径')
        if f['ids']!=x['ids'] or [z.get('manager_id') for z in rows if z.get('manager_id')]!=x['ids']:errors.append('对象或顺序')
        if [z.get('record_id') for z in rows]!=x['records'] or not set(x['records'])<={s['record_id'] for s in g['sources']}:errors.append('记录')
        vals=[z.get(x['metric']) for z in rows]
        if None in vals or list(map(D,map(str,vals)))!=list(map(D,x['values'])):errors.append('值')
        if x['delta'] is not None:
            d=g.get('delta')
            if not d or D(d['value'])!=D(x['delta']) or d['unit']!=x['unit']:errors.append('差值')
    return list(dict.fromkeys(errors))
def run(name,live=True,split='dev',only=()):
    raw=(DIR/'questions.json').read_bytes()
    assert hashlib.sha256(raw).hexdigest()==SHA
    data=json.loads(raw);assert data['db']==C.digest(C.DB)
    app,_=application(ad.configured(live),False)
    engine=app.extensions['planning'];engine.inner.capture=True
    subset=[c for c in data['cases'] if (split=='all' or c['split']==split) and (not only or c['id'] in only)]
    def one(c):
        res=[]
        with app.test_client() as client:
            sid=key()
            for idx,t in enumerate(c['turns']):
                start=time.monotonic()
                out=client.post('/api/ask',json=dict(session_id=sid,question=t['question'],expected_revision=idx,client_request_id=key()))
                assert out.status_code==200,(c['id'],out.status_code)
                r=out.get_json();tr=engine.audit[r['request_id']]
                errs=grade(t,r)
                row=dict(id=c['id']+'-'+str(idx+1),cat=c['cat'],question=t['question'],expected=t['expect'],answer=r['answer'],status=r['status'],errors=errs,
                         ms=round((time.monotonic()-start)*1000),filters=[g['filters'] for g in r.get('groups',[])],trace=tr)
                res.append(row)
                if errs and split!='hold':print(row['id'],t['question'],errs[:3],r['answer'][:45],flush=True)
        return res
    src={p.name:C.digest(p) for p in Path(__file__).parent.glob('*.py')}
    with ThreadPoolExecutor(3) as pool:rows=[r for group in pool.map(one,subset) for r in group]
    engine.close()
    assert C.digest(C.DB)==data['db']
    result=dict(sha=SHA,db=data['db'],src=src,live=live,split=split,rows=rows)
    with (DIR/(name+'.json')).open('x',encoding='utf8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(name,sum(not r['errors'] for r in rows),len(rows))
if __name__=='__main__':run(sys.argv[1],'offline' not in sys.argv,sys.argv[2])
