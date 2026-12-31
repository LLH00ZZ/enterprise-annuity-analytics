"""Build the release report solely from the selected, completed, local runs."""
from .scores214 import OUT,lines,pct,table,percentage
from .gates214 import validate
from .baseline import save,digest
from .replay import code
from .extra_grade import audit
from pathlib import Path
import json,re,sys,statistics
from collections import Counter

def release(old,direct,new,qa,ui,charts,extra,deck,diag,output):
    validate(old,direct,new,qa,ui)
    read=lambda path:json.loads((OUT/path).read_text('utf8'))
    applications=read(qa+'/gates.json')
    assert all(x['source']==code() for x in applications.values())
    frozen=read(new+'/fixed.json')
    assert digest(OUT/new/'fixed.json')==(OUT/new/'fixed.sha256').read_text('ascii')
    assert len(frozen['cases'])==30
    assert all(len(x['turns'])==4 for x in frozen['cases'])
    audit(OUT/extra)
    checked=read(extra+'/results.json')
    assert len(checked)>=56
    calls=read(charts+'/http.json')
    assert not calls['errors']
    cnt=Counter(k for k,status in calls['calls'] if status==200)
    assert cnt['series']==1 and cnt['plots']==4 and not cnt['insight'] and not cnt['ask']
    real=read(diag+'/summary.json')
    assert real['offline']==real['live']=='ok' and {e['task'] for e in real['retrieval'] if e['ok']}=={'embeddings','rerank'}
    jobs=read(deck+'/jobs.json')
    assert len(jobs)>=3 and all(r['status']=='ready' and r['summary']['count']==3 and r['pages']==6 and r['download']>40000 for r in jobs)
    times=[r['elapsed_ms'] for r in jobs]
    assert max(times)<90000
    modules=[]
    for key in ('planning','verification'):
        text=(OUT/qa/(key+'.log')).read_text('utf8')
        names=[s.split(' ...')[0] for s in text.splitlines() if s.startswith('test_') and ' ...' in s]
        assert len(names)==len(set(names))==int(re.search(r'Ran (\d+) tests',text)[1]) and '\nOK' in text
        modules.append(len(names))
    latency=json.loads(re.search(r'direct ms (\[.*?\])',text)[1])
    assert max(latency[1:])<2000
    tables=[];rows=[];failures=[]
    for run,title in [(old,'历史压力题'),(direct,'完整表达对照'),(new,'全新四轮对话')]:
        raw=lines(OUT/run/'results.jsonl')
        grades=read(run+'/grades.json') if run!=new else raw
        assert len(grades)==len(raw) and len(set((r['case'],r['turn'],r['rep']) for r in raw))==len(raw)
        assert set(r['rep'] for r in raw)=={1,2,3}
        assert len({x['request'] for x in raw})==len(raw)
        by_req={r['request']:r for r in grades}
        tables.append((f'[{title}]({run}/score.md)',grades))
        def ok(r):return by_req[r['request']]['grade']=='通过'
        def issue(r):return any(e.get('error') for e in r.get('events',[]))
        def repair(r):return any(e['stage']=='v3_repair' for e in r.get('events',[]))
        def hasplan(r):return any(e['stage']=='v3_plan' for e in r.get('events',[]))
        def online(r):return not issue(r) and r.get('insight') in (None,'ready') and not r.get('deck_template')
        def spent(r):return r.get('query_ms',r['ms'])
        ai=[r for r in raw if r.get('insight')]
        slow=[r.get('analysis_ms',r.get('ai_ms')) for r in ai if r.get('insight')=='fallback']
        rel=[r for r in raw if repair(r)]
        first=[r for r in raw if hasplan(r) and not repair(r)]
        strict=sum(online(r) and ok(r) for r in raw)
        rows.append('| '+' | '.join([title,percentage(strict,len(raw)),percentage(sum(map(ok,first)),len(first)),percentage(sum(map(ok,rel)),len(rel)),str(sum(issue(r) for r in raw)),str(len(slow))+'/'+str(len(ai)),pct([spent(r) for r in raw]),pct(slow)])+' |')
        counts=Counter((r.get('text',r.get('question')),by_req[r['request']].get('why',by_req[r['request']].get('reason'))) for r in raw if not ok(r))
        failures.extend(f'- {title}有 {n} 次未通过，问题为“{q}”。评分原因是{reason}。' for (q,reason),n in counts.items())
    decks=[r for r in raw if r.get('export')]
    assert len(decks)==9 and all(r['export']=='ready' for r in decks)
    assert all('deck_template' in r for r in decks)
    report=['# 2.14 发布验收','',
        '本地验收覆盖 22 家投管人、2021Q4 至 2026Q3 共 20 个季度。175 份公开报告包括 126 份 PDF、14 份 DOCX、35 份 HTML。查询和验收使用同一个只读 SQLite 数据库。','',
        f"应用指纹 {code()[:12]}，数据库指纹 {frozen['db'][:12]}。参见[门槛复核]({qa}/gates.json)、[问题与独立答案]({new}/fixed.json)、[操作说明](../../src/README.md)。",'',
        '## 业务结果','',*table(tables),'',
        '历史压力题沿用原始评分器，[2.13 基线](baseline/README.md) 为 153/243。补全表达对照是自然语言问句。全新对话从实际可用机构和季度取样，按 10 类任务各 3 段、每段 4 轮、独立运行 3 遍。新题与之前九批按去标点后的问句去重。每组的三遍采用同一冻结题集，随机改变会话顺序。','',
        '新题中应返回数据的轮次先检查查询机构及顺序、期间、维度、行数、来源、数值和差值方向。开放问题另检查必要事实和经营归因的限制，解读必须引用有效证据。新题的[独立计算](../../src/verification/oracle214.py)从原表用 Decimal 复算。[生成器](../../src/verification/final_holdout214.py)使用固定种子。成绩只反映这些构造的业务场景，无法外推到任意用户提问。','',
        '## 端到端可靠性','',
        '| 题组 | 严格通过 | 未触发修复且有规划调用的答对数 | 触发修复后答对 | 含请求异常的轮数 | 解读回退 / 发起 | 问数 P50 / P95 毫秒 | 解读回退 P50 / P95 毫秒 |',
        '|---|---|---|---|---|---|---|---|',*rows,'',
        '严格通过同时要求业务结果正确、已记录的调用无异常、解读若发起则在线完成、文稿若导出则未回退模板。模型返回结构不合格后完成定向修复，若接口未报错，可计严格通过。核验事实回退仍可给出有效数据。按题组打开逐轮报告可查看令牌、耗时、开放题、首次偏差和调用轨迹。','',
        '## 仍需注意','',*(failures or ['本次三组业务评分没有失败项。真实部署仍受模型波动、语义歧义和报告范围限制。']),'',
        '## 模块与真实链路','',
        f"- [原有测试]({qa}/planning.log) {modules[0]} 项和[模块测试]({qa}/verification.log) {modules[1]} 项均通过，已检查重复用例。覆盖日期和机构重放、任务依赖、口径与空值、图形与数据一致性、材料过期、重复点击、异步任务和访问隔离。",
        f"- [专项联调]({extra}/results.json) {len(checked)} 轮。U01 至 U06、U08、U10，另测散点图选型和错误前提。U07 见三轮导出，U09 见离线直查。早期故障与稳定性复测均保留。",
        f"- [真实检索与故障注入]({diag}/summary.json) 验证 Embedding、Reranker、检索不可用时的本地检索、模型断开时的提示、解读回退和影子策略。",
        f"- [直接取数]({charts}/direct.png) 在关闭模型的 Chrome 中执行 1 次取数、4 次切图和重绘，问数及解读请求均为 0。[请求记录]({charts}/http.json)及[下载图]({charts}/return.svg)可核验。开模型时也测试了 12 次七季度三图，模型调用为零。首个请求 {latency[0]} 毫秒，随后 11 次 P50 / P95 为 {pct(latency[1:])} 毫秒。",
        f"- [三轮会话导出]({deck}/jobs.json) 共 {len(jobs)} 次，均在点击后追问第 4 轮，校验文件仅含前三轮。在线编排 {sum(not r['template'] for r in jobs)} 次。请求到就绪 P50 / P95 为 {pct(times)} 毫秒。另有新题下载并重新打开 {len(decks)} 份，模板回退 {sum(bool(r['deck_template']) for r in decks)} 份。",
        f"- 实际启动服务的 Chrome 验收包括[首页]({ui}/home.png)、[多轮结果]({ui}/three.png)、[窄屏]({ui}/mobile.png)、[接口记录]({ui}/http.json)和[浏览器生成的 PPT]({ui}/browser.pptx)。[六页样例]({deck}/report0.pptx)的文字可编辑，图表为静态图片，详细来源在备注。用 python-pptx 重开并复核结构与页数，预览由本地程序生成，未通过桌面 PowerPoint 核验字体替换和渲染。",'',
        f'![逐页预览]({deck}/thumb.png)','',
        '问数压力回放并发为 5，新题并发为 4，会话内部串行。部分任务同时运行。直查统计从发起服务请求开始，不含首次启动进程。PPT 的三轮专项仅 3 份，P95 取样本最大值。性能数据仅代表当前机器和内网接口。','',
        '## 选型与迭代历史','',
        '[模型实测与选型](probes/r1/选型报告.md)记录 17 个候选、9 个可用模型和 1020 次请求。kimi-k2.5 用于有歧义的选图，保留集 24/24。glm-5.1 用于 PPT 首个主题选择，保留集 12/12。deepseek-v4-flash 的独立条件规划为 16/24，配合服务端约束、至多一次定向修复和事实核验。计算、作图和排版均由代码完成。','',
        '以下开发轮次用来排查问题，不计入最终成绩。失败样例重新跑通后用新的表达重新测量。','',
        ' · '.join(f'[第{i}批]({p.name}/score.md)' for i in range(1,10) if ((p:=OUT/f'blind{i}')/'score.md').exists()),'',
        '后期发现过否定表达、名单截取、年初以来、倒序日期、解释与来源分流、“前一季度”和双机构比较顺序的歧义。对应修复回放为 [32/32](retry7/results.json)、[96/96](retry8/results.json)、[36/36](retry9/results.json) 和[调换顺序 48/48](retry10/results.json)。详见[验收脚本和复跑方法](复跑说明.md)。']
    out=OUT/output
    for ref in re.findall(r'\]\(([^)]+)\)','\n'.join(report)):
        assert (out.parent/ref).is_file(),ref
    out.write_text('\n'.join(report)+'\n','utf8')
    print('release',sum(modules),rows,failures)
if __name__=='__main__':release(*sys.argv[1:])
