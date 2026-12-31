"""从指定实测记录离线生成需求文档中对应的数据表。生产查询无依赖。"""
from retrieval_probe import *
from pathlib import Path
DOC=ROOT/'2.10-检索增强与Text2SQL泛化能力优化开发需求.md'
def tables():
    folder=OUT/'run1'
    base=load(OUT/'smoke.json')
    data=load(folder/'summary.json')
    micro=load(folder/'latency.json')
    log=load(folder/'calls.json')
    audit=load(folder/'audit.json')
    check(data['metrics']==measure(load(folder/'cards.json')) and data['sql_metrics']==measure(load(folder/'sql.json')),'mismatch')
    check(perf(log)==data['timing'],'latency')
    records=base['requests']+log+[c for r in micro['rows'] for c in r['calls']]
    check(all(x.get('ok') and x.get('http')==200 for x in records),'failed requests')
    check(len(records)==130 and len({x['key'] for x in records})==len(records),'calls')
    check(all(x.get('dimension',1024)==1024 for x in records),'dimension')
    check(load(KNOW/'manifest.json')['version']=='be96bcc5ae06340efdaf','基线版本需重新确认')
    check(audit['applicable']['current']==5 and len(audit['cards']['hurt'])==6,'基线需复核')
    primary=micro['summary']
    lines=[f"按本机时间 {log[0]['at'][:10]} 测试。共 {len(records)} 次成功请求，包含 4 次连通性测试、{len(log)} 次批量及业务检索测试、24 次串行测时。接口报告的用量合计 {sum(x['tokens'] for x in records):,} tokens。未调用聊天模型生成 SQL，未执行生产查询。", '',
      '| 任务 | 成功请求 | 每次输入 | P50 | P95 |','| --- | ---: | --- | ---: | ---: |']
    for stats,task,desc in [(data['timing'],'embeddings','批量向量化'),(data['timing'],'rerank','候选精排'),
                            (primary['per_task'],'embeddings','单问向量化复测'),(primary['per_task'],'rerank','逆序精排复测')]:
        x=stats[task]
        lines.append(f"| {desc} | {x['passed']}/{x['n']} | {'、'.join(map(str,x['sizes']))} 条 | {x['p50']:.1f} ms | {x['p95']:.1f} ms |")
    lines.extend(['',f"12 组单问串行测时中，向量化与 6 条候选精排两次请求耗时之和 P50 为 **{primary['serial_ms_p50']:.1f} ms**，P95 为 **{primary['serial_ms_p95']:.1f} ms**。反转同一批候选后首位一致 {primary['top_same']}/12。计时不含 SQL、聊天模型、图表及本地候选搜索。P95 按最近秩统计，12 次样本中的 P95 等于最大值，不能推断长期服务水平。"])
    names=dict(bm25='BM25',embedding='Embedding',rrf='两路 RRF',rerank='RRF 后精排')
    for title,field in [('业务概念检索','metrics'),('SQL 示例任务族检索','sql_metrics')]:
        lines+=['','### '+title,'','| 方法 | 首位命中 | 前 3 命中 | 前 6 命中 | MRR@6 | 规范首位 | 口语首位 |','| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
        for name,desc in names.items():
            src=data[field];a=src['all'][name];n=a['n']
            frac=lambda kind:f"{src[kind][name]['hit1']}/{src[kind][name]['n']}"
            lines.append(f"| {desc} | {a['hit1']}/{n}（{a['hit1']/n:.1%}） | {a['hit3']}/{n} | {a['hit6']}/{n} | {a['mrr6']:.4f} | {frac('规范')} | {frac('口语')} |")
        group=audit['cards' if field=='metrics' else 'sql']
        lines+=['',f"精排将 {len(group['fixed'])} 道题的正确目标提到首位，同时让 {len(group['hurt'])} 道原本首位正确的题退位。两路前 10 的并集命中 {group['union10']}/{n}，截到 6 个候选后有 {len(group['out_of_pool'])} 道题缺少正确目标。"]
    return '\n'.join(lines)
def main():
    a,b='<!-- auto:results:start -->','<!-- auto:results:end -->'
    doc=DOC.read_text(encoding='utf8')
    check(doc.count(a)==doc.count(b)==1,'markers')
    doc=doc.split(a)[0]+a+'\n'+tables()+'\n'+b+doc.split(b)[1]
    for link in re.findall(r'\]\((\./[^)]+)\)',doc):check((ROOT/link.split('#')[0]).exists(),link)
    for snippet in re.findall(r'```json\n(.*?)\n```',doc,re.S):json.loads(snippet)
    check(doc.count('```')%2==0 and doc.count('```mermaid')==1,'fences')
    DOC.write_text(doc,encoding='utf8')
    print(DOC.name,len(doc),'有效链接',len(re.findall(r'\]\(\./',doc)))
if __name__=='__main__':main()
