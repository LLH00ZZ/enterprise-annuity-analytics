import unittest,copy
from unittest.mock import patch
from planning import adapter as ad
from planning.executor import execute
from planning.planner import bind_plan
from planning.contracts import CFG,Budget,Invalid
from planning.contracts214 import seal
from planning.receipt214 import forecast,check_delivery
from planning.memory import digest
def scale(k='assets_wan',**kw):
    return dict(dict(topic='scale',metric=k,ids=[],start='2026Q2',end='2026Q2',chart='bar',asc=False,explain=False),**kw)
def perf(**kw):
    return dict(scale('return_pct',topic='performance',plan='SINGLE',category='FI',kind='YTD',negative=False),**kw)
class Dag(unittest.TestCase):
    def setUp(self):
        self.s=ad.configured(False)
        self.b=Budget(CFG)
        self.b.compiled_only=True
    def tasks(self,plans,dependent=False):
        self.tr={'plan_hash':digest(plans),'verified_v3':seal('verified',self.s.meta['version'],targets=plans)}
        self.t=bind_plan(plans,self.s.meta,self.tr,None,dependent)
        forecast(self.t,self.s.meta,self.b)
    def fetch(self,plans,dep=False):
        self.tasks(plans,dep)
        result=execute(self.t,self.s,self.b,None,self.s.signature(),self.tr)
        self.check(result)
        return result
    def check(self,r):check_delivery(self.t,r,self.tr,self.s.meta)
    def test_merge_order(self):
        g=self.fetch([scale(),scale('portfolio_count'),perf()])
        self.assertEqual(self.tr['main_queries'],2)
        self.assertTrue(self.tr['overlap'])
        self.assertEqual([x['id'] for x in g],['s1','s2','p1'])
        self.assertTrue(all(x['status']=='ok' for x in g))
    def test_prior_failure_stops_child(self):
        from planning.executor import failed
        def fake(batch,*args):return [failed(batch[0],'超时')],dict(main=0,start=0,end=1)
        with patch('planning.executor.run_batch',side_effect=fake) as worker:
            result=self.fetch([scale(limit=3),perf(limit=3)],True)
            self.assertEqual(worker.call_count,1)
            self.assertEqual(result[1]['status'],'error')
    def test_empty_list_stops_child(self):
        def fake(batch,*args):return [dict(status='error',id=batch[0]['id'],rows=[])],dict(main=1,start=0,end=1)
        with patch('planning.executor.run_batch',side_effect=fake) as worker:
            self.fetch([scale(limit=3),perf(limit=3)],True)
            self.assertEqual(worker.call_count,1)
    def test_waits_for_list(self):
        result=self.fetch([scale(limit=3),perf(limit=3)],True)
        self.assertFalse(self.tr['overlap'])
        self.assertEqual(result[1]['filters']['ids'],['M17','M19','M13'])
        self.assertEqual([r['return_pct'] for r in result[1]['rows']],['1.81','2.34','1.55'])
    def test_tie_cut(self):
        ordinary=self.fetch([perf(limit=11)])[0]
        self.assertEqual(len(ordinary['rows']),11)
        ties=self.fetch([perf(limit=11,include_ties=True)])[0]
        self.assertEqual(len(ties['rows']),12)
        self.assertEqual([x['rank'] for x in ties['rows'][-2:]],[11,11])
    def test_damaged(self):
        g=self.fetch([scale(ids=['M01','M02'])])
        for alter in (lambda x:x['rows'].reverse(),lambda x:x['rows'].append(x['rows'][0]),lambda x:x['sources'].clear(),lambda x:x['columns'].clear()):
            bad=copy.deepcopy(g);alter(bad[0])
            with self.assertRaises(Invalid):self.check(bad)
    def test_over_budget(self):
        with self.assertRaises(Invalid):self.tasks([scale(start='2021Q4'),perf(start='2021Q4')])
    def test_partial(self):
        from planning.executor import run_batch,failed
        def fail_one(batch,*args):
            if batch[0]['id']=='p1':return [failed(batch[0],'超时')],dict(main=0,start=0,end=1)
            other=list(args);other[-1]=None
            return run_batch(batch,*other)
        with patch('planning.executor.run_batch',side_effect=fail_one):
            g=self.fetch([scale(),perf()])
            self.assertEqual([v['status'] for v in g],['ok','error'])
if __name__=='__main__':unittest.main()
