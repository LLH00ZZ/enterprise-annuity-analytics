"""Contract and state tests. All gateway calls mocked explicitly."""
import unittest,json,copy,time
from unittest.mock import patch
from .schema213 import *
from .contracts import Invalid,CFG,Budget
from .audit213 import OUT
from .memory import SessionStore,Session
def obj(**kw):
    return dict(dict(base='t1',route='query',op='keep',time='',metrics=['assets_wan'],ids=['M11','M12']),**kw)
class Contracts(unittest.TestCase):
    def test_all_routes(self):
        for k in ROUTES:
            x=obj(route=k,quote='管理规模')
            self.assertEqual(parse(x,'查管理规模',['t1']),x)
    def test_deny(self):
        for bad in [dict(sql='x'),dict(base='t2'),dict(ids=['X']),dict(group=True),dict(basis=['FI']),dict(metrics=['abc']),dict(time='2025Q5'),dict(removed=['M11']),dict(quote='不存在')]:
            with self.assertRaises(Invalid):parse(obj(**bad),'问题',['t1'])
    def test_catalog(self):
        self.assertEqual(MATRIX['return_pct']['topic'],'performance')
        with self.assertRaises(Invalid):frozen([], [dict(a='model')])
        with self.assertRaises(Invalid):decode('{"op":1,"op":2}')

from .state_transition import draft,selection
from .context import build
class State(unittest.TestCase):
    def test_u03_pending(self):
        s=Session('v')
        r=dict(turn_id='t1',request_id='r',status='ok',data_version='v',answer='x',understanding={'fields':[]},_unified=True,
            groups=[dict(id='p1',status='ok',filters=dict(ids=['M05'],metric='return_pct',category='EQ'))])
        s.update(r,'x',None,CFG)
        p=draft(s,dict(draft=dict(category='FI')),'改固收',['basis'],{'yes':'固收'})
        s.update(dict(r,status='need_clarification',turn_id='t2',groups=[]),'改固收',p,CFG)
        ctx=build(s,'南方和它比',{}, {})
        self.assertEqual(ctx['pending']['draft']['category'],'FI')
        self.assertEqual(s.focus,s.confirmed['turn'])
        req=dict(clarification_id=p['id'],choice_id='yes')
        self.assertEqual(selection(s,req),'固收')
        s.update(dict(r,status='ok',partial=True,turn_id='t3'),'x',None,CFG)
        self.assertEqual(s.focus,'t1')
        with self.assertRaises(Invalid):selection(s,req)
    def test_race(self):
        st=SessionStore(CFG)
        req=dict(client_request_id='test')
        t,_=st.begin('s','v',req)
        with self.assertRaises(Invalid):st.begin('s','v',req)
        st.begin('s','v',{},True)
        with self.assertRaises(Invalid):st.finish('s',t,{},'',None,req)
    def test_unknown(self):
        from intent import Clarify
        with self.assertRaises(Clarify):build(Session('v'),'回到第一轮',{}, {})

from .validator import verify,clues
class Reducer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.s=ad.configured(False)
    def probe(self,text,prev,o):
        m=Session('v');m.focus='t1';m.plans['t1']=dict(plans=[prev])
        tr={};ctx=build(m,text,{},tr)
        return verify(text,o,ctx,m,self.s,tr,clues(text,ctx,self.s))
    def old(self,ids,q='2026Q3',k='assets_wan'):
        return dict(topic=MATRIX[k]['topic'],ids=ids,metric=k,start=q,end=q)
    def test_u08(self):
        text='就2026Q3，把华泰资产换成国泰基金，重新对照管理规模'
        prev=self.old(['M11','M12'])
        self.probe(text,prev,obj(op='replace',time='2026Q3',ids=['M11','M15']))
        with self.assertRaises(Invalid):self.probe(text,prev,obj(op='replace',time='2026Q3',ids=['M12','M15']))
    def test_u03(self):
        prev=dict(self.old(['M05'],'2025Q3','return_pct'),plan='SINGLE',category='EQ',kind='YTD')
        r=self.probe('换成固收类，单一计划，还是当年累计收益率',prev,obj(ids=['M05'],metrics=['return_pct'],basis=['SINGLE','FI','YTD']))
        self.assertEqual(r[0]['category'],'FI')
    def test_u05(self):
        prev=self.old(['M10','M08'],'2026Q2','portfolio_count')
        t='只保留中金公司，换到最新披露季度看组合数'
        o=obj(ids=['M10'],op='only',time='latest',metrics=['portfolio_count'])
        self.assertEqual(self.probe(t,prev,o)[0]['end'],'2026Q3')
        with self.assertRaises(Invalid):self.probe(t,prev,dict(o,time=''))
    def test_u07(self):
        prev=self.old(['M21','M19'],'2024Q4','share_pct')
        o=obj(ids=['M19','M21'],op='reorder',metrics=['share_pct'])
        p=self.probe('把国寿养老放在前面，人保养老放在后面',prev,o)[0]
        self.assertEqual(self.probe('再往后推一季，份额照样比',p,dict(o,time='+1',op='keep'))[0]['end'],'2025Q1')

from .router import supplement
class Retrieval(unittest.TestCase):
    def test_offline(self):
        svc=ad.configured(False)
        for route,q,required in [('query','招商市场份额',False),('retrieve','招商市场份额',True),('query','全行业每一百元里招商管几元',True)]:
            tr={}
            x,_=supplement(svc,q,obj(route=route,metrics=['share_pct'],quote=q),Budget(CFG),tr)
            self.assertEqual(bool(tr.get('attempted')),required)
            self.assertEqual(x['metrics'],['share_pct'])
    def test_empty(self):
        from intent import Clarify
        with patch('planning.router.ranked',return_value=dict(rrf=[],bm25=[],dense=[])):
            with self.assertRaises(Clarify):supplement(ad.configured(False),'未知',obj(route='retrieve'),Budget(CFG),{})

from .compiler import receipt,check_graph
class Execution(unittest.TestCase):
    def test_predecessors(self):
        with self.assertRaises(Invalid):
            check_graph([dict(id='a',depends_on=[]),dict(id='b',depends_on=[]),dict(id='c',depends_on=['a','b'])])
    def test_wrong_quarter(self):
        p=dict(ids=['M01'],start='2025Q3',end='2025Q3')
        with self.assertRaisesRegex(Invalid,'wrong_period'):
            receipt([dict(id='s1',plan=p,depends_on=[])],[dict(id='s1',filters=p,status='ok',rows=[dict(report_q='2025Q1',manager_id='M01')])],{})
from .webapp import application
class Chain(unittest.TestCase):
    def setUp(self):
        self.app,_=application(ad.configured(True),True,planner_strategy='unified')
        self.e=self.app.extensions['planning']
        self.addCleanup(self.e.close)
        self.client=self.app.test_client()
        api=patch('planning.understanding.call')
        self.llm=api.start();self.addCleanup(api.stop)
        sql=patch('adapter.generate',side_effect=lambda gw,q,p,*args:(*ad.engine.compile_sql(p)[:2],'compiled'))
        sql.start();self.addCleanup(sql.stop)
    def post(self,q,n,**kw):
        data=dict(session_id='test',client_request_id='k'+str(n),expected_revision=n,**kw)
        if q:data['question']=q
        return self.client.post('/api/ask',json=data)
    def test_manager_overview(self):
        from .aggregate import material
        self.llm.side_effect=[obj(base='',op='new',ids=[],time='2025Q4',metrics=['overview']),
                              obj(ids=[],op='all',metrics=['assets_yi']),
                              obj(ids=[],op='all',metrics=list(MANAGER_OVERVIEW)),
                              obj(ids=[],op='keep',base='t2',metrics=['share_pct'])]
        self.post('2025年第四季度全国企业年金基本情况如何？',0)
        r=self.post('那各投管人分别情况呢？',1).get_json()
        self.assertTrue(r['manager_overview'])
        self.assertEqual([c['key'] for c in r['columns']],['report_q','name','rank',*MANAGER_OVERVIEW])
        self.assertEqual([g['filters']['metric'] for g in r['groups']],list(MANAGER_OVERVIEW))
        self.assertEqual(r['understanding']['main_queries'],1)
        self.assertEqual({x['manager_id'] for x in r['rows']},set(self.e.meta['rosters']['2025Q4']))
        self.assertTrue(all(x['report_q']=='2025Q4' and x['rank'] for x in r['rows']))
        self.assertTrue(r['analysis']['eligible'])
        facts=material(r['groups'])
        self.assertIn('前五家',facts['texts']['s2:E1'])
        self.assertIn('组合数量',facts['texts']['s3:E1'])
        share=self.post('只看市场份额',2).get_json()
        self.assertEqual(share['filters']['metric'],'share_pct')
        self.assertNotIn('manager_overview',share)
    def test_national_to_managers(self):
        self.llm.return_value=obj(base='',op='new',ids=[],time='2026Q3',metrics=['accumulated_yi'])
        self.assertEqual(self.post('2026年第三季度，全国企业年金积累基金有多少亿元？',0).get_json()['status'],'ok')
        # Even if the model repeats the national amount, require a corrected proposal.
        self.llm.side_effect=[obj(ids=[],op='all',metrics=['accumulated_yi']),
                              obj(ids=[],op='all',metrics=['assets_yi']),
                              obj(ids=[],base='t2',time='-4',metrics=['assets_yi'])]
        r=self.post('那各投管人分别情况呢？',1).get_json()
        self.assertIn('统计口径不同',r['answer'])
        self.assertEqual(r['filters']['metric'],'assets_yi')
        self.assertEqual({x['manager_id'] for x in r['rows']},set(self.e.meta['rosters']['2026Q3']))
        self.assertEqual({x['report_q'] for x in r['rows']},{'2026Q3'})
        old=self.post('去年同期呢？',2).get_json()
        self.assertEqual({x['report_q'] for x in old['rows']},{'2025Q3'})
        self.assertEqual(len(old['rows']),len(self.e.meta['rosters']['2025Q3']))
    def test_no_national_allocation(self):
        self.llm.return_value=obj(base='',op='new',ids=[],time='2026Q3',metrics=['accumulated_yi'])
        self.post('2026Q3全国积累基金多少亿元？',0)
        self.llm.return_value=obj(ids=[],op='all',metrics=['assets_yi'])
        r=self.post('把全国积累基金按投管人拆分',1).get_json()
        self.assertEqual(r['status'],'need_clarification')
        self.assertEqual(r['understanding']['main_queries'],0)
        self.assertIn('没有投管人明细',r['answer'])
        k=next(k for k,v in r['choices'].items() if v=='管理规模')
        r=self.post(None,2,clarification_id=r['clarification_id'],choice_id=k).get_json()
        self.assertEqual(r['status'],'ok')
        self.assertEqual(len(r['rows']),len(self.e.meta['rosters']['2026Q3']))
    def test_once(self):
        self.llm.return_value=obj(base='',op='new',time='2026Q1',metrics=['assets_wan','return_pct'],basis=['SINGLE','FI','YTD'])
        q='2026Q1中信证券和华泰资产的管理规模和单一固收当年累计收益率'
        r=self.post(q,0).get_json()
        self.assertEqual(r['status'],'ok',r)
        self.assertEqual(len(r['groups']),2)
        self.assertEqual(self.e.analysis.latest['test'],r['request_id'])
        self.assertEqual(self.post(q,0).get_json(),r)
        self.assertEqual(self.llm.call_count,1)
        self.assertEqual(self.post('新问题',0).status_code,409)
        self.assertEqual(self.e.store.sessions['test'].revision,1)
    def test_no_stale_focus(self):
        self.llm.return_value=obj(base='',op='new',time='2025Q3',metrics=['return_pct'],ids=['M05'],basis=['SINGLE','EQ','YTD'])
        self.assertEqual(self.post('2025Q3嘉实基金单一含权当年累计收益率',0).get_json()['status'],'ok')
        self.llm.side_effect=TimeoutError
        self.assertEqual(self.post('改成固收类，单一计划',1).get_json()['status'],'need_clarification')
        self.llm.side_effect=None
        self.llm.return_value=obj(op='compare',ids=['M03','M05'],metrics=['return_pct'],basis=['SINGLE','EQ','YTD'])
        r=self.post('南方和它比谁更高',2).get_json()
        self.assertNotEqual(r['status'],'ok')
        self.assertEqual(self.e.store.sessions['test'].focus,'t1')
        self.assertEqual(self.post('放弃本次修改',3).get_json()['status'],'ok')
        self.assertIsNone(self.e.store.sessions['test'].pending)
