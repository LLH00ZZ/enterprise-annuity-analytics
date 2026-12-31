"""National benchmarks must not introduce an investment manager."""
from decimal import Decimal
from unittest import TestCase
from unittest.mock import patch

from verification.panel import ad, application, key


class NationalChanges(TestCase):
    def setUp(self):
        app, _ = application(ad.configured(True), False, planner_strategy='v3')
        self.addCleanup(app.extensions['planning'].close)
        self.client = app.test_client()
        self.sid = key()
        # Emulate the misleading model suggestion that exposed the original bug.
        mock = patch('planning.proposal214.complete')
        self.complete = mock.start()
        self.addCleanup(mock.stop)
        log = patch('planning.coordinator.LOG')
        log.start()
        self.addCleanup(log.stop)

    def ask(self, text, metric='qoq_pct', ids=()):
        self.complete.return_value = dict(route='query', op='keep', time='', ids=list(ids), metrics=[metric])
        result = self.client.post('/api/ask', json=dict(
            question=text, session_id=self.sid, client_request_id=key())).get_json()
        self.assertEqual('ok', result['status'], result['answer'])
        return result

    def test_direct_and_reordered_scopes(self):
        r = self.ask('2025Q3全国企业年金积累基金环比增长了多少？')
        self.assertEqual('accumulated_yi', r['filters']['metric'])
        self.assertEqual([], r['filters']['ids'])
        self.assertIn('环比增量 2,434.64亿元', r['answer'])
        self.assertIn('环比增长率 6.3327%', r['answer'])
        self.assertEqual({'N-2025Q3','N-2025Q2'}, {s['report_id'] for s in r['sources']})
        r = self.ask('招商基金2025Q3管理规模环比增长率', ids=['M06'])
        self.assertEqual('qoq_pct', r['filters']['metric'])
        self.assertIn('2.4588%', r['answer'])
        r = self.ask('全国积累基金的规模同比增长了多少？', 'yoy_pct')
        self.assertEqual('accumulated_yi', r['filters']['metric'])
        self.assertEqual([], r['filters']['ids'])
        self.assertIn('16.2542%', r['answer'])

    def test_followup_and_date_edit(self):
        base = self.ask('2025Q3全国企业年金积累基金是多少亿元？', 'accumulated_yi')
        self.assertNotIn('period', base['filters'])
        qoq = self.ask('环比增长率是多少？')
        self.assertIn('6.3327%', qoq['answer'])
        self.assertEqual('2025Q3', qoq['filters']['start'])
        changed = self.ask('换到2025Q2呢？', 'accumulated_yi')
        self.assertEqual('qoq', changed['filters']['period'])
        self.assertEqual('2025Q2', changed['filters']['end'])
        self.assertEqual({'N-2025Q2','N-2025Q1'}, {s['report_id'] for s in changed['sources']})
        yoy = self.ask('不看环比，改看同比。', 'yoy_pct')
        self.assertEqual('yoy', yoy['filters']['period'])
        self.assertNotIn('环比', yoy['answer'])
        self.assertEqual({'N-2025Q2','N-2024Q2'}, {s['report_id'] for s in yoy['sources']})

    def test_both_bases_and_sources(self):
        r = self.ask('2025Q3全国积累基金同比和环比增长多少？')
        self.assertEqual(1, len(r['groups']))
        self.assertIn('16.2542%', r['answer'])
        self.assertIn('6.3327%', r['answer'])
        self.assertEqual({'N-2025Q3','N-2025Q2','N-2024Q3'}, {s['report_id'] for s in r['sources']})
        self.assertTrue({'accumulated_yi_qoq_pct','accumulated_yi_yoy_pct'} <= {c['key'] for c in r['columns']})

    def test_overview_and_specific_field(self):
        self.ask('2025Q3全国企业年金基本情况', 'overview')
        r = self.ask('环比呢？')
        self.assertEqual('overview', r['filters']['metric'])
        self.assertIn('环比增长率 6.3327%', r['answer'])
        r = self.ask('职工人数同比增幅呢？', 'yoy_pct')
        self.assertEqual('employee_wan', r['filters']['metric'])
        self.assertIn('113.52万人', r['answer'])
        self.assertIn('3.5271%', r['answer'])

    def test_discontinuity_and_missing_baseline(self):
        changed = self.ask('2022Q4全国运作资产环比变化多少？')
        self.assertIn('统计口径变化', changed['answer'])
        self.assertNotIn('%', changed['answer'])
        missing = self.ask('2021Q4全国积累基金同比增幅？', 'yoy_pct')
        self.assertIn('缺少基期', missing['answer'])
        self.assertNotIn('%', missing['answer'])
        down = self.ask('2022Q1全国积累基金环比增长多少？')
        self.assertIn('-101.88亿元', down['answer'])
        self.assertEqual(Decimal('-0.3858'), Decimal(down['rows'][0]['accumulated_yi_qoq_pct']))
