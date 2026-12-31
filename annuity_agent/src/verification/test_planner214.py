"""Independent semantic contract, repair, state and route tests."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from planning import adapter as ad
from planning.webapp import application
from planning.memory import key
from planning.evidence214 import dates,span,actors,entities,basis
from planning.proposal214 import parse
from planning.schema213 import MATRIX
from planning.contracts import Invalid
from planning.contracts214 import open_seal,seal
from intent import Clarify

def proposal(**kw):
    return dict(dict(route='query',op='keep',time='',ids=[],metrics=[]),**kw)

class Rules(unittest.TestCase):
    def test_time(self):
        base=dict(start='2025Q3',end='2026Q2')
        for s,target in [('上年末','2025Q4'),('去年同期','2025Q2'),('2026年6月底','2026Q2'),('26年二季度末今年以来','2026Q2'),('25年9月末','2025Q3'),('最后一个季度','2026Q2'),('上一个季度','2026Q1'),('往前拨一年','2025Q2'),('区间首季','2025Q3')]:
            with self.subTest(s=s):self.assertEqual(span(s,base,'2026Q3'),(target,target))
        self.assertEqual(span('25Q1以来',base,'2026Q3'),('2025Q1','2026Q3'))
        with self.assertRaises(Clarify):dates('2026年5月底')
    def test_excluded_dimensions(self):
        from planning.evidence214 import requested_terms
        rx='分省|按地区|各省|省级'
        self.assertNotIn('分省',requested_terms('不再分省，只报全国。',rx))
        self.assertIn('各省',requested_terms('不按地区，改看各省。',rx))
        self.assertIn('分省',requested_terms('全国数据能不能分省看？',rx))
        self.assertIn('按地区',requested_terms('先给全国，再按地区列一遍',rx))
    def test_change_unit_polarity(self):
        from planning.resolve214 import metric_set
        for text,key in [('同比增速，金额先不列了','yoy_pct'),('增幅不要，改报同比增量','yoy_wan'),('别再给增长额，环比增长率就行','qoq_pct'),('环比金额，增长率不报','delta_wan')]:
            with self.subTest(text=text):
                self.assertEqual(metric_set(text,proposal(metrics=['assets_yi']),[dict(metric='delta_wan')],None,False,['M06'],{}),[key])
    def test_ordered_dates(self):
        self.assertEqual(span('截至2026Q1，从2025Q3以来',{},'2026Q3'),('2025Q3','2026Q1'))
        self.assertEqual(span('2026Q1至2025Q3',{},'2026Q3'),('2026Q1','2025Q3'))
        self.assertEqual(span('2025Q1至Q3',{},'2026Q3'),('2025Q1','2025Q3'))
        self.assertEqual(basis('集合固收年初以来'),['COLLECTIVE','FI','YTD'])
    def test_explicit_roster(self):
        from planning.resolve214 import retained_list
        from planning.planner import display_projection
        names=['M05','M09','M01']
        self.assertEqual(retained_list('前两家保留',names),names[:2])
        self.assertEqual(retained_list('去掉前两家',names),names[2:])
        self.assertEqual(retained_list('只要后两家',names),names[1:])
        self.assertIsNone(retained_list('只看全市场排名前两家',names))
        with self.assertRaises(Clarify):retained_list('只留前五家',names)
        mem=SimpleNamespace(focus='t1',plans={'t1':{'plans':[{}]}})
        self.assertEqual(display_projection('把第二家先删掉',mem),'去掉第二家，其余不变')
        self.assertEqual(display_projection('把第二家先删掉，再删除数据表',mem),'把第二家先删掉，再删除数据表')
    def test_source_vs_request(self):
        from planning.strategy214 import new_request
        self.assertTrue(new_request('为核对原表，换成万元'))
        self.assertTrue(new_request('解释市场份额减少，有客户流失的证据吗'))
        self.assertFalse(new_request('请提供第一条分析的证据'))
    def test_previous_quarter_relative_to_focus(self):
        state={'start':'2024Q1','end':'2025Q1'}
        for q in ('前一季度的管理规模','前1个季度','前一季末','往前一个季度','上一季度'):
            self.assertEqual(span(q,state,'2026Q3'),('2024Q4','2024Q4'))
        self.assertEqual(span('最近一个季度',state,'2026Q3'),('2026Q3','2026Q3'))
    def test_reference_does_not_expand_metric(self):
        from planning.resolve214 import metric_set
        self.assertEqual(metric_set('第三行的全部组合数也列一下',proposal(metrics=['portfolio_count']),[dict(metric='assets_yi')],None,False,['M06'],{}),['portfolio_count'])
        self.assertEqual(metric_set('同类比较',proposal(metrics=['return_pct','performance_rank']),[dict(metric='return_pct')],None,False,['M06'],{}),['return_pct'])
    def test_reverse_order_overrides_keep(self):
        old=['M09','M18']
        for cmd in ['调换顺序','调转比较方向','颠倒两家的先后顺序','对调','反向算一次']:
            self.assertEqual(actors(cmd,old,[],[],proposal(ids=old))[0],old[::-1])
        self.assertEqual(actors('不要调换顺序',old,[],[],proposal(ids=old))[0],old)
    def test_wire_boundary(self):
        ctx={'history':{}}
        for obj in (proposal(sql='free'),proposal(ids=['M06','M06']),proposal(top=100),proposal(quote='伪造'),proposal(base='t8'),proposal(metrics=['unknown']),proposal(route='retrieve')):
            with self.assertRaises(Invalid):parse(obj,'规模',ctx,MATRIX)
        doc=seal('verified','data',metrics=['assets_yi'])
        doc['metrics'].clear()
        with self.assertRaises(Invalid):open_seal(doc,'verified','data')
    def test_basis(self):
        self.assertEqual(basis('其他都不变，固收换成含权益',['SINGLE','FI','YTD']),['SINGLE','EQ','YTD'])
        self.assertEqual(basis('集合计划的同类呢',['SINGLE','EQ','YTD']),['COLLECTIVE','EQ','YTD'])
        with self.assertRaises(Clarify):basis('固收和含权益')
    def test_roles(self):
        svc=ad.configured(False)
        old=['M22','M21']
        def f(s):return actors(s,old,*entities(s,svc),proposal(op='replace',ids=old))
        self.assertEqual(f('不是人保养老，是国寿养老，别把新华删了')[0],['M22','M19'])
        self.assertEqual(f('后者换成嘉实')[0],['M22','M05'])
        self.assertEqual(f('把两家颠倒一下，顺序反过来')[0],old[::-1])
        with self.assertRaises(Clarify):f('它和富国相比呢')
        with self.assertRaises(Clarify):f('招商银行呢')
        self.assertEqual(entities('企业数和积累基金',svc)[0],[])

class State(unittest.TestCase):
    def setUp(self):
        self.app,_=application(ad.configured(True),False,planner_strategy='v3')
        self.core=self.app.extensions['planning']
        self.client=self.app.test_client();self.sid=key()
        self.guard=patch('planning.coordinator.LOG',new=SimpleNamespace(open=unavailable))
        self.guard.start()
        self.m=patch('planning.proposal214.complete').start()
        self.sql=patch('planning.executor.ad.generate',side_effect=lambda g,s,p,*a:(*ad.engine.compile_sql(p)[:2],'compiled')).start()
    def tearDown(self):
        self.core.close();patch.stopall()
    def ask(self,q,o,**kw):
        self.m.side_effect=None;self.m.return_value=o
        return self.client.post('/api/ask',json=dict(question=q,session_id=self.sid,client_request_id=key(),**kw)).get_json()
    def test_overview_then_refine(self):
        a=self.ask('2025Q3富国基金收益率',proposal(metrics=['return_pct'],time='2025Q3',ids=['M07']))
        self.assertEqual(a['status'],'ok')
        self.assertEqual(len(a['groups']),12)
        self.assertTrue(a['planning_summary']['state_committed'])
        b=self.ask('单一计划',proposal(route='clarify',op='resume'))
        self.assertEqual(len(b['groups']),4)
        self.assertTrue(all(g['filters']['plan']=='SINGLE' for g in b['groups']))
        c=self.ask('固定收益类当年累计',proposal(op='resume'))
        self.assertEqual(c['filters']['plan'],'SINGLE')
        self.assertEqual(c['filters']['ids'],['M07'])
        self.assertTrue(c['planning_summary']['state_committed'])
        bad=self.ask('上一个季度',proposal(),expected_revision=1)
        self.assertEqual(bad['status'],'stale')
    def test_repair(self):
        self.m.side_effect=[proposal(sql='free'),proposal(ids=['M06'],metrics=['assets_yi'],time='2025Q3')]
        z=self.core.ask('招商基金2025Q3管理规模',self.sid,debug=True)
        self.assertEqual(z['status'],'ok')
        self.assertEqual(self.m.call_count,2)
        self.assertIn('invalid_keys',z['trace']['validation_errors'])
    def test_cancel(self):
        a=self.ask('2025Q4招商管理规模',proposal(ids=['M06'],time='2025Q4',metrics=['assets_wan']))
        b=self.ask('改成百分比',proposal(metrics=['share_pct']))
        self.assertIn('分母',b['answer'])
        c=self.ask('放弃本次修改',proposal())
        self.assertEqual(c['base_turn_id'],a['turn_id'])
        self.assertEqual(c['planning_summary']['pending_fields'],[])
    def test_unchanged_focus(self):
        a=self.ask('2026Q2华夏基金规模',proposal(ids=['M02'],time='2026Q2',metrics=['assets_wan']))
        b=self.ask('分省呢',proposal())
        self.assertIn('省市',b['answer'])
        self.assertEqual(a['turn_id'],b['base_turn_id'])
        self.assertEqual(b['understanding']['main_queries'],0)
def unavailable(*args,**kw):raise OSError()
if __name__=='__main__':unittest.main()
