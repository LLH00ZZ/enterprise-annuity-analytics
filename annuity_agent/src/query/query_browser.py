"""真实 Edge 无头交互回归。浏览器副本、截图和临时目录仅在本模块。"""
import sys,os,threading,logging
sys.dont_write_bytecode=True
from query_catalog import TMP,OUT,dump
sys.path.insert(0,str(TMP/'browser'))
from playwright.sync_api import sync_playwright,expect
from app import create_app,make_server,Service
def main():
    live='--live' in sys.argv
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    server=make_server('127.0.0.1',0,create_app(Service(live)),threaded=True)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    errors=[];passed=[]
    try:
        with sync_playwright() as pw:
            b=pw.chromium.launch(channel='msedge',headless=True,args=['--disable-background-networking','--disable-sync','--no-first-run'])
            page=b.new_page(viewport={'width':1280,'height':860})
            page.on('pageerror',lambda e:errors.append(type(e).__name__))
            page.set_default_timeout(120000 if live else 9000)
            page.goto(f'http://127.0.0.1:{server.server_port}')
            def click(selector):
                with page.expect_response('**/api/ask') as response:page.locator(selector).click()
                page.wait_for_function("!document.querySelector('#submit').disabled")
                return response.value.json()
            def check(name,ok):
                if not ok:raise AssertionError(name)
                passed.append(name)
            page.wait_for_selector('#examples button')
            check('metadata','2026Q3' in page.inner_text('#range'))
            r=click('#examples button:first-child')
            check('comparison',r['status']=='ok' and '0.25' in page.inner_text('#answer') and page.locator('.barrow').count()==2)
            page.screenshot(path=str(OUT/'desktop.png'),full_page=True)
            page.click('#table')
            check('rows',page.locator('#grid tbody tr').count()==2 and '0.31' in page.inner_text('#grid'))
            page.click('#proof summary')
            with page.expect_popup() as pop:page.locator('#sources a').first.click()
            report=pop.value
            report.wait_for_url('**/api/source/**',wait_until='commit',timeout=10000)
            check('report','/api/source/' in report.url)
            report.close()
            page.fill('#question','换成含权益类比较一下')
            r=click('#submit')
            check('followup','0.32' in page.inner_text('#answer') and r['filters']['category']=='EQ')
            page.click('#reset')
            r=click('#examples button:nth-child(4)')
            check('clarification',r['status']=='need_clarification' and page.locator('#options button').count()>=3)
            for i in range(3):r=click('#options button:first-child')
            check('choices',r['status']=='ok' and r['rows'][0]['return_pct']=='0.31')
            page.click('#reset')
            r=click('#examples button:nth-child(3)')
            check('line',page.locator('#chart circle').count()==20)
            page.set_viewport_size({'width':390,'height':840})
            page.wait_for_function("document.querySelector('.plot').viewBox.baseVal.width===410")
            check('mobile',page.evaluate('document.documentElement.scrollWidth<=innerWidth && document.querySelector(\'#chart\').scrollWidth<=document.querySelector(\'#chart\').clientWidth'))
            page.screenshot(path=str(OUT/'mobile.png'),full_page=True)
            page.click('#reset')
            page.click('#filter summary')
            page.select_option('#topic','scale')
            page.select_option('#season','2025Q1')
            page.select_option('#manager','M06')
            r=click('#filters button')
            check('filter',r['rows'][0]['assets_wan']=='8311514.72')
            check('safeDOM',not errors)
            b.close()
    finally:
        server.shutdown();server.server_close();thread.join()
        dump(OUT/('browser-live.json' if live else 'browser.json'),dict(live=live,passed=passed,errors=errors))
        print('Edge',passed,'errors',errors)
if __name__=='__main__':main()
