"""Independent cell-level census. No live models: this checks the direct route and chart/row integrity."""
import sys,sqlite3,json,time
from collections import Counter
from decimal import Decimal
from .panel import application,ad,query
from .baseline import DB,OUT,digest,save
from .replay import code
from planning import coordinator

def run(folder):
    folder.mkdir(parents=True)
    app,_=application(ad.configured(False),False,planner_strategy='v3')
    core=app.extensions['planning'];core.inner.capture=True
    coordinator.LOG=folder/'traces.jsonl'
    src=code();ver=digest(DB)
    db=sqlite3.connect(DB.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
    checks=[];seen=set();counts=Counter()
    with app.test_client() as client:
        for q in core.meta['quarters']:
            expected={x[0]:x[1:] for x in db.execute('select record_id,manager_id,plan_type,portfolio_type,return_kind,return_pct,return_pct_status,report_id from performance where report_q=?',(q,))}
            ask=query(ids=[],start=q,end=q,series=[dict(metric='return_pct',plan='',category='',kind='')])
            t=time.monotonic()
            r=client.post('/api/series',json=ask).get_json()
            ms=round((time.monotonic()-t)*1000)
            assert r['status']=='ok' and not r.get('partial') and r['planning_summary']['state_committed'],(q,r['answer'])
            assert not core.audit[r['request_id']]['events']
            cols=r['return_overview']['items']
            assert len(expected)==len(cols)==len(set(row['record_id'] for row in cols)),q
            points={t['record']:t for chart in r['charts'] for t in chart['points']}
            sources={(s['record_id'],s['report_id']) for g in r['groups'] for s in g['sources'] if s['field_name']=='return_pct'}
            assert len(points)==len(expected)
            for item in cols:
                rid=item['record_id']
                assert rid not in seen
                seen.add(rid)
                mid,plan,category,kind,val,state,report=expected[rid]
                assert (rid,report) in sources
                assert [item[k] for k in ('report_q','manager_id','plan','category','kind','value','status')]==[q,mid,plan,category,kind,val,state]
                assert points[rid]['value']==val and bool(points[rid]['missing'])==(state!='VALID')
                counts[state]+=1
                if state!='VALID':assert val is None and item['rank'] is None
                else:
                    if Decimal(val)==0:counts['zero']+=1
                    peers=[Decimal(x[4]) for x in expected.values() if x[1:4]==(plan,category,kind) and x[5]=='VALID']
                    rank=1+sum(v>Decimal(val) for v in peers)
                    assert item['rank']==rank and item['valid_count']==len(peers),(q,rid,item['rank'],rank,item['valid_count'],len(peers))
            checks.append(dict(quarter=q,read_ms=ms,count=len(cols),valid=sum(i['status']=='VALID' for i in cols),query_count=r['planning_summary']['main_queries']))
            print(q,len(cols),ms,flush=True)
    assert code()==src and ver==digest(DB) and db.execute('select count(*) from performance').fetchone()[0]==len(seen)
    core.close();db.close()
    save(folder/'cells.json',dict(source=src,db=ver,total=len(seen),statuses=counts,periods=checks))
    print(len(seen),counts)
if __name__=='__main__':run(OUT.parent/'v215'/sys.argv[1])
