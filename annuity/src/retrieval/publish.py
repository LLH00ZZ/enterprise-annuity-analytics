"""Update the requested checklist only after the evidence gates pass."""
from report import report,read,save,load,REPORT,HERE,cat
from adapter29 import configured
import re
def publish():
    summary=report()
    for s in ['90','dev','sealed']:
        check=read('check-'+s)
        assert check['passed']==len(check['rows'])
        assert [x['digest'] for x in check['rows']]==[x['digest'] for x in read(s+'-enhanced-offline')['rows']]
    target=cat.ROOT/'2.10-检索增强与Text2SQL泛化能力优化开发需求.md'
    body=target.read_text(encoding='utf-8-sig')
    backup=HERE/'frozen'/'requirements-before.md'
    if not backup.exists():backup.write_bytes(target.read_bytes())
    prefix='./src/retrieval/'
    def change(start,new):
        nonlocal body
        body,n=re.subn('^'+re.escape(start)+'.*$',lambda m:new,body,flags=re.M)
        assert n==1,(start,n)
    change('**当前状态**','**当前状态**　2.10.0–2.10.8 已在 05 独立入口完成开发和脚本验收。原有 2.9 入口、前四个模块和正式库保持原样。[启动与复跑说明]('+prefix+'README.md) · [验收报告]('+prefix+'reports/验收报告.md) · [逐题错误明细]('+prefix+'reports/errors.json)')
    change('**业务卡结构示例**','**业务卡结构示例**　以下是设计示意。实际字段由 `build_corpus.py` 生成，包含指标别名、冲突对象、强制适用规则和来源字段。')
    change('**本次范围**','**本次范围**　05 通过适配器只读复用上游业务库、知识字典、SQL 校验和复算逻辑。所有新增代码、索引和测试证据在 `annuity/src/retrieval/` 内。下表列出当前实现的责任划分。')
    body=body.replace('| 待开发脚本 |','| 实现脚本 |').replace('示例为设计草案，未上线。','以下为概念接口示意。实际字段见 `resolve.py` 与开发审计结果。').replace('后续再编写 **120 条独立问题**，建议分为','已新增 **120 条独立问题**，分为').replace('按同义问法族和整段会话划分','按表达和完整会话划分')
    change('以上指标属于','以上指标属于 2.10 的验收门槛。早期 64 题只用于接口诊断。第十节记录独立开发集、封存集和 90 题回归的实际成绩。') if '以上指标属于' in body else None
    body=re.sub(r'(?m)^- \[ \] \*\*2\.10\.([2-8])　',r'- [x] **2.10.\1　',body)
    assert len(re.findall(r'(?m)^- \[x\] \*\*2\.10\.\d　',body))==9
    if '**建议下一步**' in body:change('**建议下一步**','<!-- acceptance-start -->\n<!-- acceptance-end -->')
    first,tail=body.split('<!-- acceptance-start -->')
    _,rest=tail.split('<!-- acceptance-end -->')
    a,b,n=summary['oral']
    rows=summary['stages'][0]
    evidence=f"""
### 10.1 独立验收结果

| 核查项目 | 实测结果 |
| --- | --- |
| 兼容性与隔离 | 原 90 题离线和联网均 90/90。前四模块、公共脚本和业务库共 {summary['checked']:,} 份文件摘要零变化 |
| 封存集 80 题 | 原版联网 {summary['old']}/80，仅修规则离线 {read('sealed-rules-offline')['passed']}/80，增强版联网 {summary['new']}/80。开发集另计 40/40 |
| 明确口语 | 原版 {a}/{n}，增强版 {b}/{n}。缺项问题正确追问 7/7，无必要追问 0/65 |
| 识别与检索 | 规则直达与约束后候选在执行前命中 57/57，多目标 16/16。纯融合前 3 只有 54/57 和 12/16，不能单独放行 |
| Text2SQL | 25 道应走 SQL 的题，首次合规 {rows[2]} 道，纠错通过 {rows[3]} 道，本地回退 {rows[4]} 道。最终 25/25，全部可查业务题 65/65 |
| 独立测试 | 模块 {summary['tests']}/{summary['tests']}，Edge 离线及联网各 15 项通过。离线再次复跑 210 题，结果摘要全部一致 |
| 性能 | 明确快路额外检索调用 0。封存集 14 次增强检索的 P95 为 {summary['p95']:.0f} 毫秒。另做每题强制精排的压力测试，5 次超时、1 次预算不足，均保留原候选 |

**当前启用范围**　05 使用规则、BM25、内部向量、RRF 和业务约束。按需精排在封存集触发 9 题，最终成绩与关闭时相同，未启用任何精排任务族。SQL 示例精排保持关闭。将 [settings.json]({prefix}settings.json) 中的 `mode` 改为 `legacy` 并重启 05 即可切回旧版。04 原入口不受影响。

**证据边界**　上述勾选对应脚本开发和自动化验收。测试题由项目内部构造，不能外推为任意问题的准确率。19 条相近口径由独立模型盲审并与标注核对，未进行双人人工业务签字。详细分母、方法对照、纠错与降级见[完整报告]({prefix}reports/验收报告.md)。
"""
    body=(first+'<!-- acceptance-start -->\n'+evidence+'\n<!-- acceptance-end -->'+rest).replace('`',chr(96))
    save(HERE/'settings.json',dict(mode='enhanced',rerank_families=[],sql_rerank=False))
    service=configured(False)
    assert service.mode=='enhanced' and service.ask('2025Q2招商手里管了多少钱')['status']=='ok'
    tmp=HERE/'.tmp'/'requirements.tmp'
    tmp.write_text(body,encoding='utf8')
    tmp.replace(target)
    assert target.read_text(encoding='utf8')==body
    print('published',target.name,'9/9')
if __name__=='__main__':publish()
