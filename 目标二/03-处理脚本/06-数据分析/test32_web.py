"""Run the actual desktop app in Edge. No remote calls without --live."""
from test32_live import HERE, OUT, QUERIES, ad, sys, threading, argparse, json, time
import desktop,logging,os
sys.path.insert(0,str(HERE.parent/'04-自然语言查询'/'.tmp'/'browser'))
from playwright.sync_api import sync_playwright
os.environ['TEMP']=os.environ['TMP']=str(HERE/'.tmp')

def run(live):
    OUT.mkdir(exist_ok=True,parents=True)
    app,tag=desktop.application(ad.configured(live))
    assert tag.startswith('3.2') if live else tag=='off'
    server=ad.evaluation.make_server('127.0.0.1',0,app,threaded=True)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    results=[]
    errors=[]
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel='msedge',headless=True,args=['--disable-background-networking','--no-first-run','--disable-sync'])
            page=browser.new_page(viewport={'width':1250,'height':940})
            page.set_default_timeout(40000)
            page.on('pageerror',lambda err: errors.append(str(err)[:100]))
            page.goto(f'http://127.0.0.1:{server.server_port}')
            page.wait_for_selector('#examples button')
            def query(i,indicator,manual=False):
                page.click('#reset')
                if manual:
                    page.click('#filter summary')
                    page.select_option('#topic','scale')
                    page.select_option('#season','2026Q3')
                    page.select_option('#manager','M06')
                else:
                    page.fill('#question',QUERIES[i])
                start=time.monotonic()
                with page.expect_response('**/api/ask',timeout=150000) as res:
                    page.click('#filters button' if manual else '#submit')
                data=res.value.json()
                assert data['status']=='ok' and data['sources']
                page.wait_for_selector('#facts')
                row={'scenario':i,'request':data['request_id'],'query_seconds':round(time.monotonic()-start,2)}
                if not live:
                    assert 'analysis' not in data and not page.locator('#insight32').count()
                    results.append(row)
                    return
                assert data['analysis']['eligible']
                if manual:page.get_by_text('生成 AI 解读',exact=True).click()
                page.locator('#insight32 strong').filter(has_text='解读').or_(page.locator('#insight32 strong').filter(has_text='摘要')).wait_for()
                if page.locator('#insight32 strong').inner_text()=='数据摘要':
                    row['retry']=True
                    page.get_by_text('重试解读',exact=True).click()
                    page.locator('#insight32 strong').filter(has_text='解读').or_(page.locator('#insight32 strong').filter(has_text='摘要')).wait_for()
                row.update(elapsed=round(time.monotonic()-start,2),status=page.locator('#insight32 strong').inner_text())
                results.append(row)
                content=page.locator('#insight32').inner_text()
                print(row,content[:240],flush=True)
                page.locator('#insight32').screenshot(path=str(OUT/f'card-{i}.png'))
                assert row['status']=='AI 解读' and indicator in content,content
                assert not page.locator('#submit').is_disabled()
                proof=page.locator('#insight32 summary').first
                proof.click()
                link=page.locator('#insight32 a').first.get_attribute('href')
                response=page.request.get(f'http://127.0.0.1:{server.server_port}'+link)
                assert response.ok and len(response.body())>100
                row['proof']=link
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                page.click('#table')
                assert page.is_visible('#grid')
            query(20,'0.40')
            query(0,'积累基金')
            page.set_viewport_size({'width':390,'height':920})
            query(10,'0.083714',True)
            if live:
                page.click('#reset')
                page.fill('#question',QUERIES[20])
                with page.expect_request('**/api/insight',timeout=150000):page.click('#submit')
                page.click('#reset')
                page.fill('#question','2025Q3招商基金收益率是多少')
                page.click('#submit')
                page.wait_for_selector('#options button')
                page.wait_for_timeout(12500)
                assert not page.locator('#insight32').count()
                results.append({'reset_during_analysis':True})
            assert not errors,errors
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        (OUT/('edge-live.json' if live else 'edge-offline.json')).write_text(json.dumps(dict(results=results,errors=errors),ensure_ascii=False,indent=2),encoding='utf8')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--live',action='store_true')
    run(p.parse_args().live)
