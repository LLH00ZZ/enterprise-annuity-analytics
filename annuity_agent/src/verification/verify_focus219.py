"""Replay public performance questions through v3, grading against read-only SQLite.

python src/verification/verify_focus219.py --offline
python src/verification/verify_focus219.py --repeat 3 --workers 2
python src/verification/verify_focus219.py --cases original,follow --repeat 2
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from decimal import Decimal as D
from pathlib import Path
import argparse
import json
import re
import sys
import time

SRC = Path(__file__).resolve().parents[1]
if __name__ == '__main__' and not __package__:
    sys.path.insert(0, str(SRC))
from verification.bench215_cases import Ledger, DB, digest, dump

OUT = SRC.parent / 'acceptance' / 'focus219'
PERIOD = '2026Q1:2026Q3'
YTD = '*/*/YTD'
SF = 'SINGLE/FI/YTD'
CE = 'COLLECTIVE/EQ/YTD'


def turn(question, focus='', ids='*', scope=YTD, period=PERIOD, **options):
    return dict(question=question, focus=focus.split(), ids=ids, scope=scope, period=period, **options)


CASES = {
    'original': [turn('算一下各投管人2026年Q1到Q3的收益率，以及易方达在各投管人中的排名',
                      'M04', optional_rolling=True)],
    'rephrase': [turn('2026Q1至2026Q3，各家投管人的当年累计回报率都列出来，重点看看华夏基金每季排第几。',
                      'M02')],
    'follow': [
        turn('把2026年Q1到Q3全行业各投管人的当年累计收益率列出来，重点分析易方达的同类排名。',
             'M04'),
        turn('那重点看招商基金呢？', 'M06'),
        turn('只看招商基金的单一计划固定收益类当年累计收益率。', ids='M06', scope=SF),
    ],
    'specific': [turn('列出所有投管人2025Q2到2025Q4集合计划含权益类当年累计收益率，特别关注南方基金的排名。',
                      'M03', scope=CE, period='2025Q2:2025Q4')],
    'single': [turn('易方达基金2026Q3单一计划固定收益类当年累计收益率在各投管人中排名第几？',
                    ids='M04', scope=SF, period='2026Q3')],
    'industry': [turn('列出全部投管人2026Q1至2026Q3各季度的当年累计收益率和同类排名，按计划和组合类别分别列示。')],
    'pair': [turn('比较易方达基金和招商基金2026Q3集合计划含权益类当年累计收益率。',
                  ids='M04 M06', scope=CE, period='2026Q3')],
    'one_period': [turn('2026Q3全行业各投管人单一计划固定收益类当年累计收益率是多少？重点看嘉实基金的排名。',
                        'M05', scope=SF, period='2026Q3')],
    'two_focus': [turn('2026年前三季度，列一下各家投管人的集合计划含权益类当年累计收益率，标出易方达和招商基金各季的排名。',
                       'M04 M06', scope=CE)],
    'cross_year': [turn('把2025Q4至2026Q2全行业各投管人的单一计划固定收益类当年累计收益率放在一起，重点看招商基金的名次。',
                        'M06', scope=SF, period='2025Q4:2026Q2')],
    'single_path': [turn('易方达基金2026Q1到Q3单一计划含权益类的当年累计收益率和同类排名分别是多少？',
                         ids='M04', scope='SINGLE/EQ/YTD', path=True)],
}


class Mismatch(ValueError):
    """Public, fixed diagnostic messages safe to publish."""


def require(test, reason):
    if not test:
        raise Mismatch(reason)


def expected(db, case):
    """Compare every manager-quarter-plan-category-window, including missing returns."""
    groups = db.group('return_pct', case['period'], case['ids'], case['scope'])
    extra = db.group('return_pct', case['period'], case['ids'], '*/*/ROLL3_CUM') if case.get('optional_rolling') else []
    def index(gs):
        return {(g['key'].split('/', 1)[1], r['q'], r['actor']): r for g in gs for r in g['rows']}
    primary, optional = index(groups), index(extra)
    require(primary and (case['ids'] != '*' or len({k[2] for k in primary}) == 22), '基准机构名单异常')
    require(all(any(k[2] == m and row['status'] == 'VALID' for k, row in primary.items())
                for m in case['focus']), '重点机构基准缺少有效收益')
    return primary, optional


def verify_rows(case, baseline, r):
    require(r.get('status') == 'ok', '查询状态异常')
    require((r.get('focus_ids') or []) == case['focus'], '重点机构不符合预期')
    primary, optional = baseline
    observed = {}
    for g in r.get('groups', []):
        p = g['filters']
        require(p['metric'] in ('return_pct', 'performance_rank'), '指标不符')
        dims = '/'.join(p[k] for k in ('plan', 'category', 'kind'))
        for x in g['rows']:
            k = (dims, x['report_q'], x['manager_id'])
            require(k not in observed, '重复行')
            observed[k] = x
    target = primary | optional if optional.keys() & observed.keys() else primary
    require(observed.keys() == target.keys(), f'范围或口径不符，缺 {len(target.keys()-observed.keys())}，多 {len(observed.keys()-target.keys())}')
    for key, ref in target.items():
        x = observed[key]
        require(x['record_id'] == ref['record'] and x['return_pct_status'] == ref['status'], '记录来源或缺失原因不符')
        require(x.get('rank') == ref.get('rank'), '同类排名错误')
        if ref['status'] == 'VALID':
            require(D(str(x['return_pct'])) == D(ref['values']['return_pct']), '收益率数值错误')
            require(x['valid_count'] == ref['valid_count'], '排名分母错误')
        else:
            require(x.get('return_pct') is None and x.get('rank') is None, '缺失值被当作有效值')
    grid = r.get('return_overview')
    if grid:
        as_rows = {('/'.join(t[k] for k in ('plan','category','kind')), t['report_q'], t['manager_id']): t for t in grid['items']}
        require(len(as_rows) == len(grid['items']) and as_rows.keys() == target.keys(), '收益总览缺项或重复')
        for key, x in observed.items():
            t = as_rows[key]
            require((t['value'], t['rank'], t['status']) == (x['return_pct'], x['rank'], x['return_pct_status']), '总览值与明细不符')


def verify_analysis(case, primary, ai):
    claims = ai.get('claims') or []
    require(ai.get('analysis_status') in ('ready', 'fallback') and claims, '洞察未返回')
    for c in claims:
        require(c.get('evidence'), '缺少事实引用')
        for eid in c['evidence']:
            keys = ai.get('evidence', {}).get(eid, {}).get('source_keys', [])
            require(keys and all(ai.get('extra_sources', {}).get(k) for k in keys), '缺少字段证据')
    for mid in (case['ids'].split() if case.get('path') else case['focus']):
        rows = {key: x for key, x in primary.items() if key[2] == mid and x['status'] == 'VALID'}
        who = next(iter(rows.values()))['name']
        texts = [re.sub(r'\s+', '', c['text']) for c in claims if who in c['text']]
        require(texts, '洞察未提到重点机构')
        def covered(dim, text):
            # Inspect only this institution's sentence in a multi-focus claim.
            text=text.split(who,1)[1]
            if len(case['focus'])>1:text=text.split('。',1)[0]
            seq = [x for key,x in rows.items() if key[0] == dim]
            if len(seq) != len({k[1] for k in rows}):
                return False
            for x in seq:
                value = f"{D(x['values']['return_pct']):.2f}%"
                segments = re.findall(x['q']+r'((?:(?!20\d\dQ\d).)*)', text)
                rank = f"{x['rank']}/{x['valid_count']}"
                if not any(re.search(r'(?<![\d.\-])'+re.escape(value), part)
                           and re.search(r'(?<!\d)'+rank+r'(?!\d)', part) for part in segments):
                    return False
            return True
        require(any(covered(dim, text) for dim in {k[0] for k in rows} for text in texts),
                '重点机构缺少同一口径逐季收益率或逐季排名')


def run(args, cases, oracle):
    from planning import coordinator, adapter
    from planning.memory import key
    from planning.webapp import application
    from insight import service
    folder = OUT / args.run_id
    folder.mkdir(parents=True, exist_ok=False)
    dump(folder / 'run.json', dict(cases=cases, db=digest(DB), repeat=args.repeat, workers=args.workers))
    coordinator.LOG = folder / 'query-audit.jsonl'
    service.LOG = folder / 'insight-audit.jsonl'
    adapter.srv.OUT = folder
    app, _ = application(adapter.configured(True), True, planner_strategy='v3')
    core = app.extensions['planning']
    core.inner.capture = True

    def job(name, iteration):
        out = []
        with app.test_client() as c:
            sid, rev = key(), 0
            for i, case in enumerate(cases[name]):
                rec = dict(case=name, iteration=iteration, turn=i+1, passed=False, strict=False)
                started = time.monotonic()
                try:
                    r = c.post('/api/ask', json=dict(session_id=sid, question=case['question'], expected_revision=rev,
                                                     client_request_id=key())).get_json() or {}
                    rev = r.get('revision', rev)
                    trace = core.audit.get(r.get('request_id'), {})
                    rows = [x for g in r.get('groups', []) for x in g['rows']]
                    events = trace.get('events', [])
                    rec.update(query_ms=round((time.monotonic()-started)*1000), status=r.get('status'),
                               focus=r.get('focus_ids', []), actors=len({x['manager_id'] for x in rows}),
                               periods=sorted({x['report_q'] for x in rows}), rows=len(rows),
                               valid=sum(x.get('return_pct_status') == 'VALID' for x in rows),
                               queries=trace.get('main_queries'), reused=len(trace.get('reused', [])),
                               first_proposal_ok=any(e.get('stage') == 'v3_plan' and e.get('http') == 200 for e in events),
                               planner_ok=any(e.get('stage') in ('v3_plan','v3_repair') and e.get('http') == 200 for e in events)
                                     and not trace.get('plan_failure'))
                    ai = {}
                    if r.get('analysis', {}).get('eligible'):
                        ai = c.post('/api/insight', json=dict(session_id=sid, request_id=r['request_id'],
                                                              data_version=r['data_version'], trigger='auto')).get_json() or {}
                    rec.update(analysis=ai.get('analysis_status'), origin=ai.get('origin'),
                               claims=[x['text'] for x in ai.get('claims', [])])
                    verify_rows(case, oracle[name][i], r)
                    rec['rows_ok'] = True
                    verify_analysis(case, oracle[name][i][0], ai)
                    rec['passed'] = True
                    rec['strict'] = rec['planner_ok'] and rec['analysis'] == 'ready' and rec['origin'] == 'model_verified'
                except Mismatch as exc:
                    rec['issue'] = str(exc)
                except Exception as exc:
                    rec['issue'] = type(exc).__name__
                rec['total_ms'] = round((time.monotonic()-started)*1000)
                out.append(rec)
        return out

    all_rows = []
    try:
        with ThreadPoolExecutor(args.workers) as workers, (folder / 'results.jsonl').open('x', encoding='utf8') as f:
            for n in range(1, args.repeat + 1):
                for future in as_completed([workers.submit(job, name, n) for name in cases]):
                    for rec in future.result():
                        all_rows.append(rec)
                        f.write(json.dumps(rec, ensure_ascii=False)+'\n')
                        f.flush()
                        print(n, rec['case'], rec['turn'], rec.get('status'), rec.get('rows'), rec.get('focus'),
                              'strict' if rec['strict'] else 'fallback' if rec['passed'] else rec.get('issue'), flush=True)
    finally:
        core.close()
    summary = dict(turns=len(all_rows), passed=sum(x['passed'] for x in all_rows),
                   strict=sum(x['strict'] for x in all_rows), results_sha256=digest(folder / 'results.jsonl'))
    dump(folder / 'summary.json', summary)
    print(folder, summary)
    return int(summary['strict'] != summary['turns'])


def main():
    parser = argparse.ArgumentParser(description='多轮收益率与全行业重点机构验收')
    parser.add_argument('--offline', action='store_true', help='仅建立独立 SQLite 期望值，不联网')
    parser.add_argument('--repeat', type=int, default=2)
    parser.add_argument('--workers', type=int, default=2)
    parser.add_argument('--run-id', default=datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    parser.add_argument('--cases', help='逗号分隔题组名称，默认全部')
    args = parser.parse_args()
    if not re.fullmatch('[A-Za-z0-9_-]{1,48}', args.run_id) or not (1 <= args.repeat <= 10 and 1 <= args.workers <= 4):
        parser.error('请使用合法运行编号、1–10 遍与 1–4 并发')
    names = args.cases.split(',') if args.cases else list(CASES)
    if not names or set(names) - set(CASES):
        parser.error('可选题组 ' + ','.join(CASES))
    cases = {k:CASES[k] for k in names}
    db = Ledger()
    oracle = {name: [expected(db, case) for case in qs] for name, qs in cases.items()}
    if args.offline:
        for name, groups in oracle.items():
            print(name, [(len(o), len(e)) for o,e in groups])
        return 0
    return run(args, cases, oracle)


if __name__ == '__main__':
    sys.exit(main())

