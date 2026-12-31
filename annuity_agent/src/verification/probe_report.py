from .role_probe import OUT,readrows,save
from planning.contracts214 import role_config
import json,sys
from collections import Counter
def report(folder):
    doc=['# 2.14.2　图表、PPT 与问数规划模型实测','']
    calls=[r for p in folder.glob('*.jsonl') for r in readrows(p)]
    status=Counter(r.get('http',r.get('error')) for r in calls)
    doc.extend([f'17 个候选，9 个可用。全程 {len(calls)} 次内部 API 请求，HTTP 200 共 {status[200]} 次，403 共 {status[403]} 次，404 共 {status[404]} 次，其余错误 {len(calls)-sum(status[k] for k in [200,403,404])} 次。响应按角色独立配置，不记录密钥。','',
    '## 选型','',
    '- 图表用 kimi-k2.5 处理需要理解表达偏好的选图。保留集 24/24，P95 为 781 毫秒。固定筛选、切图与重绘始终走本地。',
    '- PPT 用 glm-5.1 选择分析开篇，保留集 12/12，P95 为 2,328 毫秒。开发集有一次未达标，故限制等待时间并保留原序模板。qwen3.6-plus 作为备选，保留集 11/12。两者合计全测均为 35/36，优先保留集准确性。',
    '- 问数规划保留 deepseek-v4-flash 作为语义来源，保留集 16/24，高于 pro 的 11/24。独立生成最终条件未达直接采用要求。明确顺序、排除、时间和来源由程序复核。暂不启用额外 Judge。分析沿用已验证的 3.1 模型。','',
    '## 方法和限制','',
    '第一轮对完整结构评分。筛选时每角色四个小题合并为一次请求，规划无全对，补充了歧义和顺序指令后复测，并保留现有模型对照。全测 24 道选图、12 段材料、24 道条件规划，逐题三遍，前 2/3 用来选出两个候选，锁定后才发最后 1/3。超时计入失败，禁用自动重试。统计原始命中率，稳定表示同题三次全部正确。模板只看数据形态和有效性，不读自然语言。',
    '',
    '第二轮换为受限决策，图表使用其他机构与时间组合，报告复用部分历史主题并更换顺序要求，程序先排除无效材料。测试目标为图型或首个主题，未要求模型接管渲染。不宜直接比较两轮百分比。程序可重现的第二轮得分由选择正确 85 分、三遍全对 10 分和延迟 5 分组成。首答合法率至少 95%、留出综合分至少 85，再比较稳定性与模板收益。无可核对单价，仅统计令牌。全部结果只代表本次样本。',
    '',
    '第一轮按引用绑定、布局、顺序、稳定和时延评分。布局用命中参考规格衡量，另检查匿名预览。B22 的折线连接了不同机构，A09 部分布局未按目标表达，E09 把三家横比排为表格。程序必须固定分组和模板。此处是图表和顺序样机，最终成品另在 2.14.7、2.14.9 和 2.14.10 验证。',
    '',
    '[候选及预检题](screen.json) · [原始规格测试](frozen.json) · [锁定记录](lock.json) · [受限测试](choice_inputs.json) · [图型预览](holdout_renders/chart/sheet0.png) · [页序预览](holdout_renders/deck/sheet0.png) · [回退策略](selection.json)',''])
    for name,label in [('choice_held','受限选择留出集'),('choice_dev','受限选择开发集'),('holdout','完整结构留出集'),('development','完整结构开发集')]:
        d=json.loads((folder/(name+'_scores.json')).read_text('utf8'))
        doc+=['## '+label,'','| 角色 | 候选 | 首答有效 | 完整通过 | 三遍全对 | P50 / P95 毫秒 | 令牌 | 分数 |','|---|---|---:|---:|---:|---:|---:|---:|']
        for role,group in d.items():
            for r in group:
                n=r['trials']
                doc.append(f"| {role} | {r['name']} | {r['valid']}/{n} | {r['exact']}/{n} | {r['stable']}/{n//3} | {r['p50']} / {r['p95']} | {r['tokens']} | {r['score']} |")
        doc+=['',f'[原始调用]({name}.jsonl) · [评分]({name}_scores.json)','']
    doc+=['## 复跑','', '在 src 下执行，使用新的批次名，避免混入此前调用。以下命令会使用内部接口。','~~~powershell']
    for line in ['role_probe','probe_run {} development','probe_control','probe_grade {} lock','probe_run {} holdout','probe_grade {} holdout','probe_render {} development','probe_render {} holdout','choice_probe {} dev','choice_probe {} held']:
        doc.append('python -B -m verification.'+((line if '{}' in line else line+' {}').format('r2')))
    doc+=['~~~','','此文为 r1 选型记录，新批次需要根据实际评分另建选型记录。']
    save(folder/'selection.json',{r:role_config(r) for r in ('plan','analysis','chart','deck')})
    (folder/'选型报告.md').write_text('\n'.join(doc),encoding='utf8')
    print(doc[2])
if __name__=='__main__':report(OUT/'probes/r1')
