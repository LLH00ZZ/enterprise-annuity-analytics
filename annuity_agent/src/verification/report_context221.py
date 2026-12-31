"""Produce an auditable Chinese scorecard from one completed run (no API calls)."""
from pathlib import Path
from statistics import median
import argparse
import json
import re
import sys

SRC=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SRC))
from planning.roster import directory

NAMES={x['id']:x['name'] for x in directory()}
FIELDS={'assets_yi':'规模（亿元）','assets_wan':'规模（万元）','share_pct':'市场份额',
        'portfolio_count':'全部组合数','return_pct':'收益率'}
BASIS={'SINGLE/FI/YTD':'单一固收当年累计','SINGLE/EQ/YTD':'单一含权益当年累计'}
LABELS={'original':'原问题与开放式追问','append':'增加与取消关注、缩小范围',
        'measure':'换指标和相对季度','ascending':'升序、跨季及单家取数',
        'returns':'收益率和组合口径','single':'单家场景对照','clear':'清除高亮',
        'different_wording':'换观察对象与组合数量','carry_two':'两家关注跨季保留',
        'scope_change':'单家与全行业往返','new_scale':'全新规模对话','new_return':'全新投资业绩对话'}

def who(ids):
    return '、'.join(NAMES.get(x,x) for x in ids)

def describe(c):
    scope=who(c['ids'])+'单家' if c['ids'] else '全行业'+('升序' if c['asc'] else '降序')
    chart='数值卡' if c['chart']=='card' else '柱状图'
    return ' · '.join(x for x in [c['period'],BASIS.get(c['basis'],''),FIELDS[c['metric']],scope,chart,
                                  '突出'+who(c['focus_ids']) if c['focus_ids'] else ''] if x)

def generate(folder):
    def load(name):
        return json.loads((folder/name).read_text(encoding='utf8'))
    run=load('run.json')
    summary=load('summary.json')
    rows=[json.loads(x) for x in (folder/'results.jsonl').read_text(encoding='utf8').splitlines()]
    cases=run['cases']
    n=run['repeat']
    expected={(k,i,j) for k in cases for i in range(1,len(cases[k])+1) for j in range(1,n+1)}
    actual={(r['case'],r['turn'],r['iteration']) for r in rows}
    if expected!=actual or len(actual)!=len(rows):raise ValueError('缺少结果或存在重复轮次')
    good=sum(r['passed'] for r in rows)
    if good!=summary['passed']:raise ValueError('汇总与明细不符')
    seconds=sorted(r['ms']/1000 for r in rows)
    models=sorted({m for r in rows for m in r.get('models',[]) if m})
    lines=['# 企业年金问数 2.21 多轮实测','',
           f"使用 {', '.join(models)} 和项目 SQLite 数据。{len(cases)} 组对话各独立运行 {n} 次。每次新建会话，组内连续提问，不跳过失败后的追问。",'',
           '| 评测项 | 结果 |','|---|---:|',
           f'| 问答轮次通过 | {good}/{len(rows)}（{good/len(rows):.1%}） |',
           f'| 每次均通过的问题 | {summary["stable"]}/{summary["unique_turns"]} |',
           f'| 全程通过的会话 | {summary["complete"]}/{summary["sessions"]} |',
           f'| 一次规划调用即通过的轮次 | {summary["single_call_pass"]}/{len(rows)} |',
           f'| 发生多次规划调用的轮次 | {summary["retried_turns"]} |',
           f'| 规划读取超时次数 | {summary["read_timeouts"]} |',
           f'| 问数接口耗时中位数 | {median(seconds):.2f} 秒 |',
           f'| 问数接口耗时 P95 | {seconds[(len(rows)*95-1)//100]:.2f} 秒 |','',
           '每轮核对模型调用、会话提交、查询对象、关注名单、指标、季度、单位、图型及顺序。使用独立 SQLite 查询比对明细和每个图上数据点的数值与来源，收益率还核对样本状态和排名。耗时包含问数接口内的重试，未计入异步 AI 解读和浏览器绘制。','',
           '模型决定关注名单的替换、追加、移除、清空，以及是否单独取数。程序校验名单和查询条件，按已确认的结果取数、排序、绘图。无效提案或接口超时不应覆盖已确认的查询。','',
           '[问题和预期](run.json) · [逐轮模型输出与核对结果](results.jsonl) · [汇总](summary.json) · [失败记录](failures.json)','']
    for k,questions in cases.items():
        lines.extend(['## '+LABELS.get(k,k),'','| 轮次 | 问题 | 预期 | 通过 |','|---:|---|---|---:|'])
        for i,c in enumerate(questions,1):
            subset=[r for r in rows if r['case']==k and r['turn']==i]
            passed=sum(r['passed'] for r in subset)
            lines.append(f"| {i} | {c['question']} | {describe(c)} | {passed}/{n} |")
        lines.append('')
        for r in rows:
            if r['case']==k and not r['passed']:
                a=r['actual']
                desc='、'.join(r['issues'])
                lines.append(f"- 第 {r['iteration']} 次第 {r['turn']} 轮未通过（{desc}）。实际状态 {a['status']}，返回 {a.get('rows',0)} 行，关注机构为{who(a['focus_ids']) or '空'}。")
        lines.append('')
    (folder/'report.md').write_text('\n'.join(lines),encoding='utf8')
    print(folder/'report.md')

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('run_id')
    name=ap.parse_args().run_id
    if not re.fullmatch('[A-Za-z0-9_-]+',name):ap.error('无效的运行编号')
    generate(SRC.parent/'acceptance'/'context221'/name)
