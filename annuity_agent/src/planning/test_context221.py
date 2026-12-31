"""Model decisions exercised through the real v3 compiler and session store."""
from unittest import TestCase
from requests.exceptions import ReadTimeout
from . import test_focus219 as api
from .memory import key
from .focus219 import decision,scene
from .contracts import Invalid
from metrics.catalog import CATALOG


class Context(TestCase):
    setUp=api.State.setUp
    ask=api.State.ask

    def start(self, pins=('M12',)):
        q='2025Q3每家机构管理规模从大到小画成柱状图，突出华泰资产'
        if 'M06' in pins:q+='和招商基金'
        reply=self.ask(q,scope='market',focus_ids=list(pins),metrics=['assets_yi'],view='bar')
        self.assertEqual(len(reply['groups'][0]['rows']),22)
        self.model.reset_mock()
        return reply

    def test_model_decides_same_text_not_regex(self):
        for text in ('易方达呢？','那易方达表现怎么样？','换个角度，易方达在这张图上算哪一档？'):
            for action in ('focus','members'):
                self.sid=key()
                baseline=self.start()
                if action=='focus':
                    r=self.ask(text,scope=action,focus_ids=['M04'],metrics=[])
                    self.assertEqual(r['charts'][0]['points'],baseline['charts'][0]['points'])
                    self.assertEqual(r['focus_ids'],['M04'])
                    self.assertEqual(r['planning_summary']['main_queries'],0)
                else:
                    r=self.ask(text,scope=action,op='only',ids=['M04'],metrics=['assets_yi'],quote=text.rstrip('？').replace('，',','))
                    self.assertEqual(r['charts'][0]['kind'],'card')
                    self.assertEqual(r['groups'][0]['filters']['ids'],['M04'])
                self.model.assert_called_once()
                self.assertEqual(r['planning_summary']['population_decision']['scope'],action)
                self.assertTrue(r['planning_summary']['state_committed'])
                self.assertIn('当前对照',self.model.call_args.args[1])

    def test_pronoun_does_not_preempt_model(self):
        self.start()
        both=self.ask('把它和华夏基金并排看看，同行都留着。',scope='focus',
                      focus_ids=['M12','M02'],metrics=[])
        self.assertEqual(both['focus_ids'],['M12','M02'])
        r=self.ask('这两家就行',scope='members',op='only',ids=['M12','M02'],metrics=[],quote='这两家就行')
        self.assertEqual([x['manager_id'] for x in r['groups'][0]['rows']],['M12','M02'])
        self.assertFalse(r.get('focus_ids'))

    def test_compact_model_changes_and_rollback(self):
        self.start()
        self.model.side_effect=[
            dict(action='replace',targets=['M04']),
            dict(action='add',targets=['M06'],quote='也加上'),
            dict(action='remove',targets=['M04']),
            dict(action='keep',time='2025Q2',metrics=['share_pct'],asc=True),
            dict(action='select',targets=['M06'],quote='单独查它'),
            dict(action='clear')]
        for q,action,pins in [('那易方达表现怎么样？','replace',['M04']),
                              ('也加上招商基金','add',['M04','M06']),
                              ('易方达改为普通颜色','remove',['M06']),
                              ('换到2025Q2市场份额，升序','keep',['M06'])]:
            r=self.ask(q)
            self.assertEqual(r['planning_summary']['context_action'],action)
            self.assertEqual(r['charts'][0]['focus_ids'],pins)
            self.assertEqual(len(r['charts'][0]['points']),22)
        self.assertTrue(r['groups'][0]['filters']['asc'])
        one=self.ask('单独查它')
        self.assertEqual(one['groups'][0]['filters']['ids'],['M06'])
        self.assertEqual(one['charts'][0]['field'],'share_pct')
        self.assertEqual(one['charts'][0]['periods'],['2025Q2'])
        self.ask('撤销上一轮')
        self.assertFalse(self.ask('全都统一颜色').get('focus_ids'))
        self.assertEqual(self.model.call_count,6)

    def test_compact_cannot_select_outside_mentioned_or_retained(self):
        self.start()
        self.model.side_effect=[dict(action='add',targets=['M09'],quote='想看看'),dict(action='remove',targets=['M04'])]
        r=self.ask('我想看看易方达',expected='need_clarification')
        self.assertFalse(r.get('groups'))
        self.assertEqual(self.core.store.sessions[self.sid].focus,'t1')

    def test_do_not_assume_a_plan_from_an_unsubstantiated_model_default(self):
        r=self.ask('2026Q3全行业各家当年累计收益率，重点看易方达。',scope='market',metrics=['return_pct'],
                   focus_ids=['M04'],basis=['SINGLE','','YTD'])
        self.assertEqual(r['return_overview']['scope'],['','','YTD'])
        self.assertEqual(len(r['groups']),6)

    def test_add_without_quote_needs_a_second_decision(self):
        self.start()
        self.model.side_effect=[dict(action='add',targets=['M06']),dict(action='replace',targets=['M06'])]
        r=self.ask('轮到招商基金了')
        self.assertEqual(r['focus_ids'],['M06'])
        self.assertEqual(self.model.call_count,2)

    def test_transient_network_error_retries_the_same_prompt(self):
        self.start()
        self.model.side_effect=[ReadTimeout(),ReadTimeout(),dict(action='replace',targets=['M04'])]
        r=self.ask('那易方达表现怎么样？')
        self.assertEqual(r['focus_ids'],['M04'])
        self.assertEqual(len(set(call.args[1] for call in self.model.call_args_list)),1)
        self.assertEqual(self.model.call_count,3)

    def test_new_topic_delegates_to_full_planner(self):
        self.start()
        self.model.side_effect=[dict(action='other'),api.proposal(scope='standard',metrics=['accumulated_yi'])]
        r=self.ask('改查同季全国积累基金。')
        self.assertEqual(r['groups'][0]['filters']['metric'],'accumulated_yi')
        self.assertFalse(r.get('focus_ids'))
        self.assertEqual(self.model.call_count,2)

    def test_clear_then_rehighlight(self):
        self.start()
        clear=self.ask('让所有柱子同色。',scope='focus',focus_ids=[],metrics=[])
        self.assertFalse(clear.get('focus_ids'))
        r=self.ask('帮我认一下平安养老在哪个位置。',scope='focus',focus_ids=['M13'],metrics=[])
        self.assertEqual(r['focus_ids'],['M13'])
        self.assertEqual(r['charts'][0]['points'],clear['charts'][0]['points'])

    def test_repair_ungrounded_result(self):
        self.start()
        self.model.side_effect=[api.proposal(scope='focus',focus_ids=[m],metrics=[]) for m in ['M10','M04']]
        result=self.ask('易方达呢？')
        self.assertEqual(self.model.call_count,2)
        self.assertEqual(result['focus_ids'],['M04'])
        self.assertIn('unverified_manager',self.model.call_args.args[1])

    def test_no_model_no_new_selection(self):
        self.start()
        self.model.side_effect=ReadTimeout()
        r=self.ask('易方达呢？',expected='error')
        self.assertFalse(r.get('groups'))
        self.assertEqual(self.core.store.sessions[self.sid].plans['t1']['focus_ids'],['M12'])

    def test_invalid_replies_do_not_commit(self):
        for bad in [dict(scope='focus',focus_ids=['M11']),dict(scope='focus',focus_ids=['M04'],ids=['M06']),
                    dict(scope='members',op='only',ids=['M04']),
                    dict(scope='members',op='only',ids=['M04'],quote='只保留一家'),
                    dict(scope='members',op='only',ids=['M21']),dict(scope='focus',focus_ids=['M04'],metrics=['share_pct']),
                    dict(scope='market',focus_ids=['M04'],metrics=['overview']),dict(scope='focus'),
                    dict(scope='members',ids=['M04'],focus_ids=['M12'])]:
            self.sid=key()
            self.start()
            r=self.ask('易方达呢？',expected='need_clarification',**dict(dict(metrics=[]),**bad))
            self.assertFalse(r.get('groups'))
            self.assertEqual(self.core.store.sessions[self.sid].focus,'t1')

    def test_previous_subset_is_not_a_market(self):
        for constraint in ({'limit':3},{'negative':True},{'cut':0}):
            self.assertEqual(scene({'plans':[dict(topic='scale',ids=[],**constraint)]},None),{})
        with self.assertRaises(Invalid):
            decision(api.proposal(scope='focus',focus_ids=['M04'],metrics=[]),{'focus':'t1','pending':{}},
                     {'本轮按原文提及':['M04']},{},CATALOG)

    def test_change_measure_and_time_while_switching(self):
        self.start()
        r=self.ask('退回2025Q2看全行业市场份额，这回给招商基金换个颜色。',
                   scope='market',focus_ids=['M06'],metrics=['share_pct'],time='2025Q2')
        self.assertEqual(r['groups'][0]['filters']['metric'],'share_pct')
        self.assertEqual(r['charts'][0]['periods'],['2025Q2'])
        self.assertEqual(len(r['charts'][0]['points']),22)
        self.assertEqual(r['charts'][0]['focus_ids'],['M06'])
