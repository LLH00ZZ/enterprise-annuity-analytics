"""Real SQLite results with local, fixed planner/retrieval replies for chart follow-ups."""
from decimal import Decimal
from unittest import TestCase
from unittest.mock import patch

from . import test_focus219


class PlotFocus(TestCase):
    setUp=test_focus219.State.setUp
    ask=test_focus219.State.ask
    question='同一季度，把全行业各投管人的管理规模按从高到低画成柱状图，单位用亿元。'

    def market(self, text, pins, asc=False, **kwargs):
        plan=dict(metrics=['assets_yi'],view='bar',asc=not asc,scope='market',focus_ids=pins)
        plan.update(kwargs)
        if plan['scope']=='focus':plan.pop('asc')
        r=self.ask(text,**plan)
        self.assertEqual(r.get('focus_ids',[]),pins)
        self.assertEqual(len(r['groups']),1)
        g=r['groups'][0]
        p=g['filters']
        self.assertEqual(p['ids'],[])
        self.assertEqual(p['asc'],asc)
        self.assertEqual(len({x['manager_id'] for x in g['rows']}),22)
        self.assertEqual(r['charts'][0]['focus_ids'],pins)
        amounts=[Decimal(x[p['metric']]) for x in g['rows']]
        self.assertEqual(amounts,sorted(amounts,reverse=not asc))
        return r

    def test_one_manager_then_market_in_another_unit(self):
        with patch('planning.strategy214.supplement',side_effect=lambda svc,s,o,*a:(o,None)):
            one=self.ask('华泰资产在2025Q3打理的年金有多少万元，能帮忙看下吗？',
                         op='new',ids=['M12'],metrics=['assets_wan'])
        self.assertEqual(one['groups'][0]['filters']['ids'],['M12'])
        r=self.market(self.question,['M12'])
        g=r['groups'][0]
        self.assertEqual(g['filters']['metric'],'assets_yi')
        self.assertEqual(g['filters']['end'],'2025Q3')
        self.assertEqual(g['rows'][11]['manager_id'],'M12')
        self.assertEqual(Decimal(g['rows'][11]['assets_yi']),Decimal('1207.46422'))
        r=self.market('把全行业管理规模改成从小到大的柱状图',['M12'],asc=True)
        self.assertEqual(r['groups'][0]['rows'][10]['manager_id'],'M12')
        self.market('仍按全行业管理规模降序画柱状图，取消高亮。',[])

    def test_explicit_focus_and_only(self):
        self.market('2025Q3按管理规模从高到低画全行业柱状图，突出华泰资产和招商基金。',['M12','M06'])
        self.market('同一季度把各家管理规模按升序画成柱状图，用橙色标出华夏基金。',['M02'],asc=True)
        single=self.ask('只看华泰资产2025Q3的管理规模。',ids=['M12'],metrics=['assets_yi'],op='only',scope='members',quote='只看华泰资产')
        self.assertFalse(single.get('focus_ids'))
        self.assertEqual(single['groups'][0]['filters']['ids'],['M12'])

    def test_short_name_switches_only_the_highlight(self):
        with patch('planning.strategy214.supplement',side_effect=lambda svc,s,o,*a:(o,None)):
            self.ask('华泰资产在 2025Q3 打理的年金有多少万元，能帮忙看下吗？',
                     op='new',ids=['M12'],metrics=['assets_wan'])
        first=self.market(self.question.rstrip('。'),['M12'])
        self.model.reset_mock()
        switched=self.market('易方达呢？',['M04'],op='replace',scope='focus',metrics=[],ids=[])
        self.model.assert_called_once()
        self.assertEqual(first['groups'][0]['filters'],switched['groups'][0]['filters'])
        self.assertEqual(first['charts'][0]['points'],switched['charts'][0]['points'])
        chart=switched['charts'][0]
        self.assertEqual((chart['kind'],chart['unit'],chart['periods']),('bar','亿元',['2025Q3']))
        self.assertEqual(chart['points'][4]['actor'],'M04')
        self.assertEqual(Decimal(chart['points'][4]['value']),Decimal('3325.991134'))
        self.assertIn('重点关注易方达基金',switched['answer'])
        self.assertIn('5/22',switched['answer'])
        summary=switched['planning_summary']
        self.assertTrue(summary['state_committed'] and summary['reused'])
        self.assertEqual(summary['main_queries'],0)
        self.assertEqual(summary['changes'],[dict(field='focus_ids',op='set',before=['M12'],after=['M04'])])
        self.assertEqual(switched['task_plan']['changes'],summary['changes'])
        self.assertEqual(self.ask('撤销上一轮')['focus_ids'],['M12'])
        self.market('那么，易方达基金呢？',['M04'],scope='focus')
        self.market('那招商呢',['M06'],scope='focus')
        self.market('华夏基金',['M02'],scope='focus')
        one=self.ask('只看易方达',scope='members',op='only',ids=['M04'],metrics=['assets_yi'],quote='只看易方达')
        self.assertFalse(one.get('focus_ids'))
        self.assertEqual(one['groups'][0]['filters']['ids'],['M04'])
        self.assertEqual(one['charts'][0]['kind'],'card')

    def test_switch_preserves_ascending_order_and_user_selected_chart(self):
        before=self.market('2025Q3全行业管理规模升序柱状图，突出华泰资产。',['M12'],asc=True)
        chart=before['charts'][0]
        response=self.client.post('/api/plots',json=dict(session_id=self.sid,result_id=chart['result'],
                                 id=chart['id'],kind='horizontal',peer=False))
        self.assertEqual(response.status_code,200)
        r=self.market('那易方达呢？',['M04'],asc=True,metrics=[],scope='focus',view='auto')
        self.assertEqual(r['charts'][0]['kind'],'horizontal')
        self.assertEqual(r['charts'][0]['points'],chart['points'])
        one=self.ask('它占全市场份额多少？',scope='members',ids=['M04'],op='keep',metrics=['share_pct'],quote='它占全市场份额')
        self.assertEqual(one['groups'][0]['filters']['ids'],['M04'])
        self.assertFalse(one.get('focus_ids'))

    def test_short_name_without_highlight_and_new_questions_keep_normal_scope(self):
        self.market('2025Q3全行业管理规模降序柱状图。',[])
        for q,mid in [('易方达呢？','M04'),('华泰资产呢？','M12')]:
            single=self.ask(q,scope='members',op='only',ids=[mid],metrics=['assets_yi'])
            self.assertEqual(single['groups'][0]['filters']['ids'],[mid])
            self.assertFalse(single.get('focus_ids'))
        self.market(self.question,['M12'])
        single=self.ask('易方达2025Q2的市场份额呢？',scope='members',op='new',ids=['M04'],metrics=['share_pct'],quote='易方达2025Q2的市场份额')
        p=single['groups'][0]['filters']
        self.assertEqual((p['ids'],p['metric'],p['end']),(['M04'],'share_pct','2025Q2'))
        self.assertFalse(single.get('focus_ids'))

    def test_two_subjects_and_explicit_clearing(self):
        self.ask('2025Q3招商基金和华泰资产管理规模对比。',ids=['M06','M12'],metrics=['assets_yi'])
        self.market(self.question,['M06','M12'])
        self.market('同季度全行业管理规模从高到低画柱状图，全部用蓝色。',[])
        self.market(self.question,[])

    def test_do_not_highlight_unrelated_or_filtered_subjects(self):
        self.ask('华泰资产2025Q3的组合数是多少？',ids=['M12'],metrics=['portfolio_count'])
        self.market(self.question,[])
        self.ask('华泰资产2025Q3管理规模是多少？',ids=['M12'],metrics=['assets_yi'])
        self.market('画2026Q2所有投管人管理规模降序柱状图。',[])
        self.ask('2025Q3管理规模排名前五家',top=5,metrics=['assets_yi'])
        self.market(self.question,[])
        self.ask('华泰资产2025Q3管理规模是多少？',ids=['M12'],metrics=['assets_yi'])
        self.market('同季度各投管人管理规模从高到低依次列成表。',[],view='table')

    def test_share_denominator_and_benchmark(self):
        for text in ['华泰资产2025Q3占全市场份额多少？画个柱状图。','华泰资产2025Q3市场份额在各投管人中排名第几？']:
            r=self.ask(text,ids=['M12'],metrics=['share_pct'],op='new',view='bar')
            self.assertFalse(r.get('focus_ids'))
            self.assertEqual(r['groups'][0]['filters']['ids'],['M12'])

    def test_pronoun_after_industry_chart(self):
        self.market('2025Q3全行业管理规模降序柱状图，重点看华泰资产。',['M12'])
        for text in ['它占全市场份额多少？画个柱状图。','它在全行业中占多少市场份额？']:
            r=self.ask(text,metrics=['share_pct'],op='keep',scope='members',ids=['M12'],quote=text.split('？')[0])
            self.assertFalse(r.get('focus_ids'))
            self.assertEqual(r['groups'][0]['filters']['ids'],['M12'])

    def test_clear_named_pin_keeps_others_and_all_rows(self):
        self.market('2025Q3全行业管理规模降序柱状图，特别关注华泰资产和易方达。',['M12','M04'])
        self.market('去掉华泰资产的高亮，按降序排列。',['M04'])
        self.market('不再突出易方达，按降序排列。',[])
