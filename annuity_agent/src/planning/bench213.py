"""Paired fresh-session replay against the actual HTTP handler. No test input reaches production code except the current user utterance."""
from .audit213 import OUT,manifest,save,C,HERE
from .field_run import grade
from . import coordinator,adapter as ad
from .coordinator import key
from .webapp import application
import sys,json,threading,time,hashlib
from concurrent.futures import ThreadPoolExecutor
def load(setname):
    index=json.loads((OUT/'baseline.json').read_text('utf8'))
    if setname=='core':
        return [c for k in ('old','main','u') for c in load(k) if c['id'] in ('C01','G13','U03','U05','U07','U08')]
    if setname=='blind':
        p=OUT/'blind.json'
        assert C.digest(p)==(OUT/'blind.sha').read_text().strip()
    else:
        n={'old':'intent/questions','main':'generalization/questions','u':'generalization/unseen_questions'}[setname]
        p=OUT.parent/(n+'.json')
        assert C.digest(p)==index['files'][n]
    d=json.loads(p.read_text('utf8'))
    assert d['db']==index['db']==C.digest(C.DB)
    return d['cases']
def code_id():
    from .schema213 import MATRIX
    files=[p for p in HERE.glob('*.py') if not p.name.startswith(('field_','probe_','test_','audit','bench','blind','report','web213','release','check'))]
    return hashlib.sha256(b''.join(p.read_bytes() for p in sorted(files+[HERE/'settings.json']))).hexdigest()
def run(name,suites,repeats=1,mode='unified',workers=7):
    repeats=int(repeats);workers=int(workers)
    coordinator.LOG=OUT/(name+'.traces')
    ids=['G13','U03','U05','U07','U08','C01']
    cases=[]
    for k in suites.split(','):
        if k=='core':cases.extend([c for x in ['old','main','u'] for c in load(x) if c['id'] in ids])
        else:cases.extend(load(k))
    frozen=code_id()
    modes=['legacy','unified'] if mode=='paired' else [mode]
    engines={}
    for m in modes:
        app,_=application(ad.configured(True),False,planner_strategy=m)
        engine=app.extensions['planning'];engine.inner.capture=True
        engines[m]=app,engine
    lock=threading.Lock()
    def one(arg):
        rep,c=arg
        allrows=[]
        for strategy in modes[::1 if (rep+int(c['id'][1:]))%2 else -1]:
            app,engine=engines[strategy]
            with app.test_client() as client:
                sid=key()
                for i,t in enumerate(c['turns']):
                    before=time.monotonic()
                    res=client.post('/api/ask',json=dict(session_id=sid,question=t['question'],expected_revision=i,client_request_id=key()))
                    elapsed=round((time.monotonic()-before)*1000)
                    r=res.get_json();tr=engine.audit[r['request_id']]
                    errors=grade(t,r)
                    gs=r.get('groups',[])
                    filters=[g['filters'] for g in gs]
                    result=[(g['filters']['metric'],g['filters']['start'],g['filters']['end'],g['filters']['ids'],[(z.get('record_id'),z.get(g['filters']['metric'])) for z in g['rows']],g.get('delta')) for g in gs]
                    if t['expect'] and len(t['expect'])>1 and [x['metric'] for x in t['expect']]!=[x['metric'] for x in filters]:errors.append('任务顺序')
                    if t.get('stop') and r['status']!=t['stop']:errors.append('拒答类型')
                    row=dict(id=c['id']+'-'+str(i+1),cat=c['cat'],split=c['split'],strategy=strategy,rep=rep,question=t['question'],
                        expected=t['expect'],answer=r['answer'],status=r['status'],result=result,errors=errors,ms=elapsed,filters=filters,trace=tr)
                    with lock:
                        log.write(json.dumps(row,ensure_ascii=False)+'\n');log.flush()
                    allrows.append(row)
        return allrows
    with (OUT/(name+'.jsonl')).open('x',encoding='utf8') as log,ThreadPoolExecutor(workers) as pool:
        jobs=[(i,c) for i in range(1,repeats+1) for c in cases]
        rows=[]
        for j,b in enumerate(pool.map(one,jobs)):
            rows.extend(b)
            if (j+1)%len(cases)==0:print(name,j+1,len(rows),sum(not r['errors'] for r in rows),flush=True)
    for _,e in engines.values():e.close()
    assert frozen==code_id() and C.digest(C.DB)==json.loads((OUT/'baseline.json').read_text('utf8'))['db']
    save(name+'.json',dict(code=frozen,db=C.digest(C.DB),suites=suites,repeats=repeats,rows=rows))
if __name__=='__main__':run(*sys.argv[1:])
