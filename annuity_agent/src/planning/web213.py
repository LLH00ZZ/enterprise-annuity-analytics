"""Confirm the running app can answer original two-turn probes, including auto analysis."""
from .test_browser import sync_playwright
from .field_cases import DIR as OLD
from .audit213 import OUT as DIR
from .field_run import grade
import sys,json
def run(port):
    cases=json.loads((OLD/'questions.json').read_text('utf8'))['cases']
    assert 8230<=port<=8239
    captures=[]
    with sync_playwright() as pw:
        b=pw.chromium.launch(channel='msedge',headless=True,args=['--no-first-run','--disable-sync'])
        page=b.new_page(viewport=dict(width=1360,height=1060))
        page.set_default_timeout(26000)
        page.goto(f'http://127.0.0.1:{port}/')
        page.wait_for_selector('#examples button')
        for case in [x for x in cases if x['id'] in ('G03','G13')]:
            page.click('#reset')
            for i,t in enumerate(case['turns']):
                page.fill('#question',t['question'])
                with page.expect_response('**/api/ask') as reply:page.click('#submit')
                r=reply.value.json()
                page.wait_for_function("!document.querySelector('#submit').disabled")
                c=dict(case=case['id'],question=t['question'],answer=r['answer'],steps=page.inner_text('#steps'),errors=grade(t,r))
                if (i==len(case['turns'])-1 or case['id']=='G13' and i==1) and r.get('analysis',{}).get('trigger')=='auto':
                    e=page.locator('#insight strong')
                    e.filter(has_text='AI 解读').or_(e.filter(has_text='数据摘要')).wait_for()
                    if e.inner_text()=='数据摘要' and page.get_by_text('重试解读',exact=True).count():
                        c['initial_analysis']=page.inner_text('#insight')
                        with page.expect_response('**/api/insight'):page.get_by_text('重试解读',exact=True).click()
                        e.filter(has_text='AI 解读').or_(e.filter(has_text='数据摘要')).wait_for()
                    c['analysis']=page.inner_text('#insight')
                print(c['case'],c['errors'],c['steps'][:33],flush=True)
                captures.append(c)
                (DIR/'web.json').write_text(json.dumps(captures,ensure_ascii=False,indent=2),'utf8')
                if i:
                    if page.locator('#steps summary').count():page.click('#steps summary')
                    page.locator('#result').screenshot(path=str(DIR/(case['id']+'.png')))
        b.close()
    assert all(not c['errors'] for c in captures)
if __name__=='__main__':run(int(sys.argv[1]))
