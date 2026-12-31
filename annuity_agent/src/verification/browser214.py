from .panel import *
from .baseline import OUT,save
import threading,logging,sys,time,json
from pathlib import Path
from werkzeug.serving import make_server
from playwright.sync_api import sync_playwright
from planning import coordinator

def run(dest,live=False,base=None,action=None):
    dest.mkdir(exist_ok=True)
    if not base:
        coordinator.LOG=dest/'traces.jsonl'
        app,_=application(ad.configured(live),live,planner_strategy='v3')
        logging.getLogger('werkzeug').disabled=True
        server=make_server('127.0.0.1',0,app,threaded=True)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        base=f'http://127.0.0.1:{server.server_port}'
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True,args=['--disable-background-networking','--disable-sync','--no-first-run'])
        page=browser.new_page(viewport=dict(width=1320,height=940),accept_downloads=True)
        pages=[];errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        def response(r):
            if '/api/' in r.url:pages.append([r.url.split('/api/')[1].split('?')[0],r.status])
        page.on('response',response)
        page.set_default_timeout(18000)
        try:
            page.goto(base);page.wait_for_selector('#examples button')
            if action:action(page,dest)
            else:
                page.screenshot(path=dest/'home.png')
                page.click('#structured');page.click('#actors summary')
                page.check('#names input[value="M06"]');page.click('#actors summary')
                page.get_by_text('25Q1 以来',exact=True).click()
                page.check('#metrics input[value="return_pct"]')
                for k,v in dict(plan='SINGLE',category='FI',kind='YTD').items():page.select_option('#'+k,v)
                page.click('#plot')
                page.locator('.canvas svg').nth(2).wait_for()
                page.click('#nl');page.screenshot(path=dest/'direct.png',full_page=True)
                assert page.locator('.canvas').last.locator('circle').count()==14
                with page.expect_download() as download:page.get_by_text('下载图片',exact=True).last.click()
                download.value.save_as(dest/'return.svg')
                page.locator('.figure select').first.select_option('bar')
                page.locator('.canvas').first.locator('rect').nth(7).wait_for()
                page.set_viewport_size(dict(width=390,height=840));page.screenshot(path=dest/'mobile.png',full_page=True)
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                page.click('#tabs button:text("明细")');assert page.locator('table').count()==3
                page.click('#tabs button:text("来源")')
                href=page.locator('#content a').first.get_attribute('href')
                assert page.request.get(base+href).status==200
                assert sum(k=='series' for k,_ in pages)==1 and not any(k in ('ask','insight') for k,_ in pages)
                assert sum(k=='plots' for k,_ in pages)==4
            assert not errors,errors
        finally:
            save(dest/'http.json',dict(calls=pages,errors=errors))
            if errors:print(errors)
            page.screenshot(path=dest/'end.png')
            browser.close()
            if not base or 'server' in locals():server.shutdown();app.extensions['planning'].close()
    print('browser OK',len(pages))
if __name__=='__main__':run(OUT/sys.argv[1],len(sys.argv)>2)
