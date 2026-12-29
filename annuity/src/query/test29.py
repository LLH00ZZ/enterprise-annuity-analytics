"""不消耗 API 额度的独立模块与异常回归。"""
import sys,unittest,sqlite3,io
sys.dont_write_bytecode=True
from unittest.mock import patch
from catalog29 import *
from build29 import ready
from engine29 import compile_sql,execute,validate,Rejected,details
from intent29 import parse,Clarify
from service29 import Service,Gateway,write_answer
from app import create_app
import model29,engine29
from concurrent.futures import ThreadPoolExecutor

class QueryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta=ready()
        cls.names=read(KNOW/'aliases.json')
        cls.svc=Service(False)
    def plan(self,s):return parse(s,self.meta,self.names)
    def ask(self,s):return self.svc.ask(s,self.id(),True)
    def test_schema(self):
        with closing(ro(CACHE)) as db:
            self.assertEqual(set(x[0] for x in db.execute("select name from sqlite_schema where type='view'")),set(VIEWS))
            for name,item in read(KNOW/'schema.json').items():
                self.assertEqual(item['count'],db.execute('SELECT count(*) FROM '+name).fetchone()[0])
    def test_fixed_precision(self):
        self.assertEqual(fixed('-0.0001',10000),-1)
        with self.assertRaises(ValueError):fixed('0.009',100)
    def test_model_dictionary(self):
        self.assertEqual(len(read(KNOW/'sql_examples.json')),42)
        self.assertEqual(len(read(KNOW/'business_rules.yaml')['compare']),11)
    def test_names(self):
        for i,name in self.meta['rosters']['2025Q4'].items():
            self.assertEqual(self.plan(name+'25年四季度管理规模')['ids'],[i])
    def test_quarter(self):
        self.assertEqual(self.plan('近五年全国积累基金')['start'],'2021Q4')
        self.ask('2025Q1易方达规模')
        self.assertEqual(self.ask('上季度呢')['filters']['end'],'2024Q4')
    def test_off_topic(self):
        self.ask('2025Q1华夏管理规模')
        self.assertEqual(self.ask('今天是星期几')['status'],'unsupported')
    def test_group_reset(self):
        self.ask('2025Q1招商管理规模')
        x=self.ask('2025Q1所有管理规模超过1000亿元的机构')
        self.assertEqual((x['filters']['ids'],len(x['rows'])),([],12))
    def test_narrow(self):
        a=self.ask('2025Q1管理规模前三的机构')
        self.assertIn('ORDER BY assets_100 DESC',a['sql'])
        self.assertEqual([r['manager_id'] for r in a['rows']],['M17','M19','M13'])
    def test_rank(self):
        a=self.ask('招商2025Q1单一固收当年收益率')['rows'][0]
        self.assertEqual((a['rank'],a['valid_count'],a['return_pct']),(18,22,'0.31'))
    def test_order_reversal(self):
        self.assertEqual(self.ask('招商和华夏2025Q1单一固收当年收益率')['comparisons'][0]['difference_pp'],'-0.25')
        self.assertEqual(self.ask('华夏与招商比较')['comparisons'][0]['difference_pp'],'0.25')
    def test_exclusions(self):
        r=self.ask('2025Q1招商与华夏其他计划固收当年收益率')
        self.assertEqual(r['status'],'no_data')
        self.assertIsNone(r['comparisons'][0]['difference_pp'])
        self.assertEqual([x['return_pct_status'] for x in r['rows']],['NO_SAMPLE','DASH'])
        self.assertTrue(all(x['rank'] is None for x in r['rows']))
    def test_real_zero(self):
        r=self.ask('2025Q1新华养老集合固收当年收益率')['rows'][0]
        self.assertEqual(r['return_pct'],'0.00')
        self.assertIsInstance(r['rank'],int)
    def test_basis(self):
        r=self.ask('2022Q4全国投资资产净值环比增长率')
        self.assertIsNone(r['rows'][0]['operating_assets_yi_qoq_pct'])
        self.assertEqual(len(r['sources']),2)
    def test_12(self):
        r=self.ask('2025Q1招商收益率都看一下')
        self.assertEqual(len(r['rows']),12)
        self.assertEqual(len({x['record_id'] for x in r['rows']}),12)
    def test_slot_carry(self):
        first=self.ask('招商基金2025年第一季度单一计划固定收益类组合的收益率是多少？在行业中排名怎么样？和华夏基金相比呢？')
        self.assertEqual(first['status'],'need_clarification')
        self.assertEqual(len(self.ask('当年累计')['rows']),2)
        self.assertEqual(self.ask('那换成含权益类组合呢？')['comparisons'][0]['difference_pp'],'-0.32')
        self.assertEqual(len(self.ask('把这两家公司过去三年的表现画成折线图')['rows']),24)
    def test_safety(self):
        p=self.plan('2025Q1招商管理规模')
        s,b,*_=compile_sql(p)
        invalid=[s+'; SELECT 1','UPDATE report SET x=1','ATTACH DATABASE :q AS evil','PRAGMA query_only',
          'SELECT * FROM sqlite_schema',s.replace('v_manager_scale_rank','_scale'),s.replace('report_q = :q','report_q != :q'),
          s+' OR manager_id = :m0',s.replace('manager_id','name'),s+' UNION '+s,s.replace('rank','row_number()'),
          'WITH result AS ('+s+') DELETE FROM result',s.replace('record_id','(SELECT record_id FROM _perf)'),
          s.replace('manager_id = :m0','manager_id = "M06"'),s+' --',s+' '*2300]
        for item in invalid:
            with self.subTest(item=item[:50]),self.assertRaises(Rejected):validate(item,b,p)
    def test_cte(self):
        p=self.plan('2025Q1招商管理规模')
        s,b,*_=compile_sql(p)
        self.assertEqual(execute(s,b,p),execute('WITH result AS ('+s+') SELECT * FROM result',b,p))
    def test_binding(self):
        p=self.plan('2025Q1招商管理规模')
        s,b,*_=compile_sql(p)
        for params in [dict(b,q='2024Q4'),dict(b,m0="M01' OR 1=1"),{},dict(b,extra='field')]:
            with self.assertRaises(Rejected):validate(s,params,p)
    def test_query_only(self):
        for db_file in [DB,CACHE]:
            with closing(ro(db_file)) as db:
                self.assertEqual(db.execute('PRAGMA query_only').fetchone()[0],1)
                with self.assertRaises(sqlite3.OperationalError):db.execute('CREATE TABLE cannot_write(x)')
    def test_timeout(self):
        p=self.plan('2025Q1单一计划当年固收排名前五的机构')
        a,b,*_=compile_sql(p)
        with self.assertRaises(sqlite3.OperationalError):execute(a,b,p,budget=-.1)
    def test_row_limit(self):
        p=self.plan('2025Q1管理规模前三的投管人')
        a,b,*_=compile_sql(p)
        with patch.object(engine29,'MAX_ROWS',1),self.assertRaises(Clarify):execute(a,b,p)
    def test_wrong_result(self):
        p=self.plan('2025Q1招商管理规模')
        a,b,*_=compile_sql(p)
        x=execute(a,b,p)
        x[0]['assets_wan']='0'
        with self.assertRaises(Rejected):details(p,x)
    def test_clarify_no_sql(self):
        with patch('service29.execute',side_effect=AssertionError):
            self.assertEqual(self.ask('招商基金收益率怎么样')['status'],'need_clarification')
            self.assertEqual(self.ask('修改数据库')['status'],'denied')
    def test_session(self):
        s=Service(False);s.ask('2025Q1招商单一固收当年收益率','A')
        self.assertEqual(s.ask('那华夏呢','B')['status'],'need_clarification')
        s.sessions['A']['until']=0
        self.assertEqual(s.ask('查看来源','A')['status'],'need_clarification')
    def test_threads(self):
        s=Service(False)
        def run(mid):
            s.ask('2025Q1'+mid+'管理规模',mid)
            return s.ask('上季度呢',mid)['rows'][0]['manager_id']
        with ThreadPoolExecutor(max_workers=4) as pool:self.assertEqual(list(pool.map(run,['M06','M02','M04','M18'])),['M06','M02','M04','M18'])
    def test_429(self):
        with patch.object(model29,'post',return_value=(429,b'')),patch.object(model29,'build_request',return_value=None),patch.object(model29,'load_config',return_value={}):
            x=Service(True).ask('2025Q1招商管理规模',debug=True)
            self.assertEqual((x['audit']['path'],x['rows'][0]['manager_id']),('fallback','M06'))
    def test_bad_json(self):
        with patch.object(model29,'post',return_value=(200,b'{')),patch.object(model29,'build_request',return_value=None),patch.object(model29,'load_config',return_value={}):
            x=Service(True).ask('2025Q1招商管理规模',debug=True)
            self.assertEqual((x['audit']['path'],len(x['audit']['events'])),('fallback',3))
    def test_repair(self):
        p=self.plan('2025Q1招商管理规模')
        sql,b,*_=compile_sql(p)
        class Recovery(Gateway):
            def send(self,purpose,prompt):
                self.events.append({})
                return dict(status='ready',params=b,sql=sql if len(self.events)==2 else sql.replace('rank,','unknown,').replace('record_id','unknown'))
        r=Service(True,Recovery).ask('2025Q1招商管理规模',debug=True)
        self.assertEqual((r['audit']['path'],len(r['audit']['events'])),('model_sql',2))
    def test_bad_model_output(self):
        class Wrong(Gateway):
            def send(self,*a):
                self.events.append({})
                return dict(answer='招商基金9.99%，凭借择时获胜。')
        self.assertEqual(write_answer(Wrong(),['招商基金 0.31%']),('招商基金 0.31%。',False))
    def test_abuse_attempt(self):
        class Wrong(Gateway):
            def send(self,*a):
                self.events.append({})
                return dict(status='ready',sql='DROP TABLE manager',params={})
        r=Service(True,Wrong).ask('2025Q1招商管理规模',debug=True)
        self.assertEqual(r['audit']['path'],'fallback')
        self.assertNotIn('DROP',r['sql'])
        self.assertEqual(len(r['audit']['events']),1)
    def test_api(self):
        app=create_app(self.svc)
        with app.test_client() as client:
            for payload in [None,{},dict(question=22),dict(question=' ',session_id='test'),dict(question='123',sql='SELECT 1')]:
                self.assertEqual(client.post('/api/ask',json=payload).status_code,400)
            self.assertEqual(client.post('/api/ask',json={'question':'规模'},headers={'Origin':'https://untrusted.invalid'}).status_code,403)
            self.assertEqual(client.get('/.env').status_code,404)
            self.assertEqual(client.get('/api/source/0/no').status_code,404)
            r=client.post('/api/ask',json={'question':'招商基金2025Q1管理规模'}).json
            self.assertFalse({'sql','audit','params'}&set(r))
            self.assertNotIn('path',r['sources'][0])
            self.assertIn('session_id',r)
    def test_threshold_equal(self):
        a=self.ask('2025Q1管理规模超过63351673.07万元的机构')
        b=self.ask('2025Q1管理规模至少63351673.07万元的机构')
        self.assertEqual((a['status'],len(b['rows'])),('unavailable',1))
    def test_combined_clarify(self):
        for s in ['过去五年规模增长最快的五家机构，并分析其业绩','按区间增长率','单一计划','固定收益类']:
            self.assertEqual(self.ask(s)['status'],'need_clarification')
        r=self.ask('当年累计')
        self.assertEqual(len(r['rows']),5)
        self.assertEqual([D(x['period_gain_pct']) for x in r['rows']],sorted((D(x['period_gain_pct']) for x in r['rows']),reverse=True))
if __name__=='__main__':
    buf=io.StringIO()
    result=unittest.TextTestRunner(stream=buf,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(QueryTests))
    (OUT/'unit.log').write_text(buf.getvalue(),encoding='utf8')
    print(buf.getvalue())
    sys.exit(0 if result.wasSuccessful() else 1)
