"""Offline browser acceptance for focus views. Run python src/verification/browser_focus219.py.

Use real /api/series responses from the local database. Inject only the focus
metadata that is normally supplied by the natural-language planner, tested in
verify_focus219.py. All browser requests are served by Flask's test client.
"""
from pathlib import Path
from urllib.parse import urlsplit
import io
import sys
from unittest.mock import patch

SRC = Path(__file__).resolve().parents[1]
if __name__ == '__main__' and not __package__:
    sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / 'crawler' / '.deps'))
from playwright.sync_api import sync_playwright
from verification.panel import application, ad, key
from planning import coordinator


def returns(client, ids=(), start='2026Q1', end='2026Q3'):
    query = dict(manager_ids=list(ids), session_id=key(), client_request_id=key(), expected_revision=0,
                 period=dict(start=start, end=end), view='auto',
                 series=[dict(metric='return_pct', plan='', category='', kind='')])
    response = client.post('/api/series', json=query)
    assert response.status_code == 200
    data = response.get_json()
    assert data['status'] == 'ok' and data['return_overview']['items']
    return data


def check(page, client):
    errors = []
    page.on('pageerror', lambda err: errors.append(str(err)))
    page.set_default_timeout(10000)

    def serve(route):
        path = urlsplit(route.request.url).path
        if route.request.method != 'GET':
            errors.append(f'Unexpected request from a local view: {path}')
            route.abort()
            return
        res = client.get(path)
        route.fulfill(body=res.data, status=res.status_code, content_type=res.content_type)

    page.route('**/*', serve)
    page.goto('http://localhost/')
    page.wait_for_selector('#examples button')

    def show(data, title, turn):
        page.evaluate("""r => {
          historyRows.push(r);
          opt($('history'),historyRows.length-1,r.question);
          show(r);
        }""", dict(data, question=title, turn_id=f't{turn}'))

    def verify_quarters():
        assert page.locator('.focus-grid tbody tr').count() == 6
        assert page.locator('.focus-grid thead th').all_inner_texts() == ['计划与组合', '2026Q1', '2026Q2', '2026Q3']
        assert page.locator('.focus-grid button.unavailable').count() == 6
        row = page.locator('.focus-grid tbody tr').nth(1)
        assert '含权益类' in row.inner_text()
        for i, (value, rank) in enumerate([('-0.30%', '20 / 22'), ('7.30%', '5 / 22'), ('3.25%', '4 / 22')]):
            text = row.locator('td').nth(i).inner_text()
            assert value in text and rank in text, text

    market = returns(client)
    assert len(market['return_overview']['items']) == 792
    focus = dict(market, focus_ids=['M04'],
                 planning_summary=dict(market['planning_summary'], changes=[dict(field='focus_ids')]))
    show(focus, '算一下各投管人2026年Q1到Q3的收益率，以及易方达在各投管人中的排名', 1)
    assert '关注机构' in page.locator('#resume').inner_text()
    scope = page.locator('#scope').inner_text()
    assert '22 家投管人' in scope and '重点关注 易方达基金' in scope
    verify_quarters()
    assert page.locator('.return-grid tbody tr').count() == 396
    assert page.locator('.return-focus-row').count() == 18
    for i in [0, 132, 264]:
        assert '易方达基金' in page.locator('.return-grid tbody tr').nth(i).inner_text()
    page.locator('.focus-grid tbody tr').nth(1).locator('button').nth(1).click()
    source = page.locator('#content').inner_text()
    assert '2026Q2' in source and '7.30%' in source, source[:230]
    page.locator('#tabs button').get_by_text('收益总览', exact=True).click()
    page.select_option('#focus-returns select', 'ROLL3_CUM')
    assert '近三年累计收益率' in page.locator('#focus-returns strong').first.inner_text()
    page.locator('.viz-modes [data-view=matrix]').click()
    assert '易方达基金' in page.locator('.rv-canvas svg').text_content()[:380]
    page.locator('.viz-modes [data-view=table]').click()

    show(dict(market, focus_ids=['M06', 'M04']), '重点看招商基金和易方达基金', 2)
    assert '当年累计收益率' in page.locator('#focus-returns strong').first.inner_text()
    assert page.locator('.focus-grid tbody tr').count() == 12
    assert page.locator('.return-focus-row').count() == 36
    assert '招商基金' in page.locator('.return-focus-row').first.inner_text()
    for width in [390, 320, 1024]:
        page.set_viewport_size(dict(width=width, height=780))
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        page.locator('.focus-scroll').evaluate('e=>e.scrollTop=e.scrollHeight')
        assert page.locator('.focus-grid tbody tr th').first.evaluate(
            "e=>e.getBoundingClientRect().bottom < e.closest('.focus-scroll').getBoundingClientRect().top")

    show(returns(client, ['M06'], '2025Q1', '2025Q1'), '招商基金的收益率', 3)
    assert page.locator('#focus-returns').count() == 0
    assert page.locator('.return-point').all_inner_texts() == [
        '0.31%', '10.13%', '0.29%', '6.90%', '0.19%', '10.70%', '0.16%', '6.22%']
    page.select_option('#history', '0')
    assert page.locator('#focus-returns select').input_value() == 'ROLL3_CUM'
    page.select_option('#focus-returns select', 'YTD')
    verify_quarters()
    show(dict(market, focus_ids=[]), '列出全行业', 4)
    assert page.locator('#focus-returns').count() == 0
    assert page.locator('.return-focus-row').count() == 0
    assert page.locator('.return-grid tbody tr').count() == 396
    assert not errors, errors


def main():
    app, _ = application(ad.configured(False), False, planner_strategy='v3')
    try:
        with patch.object(coordinator, 'LOG') as log, sync_playwright() as pw:
            log.open.side_effect = lambda *args, **kwargs: io.StringIO()
            browser = pw.chromium.launch(channel='chrome', headless=True,
                                         args=['--disable-background-networking', '--disable-sync', '--no-first-run'])
            try:
                check(browser.new_page(viewport=dict(width=1320, height=940)), app.test_client())
            finally:
                browser.close()
    finally:
        app.extensions['planning'].close()
    print('PASS focus219 offline browser: 792 cells, quarterly ranks, sources, period switch, '
          'market and dual focus, narrow screens, single manager and turn history.')


if __name__ == '__main__':
    main()
