"""Offline integration checks for chart selection, switching and slide rendering."""
from collections import Counter
from io import BytesIO
import sqlite3
import unittest
from unittest.mock import patch

from .panel import ad, application, key, query
from materials import snapshot
from planning import coordinator
from presentation import outline, render
from PIL import Image


NEW = {'dot', 'rankbar', 'slope', 'range', 'facets'}


class ChartViews(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app, _ = application(ad.configured(False), False, planner_strategy='v3')
        cls.app.testing = True
        cls.core = cls.app.extensions['planning']
        cls.addClassCleanup(cls.core.close)
        cls.client = cls.app.test_client()

    def series(self, metric, ids, end, view='auto', **basis):
        request = query([metric], ids, '2025Q1', end, view=view)
        request['series'][0].update(basis)
        with patch.object(coordinator, 'LOG'), patch.object(ad, 'generate') as generate:
            response = self.client.post('/api/series', json=request)
            generate.assert_not_called()
        self.assertEqual(response.status_code, 200, response.get_json())
        result = response.get_json()
        self.assertEqual(result['status'], 'ok', result.get('answer'))
        self.assertEqual(len(result['charts']), 1)
        chart = result['charts'][0]
        self.assertEqual(chart['field'], metric)
        if view != 'auto':
            self.assertEqual(chart['kind'], view)
        rows = {row['record_id']: row for row in result['groups'][0]['rows']}
        self.assertEqual(len(chart['points']), len(rows))
        for point in chart['points']:
            row = rows[point['record']]
            self.assertEqual((point['q'], point['value']), (row['report_q'], row[metric]))
        return result, chart

    @staticmethod
    def payload(result, chart, kind):
        return dict(session_id=result['session_id'], result_id=result['result_id'],
                    id=chart['id'], kind=kind, peer=False)

    def plot(self, result, chart, kind):
        response = self.client.post('/api/plots', json=self.payload(result, chart, kind))
        self.assertEqual(response.status_code, 200, (kind, response.get_json()))
        scene = response.get_json()
        self.assertGreater(scene['width'], 0)
        self.assertGreater(scene['height'], 0)
        self.assertTrue(scene['items'])
        self.assertTrue({item[0] for item in scene['items']} <= {'text', 'rect', 'line', 'circle'})
        return scene

    def test_available_views_match_data_shape(self):
        for count, end, expected in (
            (1, '2025Q1', {'dot'}),
            (2, '2025Q1', {'dot', 'rankbar'}),
            (3, '2025Q1', {'dot', 'rankbar', 'range'}),
            (1, '2025Q3', {'dot', 'slope'}),
            (2, '2025Q3', {'dot', 'slope', 'facets'}),
            (6, '2025Q3', {'dot', 'slope', 'range', 'facets'}),
            (7, '2025Q3', {'range', 'facets'}),
        ):
            with self.subTest(managers=count, end=end):
                ids = [f'M{i:02d}' for i in range(1, count + 1)]
                _, chart = self.series('assets_yi', ids, end)
                self.assertEqual(len(chart['names']), count)
                self.assertEqual(NEW.intersection(chart['kinds']), expected)

    def test_panel_views_and_ppt_panels(self):
        # Exercise all new presets, both sides of the six-manager threshold,
        # and 22-manager plots with the same PNG code used for slide export.
        for metric, ids, end, kind in (
            ('accumulated_yi', [], '2025Q3', 'dot'),
            ('cr5_pct', [], '2025Q3', 'slope'),
            ('return_pct', ['M06', 'M04'], '2025Q3', 'facets'),
            ('return_pct', ['M06'], '2025Q3', 'slope'),
            ('delta_wan', [], '2025Q1', 'rankbar'),
            ('assets_yi', [], '2025Q1', 'dot'),
            ('assets_yi', [], '2025Q3', 'range'),
            ('portfolio_count', [], '2025Q3', 'facets'),
        ):
            with self.subTest(metric=metric, kind=kind):
                result, chart = self.series(metric, ids, end, kind)
                if not ids and metric not in ('accumulated_yi', 'cr5_pct'):
                    self.assertEqual(len(chart['names']), 22)
                self.plot(result, chart, kind)
                panels = list(outline.panels(chart))
                self.assertTrue(panels)
                self.assertCountEqual(
                    [p['record'] for page in panels for p in page['points']],
                    [p['record'] for p in chart['points']],
                )
                for panel in panels:
                    png, aspect = render.picture(panel)
                    with Image.open(BytesIO(png)) as image:
                        self.assertEqual(image.format, 'PNG')
                        self.assertAlmostEqual(image.width / image.height, aspect)
                        image.verify()

    def test_switch_reuses_rows_and_updates_only_new_snapshots(self):
        result, chart = self.series('share_pct', ['M04', 'M05', 'M06'], '2025Q3')
        sid, revision = result['session_id'], result['revision']
        before = snapshot(self.core, sid, revision)
        with patch.object(coordinator, 'execute') as execute, \
                patch.object(ad, 'generate') as generate, patch.object(sqlite3, 'connect') as connect:
            for kind in ('dot', 'facets', 'range', 'slope'):
                self.plot(result, chart, kind)
            execute.assert_not_called()
            generate.assert_not_called()
            connect.assert_not_called()
        after = snapshot(self.core, sid, revision)
        original = before['items'][0]['charts'][0]
        selected = after['items'][0]['charts'][0]
        self.assertEqual(original['kind'], chart['kind'])
        self.assertEqual(selected['kind'], 'slope')
        self.assertEqual(original['points'], selected['points'])
        self.assertEqual(before['items'][0]['groups'], after['items'][0]['groups'])

    def test_unavailable_views_and_unowned_results_are_rejected(self):
        result, chart = self.series('assets_yi', ['M06'], '2025Q1')
        payload = self.payload(result, chart, 'dot')
        outsider = self.app.test_client()
        self.assertEqual(outsider.post('/api/plots', json=payload).status_code, 403)
        for changes, status in (
            ({'kind': 'facets'}, 400), ({'kind': 'slope'}, 400),
            ({'kind': 'unregistered'}, 400), ({'points': []}, 400),
            ({'id': key()}, 410), ({'result_id': key()}, 410),
        ):
            with self.subTest(changes=changes):
                response = self.client.post('/api/plots', json={**payload, **changes})
                self.assertEqual(response.status_code, status)
        self.plot(result, chart, 'dot')

    def test_zero_and_missing_returns_remain_distinct(self):
        result, chart = self.series('return_pct', ['M22', 'M09'], '2025Q1', 'dot',
                                    plan='COLLECTIVE')
        self.assertEqual(Counter(p['value'] for p in chart['points']), Counter(['0.00', None]))
        self.assertEqual(next(p['missing'] for p in chart['points'] if p['value'] is None), '无样本')
        for kind in ('dot', 'rankbar'):
            self.plot(result, chart, kind)


if __name__ == '__main__':
    unittest.main()
