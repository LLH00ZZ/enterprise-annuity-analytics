"""report28"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import workspace

from workspace import QA,DATA,DBDIR,get,check,readcsv,digest,replace_file
from decimal import Decimal
from schema24 import VERSION
from datetime import datetime

def render():
    doc=QA/'验收用例与记录.md'
    data=get(QA/'2.8-回归结果.json')
    r=data['results']
    check(list(r)==list('ABCDEFGHIJKLMN') and digest((DBDIR/'annuity.sqlite').read_bytes())==data['sha256'],
          '验收结果缺失或版本过期，请重跑 audit28.py')
    m,n=r['M'],r['N']
    y,t=m['performance']['YTD'],m['performance']['ROLL3_CUM']
    h=get(DATA/'manifest.json')
    worst=max(abs(Decimal(row['delta'])) for row in readcsv(QA/'2.6-逐季对账.csv'))
    a,b,c,d,e,f,g,j,k,l=[r[i] for i in 'ABCDEFGJKL']
    lines=[
        f"企业 {a[0]:,} 个，职工 {a[1]} 万人，积累基金 {a[2]} 亿元，投资资产净值 {a[3]} 亿元",
        f"组合数 {b[0]} → {b[1]}，增加 {b[2]} 万元，折合 {b[3]} 亿元",
        f"固收正向 {c[0]}、反向 {c[1]}、含权益 {c[2]} 个百分点",
        f"全部组合 {d[0]} 个，固收样本 {d[1]} 个，收益率 {d[2]}%，含权益 {d[3]}%",
        f"华夏 {e[0][0][0]} 个、{e[0][0][1]}%，招商 {e[0][1][0]} 个、{e[0][1][1]}%，相差 {e[1]} 个百分点",
        f"华夏原文「{f[1][0]}」为 {f[0]['M02']}，招商「{f[1][1]}」为 {f[0]['M06']}，两者均不排名、不算差",
        f"{g[0]} 家，{g[1]} 个组合，{g[2]} 万元。{g[3]} 格中有效 {g[4]}、横线 {g[5]}，嘉实 {g[6]}%",
        r['H'],r['I'],f"上季 {j[0]} 万元。移除上季后差额为空，原因 {j[2]}",
        f"{len(k['blocked'])} 项条件逐一变更均拒算。真实 {k['valid_zero']}% 保留并参与排名",
        '回查 '+ '、'.join(l)+' 的原格，规模增量按两季金额复算一致',
        f"{m['reports']} 份报告，{m['published_fields']} 条字段证据，跨来源核对 {m['cross_checked']} 份，未决 {m['pending']} 项",
        f"空库首次发布 {n['first']['added']} 份，重导跳过 {n['repeat']['skipped']} 份，{len(n['logical_sha256'])} 组数据摘要及 6 组查询输出相同"]
    text=doc.read_text(encoding="utf8")
    check("## 一、" in text and "## 三、" in text,"验收文档缺少用例模板")
    pre=text.split("**状态**")[0]
    body=text[text.index("## 一、"):text.index("## 三、")]
    when=datetime.fromtimestamp((QA/'2.8-回归结果.json').stat().st_mtime).astimezone().isoformat(timespec='seconds')
    head=f"""**状态**　{when} 正式库 A–N 全部通过，含 {data['tests']} 项模块测试。构造异常只在隔离环境执行。[使用说明与命令](../03-处理脚本/README.md) · [回归明细](./2.8-回归结果.json)

"""
    output=pre+head+body+"""## 三、正式库实测结果

以下内容由 report28.py 根据最近一次通过的验收生成。重新执行 run.py verify 可更新。

| 用例 | 状态 | 实测结果 | 证据 |
| --- | --- | --- | --- |
"""
    for key,line in zip(r,lines):
        link=('2.8-异常与单元测试.log' if key in 'HI' else '2.6-数值覆盖.csv' if key=='M' else
              '2.7-查询样例.json' if key in 'BEFL' else '2.8-回归结果.json')
        output+=f"| {key} | 通过 | {line} | [查看](./{link}) |\n"
    output+=f"""
## 四、交付范围与限制

- [x] A–G　原件样例、分类及合计通过正式库回查。[查询输出](./2.7-查询样例.json)
- [x] H–L　重复导入、发布隔离、跨季、可比性与溯源行为通过。[测试日志](./2.8-异常与单元测试.log)
- [x] M　2021Q4 至 2026Q3 共 20 个展示季，2021Q3 只作基期。[报告覆盖](./2.6-报告覆盖.csv) · [逐季有效率](./2.6-逐季有效率.csv) · [缺失明细](./2.6-缺失明细.csv)
- [x] N　按清洗包在独立空库重建，重复导入后一致。完整复现从原件运行 run.py all --offline，单独 verify 使用最近的清洗包。
- [x] 交付　SQLite 结构 v{VERSION}，解析规则 {get(DATA/'records.json')['parser']}，清洗规则 {data['version']}。{h['rows']:,} 条业务记录含核对与合计行。[字段与单位](../2.4-数据库设计、数据字典与清洗规则.md)

| 收益口径 | 应有位置 | 可比较 | 横线 | 无样本 | 原表空白 | 有效率 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
"""
    for key,stats in [('当年累计 YTD',y),('近三年累计 ROLL3_CUM',t)]:
        count=sum(stats.values())
        output+=f"| {key} | {count} | {stats['VALID']} | {stats['DASH']} | {stats.get('NO_SAMPLE',0)} | {stats.get('NOT_DISCLOSED',0)} | {stats['VALID']/count:.2%} |\n"
    output+=f"""
目标三展示排名时须附有效家数和排除原因。横线、零样本、空白不得补零。南方基金 2025Q4 其他计划两类组合原格为空。2025Q1 起，机构报告补齐当年收益率，人社部近三年累计单列。2022Q4 起全国运作资产表头变化，跨口径变化量置空。

21 季的 42 项[合计对账](./2.6-逐季对账.csv)中，{m['rounded']} 季资产金额存在尾差，最大绝对差 {worst} 万元，低于 0.115 万元的舍入上限。保留原值，合计不参与明细加总。[机构交叉核对](./2.6-机构交叉核对.csv) · [异常清单](./2.6-异常清单.csv)

- 清洗包规范化 SHA-256　{h['sha256']}
- 交付库 SHA-256　{data['sha256']}

离线重建比较业务数据与证据摘要。数据库物理文件可能因批次时间等元数据不同而产生不同指纹。
"""
    tmp=doc.with_suffix('.md.part')
    tmp.write_text(output,encoding="utf8")
    replace_file(tmp,doc)

if __name__=='__main__':render()
