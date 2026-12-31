from verification import test_dag214 as dag_support
from verification.test_dag214 import scale,perf
from metrics.catalog import EXTRA,INDUSTRY,PERFORMANCE,compound,NotLinkable,infer_single,annualized
from metrics.projection import build,load,market,change
from metrics.intent import guard
from verification.baseline import DB
from decimal import Decimal as D
import sqlite3,unittest,statistics
class Metrics(unittest.TestCase):
    def setUp(self):
        self.d=dag_support.Dag()
        self.d.setUp()
        self.db=sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True)
    def tearDown(self):self.db.close()
    def test_sources(self):
        path=build(self.d.s.meta['version'],True)
        self.assertTrue(path.exists())
        idx=load(self.d.s.meta['version'])
        for q,x in idx.items():
            raw=self.db.execute('select manager_id,assets_wan,portfolio_count from manager_scale where report_q=?',(q,)).fetchall()
            nums=sorted([D(r[1]) for r in raw],reverse=True)
            total=sum(nums)
            for n in (3,5,10):self.assertAlmostEqual(D(x[f'cr{n}_pct']),sum(nums[:n])/total*100,10)
            self.assertAlmostEqual(D(x['hhi']),sum(n*n for n in nums)*10000/(total*total),10)
            for m,a,count in raw:
                self.assertEqual(x['rows'][m]['rank'],nums.index(D(a))+1)
                self.assertEqual(count,x['rows'][m]['portfolio_count'])
        self.assertEqual(market({'a':{'assets_wan':'30'}},{'a','b'}),{})
        self.assertEqual(market({'a':{'assets_wan':'0'}},{'a'}),{})
    def test_seven(self):
        for k,val in zip(['period_gain_wan','period_gain_pct','period_share_pp','rank_gain','count_delta','count_growth_pct','industry_effect_wan','share_effect_wan'],
                         ['341525.52','4.109065','-0.330759','-1','3','3.529412','1821674.7893','-1480149.2693']):
            p=scale(k,ids=['M06'],start='2025Q1',end='2026Q3',baseline='start')
            g=self.d.fetch([p])[0]
            self.assertEqual(len(g['rows']),7)
            self.assertEqual(D(g['rows'][-1][k]),D(val),k)
            if k=='share_effect_wan':self.assertEqual(len(g['sources']),154)
    def test_rate(self):
        p=perf(ids=['M06'],start='2025Q1',end='2026Q3')
        g=self.d.fetch([dict(p,metric='leading_pct'),dict(p,metric='performance_rank')])
        end=g[0]['rows'][-1]
        self.assertEqual([end[x] for x in ('comparable','ahead','tied','behind','missing')],[7,1,1,5,0])
        self.assertEqual(D(end['leading_pct']),D('14.285714'))
        self.assertEqual(g[1]['rows'][-1]['performance_rank'],19)
        self.assertEqual(len(g[1]['sources']),154)
        row=self.d.fetch([dict(p,kind='ROLL3_CUM',metric='annualized_pct')])[0]['rows'][-1]
        self.assertEqual(row['annualized_pct'],'2.576386')
    def test_compound(self):
        s=dict(series='a',method='TWR',currency='CNY',certified=True,kind='SUBPERIOD',status='VALID')
        a=dict(s,start='2025-01-01',end='2025-03-31',value='2')
        b=dict(s,start='2025-04-01',end='2025-06-30',value='-1')
        self.assertEqual(compound([a,b]),D('0.98'))
        for invalid in [dict(b,kind='YTD'),dict(b,kind='ROLL3_CUM'),dict(b,series='second'),dict(b,start='2025-03-31'),dict(b,start='2025-04-02'),dict(b,certified=False),dict(b,status='DASH'),dict(b,value=None)]:
            with self.assertRaises(NotLinkable):compound([a,invalid])
        with self.assertRaises(NotLinkable):infer_single('0.31','1.15')
        self.assertEqual(infer_single('2','0.98',verified_same_nav=True),D('-1'))
        self.assertIsNotNone(guard('七个收益率连乘起来'))
    def test_zero_and_missing(self):
        g=self.d.fetch([perf(plan='COLLECTIVE',ids=['M22','M09'],start='2025Q1',end='2025Q1')])[0]
        self.assertEqual(g['rows'][0]['return_pct'],'0.00')
        self.assertEqual(g['rows'][1]['return_pct_status'],'NO_SAMPLE')
        self.assertEqual(g['valid'],1)
        self.assertFalse(g['delta'])
        self.assertEqual(self.d.fetch([perf(plan='OTHER',ids=['M03'],start='2025Q4',end='2025Q4')])[0]['rows'][0]['return_pct_status'],'NOT_DISCLOSED')
    def test_disabled(self):
        self.assertEqual(change({},None,'0','0'),{})
        self.assertIsNone(annualized(dict(return_kind='YTD')))
        with self.assertRaises(NotLinkable):compound([])
if __name__=='__main__':unittest.main()
