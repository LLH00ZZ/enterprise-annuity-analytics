"""Five live browser turns covering a focus change, a second highlight and a filter."""
import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SRC), str(SRC/'crawler'/'.deps')]
from verification.browser214 import run
from charts.columns import BLUE, ORANGE
from insight import service


QUESTIONS = (
    '华泰资产在 2025Q3 打理的年金有多少万元，能帮忙看下吗？',
    '同一季度，把全行业各投管人的管理规模按从高到低画成柱状图，单位用亿元',
    '那易方达表现怎么样？',
    '刚才那根橙柱留着，能让招商基金也用同样的颜色吗？',
    '现在不用看同行了，单独给我招商基金这一家的管理规模，还是用亿元。',
)


def verify_market(page, chart, expected):
    """Compare every painted bar, including its accessible raw amount, to the result."""
    series = [(p['actor'], Decimal(str(p['value']))) for p in chart['points']]
    assert len(series) == len(dict(series)) == 22
    assert series == sorted(series, key=lambda pair: pair[1], reverse=True)
    assert series[4] == ('M04', Decimal('3325.991134'))
    assert series[11] == ('M12', Decimal('1207.46422'))
    assert series[13] == ('M06', Decimal('867.312072'))
    svg = page.locator('.canvas svg.columns')
    svg.wait_for()
    marks = svg.locator('rect[data-actor]').evaluate_all(
        """bars => bars.map(r => [r.dataset.actor, r.getAttribute('fill'),
            r.getAttribute('aria-label'), Number(r.getAttribute('x'))])""")
    assert len(marks) == 22, marks
    for (actor, fill, tip, _), point in zip(marks, chart['points']):
        assert actor == point['actor'], (actor, point['actor'])
        assert fill == (ORANGE if actor in expected else BLUE), (actor, fill, expected)
        assert point['name'] in tip and '2025Q3' in tip and str(point['value'])+'亿元' in tip, tip
    assert all(right[3] > left[3] for left, right in zip(marks, marks[1:]))
    return series


def check(page, folder):
    assert '在线问数' in page.locator('#info').inner_text()
    report = {'passed': False, 'turns': []}
    figure = page.locator('.figure')
    previous = None
    baseline = None
    expected_focus = {2: ['M12'], 3: ['M04'], 4: ['M04', 'M06']}
    try:
        for n, question in enumerate(QUESTIONS, 1):
            focus = expected_focus.get(n, [])
            ids = [] if focus else ['M12' if n == 1 else 'M06']
            kind = 'bar' if focus else 'card'
            field, unit = ('assets_wan', '万元') if n == 1 else ('assets_yi', '亿元')
            row = dict(question=question, expected_ids=ids, expected_focus=focus, passed=False)
            report['turns'].append(row)
            page.fill('#q', question)
            with page.expect_response(lambda r: r.url.endswith('/api/ask'), timeout=48000) as reply:
                page.click('#ask')
            assert reply.value.ok, reply.value.status
            r = reply.value.json()
            plan = r.get('planning_summary', {})
            row.update(status=r['status'], focus=r.get('focus_ids', []),
                       metrics=[g['filters']['metric'] for g in r.get('groups', [])],
                       actors=[g['filters']['ids'] for g in r.get('groups', [])],
                       views=[c['kind'] for c in r.get('charts', [])],
                       planner=r.get('understanding', {}).get('owner'),
                       changes=plan.get('changes'), main_queries=plan.get('main_queries'))
            print(n, question, row['status'], row['focus'], row['actors'], row['views'], flush=True)
            row['action']=plan.get('context_action')
            assert row['planner']=='model'
            assert r['status'] == 'ok' and not r.get('partial'), r.get('answer')
            assert plan['state_committed'] and (n == 1 or plan['base_turn'] == previous), plan
            previous = r['turn_id']
            assert len(r['groups']) == len(r['charts']) == 1, row
            g, chart = r['groups'][0], r['charts'][0]
            f = g['filters']
            assert f['ids'] == ids and f['metric'] == field, f
            assert f['start'] == f['end'] == '2025Q3' and chart['periods'] == ['2025Q3']
            assert chart['field'] == field and chart['kind'] == kind and chart['unit'] == unit
            assert sorted(row['focus']) == sorted(chart.get('focus_ids', [])) == sorted(focus)
            assert len(g['rows']) == len(chart['points']) == (22 if focus else 1)
            amounts = {x['manager_id']: Decimal(str(x[field])) for x in g['rows']}
            assert amounts == {p['actor']: Decimal(str(p['value'])) for p in chart['points']}
            page.locator('#title').get_by_text(question, exact=True).wait_for()
            figure.locator('.canvas svg').wait_for()
            assert figure.locator('select').input_value() == kind
            if r.get('analysis', {}).get('eligible'):
                page.locator('#analysis strong').first.wait_for(timeout=30000)
            if focus:
                series = verify_market(page, chart, focus)
                if n == 2:
                    baseline = series
                    report['series_yi'] = [(mid, str(amount)) for mid, amount in series]
                assert series == baseline and not f.get('asc')
                row['orange_ranks'] = [i for i, (mid, _) in enumerate(series, 1) if mid in focus]
            else:
                assert not page.locator('.canvas svg.columns').count()
                expected = Decimal('12074642.20') if n == 1 else dict(baseline)['M06']
                assert amounts == {ids[0]: expected}
                assert ('华泰资产' if n == 1 else '招商基金') in figure.locator('.canvas svg[role="img"]').text_content()
            row['screenshot'] = f'turn-{n}.png'
            figure.screenshot(path=folder/row['screenshot'])
            if n == 3:
                insight = page.locator('#analysis').inner_text()
                row['insight'] = insight
                print('AI', insight[:220], flush=True)
                page.locator('#answer').screenshot(path=folder/'switch.png')
                assert '易方达基金' in page.locator('#summary').inner_text()
                assert 'AI 解读' in insight and '易方达基金' in insight and '5/22' in insight, insight
                assert '3325.99' in insight.replace(',', ''), insight
            row['passed'] = True
        report['passed'] = True
    finally:
        (folder/'check.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, choices=range(8230, 8250))
    args = parser.parse_args()
    out = SRC.parent/'acceptance/context221/browser'
    out.mkdir(parents=True, exist_ok=True)
    service.LOG = out/'analysis-audit.jsonl'
    run(out, live=True, base=f'http://127.0.0.1:{args.port}/' if args.port else None, action=check)
