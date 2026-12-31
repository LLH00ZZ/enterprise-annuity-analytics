"""Browser-level return overview, filters, citations, deck freezing and offline direct query."""
from .browser214 import run,OUT,sys
from presentation.render import Presentation
from zipfile import ZipFile

def check(page,dest):
    def send(text,rev,expected):
        page.fill('#q',text)
        page.click('#ask')
        page.locator('#title').get_by_text(text,exact=True).wait_for(timeout=36000)
        page.locator('#analysis .insight-fold summary').get_by_text('查看同业对比与分析依据').wait_for(timeout=27000)
        assert str(rev)+' 轮' in page.locator('#export').inner_text()
        grid=page.locator('.return-grid')
        assert grid.locator('tbody tr').count()==expected,grid.inner_text()
    page.screenshot(path=dest/'home.png')
    send('2025Q1，招商基金的收益率怎么样？',1,6)
    assert page.locator('.return-point').all_inner_texts()==['0.31%','10.13%','0.29%','6.90%','0.19%','10.70%','0.16%','6.22%']
    assert page.locator('.rail').count()==8
    assert page.locator('.return-grid .unavailable').count()==4
    page.screenshot(path=dest/'overview.png',full_page=True)
    page.locator('#body').screenshot(path=dest/'overview-table.png')
    page.locator('.return-point').first.click()
    a=page.locator('#content a').first.get_attribute('href')
    from urllib.parse import urljoin
    assert a.startswith('/api/source/') and page.request.get(urljoin(page.url,a)).status==200
    page.get_by_text('收益总览',exact=True).click()
    page.set_viewport_size(dict(width=390,height=844))
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    page.screenshot(path=dest/'mobile.png',full_page=True)
    page.set_viewport_size(dict(width=1320,height=940))
    send('只看固定收益类。',2,3)
    assert '含权益类' not in page.locator('.return-grid').inner_text()
    page.screenshot(path=dest/'filtered.png',full_page=True)
    send('易方达和它比呢？',3,6)
    assert '易方达基金' in page.locator('.return-grid').inner_text()
    page.screenshot(path=dest/'compare.png',full_page=True)
    page.locator('#body').screenshot(path=dest/'compare-table.png')
    with page.expect_download(timeout=80000) as evt:page.click('#export')
    path=dest/'三轮收益率分析.pptx';evt.value.save_as(path)
    assert ZipFile(path).testzip() is None
    deck=Presentation(path)
    tables=[s.table for sl in deck.slides for s in sl.shapes if s.has_table]
    txt=' '.join(c.text for table in tables for c in table.iter_cells())
    assert len(tables)>=3 and '0.31%' in txt and '10.13%' in txt
    page.fill('#q','只看单一计划，当年累计。')
    page.click('#ask');page.locator('#title').get_by_text('只看单一计划，当年累计。',exact=True).wait_for(timeout=35000)
    page.locator('.canvas svg').first.wait_for()
    assert '0.31%' in page.locator('#summary').inner_text()
    # Let the fourth insight finish before resetting. A pending result is invalidated on reset.
    page.locator('#analysis strong').wait_for(timeout=27000)
    page.select_option('#history','0');assert page.locator('.return-point').count()==8
    page.click('#reset');page.wait_for_selector('#starter')
    page.click('#structured');page.click('#actors summary')
    page.check('#names input[value="M06"]');page.click('#actors summary')
    page.select_option('#start','2025Q1');page.select_option('#end','2025Q1')
    page.check('#metrics input[value="return_pct"]')
    page.click('#plot');page.wait_for_selector('.return-grid')
    assert page.locator('.return-point').count()==8
    page.screenshot(path=dest/'panel.png',full_page=True)
if __name__=='__main__':
    run(OUT.parent/'v215'/sys.argv[1],True,sys.argv[2] if len(sys.argv)>2 else None,check)
