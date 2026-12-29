"""由真实 SQLite 结构、指标配置和回归结果生成唯一交付文档。"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import workspace
import re
import schema24 as sc
import clean24 as c

def grid(cols,rows):
    def line(row):
        return "| "+" | ".join(str(x).replace("|","\\|").replace("\n"," ") for x in row)+" |"
    return "\n".join([line(cols),line(["---"]*len(cols)),*(line(r) for r in rows)])

def render(db,summary):
    counts=summary["counts"]
    def rows(sql):
        return [tuple(r) for r in db.execute(sql)]
    def scalar(sql):
        return db.execute(sql).fetchone()[0]
    types=dict(rows("SELECT type,count(*) FROM sqlite_master WHERE sql IS NOT NULL GROUP BY type"))
    field_count=sum(len(rows("PRAGMA table_info("+name+")")) for name in sc.TABLES)
    parts=[]
    add=parts.append
    add(f"""# 目标二 · 2.4　企业年金数据库设计、数据字典与清洗规则

[执行计划](./目标二-执行计划.md)　·　[2.3 分析范围](./2.3-数据分析范围与提取方案.md)　·　[SQLite 库](./05-数据库与查询/annuity.sqlite)　·　[建表 SQL](./05-数据库与查询/schema.sql)　·　[验收结果](./06-验收/2.4-数据库验收.json)

**交付状态**　结构版本 {sc.VERSION}，清洗规则 {c.RULE_VERSION}，验证环境 SQLite {summary['sqlite']}。本文件由 [db24.py](./03-处理脚本/03-建库/db24.py) 调用 [docs24.py](./03-处理脚本/03-建库/docs24.py) 生成。表、字段、键、规模统计及测试结果均来自脚本读取的实际结构和运行结果。调整规则后重新生成文档。

**2.4 初始化业务空库，以下统计反映本次生成时的实际库。** 已登记 {counts['report_version']} 个文件版本、{counts['quarter']} 个季末、{counts['manager']} 家投管人和 {counts['expected_slot']:,} 个应核位置。当前已发布的全国概况 {counts['national_snapshot']} 行、机构规模 {counts['manager_scale']} 行、机构业绩 {counts['performance']} 行。原件校验和样例回归不能替代全量逐格核验。2.5–2.8 的发布与验收记录见[执行计划](./目标二-执行计划.md)。

[1 复跑](#run)　·　[2 关系与粒度](#model)　·　[3 业务字典](#business)　·　[4 清洗执行规则](#rules)　·　[5 发布与追溯](#publish)　·　[6 物理数据字典](#dictionary)　·　[7 自动验收](#qa)

<a id="run"></a>
## 1　如何复跑

在目标二目录运行，Python 3.10 及以上，sqlite3 运行库至少 3.37。只用标准库，无网络、密钥或模型调用。源文件只读，样例测试只写独立内存库。

```powershell
# 推荐。建库或核对已有库，导出 SQL，自动测试并生成文档和验收报告
python -B -X utf8 ./03-处理脚本/03-建库/db24.py all

# 日常核查。只读正式库，不重写交付文件
python -B -X utf8 ./03-处理脚本/03-建库/db24.py check

# 只运行测试
python -B -X utf8 ./03-处理脚本/03-建库/db24.py test
```

- **初始化**　init 用内存库执行结构定义和离线登记校验，验证成功后才创建新库。已有库使用只读连接比较结构、版本和初始化数据，发现差异直接报错，不覆盖、不清空。docs 复验后重新生成文档和验收 JSON。
- **从零重建**　在目标二的新副本中保留 01–04 的相同输入，运行 all。只需空结构时，对全新的 SQLite 文件执行 schema.sql，得到所有结构及字段定义。该 SQL 只用于新库，不包含报告或业务记录。
- **输入**　[2.1 任务清单](./01-来源清单/2.1-应采报告明细.csv)供季度与机构映射，[2.2 来源登记](./01-来源清单/2.2-来源登记表.csv)供版本和哈希，[2.3 盘点](./04-中间数据/2.3/inventory.csv)标识 OCR。初始化逐份读归档文件核对字节、SHA256 和相对路径。回归另读 [sample_tables.json](./04-中间数据/2.3/sample_tables.json) 和 [sample_rows.json](./04-中间数据/2.3/sample_rows.json)。
- **范围版本**　初始化器对应本批 21 季、22 家和单版本盘点。新增季、名单变化或新文件版本需先核对来源并迁移，不会自动替换旧库。后续逐版写入使用 register、暂存和 publish。每次连接都要开启 PRAGMA foreign_keys=ON，推荐统一使用 db24.connect。

<a id="model"></a>
## 2　关系、粒度和应核范围

数据库含 **{types['table']} 张实体表、{field_count} 个物理字段、{types['view']} 个视图、{types['index']} 个显式索引、{types['trigger']} 个触发器**。唯一键的 SQLite 自动索引另计。全国、规模、业绩采用业务视图，底层每个指标保存一份精确值和一份证据关联，避免正式表与暂存表各存一份数值后失去同步。

```mermaid
erDiagram
    quarter ||--o{{ roster : covers
    manager ||--o{{ manager_alias : names
    manager ||--o{{ roster : participates
    quarter ||--o{{ report : groups
    report ||--o{{ report_version : versions
    report ||--o{{ expected_slot : requires
    report_version ||--o{{ batch : processed
    batch ||--o{{ evidence : captures
    batch ||--o{{ stage_record : stages
    expected_slot ||--o{{ stage_record : identifies
    basis o|--o{{ stage_record : defines
    stage_record ||--o{{ evidence_link : fields
    evidence ||--o{{ evidence_link : proves
    field_def ||--o{{ evidence_link : describes
    batch ||--o{{ reconciliation : checks
    batch o|--o{{ issue : flags
    metric_lineage ||--o{{ metric_input : uses
    evidence_link ||--o{{ metric_input : supplies
```

**如何读一行数据**　先从 expected_slot 确认谁在什么期间披露哪种指标，再从 report_version 找到原件。一个文件可有多个处理批次，每个报告任务至多一个 ACTIVE 批次。stage_record 绑定批次、位置和口径，evidence_link 用业务行与字段名指向原格。查询只读取当前批次，历史证据从 field_trace 追溯。

### 2.1　应核位置和主来源
""")
    add(grid(["业务视图","期间","主来源","应核行数","粒度"],[
        (topic,kind,"全国" if src=="N" else "机构",n,sc.TOPICS[topic][0])
        for topic,kind,src,n in rows("""SELECT topic,return_kind,substr(report_id,1,1),count(*)
          FROM expected_slot GROUP BY 1,2,3 ORDER BY 1,2,3""")]))
    add(f"""**应核位置按业务行计数。** 概况每季一行含四个主字段，规模每季每家一行含两个主字段，业绩每个“机构 × 期间 × 计划 × 组合 × 收益类型”一行。机构表一另存，合计行不进入机构排名。national_aux 的补充指标按实际披露增设位置，不预设虚构数值。

- 2021Q3 为前置，只供期末基数与规模合计核对。2021Q4–2026Q3 展示 20 季。同比必须找 t−4，环比必须找 t−1，不得跳季。机构名单按清单暂置，首次全国发布前必须按当季表 4 逐家核准 roster.verified。
- 六类由单一、集合、其他计划与固定收益类、含权益类做笛卡尔积。当年应核 2,640 格，前段全国披露 1,716 格，2025Q1 起使用机构披露 924 格。滚动三年另有 924 格，不能拿来补当年缺口。
- **业务唯一性**　slot_key 使用季度、主题、机构、两类分类、收益类型及期间。全国和合计的机构 NULL 在唯一索引中统一为空串，防止 NULL 重复。每个批次每个位置只能有一行，口径 basis_id 随行保存。不同口径或修订版保留在不同批次，正式视图每格只展示一条生效结论。期间、样本或权重不同的记录不能直接比较。
- **模型与原件的边界**　表格脚本定位并保存数字。2.5 才接入内部 LLM 分类表头或脚注，保留 mapping_id。未知模板和 OCR 结果须核实后置 checked=1。2.4 的全部建库、清洗规则和验收均能独立运行。

### 2.2　当前覆盖情况

本批 {summary['ocr']} 份原件需 OCR。以下按应核业绩格分层统计。PENDING 表示尚无正式发布，OCR_PENDING 表示来源要求图像识别。两者都不能解释为未披露。""")
    add(grid(["收益类型","位置状态","格数"],rows("SELECT return_kind,state,count(*) FROM coverage GROUP BY 1,2 ORDER BY 1,2")))
    add("""<a id="business"></a>
## 3　业务字典与对外查询

### 3.1　标准字段

下表由库内 field_def 读取。数量以 INTEGER 返回，其他数值由整数系数和位数还原成十进制文本。程序用 Decimal 继续计算或排序，不能用字符串字典序排名，也不能直接相加不同位数的系数。每个业务列配套同名的 _status 列。""")
    add(grid(["视图","字段名","来源标签或含义","标准单位","允许负值"],[
        (t,f,l,u,"是" if sign else "否") for t,f,l,u,sign in rows(
            "SELECT topic,field_name,label,unit,signed FROM field_def ORDER BY topic,field_name")]))
    add("""### 3.2　查询接口

七个业务视图共有 record_id、batch_id、report_id、report_q、manager_id、plan_type、portfolio_type、return_kind、period_start、period_end、basis_id 十一列。计划和组合的空串表示不分组。各自的专有列与上表对应。

| 对象 | 应用约定 |
| --- | --- |
| national_snapshot | 取期末四项。2022Q3 及以前保留“实际运作资产金额”，自 2022Q4 保留“投资资产净值”。资产原名取 field_trace.header_path，定义取 basis.asset_basis_id，变更处不默认连续 |
| manager_scale | 只取全国表 4 的全部组合。市场份额分母为完整同组的机构明细总额。全国概况可能含受托直投，不用于份额分母 |
| manager_check | 机构第一表只作核对和收益金额补充。位置按期末建模，income_q_wan 自季初、income_ytd_wan 自当年 1 月 1 日起，终点均为该期末 |
| performance | 机构第二表或全国表 4 的分组收益与样本。早期全国原表无样本列时，样本值和状态同时为空，不能视作零样本。样本资产原名取对应表头 |
| scale_total、return_total | 总组合数和金额用于对账，表列收益率合计只作为同类别同口径基准，百分数不能加总 |
| national_aux | 预留计划数、全国组合数、投资收益和全国收益率，按实际期间和分项补充。无披露不强制凑满列 |
| published_value | 每个已生效字段一行，含原值证据键、系数、小数位、单位、十进制文本、状态与缺失原因 |
| field_trace | 含暂存、当前与历史三种批次。通过 record_id 和 field_name 回查文件路径、版本、页码、表头、行列与原文 |
| coverage | 左连接全部预期业绩位置，保留未抽到的整行。缺口按类型、季、机构、计划、组合定位 |

### 3.3　下游计算约定

用当季减上季算增量，除以上季正值再乘 100 算增速。金额原单位先做差，再由万元除以 10,000 换成亿元。份额变化和两家收益率之差使用百分点。1 个百分点为 100 个基点。名次为 1 加同组严格大于本值的机构数，并列后跳号。比较必须按起止日期、收益类型、计划、组合及同一个已核 basis_id 分组。未知样本、未核和缺失记录不入组，只有一家不作两家比较。正式排行、份额与图表查询在 2.7 实现，计算留痕使用 metric_lineage 和 metric_input。

<a id="rules"></a>
## 4　逐步清洗规则

### 4.1　原件到标准记录

| 顺序 | 执行与判定 | 失败处理 |
| --- | --- | --- |
| 01 来源 | db24.seed 比对任务集合、季度、报告类型、归档目录、文件大小和 SHA256。report_id 是业务任务号，version 是原件版本 | 清单冲突直接中断建库。文件未到记 MISSING_REPORT，暂不发布 |
| 02 定位 | 2.5 的解析器先按标题、单位、机构和六类大表头定位。HTML 展开 rowspan 和 colspan，DOCX 读取合并格，PDF 按物理页及坐标分列。表头可以沿合并区继承，数字禁止沿用上一行 | 错列、跨页不清或单元格截断进入复核。未认出的空格先记 BLANK |
| 03 机构 | norm 做 Unicode NFKC 与空白规范化，resolve_manager 用季度、别名有效期和当季名册联合匹配。保留全称和原始行名 | 多义名、未知名拒绝匹配，不按相似度强行归类。别名生效区间禁止重叠 |
| 04 分类 | category 识别三种计划和两种组合，接受“固定收益类组合”“含权益类组合”。计划代码 SINGLE、COLLECTIVE、OTHER，组合代码 FI、EQ | 不把未知计划并入其他，不把含权益等同股票仓位 |
| 05 期间 | quarter_dates 计算起止日。classify 按表头识别当年、单季、三年累计和年平均。Q1 本季度可映射 YTD，Q2 上半年和 Q3 前三季度映射 YTD，其他季的本季度为 QTR | 与位置不一致记 UNKNOWN_BASIS。Q4 用年初至年末。禁止用相邻 YTD 相减反推单季 |
| 06 统计对象 | 区分全国含直投、全部组合、样本组合与合计行。脚注保存统计范围、权重、准入日期、是否含被动组合和净值调整方法，注册已核 basis | basis_id 缺失不得发布。新规则另建编码，缺脚注不得自动认作与他家相同 |
| 07 数字 | save_value 只取同批 evidence 的原文字串和原单位，验证列头类型并调用 clean。先写样本组合数，再写机构收益率 | 失败保留原格，计算列为空，生成 issue。原表没有样本列与出现样本数 0 分开处理 |
| 08 对账 | scale_checks 从全国暂存行重新求和，核对规模明细和合计。cross_check 按季度、机构代码比较两来源的组合数和资产，规模优先用全国表 | 组合数不符、金额超限、行数不足都不能放行。对照报告尚未发布或没有可用值返回 WAIT，差异登记 issue 人工确认 |
| 09 审核 | 先提交暂存事务，再调用 publish。审核人、原因、关键字段状态、来源定位、未解决异常均通过方可发布 | 新版失败回滚到旧版，保留暂存记录和失败原因 |

### 4.2　数值与单位

- **规范化**　原文永久保留。先做全半角转换，兼容中文负号和全角百分号。仅当千分位符合首组 1–3 位、其余每组 3 位时才删除逗号。数字中间有空白、多个小数点、科学计数法、非数值字母时转待核。解析器应先拆分脚注上标。
- **单位**　原格的单位来源是表头或明确脚注。元、万元、亿元按 10 的 0、4、8 次方精确换算。人数除以 10,000 得万人。其他单位必须匹配字典。5.70% 以数值 5.70 保存，不能自动除以 100。收益金额和收益率允许负数，期末规模与数量非负。个数必须是整数。
- **精度**　标准值 = coefficient / 10^decimals。原文保留尾零，按标准单位调整位数。支持 0–12 位小数，系数绝对值最多 9,223,372,036,854,775,807。超限转待核，不截断。展示时再按目标精度四舍五入。
- **样本**　表列横线不推断为零。样本数为 0 且收益为 0 时留存百分数原文、值为空、状态 NO_SAMPLE。零样本但收益非零转 CONFLICT。样本数未知且有收益数字时转 UNKNOWN_BASIS。全国早期原表没有样本数列时，允许按已核统一脚注使用原表有效值。

以下示例每次由 clean24.clean 当场计算。""")
    examples=[]
    for field,raw,unit,n in [("return_pct","−４.２７％","%",None),("return_pct","3.3500","%",None),
        ("assets_wan","1,117,545.97","万元",None),("assets_wan","1.25","亿元",None),
        ("return_pct","0.00","%","0"),("return_pct","0.00","%","1"),
        ("return_pct","1.00","%","0"),("return_pct","—","%",None),
        ("return_pct","0.31","万元",None),("portfolio_count","1.2","个",None)]:
        result=c.clean(field,raw,unit,c.clean("sample_count",n,"个") if n else None)
        examples.append([field,raw,unit,n or "不涉及",result.status,
          "空" if result.number is None else f"{result.coefficient} / 10^{result.decimals}", 
          "空" if result.number is None else str(result.number)+sc.FIELDS[field][1]])
    add(grid(["字段","原格","原单位","样本数","状态","系数与位数","标准值"],examples))
    add("""### 4.3　缺失和异常状态

| 代码 | 判定与处置 | 参与数值运算 |
| --- | --- | --- |
| VALID | 通过格式、单位、样本与批次复核，有明确原始数值 | 生效后允许 |
| DASH | 原格为独立短横、长横或连续横线，保留原符号 | 否 |
| NO_SAMPLE | 原文明示无样本或样本数为零且表列零收益 | 否 |
| NOT_DISCLOSED、NOT_APPLICABLE | 仅在原文明示未披露、字段不适用时使用 | 否 |
| BLANK | 空表格或纯空白，先排除错列和合并格 | 待核 |
| OCR_PENDING、PARSE_FAILED | 待识别、无法解析、超精度等。重新定位并对照原件 | 待核 |
| UNKNOWN_BASIS、CONFLICT | 样本、期间不明，或单位、列名、来源相互矛盾 | 待核 |
| MISSING_REPORT | 应有任务但没有对应原件，交回采集流程 | 待核 |
| PENDING | 仅为 coverage 的查询状态，表示尚未发布该位置 | 否 |

**空值约束**　只有 VALID 可带非空系数和位数。非数值必须保存原因，且两列均为 NULL。DASH、NO_SAMPLE、NOT_DISCLOSED、NOT_APPLICABLE 可作为有据缺失随批发布。其余状态阻断。修正时保留旧证据、新建复核后的记录并填写处理结论。

### 4.4　对账与覆盖率

1. 同期同单位合计检查先核实机构唯一性和数量，再做 Decimal 求和。差异 = 明细和 − 表列合计。组合数容差为 0。金额容差 = 各明细和合计的最小显示单位之和 / 2，仅在各项独立四舍五入时适用。原单位换算前应保留真实披露精度。
2. 差异等于零记 PASS。非零但落在上限内记 ROUNDING_CANDIDATE，必须有复核说明。超限记 CONFLICT，修正后重建批次。禁止把差额摊回某家。2024Q3 的 22 行和合计均保留两位万元，容差 0.115 万元，实际差异 +0.02 万元属于舍入候选。
3. 全国数据包含受托直投时，不要求全国一览表与投管人合计相等。机构样本数与全部组合数的含义不同。业绩六格不得简单平均或用期末资产重算披露收益。
4. 报告覆盖率按已核原件任务数除以应收任务数，重复版本只计一次。业绩核定率按 VALID 加四种有据缺失占应核格数计算。有效值覆盖率只计 VALID。可比覆盖率还须限制同一比较条件。各比例单独按收益类型统计，分母为零则返回空。

<a id="publish"></a>
## 5　导入、修订与追溯接口

[清洗函数](./03-处理脚本/02-清洗/clean24.py) 与 [独立回归用例](./03-处理脚本/03-建库/test_db24.py) 提供可执行示例。上游将一个确定的原格交给下游，不接收模型生成的财务数字。

| 顺序 | 写入和调用 | 检查位置 |
| --- | --- | --- |
| 1 | 用 db24.connect 打开连接，核验归档字节后调用 register | report_id 与 sha256 相同返回原版本键。新哈希分配新的版本号和文件路径 |
| 2 | 插入 STAGED 批次，注明解析器和规则版本。按已核定义创建 basis，查 expected_slot | 只将同任务的版本、机构、期间、类别与位置关联。全国表和机构补采不能错接 |
| 3 | 插入 stage_record 和 evidence。将 record_id、field_name、evidence_id 传给 save_value | 原格到标准值有同批外键。位置、字段主键防止一行内两次赋值 |
| 4 | 全国批次按表 4 核实 roster，调用 scale_checks。运行 cross_check 对照机构和全国原表，revision_diff 返回与生效版的差异清单 | 先提交异常记录再申请发布。issue 保留处理人、原值冲突和结论。修订差异逐项给出位置、字段和新旧值，包含口径、原文、表头和脚注 |
| 5 | 提交暂存记录，复核后调用 publish(db, batch_id, reviewer, reason) | BEGIN IMMEDIATE 内重新复算全国合计，再旧版退役、新版生效。失败自动回滚，旧版继续可见 |
| 6 | 只读业务视图，按 record_id + field_name 跳转 field_trace | 数值差额关联两端，排名保留同组输入及排除条件。脚本执行的审核逻辑不可用手写 UPDATE 绕过 |

同一原件重跑时 register 不新增来源版本。新规则需要重算同一文档时可新建批次，唯一索引保证同任务最多一个 ACTIVE。默认按整份报告发布，缺主字段、未核 OCR 或未处理异常时整份暂存。当前脚本不负责自动批准 OCR、模型输出或跨来源差异。

### 可直接执行的只读 SQL

```sql
-- 即使业务层为空，也能查看按报告期和收益口径分组的应核位置
SELECT report_q, return_kind, state, COUNT(*) AS positions
FROM coverage GROUP BY report_q, return_kind, state
ORDER BY report_q, return_kind, state;

-- 一个机构的规模及上个自然季。分页前先找基期，避免跳过缺季
SELECT a.report_q, a.manager_id, a.assets_wan, b.assets_wan AS previous_wan
FROM manager_scale a JOIN quarter q ON q.report_q=a.report_q
LEFT JOIN quarter prev ON prev.as_of=date(q.as_of,'start of month','-2 months','-1 day')
LEFT JOIN manager_scale b ON b.report_q=prev.report_q AND b.manager_id=a.manager_id
WHERE q.is_display=1 AND a.manager_id='M04' ORDER BY a.report_q;

-- 只取当前当年业绩的原格证据。测试批次不会出现在正式库
SELECT p.report_q,p.manager_id,p.plan_type,p.portfolio_type,p.return_pct,
       e.version,e.path,e.page,e.table_no,e.row_no,e.col_no,e.header_path,e.raw_text
FROM performance p JOIN field_trace e USING(record_id)
WHERE p.return_kind='YTD' AND e.field_name='return_pct' AND e.status='ACTIVE';
```

<a id="dictionary"></a>
## 6　物理数据字典

以下按实体列出 SQLite 实际字段。主键数字表示复合主键顺序。INTEGER 单列主键在插入时可省略，由 SQLite 分配。NULL 表示允许未知，空串仅在指定维度中表示不分组。所有表均启用 STRICT。完整 CHECK 条件和触发器见 [schema.sql](./05-数据库与查询/schema.sql)。""")
    add(grid(["物理表","用途","物理列数","当前行数"],[(t,label,len(cols),counts[t]) for t,(label,cols) in sc.TABLES.items()]))
    for i,(name,(label,notes)) in enumerate(sc.TABLES.items(),1):
        cols=rows(f"PRAGMA table_info({name})")
        if [r[1] for r in cols]!=list(notes):raise ValueError("字段注释缺失 "+name)
        fks={}
        for _,_,target,frm,to,*_ in rows(f"PRAGMA foreign_key_list({name})"):
            pk=next(r[1] for r in rows(f"PRAGMA table_info({target})") if r[5]==1)
            fks.setdefault(frm,[]).append(target+"."+(to or pk))
        unique=[]
        for _,idx,uniq,origin,partial in rows(f"PRAGMA index_list({name})"):
            if uniq and origin!="pk":
                if origin=="c":unique.append(idx)
                else:unique.append(" + ".join(r[2] for r in rows(f"PRAGMA index_info({idx})")))
        add(f"### 6.{i}　{name} · {label}")
        if unique:add("附加唯一约束　"+"，".join(unique))
        add(grid(["字段","类型","约束","默认","关联目标","含义"],[
            (field,typ,("PK"+str(pk) if pk else "必填" if nn else "可空"),
            default if default is not None else "—","、".join(fks.get(field,[])) or "—",notes[field])
            for _,field,typ,nn,default,pk in cols]))
    add("### 6.18　显式索引")
    add(grid(["索引","表","键与过滤条件"],[(i,t,sql.split(" ON ",1)[1]) for i,t,sql in rows(
        "SELECT name,tbl_name,sql FROM sqlite_master WHERE type='index' AND sql IS NOT NULL ORDER BY name")]))
    add(f"""<a id="qa"></a>
## 7　自动化验收

SQLite 完整性检查 {summary['integrity_check']}，外键检查 {summary['foreign_key_check']}。建表 SQL 在独立空库重新执行成功，正式库与从清单新建的内存基准库比对通过。执行了 {len(summary['tests'])} 项独立测试。测试输出仅证明结构和规则在这些样例上成立。

**样例来源**　2.3 的招商 2025Q1 两张原表保存在 sample_tables.json。测试程序按原格填入内存库，验证 1 行全部组合、6 行类别业绩，共 22 个字段。导入修订、金额舍入、异常和负值属于人工构造的测试场景，均与正式业务数据隔离。""")
    add(grid(["编号","脚本测试","结果"],[(f"T{i:02}",t,"通过") for i,t in enumerate(summary["tests"],1)]))
    add("""**交接至 2.5**　接入原件解析与脚注审核，先用 2024Q4 年度分表跑通三类事实和 22 家对账，再验证季度合并表、机构三种载体和扫描件。本命令只负责结构与规则验证。全量导入使用 publish26.py。""")
    text="\n\n".join(p.strip() for p in parts)+"\n"
    for sql in re.findall(r"```sql\n(.*?)```",text,re.S):
        for q in sql.split(";"):
            if q.strip():db.execute(q).fetchall()
    return text
