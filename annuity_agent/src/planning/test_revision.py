"""Deterministic guard tests. These mocks never call a live model."""
import unittest
from unittest.mock import patch
from requests.exceptions import ConnectTimeout
from .test_planning import TestBase
from .coordinator import Coordinator,ad
from . import understanding
from .probe_cases import DIR
import json

class RevisionTests(TestBase):
    @classmethod
    def setUpClass(cls):
        cls.service=ad.configured(True)
        cls.cases={c['id']:c['turns'] for c in json.loads((DIR/'questions.json').read_text('utf8'))['cases']}
    def setUp(self):
        self.s=Coordinator(self.service,False)
        self.sql=patch('adapter.generate',side_effect=lambda gw,q,p,*args:(*ad.engine.compile_sql(p)[:2],'compiled'))
        self.sql.start()
        self.addCleanup(self.sql.stop)
        self.api=patch.object(understanding,'call')
        self.ask_llm=self.api.start()
        self.addCleanup(self.api.stop)
        self.ask_llm.return_value=dict(route='query',action='new',metrics=['assets_wan'],anchor='',query='')
        self.check(self.cases['C07'][0]['question'])
    def proposal(self,**changes):
        values=dict(ids=['M06','M04'],removed=['M02'],metrics=['assets_wan'],offset=0,time_quote='',excluded=[])
        return dict(values,**changes)
    def exercise(self,n,**kw):
        return self.check(self.cases[n][-1]['question'],**kw)
    def test_model_drives_and_compiler_respects_replacement(self):
        self.ask_llm.return_value=self.proposal()
        r=self.exercise('C07',ids=['M06','M04'],calls=1)
        self.assertEqual(r['understanding']['action'],'edit')
        self.assertEqual(self.ask_llm.call_args.args[0],'edit')
    def test_bad_entities_no_write(self):
        self.ask_llm.return_value=self.proposal(ids=['M06','M03'])
        r=self.exercise('C07',status='need_clarification',calls=0)
        self.assertEqual(r['base_turn_id'],'t1')
        self.assertEqual(r['trace']['edit_rejected'],'actor')
    def test_scope_and_time_together(self):
        self.ask_llm.return_value=self.proposal(ids=['M06','M08'],offset=-1,time_quote='退一季')
        self.assertEqual(self.exercise('C16')['filters']['end'],'2025Q2')
    def test_reject_bad_offset(self):
        self.ask_llm.return_value=self.proposal(ids=['M06','M08'],offset=-2,time_quote='退一季')
        self.exercise('C16',calls=0,status='need_clarification')
    def test_invalid_then_repair(self):
        self.ask_llm.side_effect=[self.proposal(ids=['M03','M04']),self.proposal()]
        r=self.exercise('C07',ids=['M06','M04'])
        self.assertEqual(r['trace']['edit_retry'],'actor')
    def test_connection_limit(self):
        self.ask_llm.reset_mock()
        self.ask_llm.side_effect=ConnectTimeout
        self.exercise('C07',calls=0,status='need_clarification')
        self.assertEqual(self.ask_llm.call_count,2)
    def test_missing_metric(self):
        self.ask_llm.return_value=self.proposal(ids=['M06','M05'])
        self.exercise('C30',calls=0,status='need_clarification')
    def test_metric_and_actors(self):
        self.ask_llm.return_value=self.proposal(ids=['M06','M03'],metrics=['share_pct'],excluded=['assets_wan'])
        r=self.exercise('C18',ids=['M06','M03'])
        self.assertEqual(r['filters']['metric'],'share_pct')
    def test_unchanged_slot_cannot_move(self):
        self.check(self.cases['C42'][0]['question'],sid='pair')
        self.ask_llm.return_value=self.proposal(ids=['M07','M08'],removed=['M09'])
        self.exercise('C42',sid='pair',calls=0,status='need_clarification')
    def test_reference_requires_verified_order(self):
        self.check(self.cases['C02'][0]['question'],sid='base')
        proposal=dict(action='compare',route='query',anchor='t1',query='',metrics=['share_pct'],
                      comparison=dict(ids=['M16','M06'],reference='刚才问的那一家'))
        self.ask_llm.side_effect=[proposal,dict(ids=['M06','M16'])]
        r=self.exercise('C02',sid='base',ids=['M06','M16'])
        self.assertTrue(r['trace']['order_verified'])
    def test_spurious_clarification_with_bound_actor(self):
        self.ask_llm.side_effect=[dict(clarify=True),self.proposal(ids=['M06','M03'],metrics=['share_pct'])]
        r=self.exercise('C18',ids=['M06','M03'])
        self.assertEqual(r['trace']['edit_retry'],'clarify_locked')
        self.assertEqual(r['filters']['metric'],'share_pct')
    def test_narrow_choice_refuses_uncertain_and_forged(self):
        from .metric_choice import choose
        from .contracts import Budget,CFG,Invalid
        docs=self.service.settings['ix']['corpus']['docs']
        text=self.cases['C22'][0]['question']
        self.ask_llm.return_value={'selected':None}
        self.assertIsNone(choose(text,docs,Budget(CFG)))
        self.ask_llm.return_value={'selected':'qoq_pct'}
        with self.assertRaises(Invalid):choose(text,docs,Budget(CFG))
    def test_no_false_negation(self):
        self.ask_llm.return_value=self.proposal(ids=['M06','M02'],removed=[],metrics=['assets_wan','share_pct'])
        self.exercise('C32',calls=0,status='need_clarification')
if __name__=='__main__':unittest.main()
