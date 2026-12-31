"""Compare native data, the shared SVG/PPT layout and saved display preferences."""
from decimal import Decimal
import unittest
from unittest.mock import patch
from .panel import ad,application,query
from planning import coordinator
from presentation import render,outline
from charts.draw import scene
from charts.columns import ORANGE, BLUE, point_label
from charts.binding import preferred_view
from materials import snapshot


class Columns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app,_=application(ad.configured(False),False,planner_strategy='v3')
        cls.client=app.test_client()
        cls.core=app.extensions['planning']
        cls.addClassCleanup(cls.core.close)

    def fetch(self,metric='assets_yi',quarter='2025Q3',**kw):
        options=query([metric],kw.pop('ids',[]),quarter,kw.pop('end',quarter),**kw)
        with patch.object(coordinator,'LOG'):
            r=self.client.post('/api/series',json=options).get_json()
        self.assertEqual(r['status'],'ok',r['answer'])
        return r,r['charts'][0]

    def test_single_page_and_switch(self):
        r,c=self.fetch()
        self.assertEqual(c['kind'],'bar')
        self.assertEqual(len(list(outline.panels(c))),1)
        self.assertEqual(sum(x[0]=='rect' and x[5]==BLUE for x in scene(c)['items']),22)
        self.assertEqual(c['focus_ids'],[])
        self.assertEqual(c['points'][11]['actor'],'M12')
        self.assertEqual(Decimal(c['points'][11]['value']),Decimal('1207.46422'))
        self.assertEqual(point_label(Decimal(c['points'][11]['value']),True,2),'1207')
        def plot(kind):
            with patch.object(coordinator,'execute',side_effect=AssertionError):
                z=self.client.post('/api/plots',json=dict(session_id=r['session_id'],result_id=r['result_id'],
                    id=c['id'],kind=kind,peer=False))
                self.assertEqual(z.status_code,200)
            return snapshot(self.core,r['session_id'],r['revision'])['items'][0]['charts'][0]
        changed=plot('horizontal')
        self.assertEqual(len(list(outline.panels(changed))),3)
        restored=plot('bar')
        self.assertEqual(restored['points'],c['points'])
        self.assertEqual(len(list(outline.panels(restored))),1)

    def test_two_highlights_keep_positions_after_reversal(self):
        _,c=self.fetch()
        c['focus_ids']=['M12','M06']
        for _ in range(2):
            pic=scene(c)
            bars=[x for x in pic['items'] if x[0]=='rect']
            self.assertEqual([b[-1].split(' · ')[0] for b in bars],[p['name'] for p in c['points']])
            self.assertEqual({x[-1].split(' · ')[0] for x in bars if x[5]==ORANGE},{'华泰资产','招商基金'})
            self.assertTrue(all(b[1]<v[1] for b,v in zip(bars,bars[1:])))
            self.assertTrue(all(abs(b[2]+b[4]-bars[0][2]-bars[0][4])<1e-6 for b in bars))
            c['points'].reverse()

    def test_zero_and_unreported(self):
        series=[dict(metric='return_pct',plan='COLLECTIVE',category='FI',kind='YTD')]
        _,c=self.fetch('return_pct','2025Q1',ids=['M22','M09'],series=series)
        self.assertEqual([x['value'] for x in c['points']],['0.00',None])
        items=scene(c)['items']
        self.assertEqual(len([x for x in items if x[0]=='circle']),1)
        self.assertFalse(any(x[0]=='rect' for x in items))
        self.assertTrue(any(x[0]=='text' and x[3]=='—' and '无样本' in x[-1] for x in items))
        self.assertTrue(render.picture(c)[0])

    def test_signed_and_dense_labels_fit_report(self):
        for field in ('assets_yi','assets_wan','portfolio_count','delta_wan','share_pct','scale_rank','return_pct'):
            with self.subTest(field=field):
                _,c=self.fetch(field,'2026Q3')
                chart=scene(c)
                self.assertEqual(len(c['points']),22)
                self.assertTrue(render.picture(c)[0].startswith(b'\x89PNG'))
                bars=[v for v in chart['items'] if v[0]=='rect']
                self.assertTrue(all(x[3]>0 and x[4]>0 for x in bars))
                if field=='delta_wan':
                    zero=next(x[2] for x in chart['items'] if x[0]=='line' and x[6]>1)
                    self.assertTrue(any(x[2]==zero for x in bars))
                    self.assertTrue(any(x[2]<zero for x in bars))

    def test_legacy_and_requests(self):
        self.assertEqual(preferred_view('画个排序柱状图'),'bar')
        self.assertEqual(preferred_view('改成横向条形图'),'horizontal')
        _,series=self.fetch('assets_yi','2025Q1',end='2025Q3',view='bar')
        self.assertNotIn('horizontal',series['kinds'])
        self.assertEqual(len(list(outline.panels(series))),8)
        _,single=self.fetch(ids=['M12'])
        self.assertEqual(single['kind'],'card')
        _,legacy=self.fetch()
        legacy['kinds'].remove('horizontal')
        self.assertEqual(len(list(outline.panels(legacy))),3)
        self.assertTrue(scene(legacy)['items'])


if __name__=='__main__':
    unittest.main()
