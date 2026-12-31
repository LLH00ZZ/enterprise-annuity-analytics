"""Regression benchmark for multi-turn manager focus. No answer mocks in live mode.

python src/verification/live_context221.py --offline
python src/verification/live_context221.py --repeat 3 --workers 3
python src/verification/live_context221.py --cases original,append --repeat 2
"""
import argparse
import io
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from decimal import Decimal
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
if __name__ == '__main__' and not __package__:
    sys.path.insert(0, str(SRC))
from verification.bench215_cases import Ledger, DB, digest, dump, FIELDS
from verification.panel import application, ad, key

OUT = SRC.parent / 'acceptance' / 'context221'
SCALE = 'assets_yi'
SHARE = 'share_pct'
COUNT = 'portfolio_count'
RET = 'return_pct'
FI = 'SINGLE/FI/YTD'
EQ = 'SINGLE/EQ/YTD'


def ask(question, focus='', *, ids='', metric=SCALE, q='2025Q3', asc=False, basis='', chart=None):
    return dict(question=question, ids=ids.split(), focus_ids=focus.split(), metric=metric,
                period=q, asc=asc, basis=basis, chart=chart or ('card' if ids else 'bar'))


# Each case is an isolated session. The expected state is never included in the request.
CASES = {
    'original': [
        ask('华泰资产在 2025Q3 打理的年金有多少万元，能帮忙看下吗？', ids='M12', metric='assets_wan'),
        ask('同一季度，把全行业各投管人的管理规模按从高到低画成柱状图，单位用亿元', 'M12'),
        ask('那易方达表现怎么样？', 'M04'),
        ask('招商基金呢？', 'M06'),
    ],
    'append': [
        ask('把2025Q3各家投管人的管理规模画成降序柱状图，单位亿元，用橙色突出南方基金。', 'M03'),
        ask('把嘉实也用同一种颜色标出来，南方的标记留着。', 'M03 M05'),
        ask('南方不用再强调了，嘉实照旧，榜单上所有的公司都保留。', 'M05'),
        ask('现在我只想看它自己那一个数字，其他公司先收起来。', ids='M05'),
    ],
    'measure': [
        ask('2025Q4全行业的管理规模，按亿元从高到低画成柱状图，重点关注易方达基金。', 'M04', q='2025Q4'),
        ask('这张图把金额换为市场份额，其余不动。', 'M04', metric=SHARE, q='2025Q4'),
        ask('把镜头转到博时基金，它在这张图上的位置如何？', 'M08', metric=SHARE, q='2025Q4'),
        ask('往前挪一个季度，仍看这张份额榜。', 'M08', metric=SHARE),
    ],
    'ascending': [
        ask('2025Q2所有投管人的管理规模，按亿元从小到大排成柱状图，标记平安养老。', 'M13', q='2025Q2', asc=True),
        ask('要是换作国寿养老，落在什么位置？', 'M19', q='2025Q2', asc=True),
        ask('保持现在的顺序和单位，换到2025年第三季度看看。', 'M19', asc=True),
        ask('只报它在全市场的份额，单列这一家就行。', ids='M19', metric=SHARE),
    ],
    'returns': [
        ask('2026Q3单一计划固定收益类当年累计收益率，所有投管人按从高到低画成柱状图，重点看招商基金。', 'M06', metric=RET, q='2026Q3', basis=FI),
        ask('那华夏基金在同类里表现如何？', 'M02', metric=RET, q='2026Q3', basis=FI),
        ask('同一份全行业对比，只把固收改为含权益类，仍然关注它。', 'M02', metric=RET, q='2026Q3', basis=EQ),
        ask('沿用刚才的口径，单独查易方达基金，别的机构都不用列了。', ids='M04', metric=RET, q='2026Q3', basis=EQ),
    ],
    'single': [
        ask('招商基金2025年第三季度的管理规模是多少亿元？', ids='M06'),
        ask('易方达呢？', ids='M04'),
        ask('它那时候一共管理着多少个组合？', ids='M04', metric=COUNT),
        ask('改查华泰资产2025年第四季度的全部组合数。', ids='M12', metric=COUNT, q='2025Q4'),
    ],
    'clear': [
        ask('列出2025年第三季度各投管人的全部组合数，按数量降序画柱状图，突出富国基金。', 'M07', metric=COUNT),
        ask('榜单保持原样，我更想知道中信证券处在什么水平。', 'M11', metric=COUNT),
        ask('不用强调任何一家了，全图统一颜色就好。', metric=COUNT),
    ],
}

# A second set written after tuning the initial conversations. No test question,
# expected decision or reference value is injected into the planner's prompt.
HOLDOUT = {
    'different_wording': [
        ask('2025Q3做一张各投资管理人年金管理规模的柱形图，亿元显示，大的放左边。把长江养老标出来。','M18'),
        ask('好，换一个观察对象。中金公司放在这个队伍里算什么水平？','M10'),
        ask('关注的那家不动，纵轴能改成组合数量吗？','M10',metric=COUNT),
        ask('现在把其他行都收掉，只展示中金公司的组合数量。',ids='M10',metric=COUNT),
    ],
    'carry_two': [
        ask('2025年第三季度，按市场份额从高到低给所有投管人画柱状图，点亮一下国泰基金。','M15',metric=SHARE),
        ask('也把银华基金圈进来吧，原来的别去掉。','M15 M09',metric=SHARE),
        ask('改看下一季度的市场份额，两处标记和整张榜单都要。','M15 M09',metric=SHARE,q='2025Q4'),
        ask('把国泰那根恢复成普通颜色，银华仍然醒目。','M09',metric=SHARE,q='2025Q4'),
    ],
    'scope_change': [
        ask('先单独报一下2025年三季度太平养老管的企业年金折合多少亿元。',ids='M14'),
        ask('同口径看看人保养老。',ids='M21'),
        ask('把这家公司放回同期全部机构的规模图里，柱子从高到低，橙色留给它。','M21'),
        ask('在这张图里，工银瑞信基金处于什么位置？','M16'),
        ask('改成2025Q4的数据，还是关注工银瑞信，按从低到高的顺序显示所有机构。','M16',asc=True,q='2025Q4'),
    ],
}


# Frozen after the final application change. Keep this independent of both
# development suites so reuse of their wording cannot inflate the blind score.
BLIND = {
    'new_scale': [
        ask('请把2026年一季度所有投管人的企业年金管理规模做成柱状图，从高往低排，以亿元为单位。我主要看建信养老金。','M20',q='2026Q1'),
        ask('这次轮到新华养老，放在同行里它算什么水平？','M22',q='2026Q1'),
        ask('把新华养老和太平养老两根柱子都点亮，其他柱子也别藏。','M22 M14',q='2026Q1'),
        ask('如果仅保留太平养老自己的数字呢？',ids='M14',q='2026Q1'),
    ],
    'new_return': [
        ask('比较一下2025Q4行业内每家投管人的单一计划含权益类当年累计收益率，高的放左边画柱状图，给泰康资产做个记号。','M17',metric=RET,q='2025Q4',basis=EQ),
        ask('照这个标准，海富通基金交出的成绩如何？','M01',metric=RET,q='2025Q4',basis=EQ),
        ask('原来的关注对象不动，把这张全行业对照图切到单一计划固定收益类，仍看当年累计。','M01',metric=RET,q='2025Q4',basis=FI),
        ask('我只需要海富通基金这一个结果，同行可以收起来了。',ids='M01',metric=RET,q='2025Q4',basis=FI),
    ],
}


def reference(db, case):
    """Use the read-only ledger, independently of the application query code."""
    groups = db.group(case['metric'], case['period'], ' '.join(case['ids']) or '*', case['basis'])
    assert len(groups) == 1
    lookup = {r['actor']: r for r in groups[0]['rows']}
    assert len(lookup) == (len(case['ids']) or 22) and set(case['focus_ids']) <= lookup.keys()
    return lookup


def accurate(actual, expected, metric):
    if actual is None or expected is None:
        return actual is expected
    # The service publishes percentages at 6 decimals, whereas the oracle uses Decimal.
    tolerance = Decimal('0.0000005') if metric == SHARE else 0
    return abs(Decimal(str(actual)) - Decimal(str(expected))) <= tolerance


def check(r, case, ref):
    """Grade the final user-visible choice, the SQL rows and every plotted point."""
    groups, charts = r.get('groups', []), r.get('charts', [])
    actual = dict(status=r.get('status'), focus_ids=r.get('focus_ids', []),
                  groups=len(groups), metrics=[g['filters']['metric'] for g in groups],
                  charts=[c['kind'] for c in charts])
    issues = []
    if actual['status'] != 'ok' or r.get('partial'):
        issues.append('未返回完整结果')
    if not r.get('planning_summary', {}).get('state_committed'):
        issues.append('上下文未提交')
    if actual['focus_ids'] != case['focus_ids']:
        issues.append('关注机构')
    if groups:
        p = groups[0]['filters']
        actual.update(ids=p['ids'], period=p['end'], asc=p.get('asc', False), rows=len(groups[0]['rows']),
                      basis='/'.join(p[k] for k in ('plan','category','kind') if k in p))
        for k, label in [('ids','查询范围'), ('period','季度'), ('basis','收益口径')]:
            if actual[k] != case[k]:
                issues.append(label)
        if not case['ids'] and actual['asc'] != case['asc']:
            issues.append('方向')
        if p['start'] != case['period']:
            issues.append('起始季')
    metric = case['metric']
    if actual['metrics'] != [metric]:
        issues.append('指标')
    if actual['charts'] != [case['chart']] or r.get('table_only'):
        issues.append('图型')
    if actual['metrics'] != [metric] or len(charts) != 1:
        return actual, issues
    c = charts[0]
    if c.get('focus_ids', []) != case['focus_ids']:
        issues.append('图表高亮')
    if (c['unit'], c['periods'], c['field']) != (FIELDS[metric][1], [case['period']], metric):
        issues.append('图表口径')
    for label, items, keys in [('明细', groups[0]['rows'], ('manager_id','report_q',metric,'record_id')),
                               ('绘图', c['points'], ('actor','q','value','record'))]:
        mid, quarter, value, record = keys
        if len(items) != len(ref) or {x[mid] for x in items} != ref.keys():
            issues.append(label+'机构覆盖')
            continue
        numeric = []
        for x in items:
            row = ref[x[mid]]
            if (x[quarter] != row['q'] or x[record] != row['record'] or
                    not accurate(x[value], row['values'][metric], metric)):
                issues.append(label+'数据或来源 '+x[mid])
                break
            if label == '明细':
                if metric != COUNT and x.get('rank') != row.get('rank'):
                    issues.append('排名 '+x[mid])
                    break
                if metric == RET and (x['return_pct_status'], x['valid_count']) != (row['status'], row['valid_count']):
                    issues.append('收益状态或样本数 '+x[mid])
                    break
            if x[value] is not None:
                numeric.append(Decimal(str(x[value])))
        if numeric != sorted(numeric, reverse=not case['asc']):
            issues.append(label+'排序')
    return actual, issues


class Volatile:
    def open(self, *args, **kwargs):
        return io.StringIO()


def evaluate(app, core, name, iteration, cases, refs):
    sid, rev, records = key(), 0, []
    with app.test_client() as client:
        for i, (case, ref) in enumerate(zip(cases, refs), 1):
            start = time.monotonic()
            rec = dict(case=name, iteration=iteration, turn=i, expected=case, passed=False,
                       planner_ok=False, issues=[])
            try:
                r = client.post('/api/ask', json=dict(question=case['question'], session_id=sid,
                    expected_revision=rev, client_request_id=key())).get_json() or {}
                rev = r.get('revision', rev)
                tr = core.audit.get(r.get('request_id'), {})
                events = [e for e in tr.get('events', []) if e.get('stage') in ('v3_plan','v3_repair')]
                proposal = tr.get('proposal') or {}
                rec.update(status=r.get('status'), main_queries=tr.get('main_queries'), reused=tr.get('reused', []),
                           validation_errors=tr.get('validation_errors',[]),decision=tr.get('population_decision'),
                           action=tr.get('context_action'),models=[e.get('model') for e in events],
                           answer=r.get('answer','')[:115],shapes=tr.get('bad_shapes',[]),
                           proposal={k:proposal[k] for k in ('route','op','ids','focus_ids','metrics','basis','view',
                                      'time','asc','action','intent','scope','top','negative','periods') if k in proposal},
                           calls=[[e['stage'],e.get('http')] for e in events],
                           planner_ok=any(e.get('http') == 200 for e in events) and not tr.get('plan_failure'))
                rec['actual'], rec['issues'] = check(r, case, ref)
                if not rec['planner_ok']:
                    rec['issues'].append('缺少成功的模型规划调用')
                rec['passed'] = not rec['issues']
            except Exception as exc:
                rec['issues'].append(type(exc).__name__)
            rec['ms'] = round((time.monotonic()-start)*1000)
            records.append(rec)
            print(iteration, name, i, 'OK' if rec['passed'] else rec['issues'],
                  rec.get('actual', {}), rec['ms'], flush=True)
    return records


def report(folder, records, cases, repeat):
    summary = dict(turns=len(records), passed=sum(x['passed'] for x in records),
                   planner_ok=sum(x['planner_ok'] for x in records),
                   api_calls=sum(len(x.get('calls',[])) for x in records),
                   retried_turns=sum(len(x.get('calls',[]))>1 for x in records),
                   read_timeouts=sum(x.get('validation_errors',[]).count('ReadTimeout') for x in records),
                   single_call_pass=sum(x['passed'] and len(x.get('calls',[]))==1 for x in records),
                   repairs=sum(any(stage=='v3_repair' for stage,_ in x.get('calls',[])) for x in records),
                   sessions=len(cases)*repeat, complete=0, stable=0, unique_turns=sum(map(len,cases.values())), cases={})
    for name, turns in cases.items():
        group = [r for r in records if r['case'] == name]
        complete = sum(sum(r['passed'] for r in group if r['iteration']==i)==len(turns) for i in range(1,repeat+1))
        by_turn = [sum(r['passed'] for r in group if r['turn']==i) for i in range(1,len(turns)+1)]
        summary['complete'] += complete
        summary['stable'] += by_turn.count(repeat)
        summary['cases'][name] = dict(complete=complete, passed_by_turn=by_turn)
    dump(folder/'summary.json',summary)
    dump(folder/'failures.json',[r for r in records if not r['passed']])
    print(folder, json.dumps(summary,ensure_ascii=False),flush=True)
    return int(summary['turns'] != summary['passed'])


def main():
    parser = argparse.ArgumentParser(description='多轮对话与图表关注机构验收')
    parser.add_argument('--repeat',type=int,default=3,choices=range(1,11))
    parser.add_argument('--workers',type=int,default=3,choices=range(1,4))
    parser.add_argument('--cases',help='逗号分隔 ' + ','.join({**CASES,**HOLDOUT,**BLIND}))
    parser.add_argument('--suite',choices=['initial','holdout','all','blind'],default='initial')
    parser.add_argument('--run-id',default=datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    parser.add_argument('--offline',action='store_true',help='仅检查 SQLite 期望值，不调用模型')
    args = parser.parse_args()
    suite={'initial':CASES,'holdout':HOLDOUT,'all':{**CASES,**HOLDOUT},'blind':BLIND}[args.suite]
    names = args.cases.split(',') if args.cases else list(suite)
    if not re.fullmatch('[A-Za-z0-9_-]{1,48}',args.run_id) or set(names)-suite.keys():
        parser.error('请检查题组及运行目录名称')
    cases = {name:suite[name] for name in names}
    db = Ledger()
    refs = {name:[reference(db, t) for t in turns] for name,turns in cases.items()}
    if args.offline:
        for name, items in refs.items():
            print(name, [len(x) for x in items])
        return 0
    folder = OUT / args.run_id
    folder.mkdir(parents=True,exist_ok=False)
    dump(folder/'run.json',dict(cases=cases,db_sha256=digest(DB),repeat=args.repeat,workers=args.workers))
    from planning import coordinator
    from insight import service
    coordinator.LOG = service.LOG = Volatile()
    app,_ = application(ad.configured(True),True,planner_strategy='v3')
    core = app.extensions['planning']
    core.inner.capture = True
    records = []
    try:
        with ThreadPoolExecutor(args.workers) as pool, (folder/'results.jsonl').open('x',encoding='utf8') as f:
            for n in range(1,args.repeat+1):
                jobs = [pool.submit(evaluate,app,core,name,n,turns,refs[name]) for name,turns in cases.items()]
                for job in as_completed(jobs):
                    for row in job.result():
                        records.append(row)
                        f.write(json.dumps(row,ensure_ascii=False)+'\n')
                    f.flush()
    finally:
        core.close()
    return report(folder, records, cases, args.repeat)


if __name__ == '__main__':
    sys.exit(main())
