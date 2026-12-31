"""Run the new application in headless Edge. No remote model access without --live."""
from . import adapter as ad,HERE
from .webapp import application
from .test_planning import MULTI,Q
from .coordinator import LOG
import os,sys,threading,json,logging,argparse
sys.path.insert(0,str(HERE.parent/'query'/'.tmp'/'browser'))
from playwright.sync_api import sync_playwright
OUT=LOG.parent
os.environ['TEMP']=os.environ['TMP']=str(HERE.parent/'analysis/.tmp')
def main(live):
    tag='live' if live else 'offline'
    app,_=application(ad.configured(live))
    server=ad.evaluation.make_server('127.0.0.1',0,app,threaded=True)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    url=f'http://127.0.0.1:{server.server_port}'
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    results=[];errors=[]
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel='msedge',headless=True,args=['--disable-background-networking','--no-first-run','--disable-sync'])
            page=browser.new_page(viewport=dict(width=1320,height=950))
            page.set_default_timeout(32000)
            page.on('pageerror',lambda error:errors.append(str(error)[:130]))
            page.goto(url);page.wait_for_selector('#names>div',state='attached')
            assert page.locator('#names>div').count()==22
            page.click('#roster summary')
            assert '华夏基金管理有限公司' in page.inner_text('#names')
            page.click('#roster summary')
            def query(q,button='#submit',ai=False):
                if button=='#submit':page.fill('#question',q)
                with page.expect_response('**/api/ask') as res:page.click(button)
                ans=res.value.json()
                assert res.value.ok and ans['status']!='error',ans['answer']
                page.wait_for_function("!document.querySelector('#submit').disabled")
                result=dict(q=q,status=ans['status'],text=page.inner_text('#answer'),understanding=ans['understanding'])
                if live and ai:
                    page.locator('#insight strong').filter(has_text='解读').or_(page.locator('#insight strong').filter(has_text='摘要')).wait_for()
                    if page.inner_text('#insight strong')=='数据摘要':page.get_by_text('重试解读',exact=True).click()
                    page.locator('#insight strong').filter(has_text='AI 解读').wait_for()
                    result['ai']=page.inner_text('#insight')
                    assert page.locator('#insight a').count()
                    assert page.request.get(url+page.locator('#insight a').first.get_attribute('href')).ok
                results.append(result);print(q,ans['status'],flush=True)
                return ans
            r=query(MULTI,ai=True)
            assert len(r['groups'])==2 and '0.40' in page.inner_text('#answer')
            assert page.locator('#groupnav button').count()==2
            page.locator('#groupnav button').last.click()
            page.click('#table')
            assert '1.58' in page.inner_text('#grid')
            page.click('#graph')
            assert '收益率' in page.inner_text('#chart')
            page.locator('#result').screenshot(path=str(OUT/(tag+'-comparison.png')))
            r=query('第二项差值的依据呢')
            assert r['understanding']['main_queries']==0
            page.click('#sourcecount') if not page.is_visible('#sources a') else None
            for a in page.locator('#sources a').all():assert page.request.get(url+a.get_attribute('href')).ok
            page.click('#reset')
            query('最近五年全国积累基金走势',ai=True)
            assert page.locator('#chart circle').count()==20
            page.locator('#result').screenshot(path=str(OUT/(tag+'-trend.png')))
            page.click('#reset')
            page.set_viewport_size(dict(width=390,height=880))
            query(Q)
            r=query('换成百分比')
            assert r['status']=='need_clarification'
            r=query('比较市场份额','#options button:first-child')
            assert r['filters']['metric']=='share_pct' and '0.774901' in r['answer']
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            page.click('#reset')
            page.click('#filter summary');page.select_option('#topic','scale')
            page.select_option('#manager','M06');page.select_option('#season','2025Q3')
            r=query('表单查招商规模','#filters button')
            assert r['rows'][0]['record_id']==341
            page.reload();page.wait_for_selector('#examples button')
            assert query('后者呢')['status']=='need_clarification'
            assert not errors,errors
            browser.close()
    finally:
        server.shutdown();server.server_close();thread.join()
        app.extensions['planning'].close()
        (OUT/(tag+'-browser.json')).write_text(json.dumps(dict(results=results,errors=errors),ensure_ascii=False,indent=2),'utf8')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--live',action='store_true');main(p.parse_args().live)
