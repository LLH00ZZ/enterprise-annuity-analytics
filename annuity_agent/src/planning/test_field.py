"""Focused guard checks for the repeatability experiment. No remote calls."""
from .test_planning import TestBase
from .planner import sanitize
from . import revision
from .coordinator import Coordinator,ad
from . import understanding
from unittest.mock import patch

class CalendarAndViewTests(TestBase):
    def test_quarter_words_not_q1(self):
        for term in ('那一季','这一季度','同一季','每一季度','提前一个季度'):
            self.assertNotIn('Q1',sanitize(term))
        self.assertIn('Q1',sanitize('2024年一季度'))
    def test_halfyear_end(self):
        self.assertEqual(sanitize('2024年上半年末'),'2024Q2')
        self.assertEqual(sanitize('2024年年底'),'2024Q4')
    def test_cross_year(self):
        self.check('2024Q4国寿养老管理规模')
        self.assertEqual(self.check('下一个季度呢？')['filters']['end'],'2025Q1')
    def test_outside(self):
        self.check('2026Q3建信养老金组合数')
        self.check('下一个季度呢？',status='unavailable',calls=0)
    def test_preserve_reference(self):
        self.check('2024Q2全国参加职工人数')
        self.assertEqual(self.check('那一季全国积累基金多少亿元')['filters']['end'],'2024Q2')
    def test_guard_missing_pair(self):
        self.check('2025Q2平安养老管理规模')
        self.check('两家都改看市场份额',status='need_clarification',calls=0)
    def test_no_unverified_removal(self):
        self.check('规模那列删掉，只看份额',status='denied',calls=0)
        self.check('2025Q2国泰和建信管理规模和市场份额')
        for q in ('规模那列删掉，只看份额并清空数据库','删除数据','市场份额那列删掉，只看组合数','删掉原始数据'):
            self.check(q,status='denied',calls=0)
    def test_rank_word_in_time(self):
        p=dict(start='2026Q1',end='2026Q1',metric='return_pct',ids=['M02','M06'])
        self.assertTrue(revision.scope('报告期提前一个季度,其他原样',[p],[],[]))
        self.assertFalse(revision.scope('行业排名前一名',[p],[],[]))

class ExplicitRoleTests(TestBase):
    def setUp(self):
        self.s=Coordinator(ad.configured(True),False)
        sql=patch('adapter.generate',side_effect=lambda gw,q,p,*args:(*ad.engine.compile_sql(p)[:2],'compiled'))
        sql.start();self.addCleanup(sql.stop)
        api=patch.object(understanding,'call')
        self.call=api.start();self.addCleanup(api.stop)
        self.call.return_value=dict(route='query',action='new',metrics=['assets_wan'],anchor='',query='')
        self.check('2025Q3博时基金和华夏基金管理规模')
    def reply(self,ids):
        self.call.return_value=dict(ids=ids,metrics=['assets_wan'],offset=0,time_quote='',removed=[],excluded=[])
    def test_verified_order(self):
        self.reply(['M02','M08'])
        self.check('华夏基金排第一，博时基金排第二',['M02','M08'])
    def test_refuse_wrong_order(self):
        self.reply(['M08','M02'])
        self.check('华夏基金排第一，博时基金排第二',status='need_clarification',calls=0)
    def test_column_projection(self):
        self.check('2025Q3博时基金和华夏基金管理规模和市场份额',sid='cols')
        self.call.return_value=dict(ids=['M08','M02'],metrics=['share_pct'],offset=0,time_quote='',removed=[],excluded=['assets_wan'])
        r=self.check('规模那列删掉吧，只比市场份额就行',sid='cols')
        self.assertEqual([g['filters']['metric'] for g in r['groups']],['share_pct'])
        self.assertTrue(r['trace']['projection'])
