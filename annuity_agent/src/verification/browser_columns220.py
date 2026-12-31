"""Offline browser test for vertical manager bars, source drill-down and SVG downloads.

Runs in Chrome with the actual Flask query/plot endpoints and a fixed planning
proposal. No HTTP calls leave the machine.
"""
from pathlib import Path
import io
import sys
import xml.etree.ElementTree as ET
from urllib.parse import urlsplit
from unittest.mock import patch

SRC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SRC), str(SRC/'crawler'/'.deps')]
from playwright.sync_api import sync_playwright
from verification.panel import ad, application
from planning import coordinator
from planning.test_focus219 import proposal
from charts.columns import BLUE, ORANGE


def check(page, client):
    errors, posts = [], []
    page.on('pageerror', lambda err: errors.append(str(err)))
    page.set_default_timeout(8000)

    def serve(route):
        req = route.request
        path = urlsplit(req.url).path
        if req.method == 'GET':
            response = client.get(path)
        elif path in ('/api/ask', '/api/plots', '/api/series'):
            posts.append(path)
            response = client.post(path, json=req.post_data_json)
        else:
            errors.append(path)
            route.abort()
            return
        if response.status_code != 200:
            errors.append(f'{path} {response.status_code}')
        route.fulfill(body=response.data, status=response.status_code, content_type=response.content_type)

    page.route('**/*', serve)
    page.goto('http://localhost/')
    page.wait_for_selector('#examples button')
    page.fill('#q', '2025Q3，列出全行业投管人管理规模，重点标出华泰资产，按降序用亿元画柱状图。')
    page.click('#ask')
    svg = page.locator('.canvas svg.columns')
    svg.wait_for()
    assert page.locator('.figure select option:checked').inner_text() == '柱状图'
    assert svg.locator('[tabindex="0"]').count() == 22
    assert page.locator('.canvas').evaluate('c=>c.scrollWidth<=c.clientWidth+1')
    bars = svg.locator('rect[data-actor]')
    assert bars.count() == 22
    xs = bars.evaluate_all("bars=>bars.map(e=>parseFloat(e.getAttribute('x')))")
    heights = bars.evaluate_all("bars=>bars.map(e=>parseFloat(e.getAttribute('height')))")
    assert xs == sorted(xs) and len(set(xs)) == 22 and heights == sorted(heights, reverse=True)
    assert bars.nth(11).get_attribute('data-actor') == 'M12'
    assert bars.nth(11).get_attribute('fill') == ORANGE
    assert svg.locator(f'rect[data-actor][fill="{BLUE}"]').count() == 21
    tip = bars.nth(11).locator('title').text_content()
    assert '华泰资产' in tip and '2025Q3' in tip and '1207.46422' in tip.replace(',','')
    bars.nth(11).hover()
    assert bars.nth(11).evaluate("e=>getComputedStyle(e).stroke!=='none'")
    bars.nth(11).click()
    assert '华泰资产' in page.locator('#content').inner_text()
    assert '/api/source/347/assets_wan' in page.locator('#content a').first.get_attribute('href')
    page.get_by_role('button',name='图表',exact=True).click()
    svg.wait_for()
    page.locator('.viz-quick [data-kind=horizontal]').click()
    page.wait_for_selector('.canvas svg.regular')
    assert page.locator('.figure select').input_value() == 'horizontal'
    page.set_viewport_size({'width':390, 'height':835})
    page.locator('.viz-quick [data-kind=bar]').click()
    svg.wait_for()
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    assert '亿元' in page.locator('.viz-note').evaluate("e=>getComputedStyle(e,'::after').content")
    assert page.locator('.canvas').evaluate('e=>e.scrollWidth>e.clientWidth && e.scrollLeft>0')
    r = bars.nth(11).bounding_box()
    assert 0 < r['x'] < 390-r['width']
    with page.expect_download() as download:
        page.locator('.viz-download').click()
    f = download.value
    assert '柱状图' in f.suggested_filename
    root = ET.parse(f.path()).getroot()
    assert root.attrib['viewBox'].split()[2:] == [root.attrib['width'], root.attrib['height']]
    assert float(root.attrib['width'])>880
    assert len(root.findall(f'.//{{*}}rect[@fill="{BLUE}"]')) == 21
    assert any('华泰资产' in item.text for item in root.findall('.//{*}title'))
    assert root.find('.//*[@tabindex]') is None
    bars.nth(11).press('Enter')
    assert '华泰资产' in page.locator('#content').inner_text()
    assert posts.count('/api/ask') == 1 and posts.count('/api/plots') == 4
    # The structured form can also request either orientation explicitly.
    page.click('#structured')
    for k in ('start','end'):
        page.select_option('#'+k,'2025Q3')
    page.uncheck('#metrics input[value="portfolio_count"]')
    page.select_option('#view','horizontal')
    page.click('#plot')
    page.wait_for_selector('.canvas svg.regular')
    assert page.locator('.figure select').input_value() == 'horizontal'
    page.select_option('#view','bar')
    page.click('#plot')
    svg.wait_for()
    assert bars.count()==22 and svg.locator(f'rect[data-actor][fill="{BLUE}"]').count()==22
    assert posts.count('/api/series') == 2 and posts.count('/api/ask') == 1
    assert not errors, errors


def main():
    app, _ = application(ad.configured(True), False, planner_strategy='v3')
    mock_plan = proposal(metrics=['assets_yi'],focus_ids=['M12'])
    def compile_sql(g, s, p, *args):
        return *ad.engine.compile_sql(p)[:2], 'compiled'
    try:
        with patch.object(coordinator, 'LOG') as log, \
                patch('planning.proposal214.complete',return_value=mock_plan), \
                patch('planning.executor.ad.generate',side_effect=compile_sql), \
                sync_playwright() as pw:
            log.open.side_effect=lambda *args,**kwargs:io.StringIO()
            browser = pw.chromium.launch(channel='chrome', headless=True,
                                         args=['--disable-background-networking','--disable-sync','--no-first-run'])
            try:
                check(browser.new_page(viewport={'width':1320,'height':900}),app.test_client())
            finally:
                browser.close()
    finally:
        app.extensions['planning'].close()
    print('PASS manager bar browser: 22 bars, M12 highlight, hover, evidence, keyboard, '
          'horizontal toggle, mobile focus, complete SVG download.')


if __name__ == '__main__':
    main()
