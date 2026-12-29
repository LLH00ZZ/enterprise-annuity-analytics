"""Real SQLite data with deterministic mocks at the last model boundary."""
from test32_live import HERE,OUT,ad,CFG,QUERIES,sys,time,json,threading
from insight32 import service,gateway,facts
import unittest,copy,sqlite3
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from contextlib import closing

def verified(book,cfg,stats):
    return {'claims':[{'id':i,'relation':x['correct']} for i,x in list(book.checks.items())[:3]],'limit':book.p['topic']}

class Suite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=ad.configured(False)

    def setUp(self):
        self.base.sessions.clear()
        self.s=service.Analysis(self.base,{**CFG,'workers':2},verified)
        self.s.enabled=True # Test only. The underlying query service stays offline.
        self.addCleanup(self.s.close)
        app=ad.evaluation.create_app(self.s)
        service.register(app,self.s)
        self.client=app.test_client()

    def ask(self,t=QUERIES[20]):
        r=self.client.post('/api/ask',json=dict(question=t,session_id='alice')).get_json()
        self.obj=dict(request_id=r['request_id'],session_id='alice',data_version=r['data_version'],trigger='auto')
        return r

    def answer(self,**kw):
        return self.client.post('/api/insight',json={**self.obj,**kw})

    def test_overview(self):
        self.ask(QUERIES[0])
        data=self.answer().json
        self.assertEqual(data['analysis_status'],'ready')
        text=str(data['claims'])
        for token in ('429.33','10.51','2.59','0.61'): self.assertIn(token,text)

    def test_continuity(self):
        r=self.ask(QUERIES[8])
        self.assertEqual(len(self.answer().json['extra_sources']),20)
        r['rows'].pop(3)
        with self.assertRaises(facts.Insufficient):facts.Book(r).build()

    def test_basis(self):
        r=self.ask('最近五年全国投资资产净值走势')
        self.assertEqual(r['status'],'ok')
        with self.assertRaisesRegex(facts.Insufficient,'口径'):facts.Book(r).build()

    def test_scale(self):
        self.ask(QUERIES[10])
        ans=self.answer().json
        self.assertEqual(len(ans['extra_sources']),44)
        for s in ('第15','458,323.25','-0.083714','排名不变'):self.assertIn(s,str(ans['claims']))
        self.assertIn('447,500,968.11',str(ans['evidence']))

    def test_top_denominator(self):
        self.ask(QUERIES[11])
        ans=self.answer().json
        self.assertIn('56.3945%',str(ans['claims']))
        self.assertIn('全部22家',str(ans['evidence']))

    def test_flip(self):
        for names,diff in [('招商基金和华夏基金','-0.40'),('华夏基金和招商基金','为0.40')]:
            self.ask('2025Q3'+names+'单一固收当年收益率对比')
            d=self.answer().json
            self.assertIn(diff,d['evidence']['E1']['formula'])
            self.assertIn('华夏基金收益率更高',d['claims'][0]['text'])
            self.assertEqual(len(d['extra_sources']),22)
            for src in d['extra_sources']['3639/return_pct']:
                res=self.client.get(src['url'])
                self.assertEqual(res.status_code,200)
                res.close()

    def test_missing(self):
        self.ask('2025Q1新华养老和银华基金集合固收当年收益率对比')
        d=self.answer().json
        self.assertEqual(d['analysis_status'],'skipped')
        self.assertIn('0.00%',d['message'])
        self.assertIn('无样本',d['message'])

    def test_wrong_scope(self):
        for t in ['招商基金和华夏基金2025年的Q3管理规模对比','招商和华夏2025Q3的管理规模和单一固收当年收益率对比怎么样？']:
            r=self.ask(t)
            self.assertFalse(r['analysis']['eligible'])
            self.assertEqual(self.answer().status_code,404)

    def test_mixed(self):
        r=self.ask()
        for k,v in [('return_kind','ROLL3_CUM'),('report_q','2025Q1'),('return_pct','9.99'),('basis_id','mixed')]:
            changed=copy.deepcopy(r)
            changed['rows'][0][k]=v
            with self.assertRaises(facts.Insufficient):facts.Book(changed).build()

    def test_model_integrity(self):
        b=facts.Book(self.ask()).build()
        self.assertNotIn('3639',gateway.prompt(b))
        self.assertNotIn('correct',gateway.prompt(b))
        for k,v in [('id','E10'),('relation','招商基金收益率更高'),('relation','净赎回'),('extra','%'),('relation','<script>')]:
            answer=verified(b,None,None)
            answer['claims'][0][k]=v
            with self.assertRaises(ValueError):gateway.validate(b,answer)
        with self.assertRaises(ValueError):gateway.decode('{"claims":[],"claims":[]}')

    def test_fallback(self):
        for failure in [ConnectionError,TimeoutError,ValueError]:
            def fail(*a):raise failure()
            self.s.call=fail
            r=self.ask()
            self.assertEqual(self.answer().json['analysis_status'],'fallback')
            self.assertEqual(r['status'],'ok')
            self.s.call=verified
            self.assertEqual(self.answer(trigger='manual').json['analysis_status'],'ready')
            self.assertTrue(self.answer().json['cached'])

    def test_timeout(self):
        self.s.cfg['deadline']=0.08
        def slow(*args):
            time.sleep(.25)
            return verified(*args)
        self.s.call=slow
        self.ask()
        self.assertEqual(self.answer().json['reason_code'],'timeout')
        time.sleep(.28)
        self.assertNotIn('cached',self.s.entries[self.obj['request_id']])

    def test_scope(self):
        self.ask()
        self.assertEqual(self.answer(rows=[]).status_code,400)
        self.assertEqual(self.answer(session_id='bob').status_code,404)
        self.assertEqual(self.answer(data_version='other').status_code,409)
        self.assertEqual(self.client.post('/api/insight',json=self.obj,headers={'Origin':'https://other.invalid'}).status_code,403)
        self.s.entries[self.obj['request_id']]['expires']=0
        self.assertEqual(self.answer().status_code,409)

    def test_dedup(self):
        calls=[]
        def wait(*args):
            calls.append(1)
            time.sleep(.1)
            return verified(*args)
        self.s.call=wait
        self.ask()
        with ThreadPoolExecutor(3) as pool:
            results=list(pool.map(self.s.insight,[self.obj]*3))
        self.assertEqual(len(calls),1)
        self.assertTrue(all(x[0]['analysis_status']=='ready' for x in results))

    def test_stale(self):
        started=threading.Event()
        release=threading.Event()
        def delay(*args):
            started.set()
            release.wait(1)
            return verified(*args)
        self.s.call=delay
        self.ask()
        with ThreadPoolExecutor(1) as pool:
            z=pool.submit(self.s.insight,self.obj)
            self.assertTrue(started.wait(1))
            self.ask('重新开始')
            release.set()
            self.assertEqual(z.result()[1],409)

    def test_disabled(self):
        offline=service.Analysis(self.base)
        self.assertNotIn('analysis',offline.ask(QUERIES[20],'offline'))
        offline.close()

    def test_multi_quarter(self):
        self.ask('最近五年全行业集中度是否持续提升')
        d=self.answer().json
        self.assertIn('下降7季',str(d['claims']))
        self.assertEqual(len(d['extra_sources']),440)
        self.ask('招商和华夏最近三年逐季单一固收类当年收益率画成折线图')
        d=self.answer().json
        self.assertIn('招商基金领先3期，华夏基金领先9期',str(d['claims']))
        self.assertEqual(len(d['extra_sources']),24)

    def test_explicit_period(self):
        self.ask('易方达2025Q3比2024Q3管理规模增加金额')
        self.assertEqual(self.answer().json['analysis_status'],'ready')
        self.ask('泰康资产2021Q4管理规模环比增长率')
        self.assertIn('2021Q3',str(self.answer().json['evidence']))

    def test_official_sql(self):
        with closing(sqlite3.connect(ad.cat.DB.as_uri()+'?mode=ro',uri=True)) as db:
            def amounts(q):
                return {i:D(v) for i,v in db.execute('SELECT manager_id,assets_wan FROM manager_scale WHERE report_q=?',(q,))}
            a,b=amounts('2026Q3'),amounts('2026Q2')
            self.assertEqual(a['M06']-b['M06'],D('-458323.25'))
            self.assertEqual(round((a['M06']/sum(a.values())-b['M06']/sum(b.values()))*100,6),D('-0.083714'))
            self.assertEqual(max(a,key=a.get),db.execute("SELECT manager_id FROM manager WHERE short_name='泰康资产'").fetchone()[0])
            self.assertEqual(max(a,key=lambda m:a[m]-b[m]),db.execute("SELECT manager_id FROM manager WHERE short_name='国泰基金'").fetchone()[0])
            vals=dict(db.execute("SELECT record_id,return_pct FROM performance WHERE record_id IN (3639,3457)"))
            self.assertEqual(D(vals[3639])-D(vals[3457]),D('-0.40'))
            vals=dict(db.execute("SELECT report_q,accumulated_yi FROM national_snapshot"))
            self.assertEqual(D(vals['2026Q3'])-D(vals['2026Q2']),D('-429.33'))

if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Suite))
    (OUT/'unit.json').write_text(json.dumps(dict(tests=result.testsRun,errors=len(result.errors),failures=len(result.failures))),encoding='utf8')
    sys.exit(not result.wasSuccessful())
