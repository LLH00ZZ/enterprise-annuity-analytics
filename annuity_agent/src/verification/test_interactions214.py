"""Cross-field regressions kept separately from the frozen evaluation."""
import unittest
from planning import adapter as ad
from planning.evidence214 import span,actors
from planning.resolve214 import metric_set,row_reference
from planning.planner import display_projection,sanitize
from planning.memory import Session,digest
import time
class Interactions(unittest.TestCase):
    def test_bounds(self):
        for q,x in [('只取开头那个季度','2025Q2'),('那末尾那个季度的规模','2026Q3'),('去年的同一季度','2025Q3')]:
            self.assertEqual(span(q,dict(start='2025Q2',end='2026Q3'),'2026Q3'),(x,x))
    def test_two(self):
        s='换成长江养老和它对比份额'
        ids,_=actors(s,['M11'],['M18'],[(2,6,'M18')],dict(ids=['M18']))
        self.assertEqual(ids,['M18','M11'])
    def test_rank(self):
        mem=Session('ver')
        groups=[dict(rows=[dict(manager_id='M06',rank=2),dict(manager_id='M04',rank=1)])]
        mem.snapshots['t1']=dict(until=time.monotonic()+100,groups=groups,hash=digest(groups))
        for q,m in [('第一轮排名第一的机构','M04'),('上次榜单第一行是什么','M06')]:
            self.assertEqual(row_reference(q,mem,'t1',[dict(limit=2)],None,{}),[m])
    def test_filter(self):
        mem=Session('v');mem.focus='t1';mem.plans['t1']=dict(plans=[dict(metric='share_pct')])
        self.assertTrue(display_projection('删掉第一家，其他照旧。',mem).startswith('去掉'))
        self.assertEqual(display_projection('删除数据库',mem),'删除数据库')
        with self.assertRaises(Exception):sanitize(display_projection('删除数据库',mem))
    def test_counts_are_not_increases(self):
        for q,expected in [('全部组合数是多少个','portfolio_count'),('投资组合数量到底是多少个','portfolio_count'),('组合数量同比多了多少个','count_delta'),('组合净增了几个','count_delta')]:
            self.assertEqual(metric_set(q,dict(metrics=['count_delta']),[dict(metric='share_pct')],None,False,['M01'],{}),[expected])
    def test_percent(self):
        for q,prior,expected in [('同比增长率，别给金额了','yoy_wan','yoy_pct'),('反过来报一下百分点差','share_pct','share_pct')]:
            self.assertEqual(metric_set(q,dict(metrics=['share_change_pp']),[dict(metric=prior)],None,False,['M01','M02'],{}),[expected])
    def test_metric_precedence(self):
        for q,m in [('规模先放下，只查组合数','portfolio_count'),('看样本组合数','sample_count'),('收益率比同业中位数高出几个点','vs_median_pp')]:
            self.assertEqual(metric_set(q,dict(metrics=['return_pct','peer_median_pct']),[dict(metric='share_pct')],None,False,['M06'],{}),[m])
