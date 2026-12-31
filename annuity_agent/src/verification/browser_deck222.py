"""Download actual UI exports and match each displayed column chart to a slide."""
import argparse
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import sys

SRC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SRC), str(SRC/'crawler'/'.deps')]
from verification.baseline import save
from verification.browser214 import run
from verification.browser_context221 import QUESTIONS, verify_market
from insight import service
from presentation import render


def submit(page, button, route):
    with page.expect_response(lambda r: r.url.endswith('/api/'+route), timeout=60000) as reply:
        page.click(button)
    assert reply.value.ok, reply.value.status
    result = reply.value.json()
    assert result['status'] == 'ok' and not result.get('partial'), result.get('answer')
    if result.get('analysis', {}).get('trigger') == 'auto':
        page.locator('#analysis strong').first.wait_for(state='attached', timeout=35000)
    return result


def exported(page, path, charts):
    with page.expect_download(timeout=90000) as download:
        page.click('#export')
    download.value.save_as(path)
    deck = render.Presentation(path)
    pictures, tables = [], []
    for n, slide in enumerate(deck.slides, 1):
        for shape in slide.shapes:
            if shape.has_table:
                tables.append(shape.table)
            if shape.shape_type == render.MSO_SHAPE_TYPE.PICTURE:
                pictures.append((n, sha256(shape.image.blob).hexdigest()))
    # Read through slide relationships so unused media cannot satisfy the test.
    matches = []
    for c in charts:
        digest = sha256(render.picture(c)[0]).hexdigest()
        pages = [n for n, actual in pictures if actual == digest]
        assert len(pages) == 1, (path.name, c['basis'], c.get('focus_ids'), pages)
        matches.append(dict(slide=pages[0], basis=c['basis'], focus=c.get('focus_ids'),
                            points=len(c['points']), sha256=digest))
    assert len({m['slide'] for m in matches}) == len(charts)
    return dict(file=path.name, slides=len(deck.slides), tables=len(tables), matches=matches), tables


def returns(page, out):
    page.click('#structured')
    for metric in ('assets_yi', 'portfolio_count'):
        page.uncheck(f'#metrics input[value="{metric}"]')
    page.check('#metrics input[value="return_pct"]')
    for key, value in dict(start='2025Q1', end='2025Q1', plan='SINGLE', kind='YTD').items():
        page.select_option('#'+key, value)
    result = submit(page, '#plot', 'series')
    records = result['return_overview']['items']
    assert len(records) == 44 and len(result['charts']) == 2
    page.locator('#tabs button.active', has_text='收益总览').wait_for()
    page.click('#library summary')
    page.click('#pick')
    label = page.locator('#choices218 label')
    confirm = page.locator('#choices218 button', has_text='确认材料与顺序')
    before = label.inner_text()
    assert '可编辑收益表' in before and '柱状图' not in before, before
    confirm.click()
    page.locator('#export:enabled').wait_for()
    page.locator('#tabs button', has_text='图表').click()
    for i, c in enumerate(result['charts']):
        assert c['kind'] == 'bar' and c['unit'] == '%' and c['periods'] == ['2025Q1']
        svg = page.locator('.canvas svg.columns').nth(i)
        svg.wait_for()
        marks = svg.locator('rect[data-actor], circle[data-actor]').evaluate_all(
            """nodes => nodes.map(n => [n.dataset.actor, n.getAttribute('aria-label'),
                n.getBBox().x + n.getBBox().width / 2])""")
        points = [p for p in c['points'] if p['value'] is not None]
        assert len(marks) == len(points) == 22
        for (actor, tip, _), point in zip(marks, points):
            assert point['actor'] == actor and str(point['value'])+'%' in tip
        assert all(b[2] > a[2] for a, b in zip(marks, marks[1:]))
    page.locator('#content').screenshot(path=out/'returns.png')
    label.filter(has_text='柱状图').wait_for()
    after = label.inner_text()
    assert '可编辑收益表' in after and page.is_disabled('#export'), after
    confirm.click()
    report, tables = exported(page, out/'returns.pptx', result['charts'])
    rows = [[cell.text for cell in row.cells] for table in tables for row in list(table.rows)[1:]]
    assert len(rows) == 22 and all(row[1] == '2025Q1' for row in rows)
    actual = {row[0]: row[2:] for row in rows}
    for item in records:
        if item['value'] is not None:
            value = actual[item['name']][0 if item['category'] == 'FI' else 1]
            assert value.endswith('%') and Decimal(value[:-1]) == Decimal(item['value'])
    report.update(manager_rows=len(rows), preview=[before, after])
    return report


def focus(page, out):
    assert '在线问数' in page.locator('#info').inner_text()
    charts = []
    for text, actor in zip(QUESTIONS[:3], (None, 'M12', 'M04')):
        page.fill('#q', text)
        result = submit(page, '#ask', 'ask')
        page.locator('#title').get_by_text(text, exact=True).wait_for()
        if actor:
            chart, = result['charts']
            assert chart['focus_ids'] == [actor] and chart['field'] == 'assets_yi'
            verify_market(page, chart, [actor])
            page.locator('.figure').screenshot(path=out/f'{actor}.png')
            charts.append(chart)
    report, _ = exported(page, out/'focus.pptx', charts)
    return report


def live(page, out):
    """An explicit request for columns should work without opening the material picker."""
    question = '2026Q3，各投管人的单一计划当年累计收益率怎么样？全行业都画成柱状图，重点标出易方达基金。'
    page.fill('#q', question)
    result = submit(page, '#ask', 'ask')
    charts = result['charts']
    assert result.get('return_overview') and len(charts) == 2
    assert {g['filters']['category'] for g in result['groups']} == {'FI', 'EQ'}
    for i, c in enumerate(charts):
        assert c['kind'] == 'bar' and c['focus_ids'] == ['M04'] and c['periods'] == ['2026Q3']
        svg = page.locator('.canvas svg.columns').nth(i)
        svg.wait_for()
        actors = svg.locator('rect[data-actor], circle[data-actor]').evaluate_all(
            'nodes => nodes.map(n => n.dataset.actor)')
        assert len(actors) == 22 and actors == [p['actor'] for p in c['points']]
        assert svg.locator('[data-actor="M04"][fill="#E66C22"]').count() == 1
    page.locator('#content').screenshot(path=out/'web.png')
    report, tables = exported(page, out/'live.pptx', charts)
    assert len(tables) == 2 and report['slides'] == 6
    report.update(question=question, overview=True, focus=result['focus_ids'],
                  status=page.locator('#deck').inner_text())
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    server = parser.add_mutually_exclusive_group()
    server.add_argument('--port', type=int)
    server.add_argument('--url')
    parser.add_argument('--out', type=Path, default=SRC.parent/'acceptance/deck222/browser')
    parser.add_argument('--case', choices=['returns', 'focus', 'live', 'all'])
    args = parser.parse_args()
    base = args.url or (f'http://127.0.0.1:{args.port}/' if args.port else None)
    cases = args.case or ('all' if base else 'returns')
    for action in (returns, focus, live):
        if cases in ('all', action.__name__):
            dest = args.out/action.__name__
            dest.mkdir(parents=True, exist_ok=True)
            service.LOG = dest/'analysis-audit.jsonl'

            def check(page, folder):
                report = action(page, folder)
                save(folder/'check.json', report)
                print(report, flush=True)
            run(dest, live=action is not returns, base=base, action=check)
