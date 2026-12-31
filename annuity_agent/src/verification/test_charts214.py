from .panel import *
from unittest.mock import patch
import unittest,time,statistics
from charts.draw import scene
from planning import coordinator
from .baseline import OUT
import json
class Charts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app,_=application(ad.configured(False),False,planner_strategy='v3')
        cls.c=cls.app.test_client()
        cls.s=cls.app.extensions['planning'];cls.s.inner.capture=True
    def post(self,o):
        with patch.object(ad,'generate',side_effect=AssertionError):
            r=self.c.post('/api/series',json=o).get_json()
        self.assertIn('charts',r,str(r.get('answer',''))[:110])
        self.assertTrue(r['charts'])
        self.assertEqual(self.s.audit[r['request_id']]['events'],[])
        for c in r['charts']:
            rows=next(g['rows'] for g in r['groups'] if c['group']==g['id'])
            for t in c['points']:
                row=next(x for x in rows if x['record_id']==t['record'])
                self.assertEqual(t['value'],row[c['field']])
                self.assertEqual(t['q'],row['report_q'])
            for kind in c['kinds']:self.assertTrue(scene(c,kind)['items'])
        return r
    def test_u09(self):
        r=self.post(query())
        self.assertEqual([c['unit'] for c in r['charts']],['亿元','个','%'])
        self.assertEqual([len(c['points']) for c in r['charts']],[7]*3)
        self.assertTrue(r['planning_summary']['state_committed'])
        pp=r['charts'][2]['points']
        self.assertEqual([p['q'] for p in pp if p['start']],['2025Q1','2026Q1'])
        self.assertEqual((pp[-1]['value'],pp[-1]['peer']),('1.72','1.91'))
    def test_missing(self):
        o=query(['return_pct'],['M22','M09'],'2025Q1','2025Q1');o['series'][0]['plan']='COLLECTIVE'
        pp=self.post(o)['charts'][0]['points']
        self.assertEqual((pp[0]['value'],pp[1]['missing']),('0.00','无样本'))
        o=query(['return_pct'],['M03'],'2025Q4','2025Q4');o['series'][0]['plan']='OTHER'
        pt=self.post(o)['charts'][0]['points'][0]
        self.assertIsNone(pt['value']);self.assertTrue(pt['missing'])
    def test_all(self):
        c=self.post(query(['assets_yi'],[]))['charts'][0]
        self.assertEqual((len(c['points']),c['kind']),(154,'heat'))
        c=self.post(query(['delta_wan'],[],'latest'))['charts'][0]
        self.assertEqual((len(c['points']),c['kind']),(22,'bar'))
        self.assertTrue(any(float(t['value'])<0 for t in c['points']))
    def test_overview(self):
        cs=self.post(query(['overview'],[],'2022Q3','2023Q1'))['charts']
        c=next(t for t in cs if t['field']=='operating_assets_yi')
        self.assertTrue(c['points'][1]['start'])
    def test_scatter(self):
        c=self.post(query(['assets_yi','return_pct'],[],'latest',view='scatter'))['charts'][0]
        self.assertEqual(c['kind'],'scatter')
    def test_bad(self):
        for opt in [dict(sql='select 1'),dict(manager_ids=['M00']),dict(series=[dict(metric='return_pct')]),dict(series=[dict(metric='assets_yi',value=1)]),dict(view='http://local')]:
            self.assertEqual(self.c.post('/api/series',json=query(**opt)).status_code,400)
    def test_switch(self):
        o=query();r=self.post(o)
        d=dict(session_id=o['session_id'],result_id=r['result_id'],id=r['charts'][0]['id'],kind='bar',peer=False)
        with patch.object(coordinator,'execute',side_effect=AssertionError),patch.object(ad,'generate',side_effect=AssertionError):
            self.assertEqual(self.c.post('/api/plots',json=d).status_code,200)
            self.assertEqual(self.c.post('/api/plots',json=dict(d,session_id=key())).status_code,410)
            self.assertEqual(self.c.post('/api/series',json=dict(o,client_request_id=key())).status_code,409)
    def test_live_no_call(self):
        app,_=application(ad.configured(True),True,planner_strategy='v3');s=app.extensions['planning'];s.inner.capture=True
        times=[]
        with app.test_client() as c:
            for i in range(12):
                a=time.monotonic();r=c.post('/api/series',json=query()).get_json()
                times.append(round((time.monotonic()-a)*1000))
                self.assertEqual(s.audit[r['request_id']]['events'],[])
                self.assertEqual(r['analysis']['trigger'],'manual')
        print('direct ms',times);self.assertLess(max(times[1:]),2000)
        s.close()
