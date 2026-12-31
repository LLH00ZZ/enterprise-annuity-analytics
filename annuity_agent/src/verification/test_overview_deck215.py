"""Regression checks for combined return tables, using the published SQLite reports."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest,copy
from itertools import product
from .panel import query,application,ad,key
from materials import Journal
from presentation import render,outline
from planning import coordinator
from planning.memory import digest
from planning.contracts import Invalid

class OverviewDeck(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(dir=Path(__file__).resolve().parents[1])
        self.root=Path(tmp.name)
        self.addCleanup(tmp.cleanup)
        log=patch.object(coordinator,'LOG',self.root/'trace.jsonl')
        log.start();self.addCleanup(log.stop)
        self.app,_=application(ad.configured(False),False,planner_strategy='v3')
        self.addCleanup(self.app.extensions['planning'].close)
        self.client=self.app.test_client()

    def results(self,ids=('M06',),extra=False,start='2025Q1',end='2025Q1'):
        # Exercise the actual panel query and evidence paths. Use one request per horizon
        # here so the combined-page renderer can be tested independently from NLP.
        groups=[];charts=[];items=[]
        for k in ('YTD','ROLL3_CUM'):
            q=query(metrics=['return_pct'],ids=ids,start=start,end=end)
            q['series']=[dict(metric='return_pct',kind=k,plan=p,category=c)
                         for p,c in product(('SINGLE','COLLECTIVE','OTHER'),('FI','EQ'))]
            r=self.client.post('/api/series',json=q).get_json()
            for g in r['groups']:
                c=next(x for x in r['charts'] if x['group']==g['id'])
                g['id']=c['group']='p'+str(len(groups)+1)
                c['id']=g['id']+'-return_pct'
                groups.append(g);charts.append(c)
                for row in g['rows']:
                    items.append(dict(group=g['id'],record_id=row['record_id'],manager_id=row['manager_id'],name=row['name'],
                               report_q=row['report_q'],plan=row['plan_type'],category=row['portfolio_type'],kind=row['return_kind'],
                               value=row['return_pct'],status=row['return_pct_status'],rank=row['rank'],
                               valid_count=row['valid_count'],sample_count=row.get('sample_count')))
        if extra:
            scale=self.client.post('/api/series',json=query(metrics=['assets_yi'],ids=ids,start=start,end=end)).get_json()
            groups.extend(scale['groups']);charts.extend(scale['charts'])
        return dict(status='ok',partial=False,turn_id='t1',request_id=key(),data_version=r['data_version'],
                    groups=groups,charts=charts,answer='收益率对照',return_overview={'items':items})

    def freeze(self,r):
        j=Journal(r['data_version'])
        j.capture(r,'收益率怎么样',{'route':'multi_task'},True)
        return j.freeze(1)

    def run_render(self,book):
        plan=outline.make(book,False,[])
        path=self.root/'export.pptx'
        checks=render.write(plan,path)
        self.assertEqual(render.verify(path,checks,self.root),len(plan['pages'])+2)
        return render.Presentation(path)

    def test_detail(self):
        book=self.freeze(self.results())
        ppt=self.run_render(book)
        self.assertEqual(len(ppt.slides),3)
        sl=ppt.slides[1]
        t=next(s.table for s in sl.shapes if s.has_table)
        self.assertEqual(len(t.rows),7)
        for row,want in zip(list(t.rows)[1:],['0.31%','0.29%','0.19%','0.16%','无样本','无样本']):
            self.assertEqual(row.cells[2].text,want)
        self.assertEqual(t.cell(1,3).text,'18 / 22')
        self.assertEqual(t.cell(1,4).text,'10.13%')
        self.assertEqual(t.cell(6,4).text,'原表横线')
        for token in ('M06-2025Q1','N-2025Q1','record_id','2022-04-01','2025-01-01'):
            self.assertIn(token,sl.notes_slide.notes_text_frame.text)

    def test_keep_other_measures(self):
        book=self.freeze(self.results(extra=True))
        deck=self.run_render(book)
        self.assertEqual(len(deck.slides),4)
        self.assertTrue(any(sh.has_table for sh in deck.slides[1].shapes))
        self.assertTrue(any(sh.shape_type==render.MSO_SHAPE_TYPE.PICTURE for sh in deck.slides[2].shapes))

    def test_industry(self):
        book=self.freeze(self.results(ids=[]))
        deck=self.run_render(book)
        self.assertEqual(len(deck.slides),6)
        tables=[s.table for sl in deck.slides for s in sl.shapes if s.has_table]
        self.assertEqual(sum(len(t.rows)-1 for t in tables),44)
        self.assertTrue(any(c.text=='0.00%' for t in tables for row in t.rows for c in row.cells))

    def test_reject_broken_snapshot(self):
        good=self.results()
        for change in ('value','status','partial','failure','row','chart','src'):
            with self.subTest(change=change):
                r=copy.deepcopy(good)
                first=r['return_overview']['items'][0]
                if change=='value':first['value']='999'
                if change=='status':first['status']='NO_SAMPLE'
                if change=='partial':r['partial']=True
                if change=='failure':r['groups'][0]['status']='error'
                if change=='row':r['return_overview']['items'].pop()
                if change=='chart':r['charts'][0]['points'][0]['value']='111'
                if change=='src':r['groups'][0]['sources']=[]
                with self.assertRaises(Invalid):self.freeze(r)
        book=self.freeze(good)
        book['items'][0]['groups'][0]['rows'][0]['return_pct']='999'
        book['checksum']=digest(book['items'])
        with self.assertRaises(Invalid):outline.make(book,False,[])

if __name__=='__main__':unittest.main()
