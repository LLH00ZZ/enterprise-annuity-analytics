from .browser214 import run,OUT,sys,save
from .business import SHOW
from presentation.render import Presentation
from .panel import key
def action(page,dest):
    page.screenshot(path=dest/'home.png')
    def ask(s):
        page.fill('#q',s);page.click('#ask')
        page.locator('#title').get_by_text(s,exact=True).wait_for(timeout=33000)
        page.locator('#analysis strong').wait_for(timeout=28000)
    for i,s in enumerate(SHOW):
        ask(s)
        assert str(i+1)+' 轮' in page.locator('#export').inner_text()
    page.locator('.canvas svg').first.wait_for()
    page.screenshot(path=dest/'three.png',full_page=True)
    with page.expect_download(timeout=100000) as evt:
        page.click('#export')
        page.fill('#q','换个话题，2025Q3建信养老金管理规模有多大？')
        page.click('#ask')
    evt.value.save_as(dest/'browser.pptx')
    ppt=Presentation(dest/'browser.pptx')
    text=''.join(sh.text for sl in ppt.slides for sh in sl.shapes if sh.has_text_frame)
    assert all(v in text for v in ('招商基金','4.11%','21.92%','1.72%','1.91%','88')) and '建信' not in text
    page.locator('#title').get_by_text('换个话题',exact=False).wait_for(timeout=33000)
    assert '建信' in page.locator('#summary').inner_text()
    href=page.locator('#deck a').get_attribute('href')
    page.screenshot(path=dest/'four.png',full_page=True)
    assert page.request.get(page.url.rstrip('/')+href).status==200
    page.click('#reset');page.locator('#starter').wait_for()
    assert page.request.get(page.url.rstrip('/')+href).status in (403,404,410)
    page.click('#structured');page.click('#actors summary')
    page.check('#names input[value="M06"]');page.get_by_text('25Q1 以来',exact=True).click()
    page.check('#metrics input[value="return_pct"]')
    for k,v in dict(plan='SINGLE',category='FI',kind='YTD').items():page.select_option('#'+k,v)
    page.click('#plot');page.locator('.canvas svg').nth(2).wait_for()
    page.locator('.figure select').first.select_option('bar')
    page.locator('.canvas').first.locator('rect').nth(7).wait_for()
    page.click('#tabs button:text("来源")')
    with page.expect_popup() as new:page.locator('#content a').first.click()
    popup=new.value;popup.wait_for_load_state('commit');assert '/api/source/' in popup.url;popup.close()
    page.click('#nl');ask('换成易方达呢？')
    assert '易方达' in page.locator('#summary').inner_text()
    page.set_viewport_size(dict(width=390,height=840));page.screenshot(path=dest/'mobile.png',full_page=True)
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
if __name__=='__main__':run(OUT/sys.argv[1],True,sys.argv[2] if len(sys.argv)>2 else None,action)
