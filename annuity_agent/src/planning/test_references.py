"""Exercise the reported two-turn issue through the planner, including invalid model advice."""
import unittest
from unittest.mock import patch
from .coordinator import ad, Coordinator
from . import understanding
from .test_planning import TestBase

FIRST='招商基金2025Q3占全市场份额多少？'
NEXT='易方达和它相比呢？'

def response(ref='它',ids=('M04','M06')):
    return dict(route='query',action='compare',anchor='t1',metrics=['share_pct'],query='',
                comparison=dict(reference=ref,ids=list(ids)))

class ReferenceTests(TestBase):
    def test_real_values_and_order(self):
        for idx,(q,ids,difference) in enumerate([
            (NEXT,['M04','M06'],'6.088025'),('它和易方达相比呢？',['M06','M04'],'-6.088025'),
            ('易方达跟刚才那家差多少？',['M04','M06'],'6.088025')]):
            self.check(FIRST,sid=str(idx))
            r=self.check(q,ids,sid=str(idx))
            self.assertEqual(r['filters']['metric'],'share_pct')
            self.assertEqual(r['filters']['end'],'2025Q3')
            self.assertEqual(r['groups'][0]['delta']['value'],difference)
            self.assertEqual(r['understanding']['resolved_reference']['owner'],'fallback')
    def test_model_reads_raw_question_before_name_guard(self):
        self.s=Coordinator(ad.configured(True),False)
        with patch('adapter.generate',side_effect=lambda gw,q,p,*args:(*ad.engine.compile_sql(p)[:2],'compiled')):
            self.check(FIRST)
            with patch.object(understanding,'call',return_value=response()) as m:
                r=self.check(NEXT,['M04','M06'])
                msg=m.call_args.args[1]
                self.assertIn('易方达和它相比呢',msg)
                self.assertIn('"ids":["M06"]',msg)
                self.assertEqual(r['understanding']['resolved_reference']['owner'],'model')
            with patch.object(understanding,'call',return_value=response('上述投管人')) as m:
                self.check(FIRST,sid='novel')
                r=self.check('易方达跟上述投管人相差多少',['M04','M06'],sid='novel')
                self.assertEqual(r['understanding']['resolved_reference']['text'],'上述投管人')
    def test_wrong_advice_never_runs(self):
        self.s=Coordinator(ad.configured(True),False)
        with patch('adapter.generate',side_effect=lambda gw,q,p,*args:(*ad.engine.compile_sql(p)[:2],'compiled')):
            self.check(FIRST)
        for wrong in [('M06','M04'),('M04','M03')]:
            with patch.object(understanding,'call',return_value=response(ids=wrong)):
                self.check(NEXT,status='need_clarification',calls=0)
    def test_ambiguous_or_missing(self):
        self.check(NEXT,status='need_clarification',calls=0)
        self.check('它和易方达相比呢？',status='need_clarification',calls=0,sid='reverse')
        self.check('招商和华夏2025Q3市场份额')
        r=self.check(NEXT,status='need_clarification',calls=0)
        self.assertEqual(len(r['choices']),2)
        self.check('易方达和后者相比呢？',['M04','M02'])
    def test_context_limits(self):
        self.check(FIRST)
        self.check('招商和它相比呢？',status='need_clarification',calls=0)
        self.check('远帆和它相比呢？',status='need_clarification',calls=0)
        self.check('易方达和它相比，管理规模呢？',['M04','M06'])
        self.check('清空会话',status='reset',calls=0)
        self.check(NEXT,status='need_clarification',calls=0)
    def test_performance_basis(self):
        self.check('2025Q3招商单一固收当年累计收益率')
        f=self.check(NEXT,['M04','M06'])['filters']
        self.assertEqual([f[k] for k in ('metric','plan','category','kind')],['return_pct','SINGLE','FI','YTD'])

if __name__=='__main__': unittest.main()
