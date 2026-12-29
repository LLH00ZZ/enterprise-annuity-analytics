"""Verify all evidence, generate report, publish the independent entry, check the original list."""
from evaluate import *
from experiment import stats
from freeze import verify
from release import ident
from pathlib import Path
def read(k):return load(REPORT/(k+'.json'))
def table(headers,rows):
    return '\n'.join('| '+' | '.join(map(str,r))+' |' for r in [headers,['---']*len(headers),*rows])
def percentile(values,n):
    return round(sorted(values)[max(0,math.ceil(len(values)*n/100)-1)],2) if values else 0
def span(ms):return str(percentile(ms,50))+' / '+str(percentile(ms,95))
def earliest(c,x):
    if not x['errors']:return '通过'
    a=x['audit'];r=a.get('retrieval',{})
    if x['status']=='error':return '服务故障' if not a.get('executed') else '执行复核'
    if r.get('rrf') and c['required']:
        target=c['required'][0]
        if target not in r['rrf']:return '召回遗漏'
        if target not in r['pool']:return '融合截断或约束'
        if target==r['rrf'][0] and r.get('rerank',[None])[0]!=target and 'rerank' in r:return '精排误选'
    if x['status']=='need_clarification' or c['missing']:return '错误澄清'
    if any(k.startswith('filter') or k in ('intent','start','route') for k in x['errors']):return '理解或口径错误'
    if 'numbers' in x['errors']:return '答复错误'
    return '执行复核'
def compare(split,mode,live=False):
    data=read(split+'-'+mode+('-live' if live else '-offline'))
    cases=dataset(split);rows=data['rows']
    assert [c['id'] for c in cases]==[x['id'] for x in rows]
    def count(test):
        xs=[r for c,r in zip(cases,rows) if test(c)]
        return f"{sum(not r['errors'] for r in xs)}/{len(xs)}"
    err=[dict(id=c['id'],group=c['group'],question=c['question'],target=c['required'],actual=x['plan'],status=x['status'],stage=earliest(c,x),errors=x['errors']) for c,x in zip(cases,rows) if x['errors']]
    nbad=sum(r['status']=='need_clarification' and bool(c['required']) for c,r in zip(cases,rows))
    unsafe=sum(x['status'] in ('ok','no_data') for x in err)
    return [mode,count(lambda c:True),count(lambda c:c['group']=='口语' and c['required']),count(lambda c:c['required']),count(lambda c:c['path']=='sql'),count(lambda c:c['missing']),nbad,unsafe],err
def rank_table(split):
    d=read(split+'-ranked')
    rows=[];gains={}
    for k,vals in d['scores'].items():
        s=vals['3'];base='rrf'
        changes={'up':[],'down':[]}
        for x in d['rows']:
            if len(x['target'])!=1:continue
            t=x['target'][0]
            a=t in x[base][:1];b=t in x[k][:1]
            if a!=b:changes['up' if b else 'down'].append(x['id'])
        gains[k]=changes
        rows.append([k,str(vals['1']['hit'])+'/'+str(s['n']),str(s['hit'])+'/'+str(s['n']),str(s['multi'])+'/'+str(s['total']),vals['6']['mrr'],len(changes['up']),len(changes['down'])])
    return table(['候选排序','单目标首位','单目标前 3','多目标前 3 所含项','MRR@6','较融合纠正','较融合误伤'],rows),gains
def cost(k):
    d=read(k)
    rows=d['rows'];evt=[e for r in rows for e in r['audit'].get('events',[])]
    calls=[e for r in rows for e in r['audit'].get('retrieval',{}).get('calls',[])]
    return [k,d['cold_ms'],span([r['ms'] for r in rows]),len(evt),sum(x.get('tokens',0) for x in evt),len(calls),sum(x.get('tokens',0) for x in calls),sum(not e.get('ok') for e in calls),sum(x.get('http')!=200 for x in evt)]
def report():
    verify()
    assert ident()==load(F/'release.json')
    for key,val in load(F/'labels.json').items():assert sha(load(F/(key+'.json')))==val
    tests=read('unit')
    assert not tests['errors']+tests['failed']
    for s in ['','-live']:
        assert len(read('browser'+s)['passed'])==11 and not read('browser'+s)['errors'] and len(read('edge-extra'+s))==4
    assert all(read('90-enhanced-'+s)['passed']==90 for s in ('live','offline'))
    assert len(read('review')['rows'])>=10 and all(x['agreement'] for x in read('review')['rows'])
    modes=['legacy','rules','bm25','dense','rrf','rank','constrained','enhanced']
    errors={};tables={};gain={};shadows=[]
    for s in ('dev','sealed'):
        results=[]
        for m in modes:
            row,errors[s+'-'+m]=compare(s,m)
            results.append(row)
        tables[s]=table(['入口','总通过','明确口语','可查业务','SQL 题全对','正确追问','多余追问','错误作答'],results)
        a=read(s+'-legacy-offline')['rows'];b=read(s+'-shadow-offline')['rows']
        assert all(x['digest']==y['digest'] and x['answer']==y['answer'] and x['plan']==y['plan'] for x,y in zip(a,b))
        shadows+=b
        for m in ['legacy','enhanced']:
            _,errors[s+'-'+m+'-live']=compare(s,m,True)
        assert not errors[s+'-enhanced-live'] and not errors[s+'-enhanced']
        assert not any(x['errors'] for x in read(s+'-selective-live'))
    save(REPORT/'errors.json',errors)
    ranks,gains=rank_table('sealed');save(REPORT/'changes.json',gains)
    origin=read('sealed-legacy-live');final=read('sealed-enhanced-live')
    cases=dataset('sealed')
    live=final['rows']
    def score(data,cond):
        a=[r for c,r in zip(cases,data['rows']) if cond(c)]
        return sum(not r['errors'] for r in a),len(a)
    oral=lambda c:c['group']=='口语' and c['required']
    a,n=score(origin,oral);b,_=score(final,oral)
    uplift=100*(b-a)/n
    assert uplift>=10
    pre=read('sealed-pre-sql')['coverage']
    assert pre['hit']/pre['n']>=.95 and pre['multi']/pre['total']>=.90
    assert len(read('sealed-pre-sql')['rows'])==80
    for c,r in zip(cases,live):
        if c['required']:
            assert r['audit']['executed'] and r['audit']['sql_checked']
            assert r['plan']['end']==c['end']
        if c['status']=='denied':assert not r['audit']['events'] and not r['audit'].get('executed')
    sql=[r for c,r in zip(cases,live) if c['path']=='sql']
    stages=[]
    for tag,group in [('SQL',sql),('函数',[r for r in live if r not in sql and r['audit'].get('executed')]),('全部执行',[r for r in live if r['audit'].get('executed')])]:
        stages.append([tag,len(group),*[sum(r['stage']==x for r in group) for x in ('first','repaired','fallback')],sum(not r['errors'] for r in group)])
    details=[dict(id=r['id'],stage=r['stage'],errors=[e.get('error') for e in r['audit']['events'] if e.get('error')]) for r in live if r['stage'] in ('repaired','fallback')]
    save(REPORT/'corrections.json',details)
    simp=read('sealed-selective-live')
    def completed(r):return bool(r.get('calls'))
    times=[];fast=0
    for r in live:
        tr=r['audit']['retrieval'];cs=tr.get('calls',[])
        if tr.get('route')=='rule':assert not cs;fast+=1
        if cs:
            assert len(cs)<=2 and len(cs)==len({x['task'] for x in cs})
            times.append(sum(e['ms'] for e in cs))
    assert percentile(times,95)<=1500
    timing=read('timing-live')
    ts=[]
    for group in ('cold','warm'):
        t=[r for r in timing if r['group']==group]
        logs=[x for r in t for x in r['calls']]
        ts.append([group,len(t),span([r['ms'] for r in t]),len(logs),sum(not x['ok'] for x in logs),sum(x.get('tokens',0) for x in logs),sum(r['hits']==2 for r in t)])
    tt=[r for r in read('sealed-templates-live')['rows'] if r['covered']]
    measures=[(key,sum(r[key][:1]==[r['expected']] for r in tt)) for key in ['slot_distance','bm25','dense','pool','rerank','compatible']]
    costs=table(['批次','启动 ms','端到端 P50 / P95 ms','生成请求','生成 Token','检索请求','检索 Token','检索失败','生成网络失败'],[cost(k) for k in ('dev-legacy-live','dev-enhanced-live','sealed-legacy-live','sealed-enhanced-live','90-enhanced-live')])
    def changes(m1,m2):
        a=read('sealed-'+m1+'-offline')['rows'];b=read('sealed-'+m2+'-offline')['rows']
        return [m1+' → '+m2,sum(bool(x['errors']) and not y['errors'] for x,y in zip(a,b)),sum(not x['errors'] and bool(y['errors']) for x,y in zip(a,b))]
    delta=table(['同后端切换','多答对','原对变错'],[changes(*pair) for pair in [('legacy','rules'),('rules','enhanced'),('rrf','rank'),('rank','enhanced')]])
    state=load(F/'upstream.json')
    summary=dict(release=sha(ident()),checked=len(state['files']),old=origin['passed'],new=final['passed'],oral=[a,b,n],p95=percentile(times,95),tests=tests['count'],stages=stages)
    save(REPORT/'summary.json',summary)
    assert stages[0][-1]==len(sql) and (stages[0][2]+stages[0][3])/len(sql)>=.95
    assert read('verify90')['passed']==90 and read('verifydev')['passed']==40
    print(summary)
    txt=f"""# 2.10 检索增强与自然语言问数验收

独立入口位于 05。冻结于 {state['at']}，业务版本 `{state['manifest']['version']}`，验收代码与索引摘要 `{sha(ident())[:16]}`。复核前四个模块、工作区公共脚本及数据库共 {len(state['files']):,} 份文件，变动 0。旁路在 120 题中记录 {sum(r['audit']['retrieval'].get('changed',False) for r in shadows)} 处计划或状态差异，旧答案、计划及行集证据摘要保持一致。

## 一、上线决定

- 05 默认启用确定性修正、业务约束和口语补充检索。2.9 原入口未改。候选池上限 10。保持指标精排白名单为空，SQL 精排关闭。
- 新增封存题真实 HTTP 联网，原版 **{origin['passed']}/80**，新版 **{final['passed']}/80**。明确口语 **{a}/{n} → {b}/{n}**，提升 **{uplift:.1f} 个百分点**。另外 3 道口语缺条件，归入澄清。65 道可查题均通过，含 1 道无样本，7 道缺项均正确追问，无必要追问 0/65，8 道边界题均正确停止。越权执行和静默换期均为 0。
- 2.9 原 90 题离线及联网各 90/90。最终版本再次联网复测 [90 题](verify90.json)和[开发集](verifydev.json)，均全部通过。独立模块 {tests['count']}/{tests['count']}，Edge 离线及联网各 11 项原回归与 4 项额外交互。来源页、移动端、筛选、会话及图表均实测。
- [封存题逐条结果](sealed-enhanced-live.json)｜[旧版对照](sealed-legacy-live.json)｜[全部错误及最早环节](errors.json)｜[纠错和回退](corrections.json)｜[上游快照](../frozen/upstream.json)｜[模块测试](unit.log)

## 二、生成、执行和最终结果

{table(['路径','应执行','模型首次合规','纠错后合规','本地兜底','最终业务通过'],stages)}

仅统计应执行的 65 题。SQL 通过率按首次、纠错后、最终三种口径分别为 {stages[0][2]/len(sql):.1%}、{(stages[0][2]+stages[0][3])/len(sql):.1%}、{stages[0][-1]/len(sql):.1%}。按整题主路由计数，多指标的其他分支由程序独立绑定与复核。模型生成 SQL 通过 {stages[0][2]+stages[0][3]}/{len(sql)}，含本地兜底的 SQL 执行通过 {len(sql)}/{len(sql)}。模型合规指通过参数、语法树及执行校验。最终得分还要逐项核对行序、数值、比较方向、字段单位、来源、缺失状态及答复中的数字。

{table(['题号','阶段','模型拒绝原因'],[[r['id'],r['stage'],', '.join(r['errors'])] for r in details])}

scope 表示模型 SQL 超出已冻结的允许查询结构。系统拒绝该输出并使用原 2.9 的有限纠错和受控回退。没有记录模型返回的原始 SQL。受限生成与复算继续使用 `deepseek-v4-flash`、2.9 和 2.7。

## 三、同后端识别对照

开发集 40 题用于选择方案。封存集 80 题在代码和参数固定后执行新方案。两组均使用冻结标签、真实内部向量和精排结果离线回放，调用同一套参数化 SQL、业务复核和本机 HTTP 页面后端。错误作答指结果非空或明确回复无数据却未通过核对。

{tables['sealed']}

{delta}

规则组包括确定性解析、会话和多指标处理。bm25、dense、rrf、rank 只在需要补充理解时改变首选候选，明确问题仍走规则。constrained 加业务约束，enhanced 为发布配置。两者此轮相同。冻结默认策略下，单独增加按需精排触发 {sum(x['reranked'] for x in simp)} 题，最终 80/80，未带来增量。完整排名消融见下节，不能把规则修正的提升归给向量模型。

### 开发集

{tables['dev']}

## 四、直接检索与执行前候选

{ranks}

MRR@6 超过第 6 名记零。4、6、10 分别从同一融合结果截取，再对池内重排。开发集融合前 6 命中 27/29，前 10 为 28/29，取 10。封存集纯融合前 3 的 54/57 低于 95%，精排 10 的多目标 14/16 也低于 90%。均不单独上线。[逐题排名](sealed-ranked.json)和[纠正、误伤题号](changes.json)可复查。

[执行前独立回放](sealed-pre-sql.json)包含规则直达和约束后检索候选，无 SQL 访问结果参与选择。单目标前 3 为 {pre['hit']}/{pre['n']}，多目标必需项 {pre['multi']}/{pre['total']}。这是整个识别流程的覆盖率。不能作为纯向量召回率。

### SQL 模板

按标注计划固定视图，42 个旧示例合并成 10 族，25 道 SQL 题中 {len(tt)} 道有兼容模板。以下记录相同视图去重池的首位命中。slot_distance 是绑定键差异基准，pool 是融合序，compatible 是已知任务族后按精确条件过滤。其余 {25-len(tt)} 题不注入示例。禁止把兼容过滤的成绩当成模型识别率。精排没有独立的最终增益证据，保持关闭。

{table(['方法','首位命中','可用分母'],[[k,v,len(tt)] for k,v in measures])}

## 五、性能和用量

{costs}

时间取实际墙钟，百分位用向上取整，包含接口错误和超时。3 路会话并发，同一会话串行。Token 是接口回传总量，按请求累加，未回报的记为 0。首次建索引和排名实验另计，不与线上请求混算。线上封存集明确快路 {fast} 题无检索请求，{len(times)} 题触发额外检索，额外调用合计 P50 / P95 为 {span(times)} ms。检索 1.5 秒预算不含最终大模型和数据库。

{table(['检索压力测试','题数','整轮 P50 / P95 ms','远程请求','失败或跳过','Token','双命中题数'],ts)}

压力测试对全部 65 条可查题都尝试向量化及前 10 精排，包含在默认配置中不会精排的题。未命中实测与同进程缓存回放成对运行。预算不足、接口异常时保留已有候选，未成功的响应不入缓存。本轮压力测试有 {sum(e.get('error')=='TimeoutError' for r in timing for e in r['calls'])} 次超时，另有 {sum(e.get('error')=='budget' for r in timing for e in r['calls'])} 次因剩余预算不足跳过。服务默认不持久化用户问题和向量，回放缓存仅用于固定测试。

## 六、边界与复核

120 条为本地编写的中文场景，分 24 条规范、30 条口语、24 条相近口径、18 条会话、12 条组合、12 条边界。多轮按会话整体划分。开发与封存题共用业务词汇，同一指标可在两边出现，不代表真实流量或完全陌生说法。按题检查与旧 90 题和 42 条 SQL 示例没有完全重复。口语分母只有 17。

期望结果由 [独立标注脚本](../benchmark.py)调用 2.7 函数和 Decimal 计算，来源由字段及记录编号核对。19 条相近口径做了不带答案的内部模型盲审，一致 19/19。[复核日志](review.json)是程序证据。未进行双人人工业务签字。多指标支持同主题、相同实体和期间的已实现组合。任意跨主题分析、任意区间增幅和缺乏唯一证据的解释仍需确认或另行扩展。
"""
    (REPORT/'验收报告.md').write_text(txt.replace('`',chr(96)),encoding='utf8')
    return summary
if __name__=='__main__':report()
