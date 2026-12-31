"""Real SQLite and v3 endpoints, deterministic model responses and timeout injection."""
import io
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from requests.exceptions import ReadTimeout

from .panel import ad, application, key
from planning.test_focus219 import ORIGINAL, proposal
from planning.contracts import Invalid
import narrative214
import trajectory219


class Trajectory(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[2] / 'acceptance')
        self.addCleanup(folder.cleanup)
        self.app, _ = application(ad.configured(True), True, planner_strategy='v3',
                                  conversation_path=Path(folder.name) / 'session.sqlite')
        self.core = self.app.extensions['planning']
        self.addCleanup(self.core.close)
        self.c = self.app.test_client()
        self.sid, self.rev = key(), 0

        def mock(name, **kw):
            obj = patch(name, **kw)
            self.addCleanup(obj.stop)
            return obj.start()

        for name in ('planning.coordinator.LOG','insight.service.LOG'):
            mock(name, new=SimpleNamespace(open=lambda *a, **k: io.StringIO()))
        self.planner = mock('planning.proposal214.complete')
        self.analyst = mock('narrative214.ask')
        mock('planning.executor.ad.generate',side_effect=lambda g,s,p,*a:(*ad.engine.compile_sql(p)[:2],'compiled'))

    def ask(self, q, **kwargs):
        self.planner.return_value = proposal(**kwargs)
        r = self.c.post('/api/ask', json=dict(question=q,session_id=self.sid,
            expected_revision=self.rev,client_request_id=key())).get_json()
        self.assertEqual(r['status'], 'ok', r.get('answer'))
        self.assertNotIn('摘要未完成核验', ''.join(r['warnings']))
        self.rev = r['revision']
        return r

    def insight(self, r, trigger='auto'):
        ai = self.c.post('/api/insight',json=dict(session_id=self.sid,request_id=r['request_id'],
                         data_version=r['data_version'],trigger=trigger)).get_json()
        self.assertIn(ai['analysis_status'], ('ready','fallback'), str(ai)[:100])
        return ai

    def test_model_cannot_discard_requested_quarters(self):
        r = self.ask(ORIGINAL,focus_ids=['M04'])
        choices = r['fact_set']['choices']
        rolling = next(x['id'] for x in choices if x['window']=='ROLL3_CUM' and x['kind']=='focus')
        self.analyst.return_value = {'ids':[rolling]}
        ai = self.insight(r)
        self.assertEqual(len(ai['claims']),4)
        for c in ai['claims']:
            self.assertIn('易方达基金',c['text'])
            self.assertIn('当年累计',c['text'])
            for q in ['2026Q1','2026Q2','2026Q3']:
                self.assertIn(q,c['text'])
            keys = ai['evidence'][c['evidence'][0]]['source_keys']
            self.assertTrue(all(k in ai['extra_sources'] for k in keys))
            self.assertEqual(len({ai['extra_sources'][k][0]['record_id'] for k in keys}),66)
        eq = next(c['text'] for c in ai['claims'] if '单一计划含权益' in c['text'])
        for t in ['-0.30%（20/22）','7.30%（5/22）','3.25%（4/22）','上升 16 位','2.37 个百分点']:
            self.assertIn(t,eq)
        self.assertTrue(self.insight(r)['cached'])
        self.analyst.assert_called_once()

    def test_retry_and_saved_focus_isolation(self):
        r = self.ask('列出2026Q1到Q3各投管人单一计划含权益类当年累计收益率，重点关注易方达的排名',focus_ids=['M04'])
        self.analyst.side_effect = [ReadTimeout(),{'ids':[r['fact_set']['choices'][0]['id']]}]
        self.assertEqual(self.insight(r)['analysis_status'],'ready')
        self.assertEqual(self.analyst.call_count,2)
        b = self.ask('那重点看招商基金呢？',scope='focus',focus_ids=['M06'])
        self.assertEqual(b['planning_summary']['main_queries'],0)
        self.assertEqual(b['focus_ids'],['M06'])
        self.analyst.side_effect = ReadTimeout()
        reply = self.insight(b)
        self.assertEqual(reply['origin'],'local')
        self.assertIn('招商基金',reply['claims'][0]['text'])
        self.assertIn('2026Q1',reply['claims'][0]['text'])
        self.assertEqual(self.analyst.call_count,4)
        saved = self.c.post('/api/sessions',json=dict(session_id=self.sid,expected_revision=self.rev)).get_json()
        history = self.c.post('/api/sessions/'+saved['id']+'/restore',json={}).get_json()
        for x,who,name in zip(history['history'],['M04','M06'],['易方达基金','招商基金'],strict=True):
            self.assertEqual(x['focus_ids'],[who])
            self.assertIn(name,x['ai']['claims'][0]['text'])
        memory = self.core.store.sessions[history['session_id']]
        self.assertEqual(set(memory.insights),{'t1','t2'})
        self.assertEqual(memory.plans['t2']['focus_ids'],['M06'])

    def test_one_actor_and_industry_have_time_paths(self):
        r = self.ask('易方达2026Q1至Q3单一计划含权益类当年累计收益率',op='new',ids=['M04'])
        self.assertFalse(r.get('focus_ids'))
        self.assertIn('同业中位数',r['fact_set']['choices'][0]['text'])
        whole = self.ask('相同口径换成全部投管人，逐季列出收益率。')
        self.assertFalse(whole.get('focus_ids'))
        fact = whole['fact_set']['choices'][0]
        self.assertEqual(fact['kind'],'industry')
        for q in ['2026Q1','2026Q2','2026Q3']:
            self.assertIn(q,fact['text'])

    def test_missing_focus_no_invented_zero(self):
        r = self.ask('列出所有投管人2026Q1到Q3其他计划固定收益类当年累计收益率，标出易方达排名。',focus_ids=['M04'])
        text = r['fact_set']['choices'][0]['text']
        self.assertIn('易方达基金在所选报告季均无有效值',text)
        self.assertNotIn('（0/',text)
        self.assertTrue(all(v['value'] is None and v['rank'] is None for v in
                            r['return_overview']['items'] if v['manager_id']=='M04'))

    def test_scale_and_incomplete_series(self):
        r = self.ask('列出2026Q1到Q3各投管人的管理规模，重点看易方达的排名',focus_ids=['M04'],metrics=['assets_yi'])
        self.assertEqual(r['focus_ids'],['M04'])
        t = r['fact_set']['choices'][0]['text']
        self.assertIn('易方达基金',t)
        self.assertIn('2026Q2',t)
        self.assertIn('规模排名',t)
        self.assertEqual(trajectory219._movement([{'rank':2},{'rank':None},{'rank':1}]),'')
        self.assertEqual(trajectory219._point({'return_pct':None,'return_pct_status':'NO_SAMPLE','report_q':'2025Q3'}),
                         '2025Q3 无样本')

    def test_tied_leaders_and_tamper_check(self):
        one = dict(valid_count=2,return_pct='0.00',rank=1)
        self.assertIn('并列第一',trajectory219._comparison(one,[one,one]))
        r = self.ask('全行业各家投管人2026Q3单一计划固定收益类当年累计收益率，重点看招商基金名次',focus_ids=['M06'])
        original = self.core.analysis.entries[r['request_id']]
        import json
        book = json.loads(original['body'])
        book['choices'][0]['text'] = '错误排名'
        with self.assertRaises(Invalid):
            narrative214.compute(dict(original,body=json.dumps(book).encode()),{})
        self.analyst.assert_not_called()


if __name__ == '__main__':
    unittest.main()
