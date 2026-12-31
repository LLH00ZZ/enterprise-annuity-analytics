"""Regression cases for the return overview. Real SQLite rows, fixed model proposals."""
import unittest,sqlite3
from unittest.mock import patch
from .panel import ad,application,key,query
from .baseline import DB
from .test_planner214 import proposal
from planning import coordinator
from planning.contracts import CFG
from planning.overview215 import limit
from types import SimpleNamespace

class Returns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app,_=application(ad.configured(True),False,planner_strategy='v3')
        cls.core=cls.app.extensions['planning']
        cls.core.inner.capture=True
        cls.db=sqlite3.connect(DB.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
    @classmethod
    def tearDownClass(cls):
        cls.db.close();cls.core.close()
    def setUp(self):
        self.sid=key()
        self.client=self.app.test_client()
        self.gen=patch('planning.proposal214.complete').start()
        self.addCleanup(patch.stopall)
        patch.object(coordinator,'LOG',new=SimpleNamespace(open=lambda *a,**kw: (_ for _ in ()).throw(OSError()))).start()
    def ask(self,text,**kw):
        obj=proposal(**{'ids':['M06'],'metrics':['return_pct'],**kw})
        self.gen.return_value=obj
        r=self.client.post('/api/ask',json=dict(question=text,session_id=self.sid,client_request_id=key())).get_json()
        self.assertIn(r['status'],('ok','no_data','unavailable','need_clarification'),r['answer'])
        return r
    def check(self,result,manager,q,where,params):
        grid=result['return_overview']
        sql='select record_id,plan_type,portfolio_type,return_kind,return_pct,return_pct_status from performance where manager_id=? and report_q=? '+where
        expected=set(self.db.execute(sql,(manager,q,*params)))
        match=[x for x in grid['items'] if x['manager_id']==manager and x['report_q']==q]
        self.assertTrue(expected)
        self.assertEqual(len(match),len(expected))
        self.assertEqual(expected,{(x['record_id'],x['plan'],x['category'],x['kind'],x['value'],x['status']) for x in match})
        for x in match:
            g=next(g for g in result['groups'] if g['id']==x['group'])
            self.assertIn(x['record_id'],{s['record_id'] for s in g['sources'] if s['field_name']=='return_pct'})
            self.assertTrue(any(t['record']==x['record_id'] and t['value']==x['value'] for c in result['charts'] if c['group']==x['group'] for t in c['points']))
    def test_screen_question(self):
        r=self.ask('2025Q1，招商基金的收益率怎么样？',basis=['SINGLE','FI','YTD'],route='clarify')
        self.check(r,'M06','2025Q1','',[])
        self.assertEqual((r['return_overview']['valid'],r['return_overview']['missing']),(8,4))
        self.assertFalse(r['partial'])
        self.assertTrue(r['planning_summary']['state_committed'])
        self.assertIn('0.31%',r['answer'])
        self.assertIn('10.13%',r['answer'])
        self.assertEqual(CFG['batch_limit'],6)
        self.assertEqual(CFG['task_limit'],8)
    def test_narrow_compare_and_expand(self):
        self.ask('招商基金2025Q1收益率呢？')
        r=self.ask('只看固定收益类。')
        self.check(r,'M06','2025Q1','and portfolio_type=?',['FI'])
        self.assertEqual(r['planning_summary']['main_queries'],0)
        r=self.ask('易方达和它比呢？',op='compare',ids=['M04','M06'])
        self.assertEqual(len(r['groups']),6)
        self.assertTrue(all(g['filters']['ids']==['M04','M06'] for g in r['groups']))
        for m in ('M04','M06'):self.check(r,m,'2025Q1','and portfolio_type=?',['FI'])
        r=self.ask('就看集合计划，当年累计。',ids=['M04','M06'])
        self.assertEqual(len(r['groups']),1)
        self.assertEqual(r['groups'][0]['delta']['value'],'0.03')
        r=self.ask('恢复全部收益率口径。',ids=['M04','M06'])
        self.assertEqual(len(r['return_overview']['items']),24)
    def test_pre_disclosure(self):
        x=self.ask('招商基金2024Q4收益率怎么样？')
        self.check(x,'M06','2024Q4','',[])
        self.assertEqual(len(x['groups']),6)
        self.assertIn('未披露',''.join(x['warnings']))
        y=self.ask('换到2025Q1。')
        self.assertEqual(len(y['groups']),12)
    def test_overlap(self):
        r=self.ask('招商基金2024Q4到2025Q1的收益率。')
        self.check(r,'M06','2024Q4','',[])
        self.check(r,'M06','2025Q1','',[])
        self.assertIn('2025Q1',''.join(r['warnings']))
    def test_multiple_metrics(self):
        r=self.ask('招商基金2025Q1管理规模、组合数量、收益率',metrics=['assets_yi','portfolio_count','return_pct'])
        self.assertEqual(len(r['groups']),14)
        self.check(r,'M06','2025Q1','',[])
    def test_source_and_filter(self):
        self.ask('招商基金2025Q1收益率。')
        r=self.ask('单一固收当年累计的来源？')
        self.assertEqual(len(r['groups']),1)
        self.assertEqual(r['planning_summary']['main_queries'],0)
        self.assertFalse(r['planning_summary']['state_committed'])
        r=self.ask('只看集合计划。')
        self.assertEqual(len(r['groups']),4)
    def test_missing_all(self):
        r=self.ask('招商基金2025Q1其他计划收益率')
        self.assertEqual(r['status'],'no_data')
        self.assertFalse(r['planning_summary']['state_committed'])
        self.assertEqual(r['return_overview']['valid'],0)
    def test_period_only(self):
        r=self.ask('招商基金2025Q1的当年累计收益率')
        self.check(r,'M06','2025Q1','and return_kind=?',['YTD'])
        self.assertEqual(len(r['groups']),6)
    def test_panel(self):
        x=query(ids=['M06'],start='2025Q1',end='2025Q1',series=[dict(metric='return_pct',plan='',category='FI',kind='')])
        r=self.client.post('/api/series',json=x).get_json()
        self.check(r,'M06','2025Q1','and portfolio_type=?',['FI'])
        self.gen.assert_not_called()
        x['series'][0]['plan']='*'
        self.assertEqual(self.client.post('/api/series',json=x).status_code,400)
    def test_namespace(self):
        self.assertEqual(limit([dict(metric='portfolio_count')]*9),8)
        self.assertEqual(limit([dict(metric='return_pct',ids=['M06'])]*12),8)
    def test_no_actor_asks_for_actor(self):
        x=self.ask('2025Q1收益率多少？',ids=[])
        self.assertEqual(x['status'],'need_clarification')
        self.assertNotIn('哪种计划',x['answer'])
    def test_ranking_range(self):
        from planning.evidence214 import span
        self.assertEqual(span('第一轮名单不变，回看四季管理规模，按亿元。',{'end':'2026Q3'},'2026Q3'),('2025Q4','2026Q3'))
if __name__=='__main__':unittest.main()
