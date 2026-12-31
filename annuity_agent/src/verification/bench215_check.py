"""Headless offline viewer and export validation. Keep the system clipboard unchanged."""
from .bench215_cases import OUT,load,dump,digest
from pathlib import Path
import sys,csv,re
from copy import deepcopy
from .bench215 import evaluate
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'crawler/.deps'))
from playwright.sync_api import sync_playwright
def rejects_corruption(answers):
    """Negative controls keep a green report from masking silent grading defects."""
    spec=load(OUT/'frozen.json')
    tests=[
      (1,1,'缺少披露口径',lambda r:r['groups'].pop()),
      (1,1,'汇总表少一项',lambda r:r['overview'].pop()),
      (1,1,'汇总表更换数值',lambda r:r['overview'][0].update(value='12345')),
      (1,1,'错误的图形数值',lambda r:r['charts'][0]['points'][0].update(value='12345')),
      (1,4,'未切换机构',lambda r:r['groups'][0]['rows'][0].update(manager_id='M06')),
      (5,3,'越界后提交状态',lambda r:r['plan'].update(state_committed=True)),
      (7,2,'比较方向错误',lambda r:r['groups'][0]['delta'].update(value='-6.088025')),
      (8,4,'少一个季度',lambda r:r['groups'][0]['rows'].pop()),
      (10,2,'解释触发新查询',lambda r:r['plan'].update(main_queries=1)),
      (11,1,'季度错位',lambda r:r['groups'][0]['rows'][0].update(report_q='2021Q4')),
      (11,1,'伪造来源',lambda r:r['groups'][0].update(sources=[])),
      (12,1,'缺值当零',lambda r:r['groups'][0]['rows'][1].update(return_pct='0.00')),
    ]
    caught=[]
    for ci,ti,name,mutate in tests:
        row=next((r for r in answers[ci-1]['turns'][ti-1]['runs'] if r['passed']),None)
        if row is None:continue
        trial=deepcopy(row)
        mutate(trial)
        try:evaluate(spec['cases'][ci-1]['turns'][ti-1],trial)
        except ValueError as exc:caught.append(dict(mutation=name,reason=str(exc)))
        else:raise AssertionError(name+' 未被评分器拦截')
    return caught

def check(path):
    summary=load(path/'summary.json')
    answers=load(path/'answers.json')
    output=path/'review';output.mkdir(exist_ok=True)
    with (path/'answers.csv').open('r',encoding='utf-8-sig',newline='') as f:
        rr=list(csv.DictReader(f))
    assert len(rr)==summary['total']==sum(len(t['runs']) for c in answers for t in c['turns'])
    assert sum(r['业务通过']=='是' for r in rr)==summary['passed']
    assert sum(r['严格通过']=='是' for r in rr)==summary['strict']
    text=(path/'README.md').read_text('utf8')
    assert all(t['question'] in text for c in answers for t in c['turns'])
    if path==OUT:
        assert all((path/x).exists() for x in re.findall(r'\]\(([^)]+)\)',text) if '#' not in x)
        for f in ['README.md','answers.csv','answers.json','index.html','summary.json','frozen.json']:
            assert not re.search(r'https?://|[A-Z]:\\|bearer\s|api[_-]?key|sk-[A-Za-z0-9]{16}',(path/f).read_text('utf8'),re.I),f
    errors=[];traffic=[]
    with sync_playwright() as p:
        b=p.chromium.launch(channel='chrome',headless=True,args=['--disable-background-networking','--disable-sync','--no-first-run'])
        page=b.new_page(viewport={'width':1440,'height':900},offline=True)
        page.on('pageerror',lambda exc:errors.append(str(exc)))
        page.on('request',lambda req:traffic.append(req.url.split(':')[0]))
        page.add_init_script("Object.defineProperty(navigator,'clipboard',{value:{writeText:async t=>window.captured=t}})")
        page.goto((path/'index.html').resolve().as_uri())
        page.wait_for_selector('.matrix',timeout=5000)
        assert page.locator('.matrix tbody tr').count()==6
        assert page.locator('.matrix b').count()==8
        assert page.locator('.matrix .missing').count()==4
        assert '10.13%' in page.locator('.matrix').inner_text()
        assert page.locator('.item').count()==summary['cases']
        assert page.locator('#voice').inner_text()==answers[0]['turns'][0]['question']
        page.screenshot(path=output/'desktop.png')
        page.click('#copy')
        assert page.evaluate('window.captured')==answers[0]['turns'][0]['question']
        page.keyboard.press('ArrowRight')
        assert page.locator('#voice').inner_text()==answers[0]['turns'][1]['question']
        assert page.locator('.matrix tbody tr').count()==3
        page.click('#previous')
        if summary['repeats']>1:
            page.select_option('#rep',value='1')
            assert page.locator('.answer').text_content()==answers[0]['turns'][0]['runs'][1]['answer']
        page.fill('#search','银华')
        assert page.locator('.item').count()==1
        page.fill('#search','')
        page.select_option('#filter',label='收益总览')
        assert page.locator('.item').count()==4
        page.select_option('#filter',value='')
        page.locator('#messages').wait_for(state='hidden',timeout=4000)
        page.click('#metrics')
        assert page.locator('#method').is_visible()
        page.screenshot(path=output/'metrics.png')
        page.click('#metrics')
        for i,c in enumerate(answers):
            page.locator('.item').nth(i).click()
            for n,t in enumerate(c['turns']):
                page.locator('.step').nth(n).click()
                assert page.locator('#voice').text_content()==t['question']
                if t['runs'][0]['answer']:assert page.locator('.answer').text_content()==t['runs'][0]['answer']
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                if i==6 and n==2:page.screenshot(path=output/'comparison.png')
        page.locator('.item').first.click()
        page.locator('#messages').wait_for(state='hidden',timeout=4000)
        page.set_viewport_size({'width':390,'height':844})
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        page.screenshot(path=output/'mobile.png',full_page=True)
        page.select_option('#jump',value='9')
        assert page.locator('#voice').text_content()==answers[9]['turns'][0]['question']
        page.locator('details').last.locator('summary').click()
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        b.close()
    assert not errors,errors
    assert set(traffic)=={'file'},traffic
    outcomes=[r for c in answers for t in c['turns'] for r in t['runs']]
    controls=rejects_corruption(answers)
    dump(output/'receipt.json',dict(total=summary['total'],tested_questions=summary['turns'],csv=len(rr),local_only=True,errors=errors,
         records=sum(len(g['rows']) for r in outcomes for g in r['groups']),
         evidenced_claims=sum(cl['verified'] for r in outcomes for cl in r['claims']),
         negative_controls=controls,
         files={f:digest(path/f) for f in ('index.html','answers.json','answers.csv','summary.json','README.md')}))
    print('PASS',path.name,summary['total'],summary['turns'],traffic)
if __name__=='__main__':check(OUT if len(sys.argv)==1 else OUT/'runs'/sys.argv[1]/'draft')
