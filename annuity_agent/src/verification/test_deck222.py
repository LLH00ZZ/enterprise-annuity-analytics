"""Keep displayed charts when a return overview is consolidated into editable tables."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from .panel import ad, application, key, query
from materials import snapshot, decode, encode
from planning import coordinator
from presentation import outline, render


class DisplayedCharts(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=Path(__file__).resolve().parents[1])
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        log = patch.object(coordinator, 'LOG', self.root/'trace.jsonl')
        log.start()
        self.addCleanup(log.stop)
        app, _ = application(ad.configured(False), False, planner_strategy='v3',
                             conversation_path=self.root/'test.sqlite')
        app.testing = True
        self.core = app.extensions['planning']
        self.addCleanup(self.core.close)
        self.client = app.test_client()
        self.sid, self.rev = key(), 0

    def state(self, **opts):
        return dict(session_id=self.sid, expected_revision=self.rev, **opts)

    def returns(self, view='auto', plan='SINGLE', ids=(), kind='YTD'):
        req = query(['return_pct'], ids, '2025Q1', '2025Q1', view=view, **self.state())
        req['series'][0].update(category='', plan=plan, kind=kind)
        result = self.client.post('/api/series', json=req).get_json()
        self.assertEqual(result['status'], 'ok', result.get('answer'))
        self.rev = result['revision']
        self.assertTrue(result['return_overview'])
        return result['charts']

    def view(self, chart, kind='bar'):
        response = self.client.post('/api/plots', json=dict(
            session_id=self.sid, result_id=chart['result'], id=chart['id'], kind=kind, peer=True))
        self.assertEqual(response.status_code, 200)
        return response.get_json()['material_changed']

    def preview(self):
        return self.client.post('/api/decks/preview', json=self.state()).get_json()

    def plan(self):
        return outline.make(snapshot(self.core, self.sid, self.rev), False, [])

    def test_explicit_columns_and_tables(self):
        charts = self.returns('bar')
        self.assertFalse(self.view(charts[0]))
        plan = self.plan()
        pages = plan['pages']
        self.assertEqual(len(pages), 4)
        self.assertEqual([p['chart']['points'] for p in pages[:2]], [c['points'] for c in charts])
        self.assertEqual(sum(len(p['records']) for p in pages[2:]), 44)
        path = self.root/'report.pptx'
        checks = render.write(plan, path)
        self.assertEqual(render.verify(path, checks, self.root), 6)
        deck = render.Presentation(path)
        photos = [s.image.blob for slide in deck.slides for s in slide.shapes
                  if s.shape_type == render.MSO_SHAPE_TYPE.PICTURE]
        self.assertEqual(photos, [render.picture(c)[0] for c in charts])
        self.assertEqual(sum(s.has_table for slide in deck.slides for s in slide.shapes), 2)

    def test_open_one_group_and_change_view(self):
        c = self.returns()[0]
        old = self.preview()
        self.assertEqual((old['pages'], old['options'][0]['charts']), (2, []))
        self.assertTrue(self.view(c, 'horizontal'))
        self.assertEqual(self.preview()['pages'], 5)  # 3 horizontal panels + 2 tables
        self.assertTrue(self.view(c))
        now = self.preview()
        self.assertEqual(now['pages'], 3)
        option = now['options'][0]
        self.assertTrue(option['table'])
        self.assertEqual([item['basis'] for item in option['charts']], [c['basis']])
        self.assertIn('horizontal', option['charts'][0]['kinds'])
        self.assertFalse(self.view(c))
        self.assertEqual(self.preview()['content_id'], now['content_id'])
        self.assertNotEqual(old['content_id'], now['content_id'])
        stale = self.state(content_id=old['content_id'], client_request_id=key())
        self.assertEqual(self.client.post('/api/decks', json=stale).status_code, 409)

    def test_duplicate_question_keeps_one_material(self):
        original = self.returns()
        self.view(original[0])
        latest = self.returns()
        self.assertEqual(self.preview()['pages'], 3)
        self.assertTrue(self.view(original[1]))
        self.assertFalse(self.view(latest[1]))
        self.assertEqual(self.preview()['pages'], 4)
        self.assertEqual(len(self.preview()['options']), 1)

    def test_previous_version_saved_after_render(self):
        charts = self.returns()
        journal = self.core.store.sessions[self.sid].materials
        ident, blob = next(iter(journal.entries.items()))
        old = decode(blob)
        old['charts'][0]['peer_visible'] = False  # 2.21 saved this field only after /plots
        journal.entries[ident] = encode(old)
        saved = self.client.post('/api/sessions', json=self.state()).get_json()
        restored = self.client.post('/api/sessions/'+saved['id']+'/restore', json={}).get_json()
        self.sid = restored['session_id']
        self.assertEqual(self.preview()['pages'], 3)
        self.assertEqual(self.plan()['pages'][0]['chart']['points'], charts[0]['points'])
        self.assertTrue(self.view(charts[1]))
        self.assertEqual(self.preview()['pages'], 4)

    def test_missing_groups_stay_in_tables(self):
        cs = self.returns('bar', plan='', ids=['M06', 'M04'], kind='')
        visible = [c for c in cs if c['valid']]
        self.assertLess(len(visible), len(cs))
        pages = self.plan()['pages']
        self.assertEqual([p['chart']['id'] for p in pages if 'chart' in p], [c['id'] for c in visible])
        self.assertEqual(sum(len(p['records']) for p in pages if 'table' in p), 24)
