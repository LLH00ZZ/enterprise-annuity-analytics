"""Re-test only a used set. Never count it toward the fresh-set gates."""
from .blind214 import *
from .replay import parse,OLD
def audit(name,focus,repeat):
    dest=OUT/name;dest.mkdir()
    cases=json.loads((OUT/(sys.argv[4] if len(sys.argv)>4 else 'blind1')/'fixed.json').read_text('utf8'))['cases']
    trials=[(i,cases[i-1]['turns']) for i in focus]
    app,_=application(ad.configured(True),True,planner_strategy='v3')
    core=app.extensions['planning'];core.inner.capture=True;coordinator.LOG=dest/'traces.jsonl'
    def one(job):
        (num,tests),rep=job;sid=key();rows=[]
        with app.test_client() as c:
            for i,t in enumerate(tests):
                r=c.post('/api/ask',json=dict(session_id=sid,question=t['question'],expected_revision=i,client_request_id=key())).get_json()
                try:grade(t,r,{},deck(c,sid,i+1,dest/f'case{num}-{rep}.pptx') if t.get('deck') else None);err=''
                except Exception as e:err=str(e) or type(e).__name__
                row=dict(case=num,rep=rep,turn=i+1,question=t['question'],answer=r['answer'],status=r['status'],error=err,plans=[g['filters'] for g in r.get('groups',[])],request=r['request_id'])
                rows.append(row)
                if err:print(num,rep,i,err,r['answer'][:66].replace('\n',' '),flush=True)
        return rows
    with ThreadPoolExecutor(4) as pool:rows=sum(pool.map(one,[(t,rep) for rep in range(repeat) for t in trials]),[])
    save(dest/'results.json',rows)
    print('PASS',sum(not r['error'] for r in rows),'/',len(rows))
    core.close()
if __name__=='__main__':audit(sys.argv[1],[int(k) for k in sys.argv[2].split(',')],int(sys.argv[3]))
