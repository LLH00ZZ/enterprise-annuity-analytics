from .baseline import OUT,save
from collections import Counter,defaultdict
import json,sys,math,statistics
def percentage(n,d):
    return f'{n}/{d}（{100*n/d:.1f}%）' if d else '—'
def stat(rs):
    hits=[x for x in rs if x['grade']=='通过'];first=[x for x in rs if x['turn']==1]
    chats=defaultdict(list);turns=defaultdict(list)
    for x in rs:
        chats[x['case'],x['rep']].append(x)
        turns[x['case'],x['turn']].append(x)
    ok=lambda rows:sum(x['grade']=='通过' for x in rows)
    allok=lambda seq:sum(ok(rows)==len(rows) for rows in seq)
    sizes=Counter(x['rep'] for x in rs)
    counts=Counter(x['rep'] for x in hits)
    lowest=min(sizes,key=lambda n:counts[n]/sizes[n])
    return [percentage(len(hits),len(rs)),percentage(ok(first),len(first)),percentage(len(hits)-ok(first),len(rs)-len(first)),percentage(allok(chats.values()),len(chats)),percentage(allok(turns.values()),len(turns)),percentage(counts[lowest],sizes[lowest])]
def pct(seq):
    seq=sorted(seq)
    return str(int(statistics.median(seq)))+' / '+str(seq[math.ceil(len(seq)*.95)-1]) if seq else '—'
def lines(p):
    # Empty lines can occur between concurrent appends to the shared audit file.
    return [json.loads(line) for line in p.read_text('utf8').split('\n') if line.strip()]
def table(items):
    return ['| 场景 | 全部轮次 | 首轮 | 追问 | 整段全对 | 同问三遍全对 | 最差一遍 |','|---|---|---|---|---|---|---|']+['| '+' | '.join([name,*stat(rs)])+' |' for name,rs in items]
def report(folder):
    raw=lines(folder/'results.jsonl')
    old=(folder/'grades.json').exists()
    rs=json.loads((folder/'grades.json').read_text('utf8')) if old else raw
    for x in rs:x['family']=x['title'] if old else x['category']
    categories=sorted(set(x['family'] for x in rs))
    results=[('完整集合',rs)]+[(k,[x for x in rs if x['family']==k]) for k in categories]
    missed=[x for x in rs if x['grade']!='通过']
    firstfail={}
    for x in missed:firstfail.setdefault((x['case'],x['rep']),x['turn'])
    events=[v for x in raw for v in x.get('events',[])]
    plan=[v for v in events if v.get('stage')=='v3_plan']
    repair=[v for v in events if v.get('stage')=='v3_repair']
    net=[v for v in events if v.get('error')]
    calls=[x for x in rs if x.get('insight')]
    rerun=[x for x in rs if x.get('insight')=='fallback']
    chart=[v for v in events if v.get('stage')=='chart']
    intro=['# '+folder.name+' 逐轮验收','',*table(results),'','逐题采用冻结的目标，整段全对要求每轮都通过。百分比四舍五入到一位小数。','',
           '## 响应与降级','',
           f"- 规划首调 {len(plan)} 次，定向修复 {len(repair)} 次，选图 {len(chart)} 次，事件中有 {len(net)} 次接口异常。按事件统计令牌 {sum(v.get('tokens') or 0 for v in events)}。主查询与规划合计 P50 / P95 为 {pct([x.get('query_ms',x['ms']) for x in rs])} 毫秒。",
           f"- 解读发起 {len(calls)} 次，在线完成 {sum(x['insight']=='ready' for x in calls)} 次，核验事实回退 {len(rerun)} 次。单列耗时 P50 / P95 为 {pct([x.get('analysis_ms',x.get('ai_ms',0)) for x in calls])} 毫秒。回退单列，不视为在线解读成功。",
           f"- 按问答交付打分。已恢复的接口失败若有可核验数据仍计入业务结果，另给严格网络统计。严格统计把任一接口异常、模型回退和业务错误均计入失败。"]
    audit=OUT.parents[1]/'src/analysis/results/analysis-audit.jsonl'
    ids={x['request'] for x in rs if x.get('request')}
    analytics=[x for x in lines(audit) if x.get('request_id') in ids]
    save(folder/'analysis-log.json',analytics)
    good={v.get('request') for v in rs if v['grade']=='通过' and v.get('request')}
    strict=[x for x in raw if x.get('insight') in (None,'ready') and not x.get('deck_template') and not any(e.get('error') for e in x.get('events',[])) and x.get('request') in good]
    intro+=['- 严格端到端通过 '+percentage(len(strict),len(raw))+'。分析调用记录中返回的总令牌数为 '+str(sum(v.get('tokens') or 0 for v in analytics))+'。']
    if not old:
        manifest=json.loads((folder/'fixed.json').read_text('utf8'))
        ask=lambda x:manifest['cases'][x['case']-1]['turns'][x['turn']-1]
        opened=[x for x in rs if ask(x).get('claim')]
        intro+=['- 开放题必要事实与限制通过 '+percentage(sum(x['grade']=='通过' for x in opened),len(opened))+'。非必要澄清 '+str(sum(x['status']=='need_clarification' and ask(x).get('status')!='clarify' for x in rs))+' 次，无依据结论命中 '+str(sum(x.get('why')=='无依据结论' for x in rs))+' 次。',
                '- PPT 下载后重新打开 '+percentage(sum(x.get('export')=='ready' for x in rs),sum(bool(ask(x).get('deck')) for x in rs))+'，P50 / P95 为 '+pct([x['deck_ms'] for x in rs if x.get('export')])+' 毫秒。']
    intro+=['','## 失败明细','','首错轮次按会话记录。'+('无首错' if not firstfail else '、'.join(str(k[0])+' 组第 '+str(k[1])+' 遍在第 '+str(v)+' 轮' for k,v in sorted(firstfail.items())))+'。','']
    for x in missed:intro+=['- '+str(x['case'])+' · '+str(x['rep'])+' 遍第 '+str(x['turn'])+' 轮，'+x.get('text',x.get('question',''))+'　'+x.get('why',x.get('reason',''))]
    intro+=['','[完整结果](results.jsonl) · [调用与任务追踪](traces.jsonl) · [解读日志](analysis-log.json) · '+('[原评分](grades.json)' if old else '[测试集与独立期望值](fixed.json)')]
    (folder/'score.md').write_text('\n'.join(intro),'utf8')
    print(folder.name,stat(rs),len(strict),len(analytics))
    return rs
if __name__=='__main__':
    for n in sys.argv[1:]:report(OUT/n)
