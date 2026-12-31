"""Offline checks for a full manager table plus one or more highlighted peers."""
import io
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from planning import adapter as ad
from planning.contracts import Invalid
from planning.evidence214 import entities,span
from planning.focus219 import decision
from planning.memory import key
from planning.proposal214 import parse
from planning.webapp import application
from metrics.catalog import CATALOG


ORIGINAL='算一下各投管人2026年Q1到Q3的收益率，以及易方达在各投管人中的排名'


def proposal(**changes):
    return dict(dict(route='query',op='all',ids=[],time='',metrics=['return_pct']),**changes)


class Binding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.service=ad.configured(False)

    def focus(self,q,**kwargs):
        names,_=entities(q,self.service)
        tr={}
        decision(proposal(**kwargs),{'focus':'','pending':{}},{'本轮按原文提及':names},tr,CATALOG)
        return tr.get('population_decision',{}).get('focus_ids',[])

    def test_independent_market_clause(self):
        cases=[
            ORIGINAL,
            '2026年一季度至三季度每一家投管人业绩，易方达的名次如何？',
            '给个全行业收益率横向对比图，易方达的位置标出来',
            '先看易方达排第几，再把所有投管人收益率列给我',
            '2026Q1到Q3各家的收益率，另报易方达在同业里的排名',
            '列下22家机构的管理规模，重点关注易方达',
        ]
        for q in cases:
            with self.subTest(q=q):
                self.assertEqual(self.focus(q,scope='market',focus_ids=['M04']),['M04'])
                with self.assertRaises(Invalid):
                    self.focus(q,scope='market',focus_ids=['M02'])

    def test_benchmark_not_a_population_request(self):
        cases=[
            '易方达2026年Q1到Q3在各投管人中排名多少？',
            '易方达和招商的当年累计收益率分别在全行业排第几',
            '2026Q3全行业中易方达收益率排名如何',
            '易方达占全市场份额多少？',
            '各投管人中，易方达的收益率能排第几名？',
            '不要列各家，单独看易方达在全市场中的收益率排名',
            '给出各投管人收益率',
            '易方达和招商基金同季度收益率分别多少',
        ]
        for q in cases:
            with self.subTest(q=q):
                names,_=entities(q,self.service)
                if names:self.assertEqual(self.focus(q,scope='members',ids=names,op='only'),[])
                else:self.assertEqual(self.focus(q,scope='market',focus_ids=[]),[])

    def test_dates(self):
        for text in ('2025年前三季度','2025年1至3季度','2025Q1、Q2、Q3','2025年一季度到三季度'):
            self.assertEqual(span(text,{},'2026Q3'),('2025Q1','2025Q3'))

    def test_wire_validation(self):
        ctx={'history':{},'focus':''}
        def read(**kw):return parse(proposal(**kw),'全部投管人，重点关注易方达',ctx,CATALOG)
        self.assertEqual(read(metrics=['return_pct']*6)['metrics'],['return_pct'])
        for bad in [dict(metrics=['return_pct']*9),dict(metrics=['return_pct','unknown']),
                    dict(focus_ids=['M04','M04']),dict(focus_ids=['bad']),dict(focus_ids='M04')]:
            with self.assertRaises(Invalid):read(**bad)


class State(unittest.TestCase):
    """Real query compiler, SQLite, session commits and the same API as the UI."""
    def setUp(self):
        self.app,_=application(ad.configured(True),False,planner_strategy='v3')
        self.core=self.app.extensions['planning']
        self.client=self.app.test_client()
        self.sid=key()
        self.addCleanup(self.core.close)
        def mock(name,**kwargs):
            target=patch(name,**kwargs)
            self.addCleanup(target.stop)
            return target.start()
        mock('planning.coordinator.LOG',new=SimpleNamespace(open=lambda *a,**k:io.StringIO()))
        self.model=mock('planning.proposal214.complete')
        mock('planning.executor.ad.generate',side_effect=lambda g,s,p,*a:(*ad.engine.compile_sql(p)[:2],'compiled'))

    def ask(self,q,expected='ok',**kw):
        self.model.return_value=proposal(**kw)
        r=self.client.post('/api/ask',json=dict(question=q,session_id=self.sid,client_request_id=key())).get_json()
        self.assertEqual(r['status'],expected,r.get('answer'))
        return r

    def assert_grid(self,r,pins,count):
        self.assertEqual(r['focus_ids'],pins)
        self.assertEqual(len(r['groups']),count)
        self.assertTrue(all(not g['filters']['ids'] and g['filters']['metric']=='return_pct' for g in r['groups']))
        for g in r['groups']:
            self.assertEqual(len({row['manager_id'] for row in g['rows']}),22)
        grid=r['return_overview']
        self.assertEqual((grid['start'],grid['end']),('2026Q1','2026Q3'))
        self.assertEqual(len(grid['items']),count*3*22)

    def test_mixed_switch_and_only(self):
        r=self.ask(ORIGINAL,scope='market',focus_ids=['M04'],metrics=['return_pct','performance_rank'])
        self.assert_grid(r,['M04'],12)
        self.assertEqual(r['return_overview']['valid'],558)
        r=self.ask('只看当年累计，保留所有机构',scope='market',focus_ids=['M04'],basis=['','','YTD'])
        self.assert_grid(r,['M04'],6)
        r=self.ask('那重点看招商基金呢？',metrics=['return_pct']*6,op='replace',scope='focus',focus_ids=['M06'])
        self.assert_grid(r,['M06'],6)
        r=self.ask('换成单一计划含权益类',scope='market',focus_ids=['M06'],basis=['SINGLE','EQ','YTD'])
        self.assert_grid(r,['M06'],1)
        r=self.ask('只查它的同类排名',scope='members',op='only',ids=['M06'],quote='只查它')
        self.assertFalse(r.get('focus_ids'))
        self.assertEqual(r['groups'][0]['filters']['ids'],['M06'])
        r=self.ask('撤销上一轮')
        self.assert_grid(r,['M06'],1)
        r=self.ask('只看表格')
        self.assert_grid(r,['M06'],1)
        r=self.ask('用相同报告期查全国积累基金',metrics=['accumulated_yi'])
        self.assertFalse(r.get('focus_ids'))
        self.assertEqual(r['groups'][0]['filters']['metric'],'accumulated_yi')

    def test_separate_scopes(self):
        single=self.ask('易方达2026Q1至Q3在各投管人中的单一固收当年收益率排名',scope='members',op='only',ids=['M04'])
        self.assertEqual(single['groups'][0]['filters']['ids'],['M04'])
        self.assertFalse(single.get('focus_ids'))
        r=self.ask('列出所有投管人的同口径收益率，重点看易方达和招商的排名',focus_ids=['M04','M06'])
        self.assert_grid(r,['M04','M06'],1)
        self.ask('只看它呢',route='clarify',expected='need_clarification')

    def test_short_name_preserves_all_return_bases(self):
        first=self.ask(ORIGINAL,scope='market',focus_ids=['M04'])
        self.assert_grid(first,['M04'],12)
        switched=self.ask('那招商基金呢？',scope='focus',focus_ids=['M06'])
        self.assert_grid(switched,['M06'],12)
        self.assertEqual(first['return_overview']['items'],switched['return_overview']['items'])
        self.assertEqual([c['field'] for c in switched['planning_summary']['changes']],['focus_ids'])

    def test_follow_up_after_missing_period(self):
        self.ask('所有投管人的单一计划固收当年收益率，重点看招商的排名',focus_ids=['M06'],expected='need_clarification')
        r=self.ask('2026年1至3季度')
        self.assert_grid(r,['M06'],1)
        self.assertEqual(r['return_overview']['valid'],66)


if __name__=='__main__':
    unittest.main()
