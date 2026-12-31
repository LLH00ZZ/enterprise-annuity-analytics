"""Independent checks on calculation eligibility, direction, source binding and stale inputs."""
from decimal import Decimal as D
import copy
import unittest
from .panel import ad, application, query
from planning.contracts import Invalid
import calculations216 as calc
import narrative214 as n


class Automatic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app,_=application(ad.configured(False),False,planner_strategy='v3')
        cls.core=cls.app.extensions['planning']

    @classmethod
    def tearDownClass(cls):
        cls.core.close()

    def retrieve(self,k='assets_yi',start='2025Q3',end='2025Q3',ids=('M06',),**extra):
        with self.app.test_client() as c:
            r=c.post('/api/series',json=query([k],ids,start,end,**extra)).get_json()
        self.assertEqual(r['status'],'ok',str(r.get('answer'))[:120])
        return r

    def proof(self,r,i=0):
        book=r['fact_set']
        item=book['choices'][i]
        ref=book['evidence'][item['id']]
        self.assertEqual(item['kind'],'calculated')
        self.assertTrue(all(book['extra_sources'][key] for key in ref['source_keys']))
        return item['text'],ref

    def test_one_quarter(self):
        r=self.retrieve()
        text,e=self.proof(r)
        self.assertTrue('环比增长 2.46%' in text and '同比增长 8.16%' in text)
        self.assertEqual([D(x['delta']) for x in e['results']],[D('20.813858'),D('65.398277')])
        self.assertEqual(len(e['source_keys']),3)
        self.assertEqual(len(r['groups'][0]['rows']),1)
        self.assertEqual(len(r['groups'][0]['sources']),1)
        text,market=self.proof(r,1)
        self.assertIn('低于市场 4.19 个百分点',text)
        self.assertEqual(len(market['source_keys']),44)

    def test_period_vs_quarter(self):
        for start,tag in [('2025Q2','环比'),('2025Q1','区间'),('2024Q3','同比')]:
            text,e=self.proof(self.retrieve(start=start))
            self.assertEqual(len(e['results']),1)
            self.assertEqual(e['results'][0]['period'],tag)
            self.assertIn(tag,text)
        x=self.retrieve(start='2024Q4',end='2025Q1')
        self.assertIn('环比',self.proof(x)[0])

    def test_share_count_rank(self):
        for k,word,qty in [('portfolio_count','增加 2 个',2),('share_pct','下降 0.087850 个百分点',44),
                           ('scale_rank','持平',44)]:
            text,e=self.proof(self.retrieve(k,start='2025Q2'))
            self.assertIn(word,text)
            self.assertEqual(len(e['source_keys']),qty)
            if k!='portfolio_count':
                self.assertNotIn('增长',text)

    def test_subjects_and_direction(self):
        book=self.retrieve(ids=('M04','M06'))['fact_set']
        out=n.render(book,[book['choices'][0]['id']],'model_verified')
        self.assertIn('易方达基金的管理规模高于招商基金',out['claims'][0]['text'])
        self.assertIn('4.33%',out['claims'][1]['text'])
        self.assertIn('2.46%',out['claims'][2]['text'])

    def test_guarded_national(self):
        row=self.retrieve('accumulated_yi',ids=())
        text,ref=self.proof(row)
        self.assertIn('2,434.64',text)
        self.assertEqual(len(ref['source_keys']),3)
        for start in ['2022Q3','2022Q4']:
            book=self.retrieve('operating_assets_yi',start,'2022Q4',())['fact_set']
            self.assertFalse(any(f['kind']=='calculated' for f in book['choices']))
            self.assertIn('口径',''.join(book['limitations']))

    def test_earliest(self):
        text,e=self.proof(self.retrieve(start='2021Q4',end='2021Q4'))
        self.assertIn('2021Q3',text)
        self.assertNotIn('同比',text)

    def test_growth_zero_and_negative(self):
        self.assertIsNone(calc.growth(D(0),D(1)))
        self.assertEqual(calc.growth(D(4),D(3)),D(-25))
        self.assertEqual(calc.growth(D(1),D(0)),D(-100))
        self.assertEqual(calc.number(D('-0.000012'),2),'-0.00001')
        spec=dict(op='change',current=dict(q='2025Q2',value='10'),bases=[dict(q='2025Q1',value='0')],
                  interval=False,name='示例',metric='portfolio_count')
        text,_,results=calc.evaluate(spec)
        self.assertIn('未计算增幅',text)
        self.assertIsNone(results[0]['rate'])

    def test_input_changes(self):
        r=self.retrieve()
        g=copy.deepcopy(r['groups'][0])
        g['rows'][0]['assets_yi']='999.0'
        facts,notes=calc.candidates(g,r['data_version'])
        self.assertEqual(facts,[])
        self.assertTrue(notes)
        book=r['fact_set']
        item=book['choices'][0]
        book['evidence'][item['id']]['calculation']['current']['value']='500'
        with self.assertRaises(Invalid):
            n.render(book,[item['id']],'model_verified')

    def test_opt_out_and_unsupported(self):
        r=self.retrieve(view='table')
        self.assertFalse(any(x['kind']=='calculated' for x in r['fact_set']['choices']))
        r=self.retrieve('return_pct')
        self.assertFalse(any(x['kind']=='calculated' for x in r['fact_set']['choices']))

    def test_protect_primary_fact(self):
        book=self.retrieve()['fact_set']
        for origin in ['model_verified','local']:
            out=n.render(book,[book['choices'][1]['id']],origin)
            self.assertIn('20.81',out['claims'][0]['text'])
            self.assertTrue(all(x['evidence'] for x in out['claims']))
