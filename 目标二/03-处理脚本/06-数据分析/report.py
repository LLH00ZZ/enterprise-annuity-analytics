"""离线重建本批实测报告、候选配置和演示页面。"""
import argparse,re
from collections import Counter
from grade import *
from visual import generate
from recheck import validation

def table(header,rows):
    return '\n'.join('| '+' | '.join(map(str,row))+' |' for row in [header,['---']*len(header),*rows])
def label(row):
    return ', '.join(f'{k} × {v}' for k,v in Counter(row['errors']).items()) or '无'
def render(tag):
    assert re.fullmatch('[a-zA-Z0-9_-]{1,30}',tag)
    dest=OUT/tag
    rows=audit(tag)
    dump(dest/'grades.json',rows)
    ranked=[r for r in rows if r['score'] is not None]
    other=[r for r in rows if r['score'] is None]
    assert len(rows)==len(MODELS) and ranked
    winner=ranked[0];name=winner['model']
    assert winner['insight']['accepted']==3,'候选未通过三类证据检查，暂不推荐'
    supplement=validation(name,tag)
    checks=sum(v['hits'] for v in supplement.values())
    total=sum(v['n'] for v in supplement.values())
    assert checks==total
    dump(HERE/'analysis_model.json',dict(model=name,scope='06-数据分析',tag=tag,selection='pilot',data_sha256=sha(DB.read_bytes()),use_verified_inputs=True))
    generate(tag,rows,name)
    def stat(r):return f"{r['hits']}/{r['total']}"
    comp=table(['模型','有结构的回复 / 请求','明细客观项','解读客观项','解读中位秒','综合分','异常'],
         [[r['model'],f"{r['ok']}/{r['requests']}",stat(r['raw']),stat(r['insight']),r['median'],r['score'],label(r)] for r in ranked])
    topics=table(['模型','全国','规模','业绩','解读完整达标题数','已上报 Token'],
         [[r['model'],*r['topics'],str(r['insight']['accepted'])+'/3',f"{r['tokens']:,}"] for r in ranked])
    failed=table(['模型','请求数','本次情况'],[[r['model'],r['requests'],label(r)] for r in other])
    results=[read(p) for m in MODELS for p in sorted((dest/m).glob('*.json'))]
    assert len(results)==sum(r['requests'] for r in rows)
    n=len(results)
    when=min(x['at'] for x in results)[:10]
    types=Counter(x.get('error','结构化回复') for x in results)
    stable=[r['model'] for r in ranked if r['insight']['accepted']==3]
    outputs=[read(dest/name/('D'+str(i)+'.json')) for i in (1,2,3)]
    from crosscheck import calculate
    facts=calculate()
    dump(OUT/'crosscheck.json',facts)
    nationwide=facts['national'];scale=facts['scale'];z=scale['zhaoshang'];perf,_,zero=facts['performance']
    ai=table(['场景','可核对的真实数据','入选模型短评'],[[k,t,r['note'].replace('|','／')] for k,t,r in zip(['全国基本情况','投管人规模','投管人业绩'],[
      f"2026Q3 积累基金同比 {fmt(nationwide['2025Q3-2026Q3']['accumulated_yi']['growth_pct'])}%，环比变化 {nationwide['2026Q2-2026Q3']['accumulated_yi']['delta']} 亿元。",
      f"2026Q3 {scale['top3'][0]['name']}规模第一，{scale['max_delta']['name']}增量第一。招商基金由第 {z['previous_rank']} 名至第 {z['rank']} 名，份额环比 {z['share_change_pp']} 个百分点。",
      f"甲表为 2025Q1 单一固收当年累计，华夏减招商为 {perf['difference_pp']} 个百分点。乙表为同季集合固收，新华养老 {zero['items'][0]['return_pct']}% 有效，银华基金无样本。丙表为 2026Q3 单一含权益类。"],outputs)])
    summary=read(dest/'spec.json')
    errors=[]
    for row in rows:
        for item in row['detail']:
            if item['accepted'] or '未发起' in item['flags']:continue
            errors.append(dict(model=row['model'],**item))
    dump(dest/'exceptions.json',errors)
    blocks=f"""# 目标三 · 3.1 企业年金分析模型摸底

{when}　·　批次 {tag}　·　[打开离线试验页](./三类分析与模型实测.html)　·　[复跑说明](./README.md)

## 结论

建议以 **`{name}`** 作为 06 模块的首选分析模型。10 项主测收到 {winner['ok']} 份结构化回复。去除有歧义的字段后，跨季度明细题的客观项 {stat(winner['raw'])}，给定已核验指标后的判断和证据引用 {stat(winner['insight'])}。三道解读请求的中位耗时 {winner['median']} 秒。已在 [候选配置](./analysis_model.json) 记录，尚未切换既有网页服务。

建议页面以查询程序提供的数值和排名为准，模型解释变化与局限。短评如与复算冲突，应隐藏短评并保留图表与来源。金额、比例和百分点要分别展示。未披露、无样本和真实零值分别处理。

## 真实业务案例

{ai}

[独立 SQL 复算](./results/crosscheck.json) · [三道解读输入及答案](./results/{tag}/evidence.json) · [入选模型的逐题结果](./results/{tag}/{name}/)

## 同题对照

内部手册的 16 个对话模型标识及调用示例 EFundGPT-air 一共 17 个。均使用当前配置的内部 Chat Completions 接口。没有将 Embedding、重排、OCR 或图像生成接口计入对话模型。每个模型先尝试一题覆盖三类业务的联合初筛。{len(ranked)} 个模型发起了完整 10 题，{len(other)} 个未进入完整比较。主测 {n} 次，{'，'.join(str(k)+' '+str(v)+' 次' for k,v in sorted(types.items()))}。下表仅展示发起全部题目的模型，超时题按零分。非严格 JSON 若可从代码围栏解析，保留业务分并扣格式分。

{comp}

### 各业务场景表现

{topics}

解读完整达标要求该题数值和引用、文本要点及格式同时通过。三题均达标的有 {'、'.join(stable)}。中位耗时按有结构的三类解读请求统计，样本小，不代表长期性能。Token 为 10 项已返回的接口用量之和，未上报的不作估算，无法据此推算实际账单。

### 未完成整套题的接口

{failed}

403 表示本次访问被拒，404 表示当前资源或模型标识未找到。连续两次超时只说明未在本轮等待窗口内收到答案。均不作为模型能力低的证据。不会改用外部服务。

## 测试与评分方法

1. 使用 [正式库](../../05-数据库与查询/annuity.sqlite) 的 20 个展示季度和 22 家投管人数据，覆盖 2021Q4 至 2026Q3。仅向内部模型发送公开业务字段、题面和输出要求，留在本机的有标准答案、数据库记录号和校验摘要。库 SHA-256 为 `{summary['db']}`。业务函数与独立 SQL 复核了关键数据，调用前后校验同一数据库版本。
2. A 为联合初筛，不计入综合分。B、C 两组分别以 2026Q3、2025Q4 为观察期，每组各考一题全国、规模、业绩。全国比较同比、环比和下降季度，规模要求排序并计算前三家合计占比，业绩检查同组排名、收益差方向及附表的零值与缺失。两组共 44 个无歧义客观项。D 组三题用程序算好的指标测试解释和反驳错误归因，共 15 个客观项。
3. B1 和 C1 原题的前两项既有模型返回企业与职工当季值，也有返回其同比增幅。所有模型在这两题统一只核对末五项，缺项或多余项仍作格式检查。原题、答案和原始字段保留在 [题集](./results/{tag}/tasks.json) 与各模型目录。附加验证只测试入选模型，不回填排行榜。
4. 单题按客观项 60 分、中文短评 30 分、格式 10 分计算。数值使用十进制四舍五入到题定精度，按字段逐项比对。短评以 [grade.py](./grade.py) 的方向、实体、可比限制和归因提示短语命中率计分，命中已定义的额外断言或口径错误会失去短评分。格式检查 JSON 键、长度以及数字代号。解读与明细各占一半，三类业务等权。短语评分可能误判，分数用于初筛，不代表业务准确率。
5. 联网固定 temperature=1.0、非流式，连接超时 8 秒、读取超时 60 秒。请求被拒或资源不存在时停止该模型后续试题，首两次连续不可用时停止扩测。使用同一任务集、同一提示词和独立上下文。每题主测一次，模型生成有随机性，后续需补更多季度与业务人员盲评。

## 复核与下一步

单独为首选模型补测 5 次，将两季全国题改成七个明确字段，再将三组事实换序或改变证据标号。[客观项 {checks}/{total}](./results/{tag}/supplement/{name}/checks.json)，未计入主测。主测与补测共 {n+len(supplement)} 次请求。

[模型评分明细](./results/{tag}/grades.json) · [异常和扣分项](./results/{tag}/exceptions.json) · [版本与提示词摘要](./results/{tag}/spec.json)

本轮完成目标三的模型摸底和离线展示。下一步接通按查询条件刷新图表与洞察的交互流程，绑定当前机构、期间、口径与来源，加入失败回退和缓存，再独立做页面联调。意图理解、上下文改写和检索路由另行评估。
"""
    (HERE/'3.1-分析模型摸底与选型.md').write_text(blocks,encoding='utf8')
    daily=f'今日完成企业年金历史数据验收，覆盖近五年 175 份报告和 22 家投管人，210 道查询回归题全部通过。随后启动可视化查询与 AI 洞察开发，用真实数据测试了 17 个模型，初选 {name}，并完成行业概况、投管人规模和业绩的可视化原型。明日计划评估大模型如何理解追问、改写问题和选择检索方式，后续推进图表与 AI 洞察联动。'
    (HERE/f'实习日报-{when}.md').write_text(daily+'\n',encoding='utf8')
    print(name,when,len(ranked),'models',n,'attempts',types)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--tag',default='run1')
    render(parser.parse_args().tag)
