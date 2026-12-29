"""2.4 结构与字段说明同源。离线生成 schema.sql，不依赖第三方包。"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import workspace
from itertools import product

VERSION = 1
PLANS = {"SINGLE":"单一计划", "COLLECTIVE":"集合计划", "OTHER":"其他计划"}
KINDS = {"FI":"固定收益类", "EQ":"含权益类"}
SIX = tuple(product(PLANS, KINDS))
OK = ("VALID","DASH","NO_SAMPLE","NOT_DISCLOSED","NOT_APPLICABLE")
BAD = ("BLANK","OCR_PENDING","PARSE_FAILED","UNKNOWN_BASIS","CONFLICT","MISSING_REPORT")
# 字段名、标准单位、含义。金额收益与收益率允许为负。
TOPICS = {
    "national_snapshot": ("全国期末概况", [
        ("enterprise_count","个","建立企业"),
        ("employee_wan","万人","参加职工"),
        ("accumulated_yi","亿元","积累基金"),
        ("operating_assets_yi","亿元","实际运作资产金额或投资资产净值")]),
    "manager_scale": ("投管人全部组合规模", [
        ("portfolio_count","个","组合数"),("assets_wan","万元","组合资产金额")]),
    "manager_check": ("机构第一表交叉核对", [
        ("all_count","个","期末组合数"),("all_nav_wan","万元","期末组合资产净值"),
        ("income_q_wan","万元","本期投资收益"),("income_ytd_wan","万元","本年累计投资收益")]),
    "performance": ("机构分计划、组合与期间业绩", [
        ("return_pct","%","披露收益率"),("sample_count","个","样本组合数"),
        ("sample_assets_wan","万元","样本组合期末资产净值或金额")]),
    "scale_total": ("全国表4投管人合计", [
        ("total_count","个","组合数合计"),("total_assets_wan","万元","组合资产金额合计")]),
    "return_total": ("同口径业绩合计", [("aggregate_return_pct","%","同类别表列合计")]),
    "national_aux": ("全国分项及补充披露", [
        ("plan_count","个","建立计划数或分项"),("national_portfolio_count","个","全国建立组合数"),
        ("income_yi","亿元","全国投资收益"),("national_return_pct","%","全国收益率")])}
FIELDS = {f:(topic,u,label) for topic,(_,defs) in TOPICS.items() for f,u,label in defs}
SIGNED = {f for f in FIELDS if f.startswith('income_') or f.endswith('_pct')}
TABLES = {}

def tab(name, label, columns, constraints=""):
    items = [s.strip().split(" -- ",1) for s in columns.strip().splitlines()]
    TABLES[name]=(label, {a.split()[0]:b for a,b in items})
    defs=[a for a,b in items]
    if constraints: defs.append(constraints.strip())
    return "CREATE TABLE "+name+" (\n  "+",\n  ".join(defs)+"\n) STRICT;\n"

def ddl():
    chunks = [f"PRAGMA foreign_keys=ON;\nBEGIN;\nPRAGMA user_version={VERSION};"]
    def add(*args):
        chunks.append(tab(*args))
    add("quarter","自然季日历","""
    report_q TEXT PRIMARY KEY CHECK(report_q GLOB '[0-9][0-9][0-9][0-9]Q[1-4]') -- 报告季度
    as_of TEXT NOT NULL UNIQUE -- 期末日 YYYY-MM-DD
    is_display INTEGER NOT NULL CHECK(is_display IN (0,1)) -- 0 前置，1 展示
    """)
    add("manager","机构主数据","""
    manager_id TEXT PRIMARY KEY -- 清单稳定代码
    full_name TEXT NOT NULL UNIQUE -- 标准全称
    short_name TEXT NOT NULL -- 页面简称
    org_type TEXT -- 经核实的机构类别，未知留空
    """)
    add("manager_alias","机构名称与适用期","""
    alias_raw TEXT NOT NULL -- 原始全称或简称
    alias_key TEXT NOT NULL -- 规范化后的检索名
    manager_id TEXT NOT NULL REFERENCES manager -- 所属机构
    valid_from TEXT NOT NULL REFERENCES quarter -- 生效季，含本季
    valid_to TEXT NOT NULL REFERENCES quarter -- 截止季，含本季
    ""","PRIMARY KEY(alias_key,valid_from), CHECK(valid_from<=valid_to)")
    add("roster","逐季机构名册","""
    report_q TEXT NOT NULL REFERENCES quarter -- 当季
    manager_id TEXT NOT NULL REFERENCES manager -- 应有机构
    verified INTEGER NOT NULL DEFAULT 0 CHECK(verified IN (0,1)) -- 初始按范围清单预置，核对表4后置1
    ""","PRIMARY KEY(report_q,manager_id)")
    add("report","报告任务","""
    report_id TEXT PRIMARY KEY -- 任务ID，含发布方与季度
    report_q TEXT NOT NULL REFERENCES quarter -- 原报告所属季度
    publisher_id TEXT REFERENCES manager -- 全国摘要用 NULL
    ""","UNIQUE(report_id,report_q), CHECK(report_id=coalesce(publisher_id,'N')||'-'||report_q)")
    add("report_version","原件版本登记","""
    version_id INTEGER PRIMARY KEY -- 文件版本内部键
    report_id TEXT NOT NULL REFERENCES report -- 报告任务
    version INTEGER NOT NULL CHECK(version>0) -- 爬虫版本号
    sha256 TEXT NOT NULL CHECK(length(sha256)=64 AND sha256 NOT GLOB '*[^a-f0-9]*') -- 归档字节指纹
    path TEXT NOT NULL UNIQUE -- 相对目标二的归档路径
    byte_size INTEGER NOT NULL CHECK(byte_size>0) -- 原件字节数
    format TEXT NOT NULL CHECK(format IN ('PDF','HTML','DOCX')) -- 载体
    source_url TEXT NOT NULL -- 原始链接
    entry_url TEXT -- 公告入口
    title_raw TEXT -- 原始标题，解析后补录
    published_at TEXT -- 披露日期，未知留空
    fetched_at TEXT NOT NULL -- 采集时间，含时区
    requires_ocr INTEGER NOT NULL CHECK(requires_ocr IN (0,1)) -- 1 表示需识别并复核
    ""","UNIQUE(report_id,version), UNIQUE(report_id,sha256), UNIQUE(version_id,report_id)")
    add("field_def","指标字典","""
    field_name TEXT PRIMARY KEY -- 标准业务列名
    topic TEXT NOT NULL -- 对应查询视图
    label TEXT NOT NULL -- 中文含义
    unit TEXT NOT NULL -- 标准单位
    signed INTEGER NOT NULL CHECK(signed IN (0,1)) -- 是否允许负值
    ""","UNIQUE(topic,field_name)")
    add("expected_slot","应核位置及首选来源","""
    slot_id INTEGER PRIMARY KEY -- 一个应核业务位置
    report_id TEXT NOT NULL -- 首选报告任务
    report_q TEXT NOT NULL -- 截至季度
    topic TEXT NOT NULL -- 全国、规模、业绩或辅助主题
    manager_id TEXT -- 具体机构，合计和全国为空
    plan_type TEXT NOT NULL DEFAULT '' CHECK(plan_type IN ('','SINGLE','COLLECTIVE','OTHER')) -- 计划类别，空串表示不分
    portfolio_type TEXT NOT NULL DEFAULT '' CHECK(portfolio_type IN ('','FI','EQ')) -- 组合类别，空串表示不分
    return_kind TEXT NOT NULL CHECK(return_kind IN ('POINT','YTD','QTR','ROLL3_CUM','ROLL3_AVG')) -- 期末或收益类型
    period_start TEXT NOT NULL -- 期初，时点指标等于期末
    period_end TEXT NOT NULL -- 截止日
    """,f"""FOREIGN KEY(report_id,report_q) REFERENCES report(report_id,report_q),
    FOREIGN KEY(report_q,manager_id) REFERENCES roster,
    UNIQUE(slot_id,report_id,topic), CHECK(topic IN {tuple(TOPICS)}),
    CHECK((topic IN ('manager_scale','performance','manager_check'))=(manager_id IS NOT NULL)),
    CHECK((topic IN ('performance','return_total') AND plan_type<>'' AND portfolio_type<>'' AND return_kind<>'POINT')
      OR (topic='national_aux' AND portfolio_type='')
      OR (topic IN ('national_snapshot','manager_scale','manager_check','scale_total') AND plan_type='' AND portfolio_type='' AND return_kind='POINT')),
    CHECK(period_start<=period_end)""")
    add("basis","比较与样本口径","""
    basis_id TEXT PRIMARY KEY -- 经核规则编码，口径变化须新建
    population TEXT NOT NULL -- 全国含直投、全部组合或合资格样本
    method TEXT NOT NULL -- 规模加权、时间加权、时点等
    sample_rule_id TEXT NOT NULL -- 样本准入定义与版本
    eligibility_date TEXT -- 准入截止日
    passive_included INTEGER CHECK(passive_included IN (0,1)) -- 指定方向被动组合是否纳入，NULL 未知
    weight_dates TEXT -- 权重时点列表，按原表保存
    asset_basis_id TEXT -- 运作资产旧称与投资资产净值分组
    """)
    add("batch","单一报告版本的处理批次","""
    batch_id TEXT PRIMARY KEY -- 每次处理唯一标识
    report_id TEXT NOT NULL -- 报告任务
    version_id INTEGER NOT NULL -- 对应归档版本
    parser_version TEXT NOT NULL -- 解析器版本
    rule_version TEXT NOT NULL -- 清洗及模板规则版本
    status TEXT NOT NULL DEFAULT 'STAGED' CHECK(status IN ('STAGED','ACTIVE','RETIRED')) -- 暂存、当前生效、历史
    reviewer TEXT -- 发布复核人
    reason TEXT -- 首次发布或修订依据
    published_at TEXT -- 发布时刻
    ""","FOREIGN KEY(version_id,report_id) REFERENCES report_version(version_id,report_id), UNIQUE(batch_id,report_id)")
    add("evidence","原始单元格与脚注定位","""
    evidence_id INTEGER PRIMARY KEY -- 原格唯一标识
    batch_id TEXT NOT NULL REFERENCES batch -- 处理批次
    page INTEGER CHECK(page>=1) -- PDF 物理页
    table_no INTEGER NOT NULL CHECK(table_no>=1) -- 表序号，从1起
    table_title TEXT NOT NULL -- 原表标题
    row_no INTEGER NOT NULL CHECK(row_no>=1) -- 原行号，从1起
    col_no INTEGER NOT NULL CHECK(col_no>=1) -- 原列号，从1起
    bbox TEXT -- PDF 单元格坐标
    dom_path TEXT -- 网页 DOM 位置
    xml_path TEXT -- DOCX XML 位置
    header_path TEXT NOT NULL CHECK(length(trim(header_path))>0) -- 多层原表头路径
    row_label TEXT NOT NULL -- 机构或原始行标签
    raw_text TEXT NOT NULL -- 未转换的原文，包括横线
    unit_raw TEXT NOT NULL -- 原始单位
    note_raw TEXT -- 原脚注
    note_ref TEXT -- 脚注所在页或节点
    mapping_id TEXT -- 已核模板或模型建议标识
    checked INTEGER NOT NULL DEFAULT 0 CHECK(checked IN (0,1)) -- 识别结果或新模板已复核
    ""","UNIQUE(batch_id,evidence_id)")
    add("stage_record","批次内的业务记录","""
    record_id INTEGER PRIMARY KEY -- 业务行标识
    batch_id TEXT NOT NULL -- 处理批次
    report_id TEXT NOT NULL -- 来源任务，与批次和位置一致
    topic TEXT NOT NULL -- 业务主题
    slot_id INTEGER NOT NULL -- 对应应核位置
    basis_id TEXT REFERENCES basis -- 未定允许暂存，发布前须明确
    ""","""FOREIGN KEY(batch_id,report_id) REFERENCES batch(batch_id,report_id),
    FOREIGN KEY(slot_id,report_id,topic) REFERENCES expected_slot(slot_id,report_id,topic),
    UNIQUE(batch_id,slot_id), UNIQUE(batch_id,record_id,topic)""")
    add("evidence_link","标准化字段值及证据","""
    batch_id TEXT NOT NULL -- 批次，阻止跨版本错引
    record_id INTEGER NOT NULL -- 所属业务行
    topic TEXT NOT NULL -- 主题必须与字段字典一致
    field_name TEXT NOT NULL -- 标准指标
    evidence_id INTEGER NOT NULL -- 原格证据
    coefficient INTEGER -- 十进制有符号整数系数
    decimals INTEGER CHECK(decimals BETWEEN 0 AND 12) -- 标准单位下的小数位数
    value_status TEXT NOT NULL -- 数值或缺失、待核状态
    reason_code TEXT -- 缺失或冲突原因
    """,f"""PRIMARY KEY(record_id,field_name),
    FOREIGN KEY(batch_id,record_id,topic) REFERENCES stage_record(batch_id,record_id,topic),
    FOREIGN KEY(batch_id,evidence_id) REFERENCES evidence(batch_id,evidence_id),
    FOREIGN KEY(topic,field_name) REFERENCES field_def(topic,field_name),
    CHECK(value_status IN {OK+BAD}),
    CHECK((value_status='VALID' AND coefficient IS NOT NULL AND decimals IS NOT NULL)
      OR (value_status<>'VALID' AND coefficient IS NULL AND decimals IS NULL AND length(trim(coalesce(reason_code,'')))>0))""")
    add("issue","异常与复核队列","""
    issue_id INTEGER PRIMARY KEY -- 异常编号
    batch_id TEXT REFERENCES batch -- 缺报告时可为空
    slot_id INTEGER REFERENCES expected_slot -- 影响位置
    code TEXT NOT NULL -- 异常类型
    detail TEXT NOT NULL -- 影响范围、实际值与原因
    owner TEXT NOT NULL -- 处理人或队列
    resolution TEXT -- 复核结论和处理依据，空表示未解决
    ""","CHECK(batch_id IS NOT NULL OR slot_id IS NOT NULL)")
    add("reconciliation","对账留痕","""
    check_id INTEGER PRIMARY KEY -- 对账编号
    batch_id TEXT NOT NULL REFERENCES batch -- 检查批次
    rule_id TEXT NOT NULL -- 检查规则
    actual TEXT NOT NULL -- 实际值，精确十进制文本
    expected TEXT NOT NULL -- 原表合计或对照值
    tolerance TEXT NOT NULL -- 容差，原单位
    result TEXT NOT NULL CHECK(result IN ('PASS','ROUNDING_CANDIDATE','CONFLICT')) -- 通过、舍入候选或冲突
    review_note TEXT -- 差异复核依据
    """)
    add("metric_lineage","派生指标计算留痕","""
    metric_id TEXT PRIMARY KEY -- 计算实例
    metric_name TEXT NOT NULL -- 差额、排名等派生指标
    filters TEXT NOT NULL -- JSON 保存筛选、分母、排除名单和比较顺序
    formula_version TEXT NOT NULL -- 公式版本
    result_text TEXT -- 展示前十进制结果或空
    """)
    add("metric_input","派生值的逐字段输入","""
    metric_id TEXT NOT NULL REFERENCES metric_lineage -- 计算实例
    record_id INTEGER NOT NULL -- 参与计算的来源行
    field_name TEXT NOT NULL -- 输入列名
    role TEXT NOT NULL -- 本季、上季、分母或对照组
    ""","PRIMARY KEY(metric_id,record_id,field_name,role), FOREIGN KEY(record_id,field_name) REFERENCES evidence_link(record_id,field_name)")
    chunks.append(EXTRA)
    for table in ["evidence","stage_record","evidence_link","reconciliation"]:
        for op in ["INSERT","UPDATE","DELETE"]:
            refs = ["NEW","OLD"] if op=="UPDATE" else ["OLD" if op=="DELETE" else "NEW"]
            condition=" OR ".join(f"(SELECT status FROM batch WHERE batch_id={r}.batch_id)<>'STAGED'" for r in refs)
            chunks.append(f"""CREATE TRIGGER freeze_{table}_{op} BEFORE {op} ON {table}
WHEN {condition} BEGIN SELECT RAISE(ABORT,'已发布或历史批次只读'); END;""")
    for table in ["basis","expected_slot","report_version","field_def"]:
        for op in ["UPDATE","DELETE"]:
            chunks.append(f"""CREATE TRIGGER lock_{table}_{op} BEFORE {op} ON {table}
BEGIN SELECT RAISE(ABORT,'字典、来源或应核位置变更须通过版本迁移'); END;""")
    for f,(topic,unit,label) in FIELDS.items():
        chunks.append(f"INSERT INTO field_def VALUES ('{f}','{topic}','{label}','{unit}',{int(f in SIGNED)});")
    for name,(_,fields) in TOPICS.items():
        pivots=[]
        for field,unit,_ in fields:
            expr="coefficient" if unit=="个" else "decimal_text"
            pivots.append(f"max(CASE WHEN field_name='{field}' THEN {expr} END) AS {field}")
            pivots.append(f"max(CASE WHEN field_name='{field}' THEN value_status END) AS {field}_status")
        chunks.append(f"""CREATE VIEW {name} AS
SELECT record_id,batch_id,report_id,report_q,manager_id,plan_type,portfolio_type,return_kind,
       period_start,period_end,basis_id,{', '.join(pivots)}
FROM published_value WHERE topic='{name}' GROUP BY record_id;""")
    return "\n".join(chunks)+"\nCOMMIT;\n"
 
EXTRA=f"""
CREATE UNIQUE INDEX slot_key ON expected_slot(report_q,topic,ifnull(manager_id,''),plan_type,portfolio_type,return_kind,period_start,period_end);
CREATE INDEX by_manager ON expected_slot(manager_id,report_q,topic);
CREATE INDEX by_group ON expected_slot(report_q,return_kind,plan_type,portfolio_type,topic);
CREATE INDEX by_source ON expected_slot(report_id,topic);
CREATE INDEX by_slot ON stage_record(slot_id,batch_id);
CREATE INDEX by_basis ON stage_record(basis_id,slot_id);
CREATE INDEX by_cell ON evidence_link(batch_id,evidence_id);
CREATE INDEX by_issue ON issue(batch_id,code);
CREATE UNIQUE INDEX one_active ON batch(report_id) WHERE status='ACTIVE';
CREATE TRIGGER alias_overlap BEFORE INSERT ON manager_alias
WHEN EXISTS(SELECT 1 FROM manager_alias WHERE alias_key=NEW.alias_key AND valid_from<=NEW.valid_to AND valid_to>=NEW.valid_from)
BEGIN SELECT RAISE(ABORT,'机构别名有效期重叠'); END;
CREATE TRIGGER alias_update BEFORE UPDATE ON manager_alias
WHEN EXISTS(SELECT 1 FROM manager_alias WHERE rowid<>OLD.rowid AND alias_key=NEW.alias_key AND valid_from<=NEW.valid_to AND valid_to>=NEW.valid_from)
BEGIN SELECT RAISE(ABORT,'机构别名有效期重叠'); END;
CREATE TRIGGER slot_guard BEFORE INSERT ON expected_slot
WHEN NEW.period_end<>(SELECT as_of FROM quarter WHERE report_q=NEW.report_q)
 OR NEW.period_start IS NOT date(NEW.period_start,'+0 days')
 OR (NEW.return_kind='POINT' AND NEW.period_start<>NEW.period_end)
 OR (NEW.return_kind='YTD' AND NEW.period_start<>substr(NEW.report_q,1,4)||'-01-01')
 OR (NEW.return_kind='QTR' AND NEW.period_start<>date(NEW.period_end,'start of month','-2 months'))
 OR (NEW.return_kind IN ('ROLL3_CUM','ROLL3_AVG') AND NEW.period_start<>date(NEW.period_end,'+1 day','-3 years'))
 OR NEW.report_id<>CASE WHEN NEW.topic='manager_check' OR
   (NEW.topic='performance' AND NEW.return_kind='YTD' AND NEW.report_q>='2025Q1')
   THEN NEW.manager_id ELSE 'N' END||'-'||NEW.report_q
 OR (NEW.topic IN ('performance','return_total') AND (SELECT is_display FROM quarter WHERE report_q=NEW.report_q)=0)
BEGIN SELECT RAISE(ABORT,'报告来源或期间错误'); END;
CREATE TRIGGER cell_guard BEFORE INSERT ON evidence_link
WHEN (NEW.coefficient<0 AND (SELECT signed FROM field_def WHERE field_name=NEW.field_name)=0)
 OR (NEW.decimals>0 AND (SELECT unit FROM field_def WHERE field_name=NEW.field_name)='个')
BEGIN SELECT RAISE(ABORT,'错误符号或数量精度'); END;
CREATE TRIGGER no_edit_value BEFORE UPDATE ON evidence_link
BEGIN SELECT RAISE(ABORT,'待核值需删除后重新校验写入'); END;
CREATE TRIGGER initial_stage BEFORE INSERT ON batch WHEN NEW.status<>'STAGED'
BEGIN SELECT RAISE(ABORT,'必须先暂存'); END;
CREATE TRIGGER batch_guard BEFORE UPDATE ON batch
WHEN NEW.batch_id<>OLD.batch_id OR NEW.report_id<>OLD.report_id OR NEW.version_id<>OLD.version_id
 OR NEW.parser_version<>OLD.parser_version OR NEW.rule_version<>OLD.rule_version
 OR NOT ((OLD.status='STAGED' AND NEW.status='ACTIVE') OR
   (OLD.status='ACTIVE' AND NEW.status='RETIRED' AND OLD.reviewer IS NEW.reviewer
    AND OLD.reason IS NEW.reason AND OLD.published_at IS NEW.published_at))
BEGIN SELECT RAISE(ABORT,'无效批次变更'); END;
CREATE TRIGGER check_publish BEFORE UPDATE OF status ON batch WHEN NEW.status='ACTIVE'
BEGIN
 SELECT CASE WHEN length(trim(coalesce(NEW.reviewer,'')))=0 OR length(trim(coalesce(NEW.reason,'')))=0
   OR NEW.published_at IS NULL THEN RAISE(ABORT,'缺发布依据') END;
 SELECT CASE WHEN NOT EXISTS(SELECT 1 FROM stage_record WHERE batch_id=NEW.batch_id)
   OR EXISTS(SELECT 1 FROM expected_slot s LEFT JOIN stage_record r ON r.slot_id=s.slot_id AND r.batch_id=NEW.batch_id
      WHERE s.report_id=NEW.report_id AND s.topic<>'national_aux' AND r.record_id IS NULL)
   THEN RAISE(ABORT,'应核行不全') END;
 SELECT CASE WHEN EXISTS(SELECT 1 FROM stage_record r LEFT JOIN evidence_link l ON r.record_id=l.record_id
    WHERE r.batch_id=NEW.batch_id AND (r.basis_id IS NULL OR l.field_name IS NULL OR l.value_status NOT IN {OK}))
   THEN RAISE(ABORT,'有待核字段或缺口径') END;
 SELECT CASE WHEN EXISTS(SELECT 1 FROM stage_record r JOIN field_def d ON r.topic=d.topic
    LEFT JOIN evidence_link l ON r.record_id=l.record_id AND l.field_name=d.field_name
    WHERE r.batch_id=NEW.batch_id AND r.topic<>'national_aux' AND l.record_id IS NULL
    AND NOT (r.topic='performance' AND d.field_name<>'return_pct' AND NEW.report_id LIKE 'N-%'))
   THEN RAISE(ABORT,'应核字段缺失') END;
 SELECT CASE WHEN EXISTS(SELECT 1 FROM issue i WHERE (i.batch_id=NEW.batch_id OR
     (i.batch_id IS NULL AND i.slot_id IN (SELECT slot_id FROM expected_slot WHERE report_id=NEW.report_id)))
     AND length(trim(coalesce(i.resolution,'')))=0)
   OR EXISTS(SELECT 1 FROM reconciliation WHERE batch_id=NEW.batch_id AND
     (result='CONFLICT' OR (result='ROUNDING_CANDIDATE' AND length(trim(coalesce(review_note,'')))=0)))
   THEN RAISE(ABORT,'异常或对账未通过') END;
 SELECT CASE WHEN EXISTS(SELECT 1 FROM evidence e JOIN report_version v ON v.version_id=NEW.version_id
   WHERE e.batch_id=NEW.batch_id AND ((v.format='PDF' AND e.page IS NULL)
    OR (v.format='HTML' AND coalesce(e.dom_path,'')='') OR (v.format='DOCX' AND coalesce(e.xml_path,'')='')
    OR ((v.requires_ocr=1 OR e.mapping_id IS NOT NULL) AND e.checked=0)))
   THEN RAISE(ABORT,'证据位置或复核缺失') END;
 SELECT CASE WHEN EXISTS(SELECT 1 FROM evidence_link a JOIN evidence_link b USING(record_id)
    WHERE a.batch_id=NEW.batch_id AND a.field_name='return_pct' AND a.value_status='VALID'
    AND b.field_name='sample_count' AND (b.coefficient IS NULL OR b.coefficient=0))
   THEN RAISE(ABORT,'样本资格不符') END;
END;
CREATE VIEW published_value AS
SELECT r.record_id,r.batch_id,r.basis_id,s.*,l.field_name,l.coefficient,l.decimals,
 l.value_status,l.reason_code,l.evidence_id,d.unit,
 CASE WHEN l.coefficient IS NULL THEN NULL WHEN l.decimals=0 THEN CAST(l.coefficient AS TEXT)
 ELSE (CASE WHEN l.coefficient<0 THEN '-' ELSE '' END)||
 substr(printf('%0*lld',l.decimals+1,abs(l.coefficient)),1,length(printf('%0*lld',l.decimals+1,abs(l.coefficient)))-l.decimals)||
 '.'||substr(printf('%0*lld',l.decimals+1,abs(l.coefficient)),-l.decimals) END AS decimal_text
FROM stage_record r JOIN batch b USING(batch_id) JOIN expected_slot s USING(slot_id)
JOIN evidence_link l USING(record_id) JOIN field_def d ON l.field_name=d.field_name WHERE b.status='ACTIVE';
CREATE VIEW field_trace AS
SELECT r.record_id,r.slot_id,r.report_id,r.basis_id,l.field_name,l.coefficient,l.decimals,l.value_status,
 l.reason_code,d.unit,e.*,b.status,b.parser_version,b.rule_version,v.version,v.sha256,v.path,v.source_url
FROM evidence_link l JOIN stage_record r USING(record_id) JOIN evidence e USING(batch_id,evidence_id)
JOIN batch b ON r.batch_id=b.batch_id JOIN report_version v ON b.version_id=v.version_id
JOIN field_def d ON d.field_name=l.field_name;
CREATE VIEW coverage AS
SELECT s.*,r.record_id,coalesce(l.value_status,
 CASE WHEN NOT EXISTS(SELECT 1 FROM report_version v WHERE v.report_id=s.report_id) THEN 'MISSING_REPORT'
 WHEN (SELECT requires_ocr FROM report_version v WHERE v.report_id=s.report_id ORDER BY version DESC LIMIT 1)=1 THEN 'OCR_PENDING'
 ELSE 'PENDING' END) AS state
FROM expected_slot s LEFT JOIN batch b ON b.report_id=s.report_id AND b.status='ACTIVE'
LEFT JOIN stage_record r ON r.slot_id=s.slot_id AND r.batch_id=b.batch_id
LEFT JOIN evidence_link l ON l.record_id=r.record_id AND l.field_name='return_pct'
WHERE s.topic='performance';
"""
