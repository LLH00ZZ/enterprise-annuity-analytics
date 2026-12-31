"""Live chart exports and the difference between changing focus and filtering to one manager."""
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET
import argparse
import sys
import json

SRC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SRC),str(SRC/'crawler'/'.deps')]
from verification.browser214 import run
from charts.columns import ORANGE, BLUE
from presentation import render
from insight import service

QUESTIONS = [
    '华泰资产在 2025Q3 打理的年金有多少万元，能帮忙看下吗？',
    '同一季度，把全行业各投管人的管理规模按从高到低画成柱状图，单位用亿元',
    '易方达呢？',
    '只看易方达',
]


def check(page, folder):
    def ask(text):
        page.fill('#q', text)
        with page.expect_response(lambda r: r.url.endswith('/api/ask'), timeout=32000) as result:
            page.click('#ask')
        obj = result.value.json()
        print(obj['status'], obj['answer'][:130], flush=True)
        assert obj['status'] == 'ok'
        page.locator('#title').get_by_text(text,exact=True).wait_for()
        if obj.get('analysis',{}).get('eligible'):
            page.locator('#analysis strong').first.wait_for(timeout=20000)
        return obj

    svg = page.locator('.canvas svg.columns').first
    bars = svg.locator('rect[data-actor]')

    def verify_market(reply, focus, rank, amount):
        assert reply['groups'][0]['filters']['ids']==[]
        assert len(reply['groups'][0]['rows'])==22
        chart = reply['charts'][0]
        assert chart['periods']==['2025Q3'] and chart['unit']=='亿元'
        assert chart['kind']=='bar' and chart.get('focus_ids')==[focus]
        series = [(p['actor'],Decimal(p['value'])) for p in chart['points']]
        assert len(series)==len({i for i,_ in series})==22
        assert series==sorted(series,key=lambda p:p[1],reverse=True)
        assert series[rank-1]==(focus,Decimal(amount))
        svg.wait_for()
        marks=bars.evaluate_all("nodes=>nodes.map(n=>[n.dataset.actor,n.getAttribute('fill')])")
        assert marks==[[i,ORANGE if i==focus else BLUE] for i,_ in series],marks
        assert amount+'亿元' in bars.nth(rank-1).get_attribute('aria-label')
        return series

    assert ask(QUESTIONS[0])['groups'][0]['filters']['ids'] == ['M12']
    result = ask(QUESTIONS[1])
    chart = result['charts'][0]
    series = verify_market(result,'M12',12,'1207.46422')
    metrics = svg.evaluate("""node=>{const box=node.parentElement;
        const text=[...node.querySelectorAll('text')].map(t=>t.getBBox());
        const overlaps=text.flatMap((a,i)=>text.slice(i+1).filter(b=>
          Math.min(a.x+a.width,b.x+b.width)-Math.max(a.x,b.x)>1 &&
          Math.min(a.y+a.height,b.y+b.height)-Math.max(a.y,b.y)>1).map(b=>[i,text.indexOf(b)]));
        return {width:box.clientWidth,scroll:box.scrollWidth,overlaps}}""")
    print('layout',metrics,flush=True)
    svg.screenshot(path=folder/'chart.png')
    page.locator('.figure').first.screenshot(path=folder/'web.png')
    assert not metrics['overlaps'] and metrics['scroll']<=metrics['width']+1
    with page.expect_download() as download:
        page.locator('.viz-download').first.click()
    path=folder/'chart.svg'
    download.value.save_as(path)
    doc=ET.parse(path)
    colors=[x.get('fill') for x in doc.findall('.//{*}rect')]
    assert colors.count(BLUE)==21 and colors.count(ORANGE)==1
    page.locator('[data-kind="horizontal"]').first.click()
    page.locator('.canvas svg:not(.columns)').first.wait_for()
    page.locator('[data-kind="bar"]').first.click()
    svg.wait_for()
    assert svg.locator('rect[data-actor="M12"]').get_attribute('fill')==ORANGE
    with page.expect_download(timeout=58000) as download:
        page.click('#export')
    deck = folder/'report.pptx'
    download.value.save_as(deck)
    expected = render.picture(chart)[0]
    with ZipFile(deck) as z:
        assert z.testzip() is None
        assert sum(z.read(name)==expected for name in z.namelist() if name.startswith('ppt/media/'))==1
    bars.nth(11).click()
    page.locator('#content a').first.wait_for()

    switched = ask(QUESTIONS[2])
    assert verify_market(switched,'M04',5,'3325.991134')==series
    plan = switched['planning_summary']
    assert plan['state_committed'] and plan['base_turn']==result['turn_id']
    assert plan['main_queries']==0 and plan['reused']
    assert plan['changes']==[dict(field='focus_ids',op='set',before=['M12'],after=['M04'])]
    assert '重点关注易方达基金' in page.locator('#summary').inner_text()
    insight=page.locator('#analysis').inner_text()
    print('switch insight',insight[:220],flush=True)
    assert '易方达基金' in insight and '5/22' in insight
    page.locator('.figure').first.screenshot(path=folder/'switch.png')
    single = ask(QUESTIONS[3])
    assert single['groups'][0]['filters']['ids']==['M04'] and not single.get('focus_ids')
    card = single['charts'][0]
    assert card['kind']=='card' and card['unit']=='亿元' and card['periods']==['2025Q3']
    assert [p['actor'] for p in card['points']]==['M04']
    page.locator('.canvas svg').first.wait_for()
    assert not bars.count()
    (folder/'check.json').write_text(json.dumps(dict(questions=QUESTIONS,focus=chart['focus_ids'],
        points=len(series),layout=metrics,rank=12,amount=str(series[11][1]),exported=['SVG','PPTX'],
        switch=dict(focus=switched['charts'][0]['focus_ids'],rank=5,amount=str(series[4][1]),
                    main_queries=plan['main_queries'],reused=plan['reused'],same_series=True),
        only=dict(kind=card['kind'],ids=single['groups'][0]['filters']['ids'])),
        ensure_ascii=False,indent=2),encoding='utf8')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,choices=range(8230,8250))
    args=parser.parse_args()
    out=SRC.parent/'acceptance/columns220/live'
    out.mkdir(parents=True,exist_ok=True)
    service.LOG=out/'analysis-audit.jsonl'
    run(out,live=True,base=f'http://127.0.0.1:{args.port}/' if args.port else None,action=check)
