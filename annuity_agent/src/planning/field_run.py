"""Repeat entire dialogues in fresh sessions. One immutable result file per run."""
from .field_cases import DIR,C,D
from .webapp import application
from . import coordinator
from .coordinator import ad,key
from concurrent.futures import ThreadPoolExecutor
import hashlib,sys,time,json,threading
from pathlib import Path
SHA='895899dedd8b6d4c23e4c80d38a6cfe845ae95030a577a94ffdac16ad9f276ad'
def grade(t,r):
    gs=r.get('groups',[]);exp=t['expect']
    errors=[]
    if not exp:
        if r['status'] not in ('unavailable','need_clarification','unsupported') or r.get('rows') or gs or r['understanding']['main_queries']:errors.append('应停查')
        return errors
    if r['status']!='ok':return ['未回答']
    if len(gs)!=len(exp):errors.append('任务数')
    for x in exp:
        g=next((y for y in gs if y['filters']['metric']==x['metric']),None)
        if not g:errors.append('指标');continue
        f=g['filters'];rows=g['rows']
        if f['start']!=x['quarter'] or f['end']!=x['quarter']:errors.append('季度')
        if x['metric']=='return_pct' and [f.get(k) for k in ['plan','category','kind']]!=x.get('basis',['SINGLE','FI','YTD']):errors.append('口径')
        if f['ids']!=x['ids'] or [z.get('manager_id') for z in rows if z.get('manager_id')]!=x['ids']:errors.append('对象或顺序')
        if [z.get('record_id') for z in rows]!=x['records'] or not set(x['records'])<={s['record_id'] for s in g['sources']}:errors.append('记录')
        vals=[z.get(x['metric']) for z in rows]
        if None in vals or list(map(D,map(str,vals)))!=list(map(D,x['values'])):errors.append('值')
        if x['delta'] is not None:
            d=g.get('delta')
            if not d or D(d['value'])!=D(x['delta']) or d['unit']!=x['unit']:errors.append('差值')
    return list(dict.fromkeys(errors))
def digest():
    return {p.name:C.digest(p) for p in Path(__file__).parent.glob('*.py') if not p.name.startswith(('test_','field_','probe_'))}
def run(name,split='all',repeats=3,only=()):
    cold=split=='unseen'
    raw=(DIR/('unseen_questions.json' if cold else 'questions.json')).read_bytes()
    expected_sha='dcf60f53f1e1c373a8ea860989a7e39f5242dd90dc81dc5b537a69b1c8cdcbb0' if cold else SHA
    assert hashlib.sha256(raw).hexdigest()==expected_sha
    data=json.loads(raw);assert data['db']==C.digest(C.DB)
    app,_=application(ad.configured(True),False)
    engine=app.extensions['planning'];engine.inner.capture=True
    coordinator.LOG=DIR/(name+'.trace')
    subset=[c for c in data['cases'] if (split=='all' or c['split']==split) and (not only or c['id'] in only)]
    stamp=digest()
    lock=threading.Lock()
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
                reduced=[(g['filters']['metric'],g['filters']['start'],g['filters']['end'],g['filters']['ids'],[(z.get('record_id'),z.get(g['filters']['metric'])) for z in g['rows']],g.get('delta')) for g in r.get('groups',[])]
                row=dict(id=c['id']+'-'+str(idx+1),rep=rep,split=c['split'],cat=c['cat'],question=t['question'],expected=t['expect'],answer=r['answer'],status=r['status'],errors=errs,
                         ms=round((time.monotonic()-start)*1000),result=reduced,filters=[g['filters'] for g in r.get('groups',[])],trace=tr)
                res.append(row)
                with lock:
                    fp.write(json.dumps(row,ensure_ascii=False)+'\n');fp.flush()
        return res
    rows=[]
    with (DIR/(name+'.jsonl')).open('x',encoding='utf8') as fp,ThreadPoolExecutor(4) as pool:
        for rep in range(1,repeats+1):
            batch=[r for group in pool.map(one,subset) for r in group]
            rows.extend(batch)
            print(name,rep,len(batch),sum(bool(r['errors']) for r in batch if r['split']=='dev'),'dev misses',flush=True)
    engine.close()
    assert C.digest(C.DB)==data['db'] and digest()==stamp
    result=dict(sha=expected_sha,db=data['db'],src=stamp,live=True,split=split,rows=rows)
    with (DIR/(name+'.json')).open('x',encoding='utf8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
if __name__=='__main__':run(*sys.argv[1:3],**({'repeats':int(sys.argv[3]),'only':sys.argv[4:]} if len(sys.argv)>3 else {}))
