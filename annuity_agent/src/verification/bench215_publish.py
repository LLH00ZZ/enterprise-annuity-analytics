"""Generate offline HTML and traceable Markdown / CSV from one immutable benchmark run."""
from pathlib import Path
from collections import Counter
from statistics import median
from .bench215_cases import OUT, FIELDS, PLANS, CATEGORIES, KINDS, NATIONAL, MISSING, label, digest, dump, load
from .bench215 import require, snapshot, classify
import csv, json, re, math

def pct(v,n):
    return f'{v}/{n}（{100*v/n:.1f}%）' if n else '—'
def p95(xs):
    return sorted(xs)[math.ceil(len(xs)*.95)-1] if xs else None
def issue(x):
    if not x['passed']:return x['issue']
    if x['strict']:return ''
    z=[]
    if x['api_problem']:z.append('调用异常或模型回退')
    if x.get('insight')=='fallback':z.append('解读回退到已核验事实')
    return '、'.join(z)
def summarize(data,rows,run):
    count=lambda key:sum(r[key] for r in rows)
    records=len(rows);reps=run['repeat'];cases=data['cases']
    conv=len(cases)*reps;turns=sum(len(c['turns']) for c in cases)
    require(records==turns*reps,'轮次不齐')
    def all_pass(keys):
        return len({tuple(r[k] for k in keys) for r in rows})-len({tuple(r[k] for k in keys) for r in rows if not r['passed']})
    def success(rs):
        return dict(total=len(rs),passed=sum(r['passed'] for r in rs),strict=sum(r['strict'] for r in rs))
    times=[r['query_ms'] for r in rows]
    ai=[r['insight_ms'] for r in rows if r['insight_ms'] is not None]
    per=[dict(id=c['id'],title=c['title'],topic=c['topic'],**success([r for r in rows if r['case']==c['id']])) for c in cases]
    grouped=[dict(topic=t,**success([r for r in rows if r['case'] in {c['id'] for c in cases if c['topic']==t}]))
             for t in dict.fromkeys(c['topic'] for c in cases)]
    per_rep=[success([r for r in rows if r['rep']==n]) for n in range(1,reps+1)]
    models=Counter(e.get('model') for r in rows for e in r['events'] if e.get('model'))
    return dict(cases=len(cases),turns=turns,repeats=reps,total=records,passed=count('passed'),strict=count('strict'),
        whole=all_pass(('case','rep')),conversations=conv,stable=all_pass(('case','turn')),
        strict_whole=conv-len({(r['case'],r['rep']) for r in rows if not r['strict']}),
        first=success([r for r in rows if r['turn']==1]),follow=success([r for r in rows if r['turn']>1]),
        scope=success([r for r in rows if r['case'] in ('Q01','Q02','Q03','Q04')]),
        broad=success([r for r in rows if sum(g['key'].startswith('return_pct/') for g in cases[int(r['case'][1:])-1]['turns'][r['turn']-1]['groups'])>1]),
        reject=success([r for r in rows if cases[int(r['case'][1:])-1]['turns'][r['turn']-1].get('reject')]),
        query_p50_ms=median(times),query_p95_ms=p95(times),insight_p50_ms=median(ai) if ai else None,insight_p95_ms=p95(ai),
        analysis=len(ai),online=sum(r['insight']=='ready' for r in rows),fallback=sum(r['insight']=='fallback' for r in rows),
        errors=count('api_problem'),api_exceptions=sum(bool(e.get('error')) for r in rows for e in r['events']),
        model_requests=dict(models),repairs=sum(e.get('stage')=='v3_repair' for r in rows for e in r['events']),
        per_case=per,per_topic=grouped,per_repeat=per_rep,
        failed=[dict(case=r['case'],turn=r['turn'],rep=r['rep'],question=r['question'],reason=issue(r))
                for r in rows if not r['strict']])
def source_for(g,x):
    src=next((s for s in g['sources'] if s['record_id']==x['record_id']),{})
    part=src.get('report_id','未定位')
    if src.get('page'):part+=f" 第{src['page']}页"
    if src.get('table_no'):part+=f" 表{src['table_no']}"
    return part
def flat(groups):
    for g in groups:
        metric=g['key'].split('/')[0]
        fields=NATIONAL if metric=='overview' else [metric]
        for r in g['rows']:
            for f in fields:
                unit=FIELDS.get(f,('',''))[1];v=r.get(f)
                status=MISSING.get(r.get('return_pct_status'),'缺失')
                value=str(v)+unit if v is not None else status
                name=FIELDS[f][0] if metric=='overview' else label(g['key'])
                rank=f"{r['rank']}/{r['valid_count']}" if r.get('rank') and r.get('valid_count') else ''
                yield [r['report_q'],r.get('name','全国'),name,value,rank,source_for(g,r)]
def export_csv(path,answers):
    def safe(x):
        # Avoid Excel interpreting user-authored text as a formula.
        return "'"+x if isinstance(x,str) and re.match(r'^\s*[=+\-@]',x) else x
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['场景编号','主题','演示重点','遍次','轮次','用户原问','系统原答','AI 解读','业务通过','严格通过','问题说明','问数毫秒','解读毫秒','结果与来源'])
        for c in answers:
            for t in c['turns']:
                for r in t['runs']:
                    evidence='\n'.join(' · '.join(z for z in line if z) for line in flat(r['groups']))
                    w.writerow([safe(x) for x in [c['id'],c['title'],c['check'],r['rep'],r['turn'],r['question'],r['answer'],
                        '\n'.join(claim['text'] for claim in r['claims']),'是' if r['passed'] else '否',
                        '是' if r['strict'] else '否',issue(r),r['query_ms'],r['insight_ms'],evidence]])
def md(path,answers,s,run,run_id):
    def result(x):return pct(x['passed'],x['total'])
    lines=['# 企业年金问数系统演示题库与真实回答','',
       '[离线演示页](index.html) · [逐轮 CSV](answers.csv) · [实测 JSON](answers.json) · [汇总指标](summary.json) · [冻结问题和答案](frozen.json)','',
       f"这次测试在同一版程序和 SQLite 上运行了 {s['cases']} 组四轮对话，共 {s['turns']} 个问句。每组独立运行 {s['repeats']} 遍，合计 {s['conversations']} 段会话、{s['total']} 轮。先冻结题目和独立参考值，再通过 Flask 的问数、解读接口实际调用已配置的模型。",'',
       '## 演示顺序','',
       '1. 先打开离线演示页，默认是 Q01 的招商基金原问。点击“复制问题”可到实际系统逐轮提交。每换一个题组，先在问数系统新建对话。',
       '2. 推荐依次演示 Q01、Q07、Q10 和 Q11，分别展示收益总览、比较顺序、经营分析和跨年收益率限制。Q12 解释为什么无有效样本不能填零。',
       '3. 演示离线时，可用左右键切换轮次、下拉菜单切换实测遍次。页面内的条形图根据保存的实际结果绘制，数据不会随数据库更新。','',
       '## 评测结果','',
       '| 指标 | 实测 |','|---|---:|',
       f"| 业务通过 | {result(s)} |",f"| 严格通过 | {pct(s['strict'],s['total'])} |",
       f"| 首轮通过 | {result(s['first'])} |",f"| 追问通过 | {result(s['follow'])} |",
       f"| 四轮全部通过 | {pct(s['whole'],s['conversations'])} |",f"| 同问各遍均通过 | {pct(s['stable'],s['turns'])} |",
       f"| 收益总览相关的四组对话 | {result(s['scope'])} |",f"| 缺省条件下直接展开多个收益口径 | {result(s['broad'])} |",
       f"| 需说明边界的问句 | {result(s['reject'])} |",
       f"| 问数耗时 P50 / P95 | {s['query_p50_ms']} / {s['query_p95_ms']} 毫秒 |",
       f"| 解读耗时 P50 / P95 | {s['insight_p50_ms']} / {s['insight_p95_ms']} 毫秒 |",
       f"| 在线解读完成 / 发起 | {s['online']}/{s['analysis']} |",
       f"| 问数调用异常或回退轮次 / 解读回退次数 | {s['errors']} / {s['fallback']} |",'',
       '业务通过要求返回正确机构、顺序、季度、口径和数据，保留来源及缺失状态。有明确比较、作图、拒答或解释要求的问句另设断言。有效解读应绑定可核验事实。严格通过还要求未记录问数模型异常或回退，且发起的解读在线完成。定向修复后若正常完成且没有调用异常，仍可严格通过。问数用时单独计量，不含模型解读、浏览器绘图和文稿导出。','',
       '采用同一数据库独立读取全国、管理规模与投资业绩记录。按当季全体投管人管理规模合计复算份额，排名为比该机构数值高的机构数加一，同业中位数剔除本机构。收益率保留原始披露及其所属期间。收益表中当年累计与近三年累计不能相加。','',
       '这是用于演示和回归的固定业务题库。开发时可根据试跑结果修复问题，因此得分只描述本次覆盖的场景。系统文字和图表数据做结构化核对，不包含对每句话的人工审稿或桌面端排版评估。','',
       '### 分题组结果','', '| 编号 | 主题 | 业务通过 | 严格通过 |','|---|---|---:|---:|']
    for c in s['per_case']:
        lines.append(f"| {c['id']} | [{c['title']}](index.html#{c['id']}) | {c['passed']}/{c['total']} | {c['strict']}/{c['total']} |")
    lines+=['','### 失败和降级记录','']
    lines += [f"- {x['case']} 第 {x['rep']} 遍第 {x['turn']} 轮，{x['question']}　{x['reason']}。" for x in s['failed']] or ['本批未记录失败或降级。']
    lines+=['','### 数据版本与复跑','',
        f"运行批次 {run_id}，并发 {run['workers']} 组，会话内串行。程序指纹 {run['source'][:12]}，数据库指纹 {run['db'][:12]}，题库指纹 {run['frozen'][:12]}。",
        '', '在项目的 src 目录使用现有 Python 环境运行。联网回放会使用内部模型额度，目录名请换成未用过的名称。第二条命令只使用已完成的本地记录，会重新生成本目录的展示文件。','',
        '~~~powershell',"$py = (Resolve-Path '../../environment/.venv/Scripts/python.exe').Path",
        f"& $py -B -X utf8 -m verification.bench215 demo_new --repeat {run['repeat']} --workers {run['workers']}",
        '& $py -B -X utf8 -m verification.bench215 demo_new --publish','~~~','',
        '题目由 [bench215_cases.py](../../../src/verification/bench215_cases.py) 固定，评分见 [bench215.py](../../../src/verification/bench215.py)。frozen.json 和 frozen.sha256 需要保留。若改用新数据库，应建立独立题库并重新生成参考值。','',
        '## 逐题回答','',
        '以下展示第一遍的实际系统回答和解读。可在离线演示页查看第二遍及完整表格。CSV 和 JSON 同时保存各遍输出。排名在规模类问题中指管理规模排名，在收益问题中指同类有效样本排名。']
    for c in answers:
        lines+=['',f"### {c['id']}　{c['title']}",'',c['check'],'']
        for t in c['turns']:
            r=t['runs'][0]
            lines += [f"**第 {r['turn']} 轮　{r['question']}**",'']
            if issue(r):lines.extend([f"注意　{issue(r)}。",''])
            lines.extend(r['answer'].splitlines() or ['未返回文字回答。'])
            if r['claims']:lines+=['','AI 解读','']+['- '+x['text'] for x in r['claims']]
            rows=list(flat(r['groups']))
            if rows:
                lines+=['','| 报告季 | 对象 | 口径 | 数值 | 排名 | 来源 |','|---|---|---|---:|---:|---|']
                lines+=['| '+' | '.join(line)+' |' for line in rows]
            lines+=['']
    path.write_text('\n'.join(lines)+'\n','utf8')

def compile_answers(folder):
    data=snapshot();run=load(folder/'run.json');end=load(folder/'complete.json')
    require(digest(folder/'results.jsonl')==end['results'] and end['source']==run['source'],'运行文件完整性错误')
    require(digest(OUT/'frozen.json')==run['frozen'] and run['db']==data['db'],'题库或数据版本不一致')
    require([c['id'] for c in data['cases']]==run['cases'],'展示页要求完整题集')
    rows=[json.loads(t) for t in (folder/'results.jsonl').read_text('utf8').splitlines() if t.strip()]
    index={(r['case'],r['turn'],r['rep']):r for r in rows}
    require(len(index)==len(rows),'重复回放记录')
    out=[]
    for c in data['cases']:
        item=dict(id=c['id'],title=c['title'],check=c['check'],topic=c['topic'],turns=[])
        for i,t in enumerate(c['turns'],1):
            runs=[index[c['id'],i,n] for n in range(1,run['repeat']+1)]
            for r in runs:
                require(r['question']==t['question'],'问题与冻结版不符')
                if r['status']!='exception':
                    copy=r.copy();classify(t,copy)
                    require((r['passed'],r['strict'])==(copy['passed'],copy['strict']),'评分发生变化，需重新实测')
                r['explanation']=issue(r)
            item['turns'].append(dict(question=t['question'],runs=runs))
        out.append(item)
    summary=summarize(data,rows,run)
    summary.update(run=folder.name,source=run['source'],db=run['db'],frozen=run['frozen'],workers=run['workers'])
    return out,summary,run

def publish(folder,preview=False):
    out,s,run=compile_answers(folder)
    if not preview:
        require(run['repeat']>=2,'正式展示需至少两遍')
        require(s['model_requests'] and s['analysis']>0,'缺少真实接口调用证据')
    dest=OUT if not preview else folder/'draft'
    dest.mkdir(parents=True,exist_ok=True)
    clean=json.dumps(out,ensure_ascii=False,allow_nan=False)
    require(not re.search(r'https?://|[A-Z]:\\|bearer\s|api[_-]?key|sk-[A-Za-z0-9]{16}',clean,re.I),'展示记录含本机或内部连接信息')
    dump(dest/'answers.json',out);dump(dest/'summary.json',s)
    export_csv(dest/'answers.csv',out);md(dest/'README.md',out,s,run,folder.name)
    payload=dict(summary=s,cases=out,fields=FIELDS,plans=PLANS,categories=CATEGORIES,kinds=KINDS,missing=MISSING,preview=preview)
    js=json.dumps(payload,ensure_ascii=False,separators=(',',':'),allow_nan=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    html=Path(__file__).with_name('bench215_template.html').read_text('utf8').replace('__BENCH_DATA__',js)
    (dest/'index.html').write_text(html,'utf8')
    print(folder.name,'business',s['passed'],s['total'],'strict',s['strict'],'whole',s['whole'],'stable',s['stable'],'P95',s['query_p95_ms'])
    print('missed',[(r['case'],r['turn'],r['reason']) for r in s['failed']])
