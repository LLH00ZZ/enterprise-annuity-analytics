"""Isolated switchover drill, no production session or persistent configuration changes."""
import json,time
from unittest.mock import patch
from .audit213 import OUT
from .webapp import application
from .coordinator import ad
from . import coordinator,executor
from .bench213 import code_id
from .test_213 import obj
def run():
    coordinator.LOG=OUT/'drill.traces'
    steps=[]
    for strategy in ('legacy','compare','unified','legacy'):
        app,_=application(ad.configured(True),False,planner_strategy=strategy)
        e=app.extensions['planning'];e.inner.capture=True
        with app.test_client() as client:
            def ask(q,n,sid='switch',**args):
                payload=dict(session_id=sid,expected_revision=n,client_request_id=sid+str(n),**args)
                if q:payload['question']=q
                return client.post('/api/ask',json=payload)
            if steps:
                assert ask('上一轮哪个更多',1).status_code==409
            a=ask('招商基金2025Q3占全市场份额多少？',0).get_json()
            b=ask('易方达和它相比呢？',1).get_json()
            assert b['filters']['ids']==['M04','M06'] and b['groups'][0]['delta']['value']=='6.088025',b['answer']
            assert e.store.sessions['switch'].revision==2
            steps.append(dict(strategy=strategy,answer=b['answer'],trace=e.audit[b['request_id']]))
            if strategy=='unified':
                o=obj(base='',op='new',time='2026Q1',metrics=['assets_wan','return_pct'],basis=['SINGLE','FI','YTD'])
                actual=executor.group
                def inject(t,*args):
                    if t['plan']['topic']=='performance':raise TimeoutError
                    return actual(t,*args)
                q='中信证券和华泰资产2026Q1管理规模和单一固收当年累计收益率'
                with patch('planning.understanding.call',return_value=o),patch('adapter.generate',side_effect=lambda gw,q,p,*args:(*ad.engine.compile_sql(p)[:2],'compiled')):
                    with patch.object(executor,'group',inject):
                        r=ask(q,0,'partial').get_json()
                        assert r['partial'] and not r['planning_summary']['state_committed'] and not e.store.sessions['partial'].focus
                        steps[-1]['partial']=r['planning_summary']
                    def tamper(*args):
                        g=actual(*args)
                        g['rows'][0]['report_q']='2020Q1'
                        return g
                    with patch.object(executor,'group',tamper):
                        r=ask(q,0,'corrupt').get_json()
                        assert r['status']=='error' and not r['rows'] and not e.store.sessions['corrupt'].focus
                        steps[-1]['corrupt']=r['status']
                    assert ask('删除数据库',0,'invalid').get_json()['status']=='denied'
                r=ask('把市场份额改成百分比',2).get_json()
                if r.get('choices'):
                    assert ask('',0,'other',choice_id=next(iter(r['choices'])),clarification_id=r['clarification_id']).status_code==409
        e.close()
    (OUT/'drill.json').write_text(json.dumps(dict(code=code_id(),steps=steps),ensure_ascii=False,indent=2),'utf8')
    print([step['strategy'] for step in steps])
if __name__=='__main__':run()
