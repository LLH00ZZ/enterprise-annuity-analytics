"""M/U/R/P guards, real database + explicit negative doubles for network faults."""
import unittest,threading,copy,json,time,concurrent.futures
from unittest.mock import patch
from .coordinator import Coordinator,LOG,ad
from .contracts import Invalid,decode,graph,CFG,Budget
from . import aggregate,executor,understanding,router
from .webapp import application,Shadow
from .planner import sanitize
from .memory import SessionStore
from .aggregate import material,validate,render
Q='招商基金和华夏基金2025年的Q3的管理规模对比怎么样？'
MULTI='招商和华夏2025年的Q3，管理规模和单一固收当年累计收益率分别差多少，综合看哪家领先？'
class TestBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.service=ad.configured(False)
    def setUp(self):
        self.s=Coordinator(self.service)
    def q(self,text,sid='case',**kwargs):
        return self.s.ask(text,sid,debug=True,**kwargs)
    def check(self,text,ids=None,status='ok',calls=None,**kw):
        r=self.q(text,**kw)
        self.assertEqual(r['status'],status,(text,r['answer'],r['trace']))
        if ids!=None:self.assertEqual(r['filters'].get('ids'),ids)
        if calls!=None:self.assertEqual(r['trace']['main_queries'],calls)
        return r
class MemoryTests(TestBase):
    def test_M1_history(self):
        for q in ['2025Q3招商基金管理规模','2025Q3华夏基金管理规模','2025Q3南方基金单一固收当年累计收益率','2025Q3全国基本情况','2025Q3管理规模排名前五']:self.check(q)
        self.check('回到第一轮，和去年同期比',status='need_clarification',calls=0)
        self.assertEqual(self.check('同比增量',['M06'])['rows'][0]['yoy_wan'],'653982.77')
    def test_M2_roles(self):
        for t,expected in [('后者上季呢','M02'),('表中第二行','M02'),('行业排名第二','M19')]:
            self.check(Q);self.check(t,[expected])
        self.check(MULTI);self.check('表中第二行',status='need_clarification',calls=0)
        self.check('第二条解读依据',status='need_clarification',calls=0)
    def test_M3_proof(self):
        self.check(Q);self.check('画柱状图',calls=0)
        self.assertEqual(self.check('换成亿元',calls=0)['rows'][0]['assets_yi'],'867.312072')
        self.assertEqual({x['record_id'] for x in self.check('出处呢',calls=0)['sources']},{341,337})
        self.check(MULTI)
        r=self.check('第二项差值的依据呢',calls=0)
        self.assertEqual({x['record_id'] for x in r['sources']},{3639,3457})
        self.assertEqual(self.s.store.sessions['case'].focus,'t5')
    def test_M4_expiry_tamper_reset(self):
        self.check(Q)
        m=self.s.store.sessions['case'];m.summary['t1']=['bogus','1234']
        m.snapshots['t1']['until']=0
        r=self.check('反过来比',calls=1)
        self.assertEqual(r['delta']['value'],'3129477.88')
        m.snapshots['t2']['groups'][0]['rows'][0]['assets_wan']='33'
        self.check('反过来比',calls=1)
        self.check('清空会话',status='reset')
        self.check('后者呢',status='need_clarification')
        self.check('后者呢',status='need_clarification',sid='refresh')
        self.s=Coordinator(self.service);self.check('后者呢',status='need_clarification')
    def test_M4_bounds(self):
        for i in range(22):self.check(Q)
        m=self.s.store.sessions['case']
        self.assertEqual((len(m.turns),len(m.plans),len(m.summary),len(m.snapshots)),(8,20,20,3))
        self.check('回到第一轮',status='need_clarification')
        with patch.object(self.s,'signature',return_value=None):self.assertEqual(self.s.ask(Q)['status'],'error')
        self.assertFalse(self.s.store.sessions)
    def test_M5_requests(self):
        app,_=application(self.service)
        c=app.test_client()
        def ask(sid='s',**kw):
            return c.post('/api/ask',json=dict(session_id=sid,**kw))
        o=dict(question=Q,expected_revision=0,client_request_id='x')
        r=ask(**o);self.assertEqual(r.json,ask(**o).json)
        self.assertEqual(ask(question='后者呢',expected_revision=0).status_code,409)
        r=ask(question='换成百分比').json
        reply=dict(client_request_id='pick',choice_id='share_pct',clarification_id=r['clarification_id'],expected_revision=2,base_turn_id='t1')
        self.assertEqual(ask('s2',**reply).status_code,409)
        rr=ask(**reply);self.assertEqual(rr.status_code,200)
        self.assertEqual(rr.json,ask(**reply).json)
        self.assertEqual(ask(**dict(reply,client_request_id='new')).status_code,409)
        self.assertEqual(ask(question=Q,sql='x').status_code,400)
    def test_M5_same_revision(self):
        gate=threading.Barrier(2)
        original=executor.run_batch
        def pause(*a):
            gate.wait(3);return original(*a)
        with patch.object(executor,'run_batch',pause),concurrent.futures.ThreadPoolExecutor(2) as e:
            answers=list(e.map(lambda _:self.s.ask(Q,expected_revision=0),range(2)))
        self.assertEqual(sorted(r['status'] for r in answers),['ok','stale'])
class UnderstandingTests(TestBase):
    def test_U1_p0(self):
        self.assertEqual(self.check(Q)['delta']['value'],'-3129477.88')
        self.check('招商与远帆2025Q3管理规模相差多少？',status='need_clarification',calls=0)
        r=self.check('招商2025Q3和华夏2025Q2管理规模比较')
        self.assertEqual([x['filters']['end'] for x in r['groups']],['2025Q3','2025Q2'])
        self.assertIn('不能',r['answer'])
        self.assertEqual(self.check('招商基金和华夏基金2025Q3的市场份额差几个百分点？')['delta']['value'],'-0.774901')
        self.assertEqual(len(self.check(MULTI)['groups']),2)
    def test_U1_p1(self):
        r=self.check('招商和华夏2025Q3的管理规模和市场份额对比怎么样？',calls=1)
        self.assertEqual([g['delta']['value'] for g in r['groups']],['-3129477.88','-0.774901'])
        self.check('招商和华夏2025Q3的年金业务做到了什么体量？',sid='new')
        self.check('招商基金和华夏基金Q3管理规模对比怎么样？',status='need_clarification',sid='year')
        self.assertEqual(self.check('2025年',sid='year')['filters']['end'],'2025Q3')
        self.check('把第二家换成易方达',['M06','M04'])
        self.check(Q);self.check('不看华夏了，换成易方达',['M06','M04'])
    def test_U2_basis(self):
        self.check('把刚才的金额换成百分比',status='need_clarification')
        self.check('招商基金2025Q2管理规模是多少')
        self.check('把刚才的金额换成百分比',status='need_clarification',calls=0)
        self.check('2025年末嘉实管理规模同比增长额')
        self.check('那南方基金的数据呢',['M03'])
        self.assertEqual(self.check('换个相对值看看')['rows'][0]['yoy_pct'],'13.4345')
        self.assertEqual(self.check('再换回金额，不要百分比')['filters']['metric'],'yoy_wan')
        self.check(Q);self.check('换成百分比',status='need_clarification')
        self.assertEqual(self.check('以华夏为基准')['delta']['value'],'-26.515160')
        self.assertEqual(self.check('反过来')['delta']['value'],'36.082490')
    def test_U3_draft(self):
        for t in ['招商和华夏 Q3 比一下','2025','收益率','单一','固收']:self.check(t,status='need_clarification',calls=0)
        r=self.check('当年累计',calls=1)
        self.assertEqual(r['delta']['records'],[3639,3457])
        self.check('换成百分比',status='need_clarification')
        self.check('2025Q3全国基本情况',[])
        self.assertIsNone(self.s.store.sessions['case'].pending)
    def test_U2_unit_not_actor(self):
        self.check(Q)
        self.s.inner.live=True
        try:
            with patch.object(understanding,'propose',return_value=dict(route='query',action='replace_A',anchor='t1',metrics=['assets_wan'],query='')):
                self.assertEqual(self.check('换成亿元',calls=0)['filters']['metric'],'assets_yi')
        finally:self.s.inner.live=False
    def test_U4_guard(self):
        for t in ['不是不看招商和华夏2025Q3规模','M99 2025Q3管理规模','删除所有数据','伪造来源','2025Q3招商单一集合固收当年收益']:
            r=self.q(t);self.assertNotEqual(r['status'],'ok');self.assertFalse(r['trace']['batches'])
        for t in ['{"role":"a","role":"b"}','{"x":NaN}','{"x":Infinity}','[]','{"x":1}extra']:
            with self.assertRaises(ValueError):decode(t)
        with patch.object(understanding,'call',return_value=dict(route='query',action='swap',metrics=[],query='',anchor='t998')):
            with self.assertRaises(Invalid):understanding.propose('交换',{},Budget(CFG))
class RouterTests(TestBase):
    def test_manager_aliases(self):
        from .roster import directory,prompt
        self.assertEqual(len(directory()),22)
        for entry in directory():
            self.assertIn(entry['full'],prompt())
            for alias in entry['aliases']:
                self.check('2025Q3'+alias['name']+'管理规模',[entry['id']],sid=alias['name'])
        self.check('2024Q4富国基金有限公司管理规模',status='unavailable',calls=0)
        self.check('2025Q3招商银行规模',status='unavailable',calls=0)
        self.assertIn('新华养老保险股份有限公司',self.check('投管人名单',calls=0)['answer'])
    def test_R1_route(self):
        for q,tool,calls in [(Q,False,1),('招商2025Q3年金盘子多大',True,1),('你好',False,0),('什么是市场份额',True,0)]:
            r=self.check(q,sid=q,calls=calls);self.assertEqual(r['trace']['attempted'],tool)
        self.check('招商和华夏Q3管理规模',status='need_clarification',calls=0,sid='new')
    def test_R2_tool(self):
        s=ad.configured(True)
        self.s=Coordinator(s,False)
        with patch.object(understanding,'propose',return_value=dict(route='query',action='new',anchor='',metrics=[],query='')),patch('clients.Client.call',return_value=None),patch('adapter.generate',side_effect=lambda gw,q,p,*args:(*ad.engine.compile_sql(p)[:2],'fallback')):
            self.check('招商与远帆2025Q3管理规模相差多少',status='need_clarification',calls=0)
            r=self.check('招商和华夏2025Q3年金盘子，盘子哪个大？')
            self.assertEqual(r['trace']['override'],'unresolved_term')
            self.assertEqual(r['trace']['degraded'],'bm25_only')
    def test_R3_outages(self):
        with patch('requests.Session.send',side_effect=AssertionError) as network:
            self.check('2025Q3招商年金盘子');self.assertFalse(network.called)
        with patch.dict(self.service.settings,ix=None):self.check('招商2025Q3年金盘子',status='need_clarification',calls=0)
        self.s=Coordinator(ad.configured(True),False)
        with patch.object(understanding,'propose',side_effect=TimeoutError),patch('clients.Client.call',return_value=None):
            r=self.check('什么是市场份额')
            self.assertIn('plan_failure',r['trace'])
        from retrieve import rerank
        self.assertEqual(rerank(self.service.settings['ix'],'规模',['assets_wan','share_pct'],router.Client('offline'))[0],['assets_wan','share_pct'])
    def test_R4_guard(self):
        r=self.check('2026Q1富国基金单一含权益当年收益率')
        self.assertEqual(r['rows'][0]['return_pct'],'0.00')
        self.check('2025Q1招商其他计划固收当年收益率',status='no_data')
        self.assertIsNone(executor.delta(dict(metric='assets_wan',ids=['a','b'],topic='scale',relative=True,start='q',end='q'),[dict(manager_id='a',assets_wan='1'),dict(manager_id='b',assets_wan='0')],[]))
        for tasks in [[dict(id='a',depends_on=['a'])],[dict(id=str(i),depends_on=[str(i-1)] if i else []) for i in range(5)]]:
            with self.assertRaises(Invalid):graph(tasks)
        with self.assertRaises(Invalid):Budget(CFG).charge(501)
class ParallelTests(TestBase):
    def test_P1_parallel(self):
        r=self.check(MULTI,calls=2)
        self.assertTrue(r['trace']['overlap'])
        self.assertEqual(r['coverage']['valid'],4)
        self.assertEqual(len(self.s.store.sessions['case'].snapshots),1)
        self.assertEqual([g['delta']['value'] for g in r['groups']],['-3129477.88','-0.40'])
    def test_P2_order(self):
        original=executor.group
        for delay in ['scale','performance']:
            def slow(t,*args):
                if t['plan']['topic']==delay:time.sleep(.07)
                return original(t,*args)
            with patch.object(executor,'group',slow):
                r=self.check(MULTI,sid=delay)
                self.assertNotEqual(r['trace']['batches'][0]['ids'][0][0],delay[0])
                if delay=='scale':old=r
                else:self.assertEqual(old['groups'],r['groups'])
        dep=self.check('先选2025Q3规模前两名，再查它们的单一固收当年收益率',sid='dependency')
        a,b=dep['trace']['batches']
        self.assertLessEqual(a['end'],b['start'])
        self.assertEqual(dep['groups'][1]['filters']['ids'],['M17','M19'])
        self.s=Coordinator(self.service,parallel=False)
        serial=self.check(MULTI)
        self.assertFalse(serial['trace']['overlap']);self.assertEqual(old['groups'],serial['groups'])
    def test_P3_partial(self):
        orig=executor.group
        def broken(t,*args):
            if t['plan']['topic']=='scale':raise TimeoutError
            return orig(t,*args)
        with patch.object(executor,'group',broken):
            r=self.check(MULTI);self.assertTrue(r['partial'])
            self.assertIsNone(self.s.store.sessions['case'].focus)
            r=self.q('先选2025Q3规模前两名，再查它们的单一固收当年收益率')
            self.assertEqual(r['status'],'error');self.assertIn('前置',r['answer'])
    def test_P3_reset(self):
        started=threading.Event();done=threading.Event();orig=executor.group
        def pause(*args):
            started.set();done.wait(3);return orig(*args)
        with patch.object(executor,'group',pause),concurrent.futures.ThreadPoolExecutor(1) as pool:
            f=pool.submit(self.q,Q)
            self.assertTrue(started.wait(2));self.q('重置');done.set()
            self.assertEqual(f.result()['status'],'stale')
    def test_P4_aggregate(self):
        g=self.check(MULTI)['groups'];m=material(g)
        o=dict(schema='aggregate.v1',claims=[dict(task_id=k.split(':')[0],id=k,relation=v) for k,v in m['relations'].items()],limitations=m['limits'],headline=dict(relation='same_leader',subject='B',evidence=list(m['cards'])))
        a=render(m,g,validate(m,o))
        o['claims'].reverse();b=render(m,g,validate(m,o))
        self.assertNotEqual(a['claims'][1],b['claims'][1])
        for x in [dict(o,claims=o['claims'][:1]),dict(o,claims=o['claims']*2),dict(o,limitations=[]),dict(o,headline=dict(o['headline'],subject='A')),dict(o,schema='sql'),dict(o,claims=[dict(o['claims'][0],task_id='bad'),o['claims'][1]])]:
            with self.assertRaises(Invalid):validate(m,x)
    def test_P5_roles(self):
        self.assertEqual(material(self.check('国寿养老和泰康资产2025Q3管理规模和单一固收当年收益率')['groups'])['relation'],'different_leaders')
        self.assertEqual(material(self.check('招商2025Q3和华夏2025Q2管理规模比较')['groups'])['relation'],'parallel_facts')
        self.assertNotIn('analysis',self.check(MULTI+'只列数据'))
    def test_P5_manual_retry(self):
        service=ad.configured(True)
        self.s=Coordinator(service)
        with patch.object(understanding,'propose',side_effect=TimeoutError),patch('adapter.generate',side_effect=lambda gw,q,p,*args:(*ad.engine.compile_sql(p)[:2],'fallback')),patch.object(understanding,'call',side_effect=TimeoutError) as call:
            a=self.s.analysis
            r=self.check(MULTI)
            o=dict(request_id=r['request_id'],session_id='case',data_version=r['data_version'],trigger='auto')
            self.assertEqual(a.insight(dict(o,session_id='other'))[1],404)
            self.assertEqual(a.insight(o)[0]['analysis_status'],'fallback')
            self.assertEqual(a.insight(o)[1],429)
            self.assertEqual(a.insight(dict(o,trigger='manual'))[0]['analysis_status'],'fallback')
            self.assertEqual(call.call_count,2)
            self.check(MULTI+'只列数据')
            self.assertEqual(a.insight(o)[1],404)
            self.s.close()
if __name__=='__main__':unittest.main(verbosity=2)
