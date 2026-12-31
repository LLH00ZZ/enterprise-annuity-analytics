from .panel import *
from .baseline import OUT,save
from planning import router,coordinator,webapp
from unittest.mock import patch
import sys,json
def run(folder):
    folder.mkdir()
    coordinator.LOG=folder/'traces.jsonl'
    app,_=application(ad.configured(True),True,planner_strategy='v3',rerank=True)
    core=app.extensions['planning'];core.inner.capture=True;calls=[]
    original=router.Client.call
    def observed(client,*a,**kw):
        raw=original(client,*a,**kw)
        calls.append({k:client.calls[-1].get(k) for k in ('ok','task','ms','error','http')})
        return raw
    q='2025Q4，博时基金打理的年金有多少亿元？'
    with app.test_client() as c:
        with patch.object(router.Client,'call',observed):
            live=c.post('/api/ask',json=dict(question=q,session_id=key())).get_json()
            print('real',calls,live['status'])
        with patch.object(router.Client,'call',return_value=None):
            down=c.post('/api/ask',json=dict(question=q,session_id=key())).get_json()
            print('retrieval-down',down['status'],down['warnings'])
        sid=key()
        o=query(session_id=sid)
        first=c.post('/api/series',json=o).get_json()
        with patch('planning.proposal214.complete',side_effect=TimeoutError):
            unavailable=c.post('/api/ask',json=dict(question='改成华夏基金',session_id=sid,expected_revision=1)).get_json()
            assert unavailable['status']=='error' and core.store.sessions[sid].focus=='t1'
        with patch('narrative214.ask',side_effect=TimeoutError):
            ai=c.post('/api/insight',json=dict(session_id=sid,request_id=first['request_id'],data_version=first['data_version'],trigger='manual')).get_json()
            assert ai['analysis_status']=='fallback' and ai['claims']
        with patch('planning.role_choices.ask',side_effect=TimeoutError):
            from planning.role_choices import select
            assert select('chart','',{'line':'折线','bar':'条形'},[],'line',[])=='line'
        with patch.object(coordinator,'execute',side_effect=AssertionError):
            shadow=webapp.Shadow(ad.configured(True),True)
            proposal=shadow.candidate('2025Q4博时基金管理规模多少亿元？',None)
            assert proposal and proposal[0]['metric']=='assets_yi' and not shadow.alt.sessions
    core.close()
    save(folder/'summary.json',dict(retrieval=calls,live=live['status'],offline=down['status'],warning=down['warnings'],unavailable=unavailable['answer'],focus='t1',analysis=ai['analysis_status'],shadow=proposal))
    assert any(k['task']=='embeddings' and k['ok'] for k in calls)
    assert live['status']==down['status']=='ok' and live['rows']==down['rows']
    assert '本地词项' in str(down['warnings'])
    print('OK')
if __name__=='__main__':run(OUT/sys.argv[1])
