"""Check the delivered evidence and produce a concise, repeatable acceptance report."""
import hashlib, json, re
from pathlib import Path
from .report_results import OUT, read, summarize, metric
from .roster import directory, prompt

ROOT=OUT.parent
SRC=ROOT/'src'
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def validate():
    files=[p for p in SRC.rglob('*.py') if all(not k.startswith('.') for k in p.relative_to(SRC).parts)]
    for p in files:
        compile(p.read_bytes(),str(p),'exec')
        assert not re.search(r'\d\d\.py$',p.name),p
    roster=directory()
    assert len(roster)==22 and len({x['full'] for x in roster})==22
    assert all(x['id'] in prompt() and x['full'] in prompt() and x['name'] in prompt() for x in roster)
    assert sum(len(x['aliases']) for x in roster)==67
    sha=digest(ROOT/'storage/annuity.sqlite')
    assert sha==digest(ROOT.parent/'annuity/storage/annuity.sqlite')
    chain=read('chain.json')
    assert chain['upstream_unchanged'] and chain['views_equal']==7 and chain['db_sha']==sha
    assert chain['reports']==chain['report_routes_verified']==chain['repeated']['skipped']==175
    assert chain['formats']==dict(PDF=126,HTML=35,DOCX=14)
    pipeline=read('pipeline.json')
    assert pipeline['equal'] and len(pipeline['actual'])==18 and pipeline['actual']==pipeline['reference']
    assert all(t['code']==0 and (OUT/t['log']).exists() for t in read('suite.json'))
    log=(OUT/'modules-current.log').read_text('utf-8-sig')
    assert 'Ran 38 tests' in log and log.strip().endswith('OK')
    assert read('modes.json')['launcher'] and len(read('modes.json')['shadow_equals_off'])==4
    for label in ('live','offline'):
        x=read(label+'-browser.json')
        assert len(x['results'])==8 and not x['errors']
    assert digest(OUT/'demo.pptx')==json.loads((ROOT/'.slides-build/verification.json').read_text('utf8'))['finalSha256']
    sets=read('summary.json')
    stamp={}
    archive=read('delivery-before-reference.json')
    archived=[]
    for name,k in [('live-final','联网全量'),('offline-all','离线场景'),('live-demo','演示问答'),('live-repeat','口语复测')]:
        path=OUT/(name+'.json')
        assert not path.with_suffix('.partial').exists(),name+' in progress'
        x=read(path.name)
        assert x['db']==sha and x['model']=='deepseek-v4-flash' and x['version']==chain['version']
        assert x['live']==name.startswith('live')
        historical=x['live'] and archive['results'].get(name)==digest(path)
        if historical:archived.append(name)
        for module in ('__init__','aggregate','contracts','coordinator','executor','memory','planner','roster','router','understanding','webapp'):
            p=SRC/'planning'/(module+'.py')
            expected=archive['source']['planning/'+p.name] if historical else digest(p)
            if module=='planner' and x['sources'][p.name]!=expected:
                before=OUT/'planner-before-names.txt'
                assert x['sources'][p.name]==digest(before) and name.startswith('live-')
                from difflib import SequenceMatcher
                from .planner import sanitize
                planner=OUT/'planner-before-reference.txt' if historical else p
                assert digest(planner)==expected
                guard=planner.read_text('utf8').splitlines()
                diff=[row for row in SequenceMatcher(None,before.read_text('utf8').splitlines(),guard).get_opcodes() if row[0]!='equal']
                assert len(diff)==1 and diff[0][0]=='insert' and diff[0][4]-diff[0][3]==3
                rule=guard[diff[0][3]+1].split("r'",1)[1].split("'",1)[0]
                aliases=sorted({a['name'].upper() for r in roster for a in r['aliases']},key=len,reverse=True)
                for c in x['scenarios']:
                    for t in c['turns']:
                        try:q=sanitize(t['question'])
                        except Exception:continue
                        for alias in aliases:q=q.replace(alias,'§')
                        assert not re.search(rule,re.sub(r'M\d{2}','§',q)),c['id']
            else:assert x['sources'][p.name]==expected,(name,module)
        assert summarize(x['scenarios'])==sets[k]
        assert all(c['ok']==all(not t['errors'] for t in c['turns']) for c in x['scenarios'])
        stamp[name]=digest(path)
    assert len(read('regression.json'))==210 and all(not t['errors'] for t in read('regression.json'))
    assert sets['离线场景']['passed']==120 and sets['联网保留']['total']==80
    assert read('name-check.json')['passed']==169
    paired=read('paired.json')
    assert all(t['same'] for t in paired['rows'])
    speed=read('latency-live.json')
    assert len(speed['rows'])==12 and all(x['identical'] for x in speed['rows'])
    return dict(database=sha,archived_live_runs=archived,source={p.relative_to(SRC).as_posix():digest(p) for p in files},results=stamp)

def costs(rows):
    details=[]
    for case in rows:
        for n,t in enumerate(case['turns'],1):
            tr=t['trace']
            st=t.get('stats') or {}
            llm=[e for e in tr['events'] if e.get('model')]
            llm.extend(e for b in tr['batches'] for e in b.get('events',[]) if e.get('model'))
            llm.extend(s for s in [st,st.get('first_attempt')] if s and s.get('calls'))
            details.append(dict(case=case['id'],turn=n,question=t['question'],main=tr['main_queries'],
                parallel=bool(t['expected'].get('parallel')),first=t['first_ms'],total=t['total_ms'],
                llm_attempts=sum(e.get('calls',1) for e in llm),tokens_reported=sum(e.get('tokens') or 0 for e in llm),
                embedding_attempts=len(tr.get('calls',[])),errors=t['errors']))
    (OUT/'turns.json').write_text(json.dumps(details,ensure_ascii=False,indent=2),'utf8')
    x=[d for d in details if d['parallel']]
    return [metric([d[k] for d in x],q) for k in ['first','total'] for q in [.5,.95]]

def write_report(proof):
    stats=read('summary.json')
    full,dev,res,demo,rep=[stats[k] for k in ('联网全量','联网开发','联网保留','演示问答','口语复测')]
    live=read('live-final.json')['scenarios']
    exceptions=[]
    for c in live:
        for t in c['turns']:
            if t['errors']:
                st=t.get('stats') or {}
                why=' → '.join(str(x) for x in [(st.get('first_attempt') or {}).get('failure'),st.get('failure')] if x)
                exceptions.append(f"- {c['id']}　{t['question']}　{'、'.join(t['errors'])}　{why}\n\n  系统原答　{t['answer']}")
    fail='\n'.join(exceptions) or '本次全量未出现未通过场景。此前异常另列在复盘中。'
    timings=costs(live)
    lat=read('latency-live.json')['p95']
    pair=read('paired.json')['summary']
    a,b=pair['serial'],pair['parallel']
    doc=f"""# 问数系统验收记录

[逐题查看系统原答、AI 解读与证据](index.html)　·　[使用和复跑说明](../src/README.md)　·　[详细设计](../design.md)　·　[八页演示文稿](demo.pptx)

## 验收结论

本机测试使用 deepseek-v4-flash 和发布版 410d77dd23320e6f875a。联网全量以整段对话计分，任何一轮结果错误或应有的解读最终未通过，整组计为失败。下表的演示、重复与历史题单独统计，均未加入 120 个场景的分母。

| 范围 | 结果 | 核验方式 |
| --- | --- | --- |
| [全量联网](live-final.json) | {full['passed']}/120 组，{full['turns_pass']}/{full['turns']} 轮 | 向本地网页 API 发请求，真实调用模型和 SQLite，独立取正式库数据核对 |
| [开发题](dev.json)与[保留题](reserved.json) | {dev['passed']}/40，{res['passed']}/80 | 同一脚本生成不同实例，运行前核对题集指纹。反复复测后不具备独立盲测性质 |
| [演示问答](live-demo.json) | {demo['passed']}/16 组，{demo['turns_pass']}/30 轮 | 解读首次通过 {demo['first']}/{demo['ai']}，重试后共通过 {demo['ready']}/{demo['ai']} |
| [口语复测](live-repeat.json) | {rep['passed']}/5 | 相同问题使用独立会话，模型主动请求检索 {rep['model_tools']} 次，程序补查 {rep['hits']-rep['model_tools']} 次 |
| [离线全量](offline-all.json)与[原系统题集](regression.json) | 120/120，210/210 | 复用真实数据，检查新增任务和原有行为 |
| [机构名称专项](name-check.json) | 169/169 | 67 条映射各测首末两季、22 组双机构顺序、13 个名单外名称或失效别名 |
| [新增单测](modules-current.log) | 38/38 | 记忆、规划、检索、并行、模型异常和保护措施。外部故障用受控替身注入 |
| [原模块测试](suite.json) | 7 组命令均成功 | 采集 10、清洗 7、建库 15、查询 33、检索 23、解读 19，另含原有回归与网页检查 |

**联网全量细项**　角色、时间和任务同时符合预期 {full['correct_roles']}/{full['expected_queries']} 轮，必要澄清 {full['correct_clarifications']}/{full['clarifications']}，无必要澄清 {full['unexpected_clarifications']} 轮。规定检索题命中 {full['hits']}/{full['tool']}，其中模型提出检索 {full['model_tools']} 轮，其他题额外检索 {full['extra']} 轮。应并行题的 SQL 实际重叠 {full['overlap']}/{full['parallel']}。有查询或流程检查失败的轮次共 {full['data_errors']} 轮。

**解读**　{full['ai']} 轮触发解读，首次成功 {full['first']} 轮，测试脚本模拟手动重试 {full['retried']} 轮，最终成功 {full['ready']} 轮。超时或未通过校验时只展示可以复核的事实。网页保留手动重试按钮，每份失败的解读最多再试一次。

### 本轮未通过项

{fail}

### 复盘与边界

- [首次名册专项](name-check-before.json) 有 6 例把同名前缀映射到错误机构。联网全量完成后又增加了机构后缀检查，位于模型调用之前。核对源文件差异并检查联网题目，未命中新拦截条件。补丁后重跑 169 个名称案例、38 个模块测试、210 道历史题和 120 个离线场景。联网全量数字沿用后缀检查前的实测。
- [前一轮全量](live-pre-guard.json) 的 dev-05 首次解读超时，重试未通过校验。查询本身正确，2025Q1 南方基金比长江养老多 9,768,059.95 万元。历史失败保留在结果页“补充校验前全量”。
- [早期演示](live-demo-before-clarification.json) 的 Q06 召回了市场份额，消歧未能确认。加入原问、公式和单位后，[重复测试](live-repeat-before.json) 仍有一次模型直接建议查询。现在模型推断出份额、原句存在行业分母却没明说指标时，程序会补查定义。候选冲突时继续追问。5 次样本只能说明这次实测表现。
- 模型可以选择查询、检索、澄清或历史操作。网关兼容工具调用和结构化路由。本次用服务端实际执行记录判定检索，无法仅凭路由字段推断供应商原生工具调用次数。任务依赖、权限、SQL 和数值由程序校验。
- 本机单进程，会话空闲 30 分钟过期，重启清空。当前覆盖公开披露数据，不能据此推断经营原因、个人账户或未来收益。未向公网部署、提交副本或发送邮件。

## 对照实习课题

| 要求 | 交付和证据 |
| --- | --- |
| 采集、清洗、存储和查询近五年 | 2021Q4 至 2026Q3 连续 20 季，另有 2021Q3 作基期。175 份原件含 126 份 PDF、35 份 HTML 和 14 份 DOCX。[原件访问与重复导入](chain.json) 通过，重复导入新增 0 份 |
| 可复现的数据生产 | [空库重建](pipeline.json) 比对 18 张表的记录数和逻辑摘要，差异 0。复用归档和已核验的提取、OCR、字段映射缓存，未重新下载。[发布检查](run.py_verify.log) 覆盖 7,343 个字段与 154 次交叉核对，待处理 0 |
| 基本情况、规模和业绩 | 查看 Q04、Q05 的全国概况与五年趋势，Q01、Q02 的规模及收益对比，Q12、Q13 的有效零收益与无样本。按报告季核验[22 家名册](../src/planning/managers.md)，67 条名称映射包括全称和简称 |
| HTML 查询和图表 | [联网网页](live-browser.json)和[离线网页](offline-browser.json)各 8 轮，包含图表、来源、切换、窄屏和重载。[启动与回退](modes.json)验证启动脚本和 4 组旁路对照 |
| 有出处的 AI 分析 | Q01 两批 SQL 并行取数，合并为一份快照后解读。Q02 分开指出不同领先方。Q03 先换第二个对象，再交换次序、澄清百分比分母和追溯来源，六轮主查询次数依次为 1、1、0、0、0、0 |
| 交付说明 | [架构与数据字典](../design.md)、[操作手册](../src/README.md)、[演示文稿](demo.pptx)。课题要求的每日提交、发送日报与最终材料属于交付流程，本次仅交付本地副本 |

## 性能和并行证据

- [相同的 12 道明确问题](latency-live.json)数据行、口径和状态一致。旧版首屏 P95 为 {lat['before']/1000:.2f} 秒，新版为 {lat['after']/1000:.2f} 秒。样本小，仅比较查询响应，不含后续 AI 解读。
- 全量联网首屏 P50 和 P95 分别为 {full['median_ms']}、{full['p95_ms']} 毫秒，含解读与可能重试的全程 P95 为 {full['total_p95_ms']} 毫秒。并行题首屏 P50、P95 分别为 {timings[0]}、{timings[1]} 毫秒，全程为 {timings[2]}、{timings[3]} 毫秒。[逐轮记录](turns.json)列出主查询次数、可观测调用与接口返回的令牌用量，超时未返回的用量未计入。
- [串并行对照](paired.json)取 9 道真实题各测三次，交替执行次序，使用独立会话。{b['pairs']} 对数据行、来源和聚合输入逐项一致。两组各执行 {a['sql_calls']} 次主查询，均无失败。串行最大并发 1，首屏 P50 / P95 为 {a['p50']} / {a['p95']} 毫秒。并行最大并发 2，SQL 重叠 {b['overlap']} 次，P50 / P95 为 {b['p50']} / {b['p95']} 毫秒。本组关闭网络，用于确认并行正确性。
- [交付指纹](delivery.json)记录 {len(proof['source'])} 个本地 Python 源文件的摘要、数据库摘要和原始验收结果摘要。排除第三方依赖目录。两份数据库的 SHA-256 一致。
"""
    if proof['archived_live_runs']:
        doc=doc.replace('## 验收结论','> 版本说明　下列联网全量、演示和口语复测为多轮指代修复前的存档，按原交付指纹核对。修复后的原问、模型返回与专项测试见[规则和模型分工](../decision-review.md)。\n\n## 验收结论')
    (OUT/'README.md').write_text(doc,'utf8')
    (OUT/'delivery.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2),'utf8')
    for name in ['README.md','src/README.md','design.md','acceptance/README.md']:
        p=ROOT/name
        for link in re.findall(r'\]\(([^)]+)\)',p.read_text('utf8')):
            assert (p.parent/link).exists(),(name,link)
    print('Evidence and links verified',len(proof['source']),full['passed'],res['passed'])

if __name__=='__main__':
    write_report(validate())
