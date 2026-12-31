from .panel import *
from .baseline import OUT,save
from .business import SHOW
from planning import coordinator
from materials import snapshot
from concurrent.futures import ThreadPoolExecutor
import sys,time
def run(dest):
    dest.mkdir()
    coordinator.LOG=dest/'traces.jsonl'
    app,_=application(ad.configured(True),True,planner_strategy='v3')
    core=app.extensions['planning']
    def one(item):
        i,seq=item
        with app.test_client() as c:
            sid=key();rs=[]
            for n,q in enumerate(seq):
                r=c.post('/api/ask',json=dict(question=q,session_id=sid,expected_revision=n,client_request_id=key())).get_json()
                rs.append(r)
                print(i,n,r['status'],r.get('materials'),r.get('warnings'),[k['kind'] for k in r.get('charts',[])],r['answer'][:28],flush=True)
            for r in reversed(rs):
                if r.get('analysis',{}).get('eligible'):
                    x=c.post('/api/insight',json=dict(session_id=sid,request_id=r['request_id'],data_version=r['data_version'],trigger='auto')).get_json()
                    print('late',i,r['turn_id'],x.get('analysis_status'),flush=True)
            snap=snapshot(core,sid,len(seq));save(dest/('frozen'+str(i)+'.json'),snap)
            save(dest/('short'+str(i)+'.json'),[dict(turn=r['turn_id'],plan=r.get('planning_summary'),materials=r.get('materials'),question=q,answer=r['answer']) for r,q in zip(rs,seq)])
            if i==0:
                assert snap['summary']['count']==3 and len(snap['items'])==2
                assert sum(len(v['analyses']) for v in snap['items'])==3
                assert 't2' in snap['items'][0]['explanations']
            if i==1:
                assert len(snap['items'])==1 and snap['items'][0]['actors']==['国寿养老']
                assert snap['items'][0]['charts'][0]['kind']=='bar'
    with ThreadPoolExecutor(2) as p:list(p.map(one,enumerate([SHOW,['人保养老25Q1以来的管理规模','人保说错了，是国寿','只改成条形图']])))
    core.close();print('OK')
if __name__=='__main__':run(OUT/sys.argv[1])
