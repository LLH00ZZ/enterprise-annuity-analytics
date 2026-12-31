"""Replay the two reported questions through the running local UI and record the actual decision."""
import json,sys
from .test_browser import OUT,sync_playwright
from .test_references import FIRST,NEXT

def main(port):
    assert 8230<=port<=8239
    results=[]
    with sync_playwright() as pw:
        b=pw.chromium.launch(channel='msedge',headless=True,args=['--no-first-run','--disable-sync'])
        page=b.new_page(viewport=dict(width=1360,height=1000))
        page.goto('http://127.0.0.1:'+str(port)+'/')
        page.wait_for_selector('#examples button')
        for q in (FIRST,NEXT):
            page.fill('#question',q)
            with page.expect_response('**/api/ask') as req:
                page.click('#submit')
            data=req.value.json()
            page.wait_for_function("!document.querySelector('#submit').disabled")
            assert req.value.ok and data['status']=='ok',data['answer']
            row=dict(question=q,answer=data['answer'],filters=data['filters'],understanding=data['understanding'])
            with (OUT/'decisions.jsonl').open(encoding='utf8') as stream:
                for line in stream:
                    if data['request_id'] in line:
                        tr=json.loads(line)['trace']
                        row.update(proposal=tr.get('proposal'),events=tr['events'],paths=[x['path'] for x in tr['batches']])
                        break
            if data.get('analysis',{}).get('eligible'):
                page.locator('#insight strong').filter(has_text='解读').or_(page.locator('#insight strong').filter(has_text='摘要')).wait_for()
                row['analysis']=page.inner_text('#insight')
            row['steps']=page.inner_text('#steps')
            results.append(row)
            print(row['steps'],row['answer'],flush=True)
        last=results[-1]
        assert '6.088025' in page.inner_text('#answer')
        assert last['filters']['ids']==['M04','M06'] and last['filters']['metric']=='share_pct'
        assert '模型识别“它”指招商基金' in last['steps']
        assert last['proposal']['action']=='compare' and last['proposal']['anchor']=='t1'
        assert any(e['stage']=='plan' and e.get('http')==200 for e in last['events'])
        page.click('#steps summary')
        page.locator('#result').screenshot(path=str(OUT/'reference-web.png'))
        b.close()
    (OUT/'reference-web.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),'utf8')
if __name__=='__main__':main(int(sys.argv[1]) if len(sys.argv)>1 else 8230)
