"""Frozen baseline evidence and the printable web export, using the local SQLite data."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from .panel import application,ad,query
from materials import snapshot
from planning import coordinator
from planning.contracts import Invalid
from planning.memory import digest
from presentation import outline,render


class Export216(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(dir=Path(__file__).resolve().parents[1])
        self.dest=Path(tmp.name)
        self.addCleanup(tmp.cleanup)
        log=patch.object(coordinator,'LOG',self.dest/'trace.jsonl')
        log.start()
        self.addCleanup(log.stop)
        self.app,_=application(ad.configured(False),False,planner_strategy='v3')
        self.core=self.app.extensions['planning']
        self.addCleanup(self.core.close)

    def book(self,ids=('M06',)):
        req=query(['assets_yi'],ids=ids,start='2025Q3',end='2025Q3')
        with self.app.test_client() as c:
            self.assertEqual(c.post('/api/series',json=req).get_json()['status'],'ok')
        return snapshot(self.core,req['session_id'],1)

    def test_periods_and_print_layout(self):
        plan=outline.make(self.book(),False,[])
        self.assertEqual(len(plan['pages']),1)
        pg=plan['pages'][0]
        self.assertEqual([v['q'] for v in pg['ref']['comparables']],['2024Q3','2025Q2','2025Q3'])
        for text in ('环比','同比','20.81','2.46%','8.16%'):
            self.assertIn(text,pg['claim'])
        file=self.dest/'print.pptx'
        self.assertEqual(render.verify(file,render.write(plan,file),self.dest),3)
        deck=render.Presentation(file)
        notes=deck.slides[1].notes_slide.notes_text_frame.text
        for token in ('N-2024Q3','N-2025Q2','N-2025Q3','846.498214','867.312072','基期值'):
            self.assertIn(token,notes)
        for slide in deck.slides:
            self.assertEqual(str(slide.background.fill.fore_color.rgb),'FFFFFF')
            for shape in slide.shapes:
                if shape.has_text_frame:
                    self.assertFalse(shape.text.startswith(('，','。','、')))
                    self.assertEqual(str(shape.text_frame.paragraphs[0].runs[0].font.color.rgb),'000000')

    def test_explicit_comparison_first(self):
        pg=outline.make(self.book(('M06','M04')),False,[])['pages'][0]
        self.assertIn('招商基金',pg['claim'])
        self.assertIn('易方达',pg['claim'])
        self.assertNotIn('comparables',pg['ref'])

    def test_recheck_arithmetic_before_export(self):
        book=self.book()
        facts=book['items'][0]['facts']
        for f in facts['choices']:
            if f['kind']=='calculated':
                facts['evidence'][f['id']]['formula']='已篡改'
        book['checksum']=digest(book['items'])
        with self.assertRaises(Invalid):
            outline.make(book,False,[])
