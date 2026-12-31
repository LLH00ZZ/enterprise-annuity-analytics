"""Open the file directly in Edge. Exercise search, disclosure and mobile overflow."""
from .test_browser import sync_playwright,OUT
from .report_results import read
import json
def main():
    stats=read('summary.json')
    errors=[];net=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True,args=['--disable-background-networking','--no-first-run','--disable-sync'])
        page=browser.new_page(viewport={'width':1250,'height':1060})
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('request',lambda r:net.append(r.url) if r.url.startswith('http') else None)
        page.goto((OUT/'index.html').as_uri())
        page.wait_for_selector('article .body',timeout=7000)
        assert page.locator('article').count()==16
        assert '0.40' in page.inner_text('#list') and '3,129,477.88' in page.inner_text('#list')
        page.screenshot(path=str(OUT/'report-preview.png'))
        page.click('#open')
        expected=read('live-demo.json')['scenarios']
        for i,r in enumerate(expected):
            case=page.locator('article').nth(i)
            for j,t in enumerate(r['turns']):
                actual=case.locator('section').nth(j).text_content()
                assert t['answer'] in actual and t['question'] in actual
                for claim in (t['analysis'] or {}).get('claims',[]):assert claim['text'] in actual
        page.click('#open')
        page.fill('#search','蛋糕')
        assert page.locator('article').count()==1
        page.locator('article details summary').first.click()
        assert '341' in page.inner_text('article')
        page.fill('#search','')
        for k,n in [('联网全量',120),('口语复测',5),('名册核验',169),('名称修正前',169),('联网开发',40),('联网保留',80),('历史回归',210),('离线场景',120),('重试专项',13)]:
            page.select_option('#set',value=k)
            assert page.locator('article').count()==n
            page.click('#failed')
            assert page.locator('article').count()==n-stats[k]['passed']
            page.click('#failed')
        page.select_option('#set',value='演示问答')
        page.set_viewport_size({'width':390,'height':900})
        page.click('#open')
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        assert not errors and not net,(errors,net)
        browser.close()
    print('30 displayed prompt/answer pairs + insights exact, source, search, filtering, narrow screen and no external requests OK')
if __name__=='__main__':main()
