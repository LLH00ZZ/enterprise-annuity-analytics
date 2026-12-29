"""审核证据，生成报告。仅显式 --check-off 在所有检查通过后更新原需求的勾选。"""
import sys,re
sys.dont_write_bytecode=True
from catalog29 import *
from chain29 import upstream
from model29 import PROMPT_VERSION
from evaluation import stats
from collections import Counter
def check(ok,msg):
    if not ok:raise RuntimeError(msg)
def pct(pair):return f'{pair[0]}/{pair[1]}（{100*pair[0]/pair[1]:.1f}%）' if pair[1] else '无样本'
def report():
    live,local,chain=[read(OUT/f) for f in ('live.json','offline.json','chain.json')]
    meta=read(KNOW/'manifest.json')
    check(upstream()==read(OUT/'upstream-before.json') and chain['upstream_unchanged'],'上游变更')
    check(chain['reports']==chain['report_routes_verified']==175 and len(chain['logical_hashes'])==18 and chain['views_equal']==7,'来源和重建')
    check(meta['cache_sha']==digest(CACHE) and meta['version']==version()==chain['version'],'查询层版本')
    check(len(read(KNOW/'sql_examples.json'))==42,'示例数')
    tests=read(OUT/'test_cases.json')
    check(50<=len(tests)<=100 and len({c['id'] for c in tests})==len(tests),'题集')
    codes=[]
    for item in [local,live]:
        check(item['db_sha256']==digest(DB)==chain['db_sha'],'数据库版本不符')
        check(item['test_sha']==digest(OUT/'test_cases.json'),'题集变更')
        check(item['version']==meta['version'] and item['prompt_version']==PROMPT_VERSION,'提示词版本')
        check(all(digest(HERE/f)==h for f,h in item['source_files'].items()),'评测后代码有变更，需要复测')
        check([x['id'] for x in tests]==[x['id'] for x in item['results']],'缺少测试项')
        check(stats(item['results'])==item['summary'],'统计不一致')
        for k,gate in [('SQL执行',.95),('明确问题',.95),('核心十题',1),('正确澄清',.90),('越权拦截',1),('数字复核',1)]:
            n,d=item['summary']['scores'][k]
            check(d>0 and n/d>=gate,k)
        check(not item['summary']['errors'],'需处理未通过案例')
    check(live['model']==MODEL and live['summary']['requests']>0,'需要内部模型联调')
    check(all(any(e['stage']==stage and e.get('http')==200 and not e.get('error') for r in live['results'] for e in r['events']) for stage in ('intent','text2sql','data2text')),'模型阶段未覆盖')
    log=(OUT/'unit.log').read_text(encoding='utf8')
    count=int(re.search(r'Ran (\d+) tests',log)[1])
    check(count>=33 and log.strip().endswith('OK'),'模块测试')
    for tag in ('browser','browser-live'):
        browser=read(OUT/(tag+'.json'))
        check(not browser['errors'] and browser['live']==tag.endswith('live') and set(browser['passed'])==set('metadata comparison rows report followup clarification choices line mobile filter safeDOM'.split()),'浏览器测试')
    s=live['summary'];sl=local['summary']
    retry=[r for r in live['results'] if any(e.get('error') for e in r['events'])]
    events=Counter(e['stage'] for r in live['results'] for e in r['events'])
    text=f"""# 2.9 自然语言查询验收记录

**结论**　模块测试 {count}/{count}，离线与内部模型两轮 HTTP 测试各 {len(tests)} 题。已完成只读查询、模型生成、确定性回退、真实浏览器和来源回查。详细问题、条件、标准结果与实测回答均保留在本目录。

| 验收项 | 离线 | 内部模型 | 需求门槛 |
| --- | ---: | ---: | ---: |
"""
    for k,gate in [('SQL执行','95%'),('明确问题','95%'),('核心十题','100%'),('正确澄清','90%'),('越权拦截','100%'),('数字复核','100%'),('总体','记录'),('独立扩展题','记录')]:
        text+=f"| {k} | {pct(sl['scores'][k])} | {pct(s['scores'][k])} | {gate} |\n"
    text+=f"""
## 取数与打分

- 版本为 `{MODEL}`，提示词 `{PROMPT_VERSION}`，数据版本 `{meta['version']}`。测试一次使用 {live['workers']} 个工作线程，单个会话内按提问顺序执行。正式库 SHA-256 为 `{digest(DB)}`。
- T01–T10 复用指定核心验收情景，T11–T90 为扩展和边界题。问句不与 42 条提示词示例逐字重复。参考结果由独立指定的季度、机构和口径调用 2.7 基准函数生成，另校验已知数值、原表、排名方向、条数、排序、字段状态、链接与口径。复用计算函数意味着可能共享同一业务规则错误，样本通过率不代表所有自由问法的准确率。
- SQL 执行包含返回空集的阈值题。明确问题包含无有效样本等可确定状态。答复数字复核按文本逐项匹配季度、结果表、差值和计数，关键案例另查归属与方向。状态、拒绝和追问不强制发往模型。
- 模型首次查询计划通过 {pct(s['scores']['模型首次计划通过'])}，允许有限纠错后 {pct(s['scores']['模型含纠错后计划通过'])}。路径分布为模型 SQL {s['paths'].get('model_sql',0)}，模型确认条件与业务函数 {s['paths'].get('model_function',0)}，本地兜底 {s['paths'].get('fallback',0)}，本地判断 {s['paths'].get('guard',0)}，直接回查 {s['paths'].get('source',0)}。
- 本次联调共 {s['requests']} 次模型请求，SQL 生成 {events['text2sql']} 次、条件提取 {events['intent']} 次、受约束的中文解读 {events['data2text']} 次，返回用量合计 {s['tokens']:,} tokens。不含摸底、先前试跑与浏览器测试。
- 全部 HTTP 请求 P50 / P95 为 {s['p50']:.3f} / {s['p95']:.3f} 秒，实际调用模型的请求为 {s['live_p50']:.3f} / {s['live_p95']:.3f} 秒。离线为 {sl['p50']:.3f} / {sl['p95']:.3f} 秒。延迟受接口负载影响。
- 当前未通过项为 {s['errors'] or '无'}。本次出现纠错、模型异常或模板降级的题号为 {', '.join(r['id'] for r in retry) or '无'}。可查看分项记录中的 events、warnings 和 path。

## 发现与处理

1. 首次离线试问把“哪五家最低”只取了一家，把“出自哪里”误当成普通查询。已修正数量、别名、来源识别，增加全行业重置机构和多轮上下文回归。
2. 早期联调 T14 的模型请求约 30 秒未取得响应，自动使用本地编译的同条件查询。T21 首次 SQL 结构不匹配，重新生成后通过。现已明确固定精度排序列、并列次序和 LIMIT 绑定。原记录见 [29.3 首轮联调](./live-29.3.json)。
3. 独立测试覆盖 429、坏 JSON、错误 SQL、错误数值、超时、过量行、越权、会话隔离、失效及只读 CTE。校验未通过时最多重新请求两次，越权指令直接拒绝。无法确认意图或超过数据范围时不向前回填。
4. 页面实测用本机 Edge 分别执行离线和真实模型流程，每轮通过 11 项。对照 1280 像素桌面与 390 像素手机视口，验证图表、数据表、追问、澄清、筛选和报告点击。PDF 在浏览器中打开，HTML 与 DOCX 下载到用户端查看。
5. 已核对 175 个原件哈希和 175 个来源接口响应。用已有标准化数据在独立内存库重建，18 个逻辑对象与正式库相同，重复加载跳过 175 份。7 个视图逐行一致。前三个模块的 20 个项目文件和正式库共 21 个文件哈希不变。未重新发起爬取，也未改写历史库。

## 证据与复跑

[运行说明](../README.md) · [模块日志](./unit.log) · [90 题及参考值](./test_cases.json) · [离线](./offline.json) · [内部模型](./live.json) · [重建与来源](./chain.json) · [浏览器联调](./browser-live.json) · [桌面截图](./desktop.png) · [手机截图](./mobile.png)

| 题号 | 问题 | 结果状态 | 路径 | 返回行数 | 判定 |
| --- | --- | --- | --- | ---: | --- |
"""
    for row in live['results']:
        text+='| '+' | '.join(map(str,[row['id'],row['question'],row['actual'],row['path'],row['row_count'],'通过' if row['pass'] else row['errors']]))+' |\n'
    (OUT/'验收报告.md').write_text(text,encoding='utf8')
    return count,len(tests),s
def update(count,n,summary):
    doc=ROOT/'2.9-自然语言查询与Text2SQL开发需求.md'
    text=doc.read_text(encoding='utf8')
    link='./03-处理脚本/04-自然语言查询'
    milestone=f"""**进度**　2.9 的 3.2–3.9 已完成。独立模块测试 {count} 项，离线和内部模型各 {n} 题，另已核验 175 份原件、重建一致性和浏览器操作。所有新增实现、查询投影与验收产物都在 [04-自然语言查询]({link}/)，前三个模块及正式库保持原样。本文归属[目标二](./目标二-执行计划.md)。

**交付入口**　[运行与接口说明]({link}/README.md) · [启动问数]({link}/启动问数.cmd) · [命令行]({link}/chat.py) · [验收报告]({link}/reports/验收报告.md) · [测试题与标准结果]({link}/reports/test_cases.json)

**实测边界**　当前版本覆盖全国概况、投管人规模、同口径业绩及其追问。内部模型测试中有 {summary['scores']['模型首次计划通过'][1]} 题进入模型路径，其余由本地澄清、拦截或回查。数据不足或口径不明时不推测答案。测得的通过率仅针对该题集。"""
    text=text[:text.index('**进度**')]+milestone+'\n\n'+text[text.index('**数据基准**'):]
    text=re.sub(r'^- \[ \] (\*\*3\.[2-9])',r'- [x] \1',text,flags=re.M)
    for before,after in [
      ('后续接入时单独配置模型','查询模块单独指定模型'),('真实会话保持能力仍待验收','真实会话测试详见本页验收报告'),
      ('当前基础与缺口','交付情况'),('已有 17 张实体表、10 个视图，需精简模型输入','在既有库上生成 7 个只读业务视图'),
      ('，需结构化','，已生成结构化配置'),('已有机构映射，需补口语表达与交互','已接入别名、口语、时间与选项消歧'),
      ('已有模型摸底，待实现正式生成器','已接入内部模型与 42 个可执行示例'),
      ('已有只读连接，待实现面向模型的校验','已实现语法树、受控语句、只读连接与授权回调'),
      ('待实现系统化校验','已实现事实白名单和模板回退'),('待实现会话存储','已实现进程内会话、重置及超时'),
      ('已有环境与数据回归，需补端到端评测','HTTP、网页、真实模型和浏览器已联调'),
      ('**拟定接口**','**已实现接口**'),('**第一个可运行版本的目标体验**　先跑通终端，再接 HTTP 和网页。以下是未来交互示例，当前可执行的是前置摸底脚本。','**交互示例**　运行命令行或网页即可查询。终端添加 `--sql` 可以查看实际参数化语句和绑定值。'),
      ('目标二阶段如先开发查询原型，放在 `03-处理脚本/04-自然语言查询/`，生成配置放在 `05-数据库与查询/自然语言查询/`，验收放在 `06-验收/2.9/`。后续接口复用同一服务。','本次交付将配置、查询投影、网页和验收记录全部放入 `03-处理脚本/04-自然语言查询/` 的 `knowledge/`、`web/` 和 `reports/`。上方目标三目录仅为后续拆分参考。历史摸底记录保持原位。'),
      ('模型摸底先于正式实现。勾选代表该项已按对应标准完成。','模型摸底先于正式实现。勾选代表该项已按对应标准完成。')]:
        text=text.replace(before,after)
    check(len(re.findall(r'^- \[x\] \*\*3\.[1-9]',text,re.M))==9,'阶段勾选')
    check(len(re.findall(r'^## ',text,re.M))==15,'章节数')
    for ref in re.findall(r'\]\((\./[^)]+)\)',text):check((ROOT/ref.split('#')[0]).exists(),ref)
    doc.write_text(text,encoding='utf8')
if __name__=='__main__':
    result=report()
    if '--check-off' in sys.argv:update(*result)
    print('验收通过，模块测试与题目数',result[:2],'更新原需求', '--check-off' in sys.argv)
