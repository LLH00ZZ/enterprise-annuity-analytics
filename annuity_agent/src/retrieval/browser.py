from adapter import *
import query_browser,logging,threading
from playwright.sync_api import sync_playwright
def extra(live):
    app=evaluation.create_app(Service(live,'enhanced'))
    server=evaluation.make_server('127.0.0.1',0,app,threaded=True)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    checks=[]
    try:
        with sync_playwright() as pw:
            b=pw.chromium.launch(channel='msedge',headless=True,args=['--disable-background-networking','--disable-sync','--no-first-run'])
            page=b.new_page(viewport={'width':1250,'height':850})
            page.set_default_timeout(155000)
            page.goto(f'http://127.0.0.1:{server.server_port}')
            page.wait_for_selector('#examples button')
            for question,metric,ids in [('25年二季度招商管了多少钱','assets_wan',['M06']),('换成华夏','assets_wan',['M02']),('华夏25年头一季比去年年底多管了多少钱','delta_wan',['M02']),('改成百分比','qoq_pct',['M02'])]:
                page.fill('#question',question)
                with page.expect_response('**/api/ask') as res:page.click('#submit')
                page.wait_for_function("!document.querySelector('#submit').disabled")
                r=res.value.json()
                assert r['status']=='ok' and r['filters']['metric']==metric and r['filters']['ids']==ids and r['sources'] and r['answer'] in page.inner_text('#answer')
                checks.append([metric,ids,r['filters']['end'],len(r['sources'])])
            page.screenshot(path=str(REPORT/'enhanced.png'),full_page=True)
            b.close()
        save(REPORT/('edge-extra-live.json' if live else 'edge-extra.json'),checks)
        print('additional',len(checks))
    finally:server.shutdown();server.server_close()
if __name__=='__main__':
    query_browser.OUT=REPORT
    query_browser.Service=lambda live:Service(live,'enhanced')
    query_browser.main()
    extra('--live' in sys.argv)
