"""test_clean"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import workspace
from workspace import GRIDS,DATA,OCR,LOG,ROOT,stable,digest,get,readcsv,index
from normalize25 import Parser,sc
from scan25 import reviewed
from mapping25 import approved
from decimal import Decimal
from collections import Counter
import crawler,unittest,copy

class CleanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs=get(GRIDS/"tables.json")
        cls.pkg=get(DATA/"records.json")
        cls.rows=cls.pkg['rows']
        cls.names={v["code"]:v["full"] for v in crawler.tasks().values() if v['code']!='N'}

    def test_inventory(self):
        src=index()
        self.assertEqual(len(src),175)
        self.assertEqual(set(self.docs),set(src))
        self.assertEqual(Counter(x["format"] for x in self.docs.values()),{"PDF":126,"HTML":35,"DOCX":14})
        self.assertEqual(digest(stable(self.pkg).encode()),get(DATA/"manifest.json")['sha256'])

    def test_scope(self):
        self.assertEqual(set(x['topic'] for x in self.rows),set(sc.TOPICS))
        self.assertFalse(any(r['topic']=='performance' and r['report_q']=='2021Q3' for r in self.rows))
        for r in self.rows:
            self.assertEqual(set(r['cells'])-set(f[0] for f in sc.TOPICS[r['topic']][1]),set())
            if r['topic']=='performance' and r['kind']=='YTD':
                self.assertEqual(r['report'].startswith('N-'),r['report_q']<'2025Q1')
        self.assertEqual(sum(len(r['cells']) for r in self.rows),7343)

    def test_first_middle_last(self):
        # 人社部 2024 年度摘要，第 12–13 页机构行 1、12、22。
        rows={(r['manager'],r['topic']):r['cells'] for r in self.rows if r['report']=='N-2024Q4'
              and (r['topic']=='manager_scale' or
                   (r['topic']=='performance' and r['plan']=='SINGLE' and r['category']=='FI'))}
        for mid,count,amount,rate in [('M01','104','7616679.95','4.94'),
                ('M12','169','10516777.77','5.69'),('M22','11','265843.52','3.98')]:
            s=rows[mid,'manager_scale']
            self.assertEqual((s['portfolio_count']['number'],s['assets_wan']['number'],
                              rows[mid,'performance']['return_pct']['number']),(count,amount,rate))

    def test_scan(self):
        data=reviewed()
        self.assertEqual(sum(len(x["cells"]) for x in data.values()),737)
        old=readcsv(LOG/'2.1复核/华泰-表二目视核验.csv')
        self.assertEqual(len(old),7)
        for row in old:
            self.assertEqual([data[row['任务ID']]['cells'][f'1/2/{i}/6']['text'] for i in range(2,8)],list(row.values())[4:10])

    def test_reject(self):
        doc=copy.deepcopy(self.docs['M06-2025Q1'])
        doc["tables"][1]["rows"][0][-1]='近三年累计收益率（%）'
        with self.assertRaises(ValueError):Parser('M06-2025Q1',doc,self.names,approved()).parse()
        doc=copy.deepcopy(self.docs['N-2024Q4'])
        doc['tables'][1]['rows'].pop(3)
        with self.assertRaises(ValueError): Parser('N-2024Q4',doc,self.names,approved()).parse()

    def test_known_layouts(self):
        rows={(r["report"],r['topic'],r['plan'],r['category']):r['cells'] for r in self.rows if not r['report'].startswith('N-')}
        self.assertEqual(rows['M09-2025Q4','manager_check','','']['all_count']['number'],'30')
        self.assertEqual(rows['M18-2025Q1','performance','SINGLE','FI']['sample_count']['number'],'79')
        self.assertEqual(rows['M03-2025Q4','performance','OTHER','EQ']['return_pct']['clean'][2],'NOT_DISCLOSED')
        self.assertEqual(rows['M03-2025Q1','performance','SINGLE','EQ']['sample_count']['number'],'278')
        self.assertEqual(rows['M20-2025Q1','performance','SINGLE','FI']['return_pct']['number'],'0.53')
        self.assertEqual(rows['M15-2025Q4','performance','SINGLE','FI']['return_pct']['number'],'3.3500')

    def test_same_period(self):
        a={(r['report_q'],r['manager']):r['cells'] for r in self.rows if r['topic']=='manager_scale'}
        b={(r['report_q'],r['manager']):r['cells'] for r in self.rows if r['topic']=='manager_check'}
        self.assertEqual(len(a),462)
        self.assertEqual(len(b),154)
        for key in b:
            for x,y in [('portfolio_count','all_count'),('assets_wan','all_nav_wan')]:
                self.assertEqual(Decimal(a[key][x]["number"]),Decimal(b[key][y]["number"]))

if __name__=="__main__":unittest.main(verbosity=2)
