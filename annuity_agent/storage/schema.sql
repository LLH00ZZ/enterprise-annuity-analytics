PRAGMA foreign_keys=ON;
BEGIN;
PRAGMA user_version=1;
CREATE TABLE quarter (
  report_q TEXT PRIMARY KEY CHECK(report_q GLOB '[0-9][0-9][0-9][0-9]Q[1-4]'),
  as_of TEXT NOT NULL UNIQUE,
  is_display INTEGER NOT NULL CHECK(is_display IN (0,1))
) STRICT;

CREATE TABLE manager (
  manager_id TEXT PRIMARY KEY,
  full_name TEXT NOT NULL UNIQUE,
  short_name TEXT NOT NULL,
  org_type TEXT
) STRICT;

CREATE TABLE manager_alias (
  alias_raw TEXT NOT NULL,
  alias_key TEXT NOT NULL,
  manager_id TEXT NOT NULL REFERENCES manager,
  valid_from TEXT NOT NULL REFERENCES quarter,
  valid_to TEXT NOT NULL REFERENCES quarter,
  PRIMARY KEY(alias_key,valid_from), CHECK(valid_from<=valid_to)
) STRICT;

CREATE TABLE roster (
  report_q TEXT NOT NULL REFERENCES quarter,
  manager_id TEXT NOT NULL REFERENCES manager,
  verified INTEGER NOT NULL DEFAULT 0 CHECK(verified IN (0,1)),
  PRIMARY KEY(report_q,manager_id)
) STRICT;

CREATE TABLE report (
  report_id TEXT PRIMARY KEY,
  report_q TEXT NOT NULL REFERENCES quarter,
  publisher_id TEXT REFERENCES manager,
  UNIQUE(report_id,report_q), CHECK(report_id=coalesce(publisher_id,'N')||'-'||report_q)
) STRICT;

CREATE TABLE report_version (
  version_id INTEGER PRIMARY KEY,
  report_id TEXT NOT NULL REFERENCES report,
  version INTEGER NOT NULL CHECK(version>0),
  sha256 TEXT NOT NULL CHECK(length(sha256)=64 AND sha256 NOT GLOB '*[^a-f0-9]*'),
  path TEXT NOT NULL UNIQUE,
  byte_size INTEGER NOT NULL CHECK(byte_size>0),
  format TEXT NOT NULL CHECK(format IN ('PDF','HTML','DOCX')),
  source_url TEXT NOT NULL,
  entry_url TEXT,
  title_raw TEXT,
  published_at TEXT,
  fetched_at TEXT NOT NULL,
  requires_ocr INTEGER NOT NULL CHECK(requires_ocr IN (0,1)),
  UNIQUE(report_id,version), UNIQUE(report_id,sha256), UNIQUE(version_id,report_id)
) STRICT;

CREATE TABLE field_def (
  field_name TEXT PRIMARY KEY,
  topic TEXT NOT NULL,
  label TEXT NOT NULL,
  unit TEXT NOT NULL,
  signed INTEGER NOT NULL CHECK(signed IN (0,1)),
  UNIQUE(topic,field_name)
) STRICT;

CREATE TABLE expected_slot (
  slot_id INTEGER PRIMARY KEY,
  report_id TEXT NOT NULL,
  report_q TEXT NOT NULL,
  topic TEXT NOT NULL,
  manager_id TEXT,
  plan_type TEXT NOT NULL DEFAULT '' CHECK(plan_type IN ('','SINGLE','COLLECTIVE','OTHER')),
  portfolio_type TEXT NOT NULL DEFAULT '' CHECK(portfolio_type IN ('','FI','EQ')),
  return_kind TEXT NOT NULL CHECK(return_kind IN ('POINT','YTD','QTR','ROLL3_CUM','ROLL3_AVG')),
  period_start TEXT NOT NULL,
  period_end TEXT NOT NULL,
  FOREIGN KEY(report_id,report_q) REFERENCES report(report_id,report_q),
    FOREIGN KEY(report_q,manager_id) REFERENCES roster,
    UNIQUE(slot_id,report_id,topic), CHECK(topic IN ('national_snapshot', 'manager_scale', 'manager_check', 'performance', 'scale_total', 'return_total', 'national_aux')),
    CHECK((topic IN ('manager_scale','performance','manager_check'))=(manager_id IS NOT NULL)),
    CHECK((topic IN ('performance','return_total') AND plan_type<>'' AND portfolio_type<>'' AND return_kind<>'POINT')
      OR (topic='national_aux' AND portfolio_type='')
      OR (topic IN ('national_snapshot','manager_scale','manager_check','scale_total') AND plan_type='' AND portfolio_type='' AND return_kind='POINT')),
    CHECK(period_start<=period_end)
) STRICT;

CREATE TABLE basis (
  basis_id TEXT PRIMARY KEY,
  population TEXT NOT NULL,
  method TEXT NOT NULL,
  sample_rule_id TEXT NOT NULL,
  eligibility_date TEXT,
  passive_included INTEGER CHECK(passive_included IN (0,1)),
  weight_dates TEXT,
  asset_basis_id TEXT
) STRICT;

CREATE TABLE batch (
  batch_id TEXT PRIMARY KEY,
  report_id TEXT NOT NULL,
  version_id INTEGER NOT NULL,
  parser_version TEXT NOT NULL,
  rule_version TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'STAGED' CHECK(status IN ('STAGED','ACTIVE','RETIRED')),
  reviewer TEXT,
  reason TEXT,
  published_at TEXT,
  FOREIGN KEY(version_id,report_id) REFERENCES report_version(version_id,report_id), UNIQUE(batch_id,report_id)
) STRICT;

CREATE TABLE evidence (
  evidence_id INTEGER PRIMARY KEY,
  batch_id TEXT NOT NULL REFERENCES batch,
  page INTEGER CHECK(page>=1),
  table_no INTEGER NOT NULL CHECK(table_no>=1),
  table_title TEXT NOT NULL,
  row_no INTEGER NOT NULL CHECK(row_no>=1),
  col_no INTEGER NOT NULL CHECK(col_no>=1),
  bbox TEXT,
  dom_path TEXT,
  xml_path TEXT,
  header_path TEXT NOT NULL CHECK(length(trim(header_path))>0),
  row_label TEXT NOT NULL,
  raw_text TEXT NOT NULL,
  unit_raw TEXT NOT NULL,
  note_raw TEXT,
  note_ref TEXT,
  mapping_id TEXT,
  checked INTEGER NOT NULL DEFAULT 0 CHECK(checked IN (0,1)),
  UNIQUE(batch_id,evidence_id)
) STRICT;

CREATE TABLE stage_record (
  record_id INTEGER PRIMARY KEY,
  batch_id TEXT NOT NULL,
  report_id TEXT NOT NULL,
  topic TEXT NOT NULL,
  slot_id INTEGER NOT NULL,
  basis_id TEXT REFERENCES basis,
  FOREIGN KEY(batch_id,report_id) REFERENCES batch(batch_id,report_id),
    FOREIGN KEY(slot_id,report_id,topic) REFERENCES expected_slot(slot_id,report_id,topic),
    UNIQUE(batch_id,slot_id), UNIQUE(batch_id,record_id,topic)
) STRICT;

CREATE TABLE evidence_link (
  batch_id TEXT NOT NULL,
  record_id INTEGER NOT NULL,
  topic TEXT NOT NULL,
  field_name TEXT NOT NULL,
  evidence_id INTEGER NOT NULL,
  coefficient INTEGER,
  decimals INTEGER CHECK(decimals BETWEEN 0 AND 12),
  value_status TEXT NOT NULL,
  reason_code TEXT,
  PRIMARY KEY(record_id,field_name),
    FOREIGN KEY(batch_id,record_id,topic) REFERENCES stage_record(batch_id,record_id,topic),
    FOREIGN KEY(batch_id,evidence_id) REFERENCES evidence(batch_id,evidence_id),
    FOREIGN KEY(topic,field_name) REFERENCES field_def(topic,field_name),
    CHECK(value_status IN ('VALID', 'DASH', 'NO_SAMPLE', 'NOT_DISCLOSED', 'NOT_APPLICABLE', 'BLANK', 'OCR_PENDING', 'PARSE_FAILED', 'UNKNOWN_BASIS', 'CONFLICT', 'MISSING_REPORT')),
    CHECK((value_status='VALID' AND coefficient IS NOT NULL AND decimals IS NOT NULL)
      OR (value_status<>'VALID' AND coefficient IS NULL AND decimals IS NULL AND length(trim(coalesce(reason_code,'')))>0))
) STRICT;

CREATE TABLE issue (
  issue_id INTEGER PRIMARY KEY,
  batch_id TEXT REFERENCES batch,
  slot_id INTEGER REFERENCES expected_slot,
  code TEXT NOT NULL,
  detail TEXT NOT NULL,
  owner TEXT NOT NULL,
  resolution TEXT,
  CHECK(batch_id IS NOT NULL OR slot_id IS NOT NULL)
) STRICT;

CREATE TABLE reconciliation (
  check_id INTEGER PRIMARY KEY,
  batch_id TEXT NOT NULL REFERENCES batch,
  rule_id TEXT NOT NULL,
  actual TEXT NOT NULL,
  expected TEXT NOT NULL,
  tolerance TEXT NOT NULL,
  result TEXT NOT NULL CHECK(result IN ('PASS','ROUNDING_CANDIDATE','CONFLICT')),
  review_note TEXT
) STRICT;

CREATE TABLE metric_lineage (
  metric_id TEXT PRIMARY KEY,
  metric_name TEXT NOT NULL,
  filters TEXT NOT NULL,
  formula_version TEXT NOT NULL,
  result_text TEXT
) STRICT;

CREATE TABLE metric_input (
  metric_id TEXT NOT NULL REFERENCES metric_lineage,
  record_id INTEGER NOT NULL,
  field_name TEXT NOT NULL,
  role TEXT NOT NULL,
  PRIMARY KEY(metric_id,record_id,field_name,role), FOREIGN KEY(record_id,field_name) REFERENCES evidence_link(record_id,field_name)
) STRICT;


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
    WHERE r.batch_id=NEW.batch_id AND (r.basis_id IS NULL OR l.field_name IS NULL OR l.value_status NOT IN ('VALID', 'DASH', 'NO_SAMPLE', 'NOT_DISCLOSED', 'NOT_APPLICABLE')))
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

CREATE TRIGGER freeze_evidence_INSERT BEFORE INSERT ON evidence
WHEN (SELECT status FROM batch WHERE batch_id=NEW.batch_id)<>'STAGED' BEGIN SELECT RAISE(ABORT,'已发布或历史批次只读'); END;
CREATE TRIGGER freeze_evidence_UPDATE BEFORE UPDATE ON evidence
WHEN (SELECT status FROM batch WHERE batch_id=NEW.batch_id)<>'STAGED' OR (SELECT status FROM batch WHERE batch_id=OLD.batch_id)<>'STAGED' BEGIN SELECT RAISE(ABORT,'已发布或历史批次只读'); END;
CREATE TRIGGER freeze_evidence_DELETE BEFORE DELETE ON evidence
WHEN (SELECT status FROM batch WHERE batch_id=OLD.batch_id)<>'STAGED' BEGIN SELECT RAISE(ABORT,'已发布或历史批次只读'); END;
CREATE TRIGGER freeze_stage_record_INSERT BEFORE INSERT ON stage_record
WHEN (SELECT status FROM batch WHERE batch_id=NEW.batch_id)<>'STAGED' BEGIN SELECT RAISE(ABORT,'已发布或历史批次只读'); END;
CREATE TRIGGER freeze_stage_record_UPDATE BEFORE UPDATE ON stage_record
WHEN (SELECT status FROM batch WHERE batch_id=NEW.batch_id)<>'STAGED' OR (SELECT status FROM batch WHERE batch_id=OLD.batch_id)<>'STAGED' BEGIN SELECT RAISE(ABORT,'已发布或历史批次只读'); END;
CREATE TRIGGER freeze_stage_record_DELETE BEFORE DELETE ON stage_record
WHEN (SELECT status FROM batch WHERE batch_id=OLD.batch_id)<>'STAGED' BEGIN SELECT RAISE(ABORT,'已发布或历史批次只读'); END;
CREATE TRIGGER freeze_evidence_link_INSERT BEFORE INSERT ON evidence_link
WHEN (SELECT status FROM batch WHERE batch_id=NEW.batch_id)<>'STAGED' BEGIN SELECT RAISE(ABORT,'已发布或历史批次只读'); END;
CREATE TRIGGER freeze_evidence_link_UPDATE BEFORE UPDATE ON evidence_link
WHEN (SELECT status FROM batch WHERE batch_id=NEW.batch_id)<>'STAGED' OR (SELECT status FROM batch WHERE batch_id=OLD.batch_id)<>'STAGED' BEGIN SELECT RAISE(ABORT,'已发布或历史批次只读'); END;
CREATE TRIGGER freeze_evidence_link_DELETE BEFORE DELETE ON evidence_link
WHEN (SELECT status FROM batch WHERE batch_id=OLD.batch_id)<>'STAGED' BEGIN SELECT RAISE(ABORT,'已发布或历史批次只读'); END;
CREATE TRIGGER freeze_reconciliation_INSERT BEFORE INSERT ON reconciliation
WHEN (SELECT status FROM batch WHERE batch_id=NEW.batch_id)<>'STAGED' BEGIN SELECT RAISE(ABORT,'已发布或历史批次只读'); END;
CREATE TRIGGER freeze_reconciliation_UPDATE BEFORE UPDATE ON reconciliation
WHEN (SELECT status FROM batch WHERE batch_id=NEW.batch_id)<>'STAGED' OR (SELECT status FROM batch WHERE batch_id=OLD.batch_id)<>'STAGED' BEGIN SELECT RAISE(ABORT,'已发布或历史批次只读'); END;
CREATE TRIGGER freeze_reconciliation_DELETE BEFORE DELETE ON reconciliation
WHEN (SELECT status FROM batch WHERE batch_id=OLD.batch_id)<>'STAGED' BEGIN SELECT RAISE(ABORT,'已发布或历史批次只读'); END;
CREATE TRIGGER lock_basis_UPDATE BEFORE UPDATE ON basis
BEGIN SELECT RAISE(ABORT,'字典、来源或应核位置变更须通过版本迁移'); END;
CREATE TRIGGER lock_basis_DELETE BEFORE DELETE ON basis
BEGIN SELECT RAISE(ABORT,'字典、来源或应核位置变更须通过版本迁移'); END;
CREATE TRIGGER lock_expected_slot_UPDATE BEFORE UPDATE ON expected_slot
BEGIN SELECT RAISE(ABORT,'字典、来源或应核位置变更须通过版本迁移'); END;
CREATE TRIGGER lock_expected_slot_DELETE BEFORE DELETE ON expected_slot
BEGIN SELECT RAISE(ABORT,'字典、来源或应核位置变更须通过版本迁移'); END;
CREATE TRIGGER lock_report_version_UPDATE BEFORE UPDATE ON report_version
BEGIN SELECT RAISE(ABORT,'字典、来源或应核位置变更须通过版本迁移'); END;
CREATE TRIGGER lock_report_version_DELETE BEFORE DELETE ON report_version
BEGIN SELECT RAISE(ABORT,'字典、来源或应核位置变更须通过版本迁移'); END;
CREATE TRIGGER lock_field_def_UPDATE BEFORE UPDATE ON field_def
BEGIN SELECT RAISE(ABORT,'字典、来源或应核位置变更须通过版本迁移'); END;
CREATE TRIGGER lock_field_def_DELETE BEFORE DELETE ON field_def
BEGIN SELECT RAISE(ABORT,'字典、来源或应核位置变更须通过版本迁移'); END;
INSERT INTO field_def VALUES ('enterprise_count','national_snapshot','建立企业','个',0);
INSERT INTO field_def VALUES ('employee_wan','national_snapshot','参加职工','万人',0);
INSERT INTO field_def VALUES ('accumulated_yi','national_snapshot','积累基金','亿元',0);
INSERT INTO field_def VALUES ('operating_assets_yi','national_snapshot','实际运作资产金额或投资资产净值','亿元',0);
INSERT INTO field_def VALUES ('portfolio_count','manager_scale','组合数','个',0);
INSERT INTO field_def VALUES ('assets_wan','manager_scale','组合资产金额','万元',0);
INSERT INTO field_def VALUES ('all_count','manager_check','期末组合数','个',0);
INSERT INTO field_def VALUES ('all_nav_wan','manager_check','期末组合资产净值','万元',0);
INSERT INTO field_def VALUES ('income_q_wan','manager_check','本期投资收益','万元',1);
INSERT INTO field_def VALUES ('income_ytd_wan','manager_check','本年累计投资收益','万元',1);
INSERT INTO field_def VALUES ('return_pct','performance','披露收益率','%',1);
INSERT INTO field_def VALUES ('sample_count','performance','样本组合数','个',0);
INSERT INTO field_def VALUES ('sample_assets_wan','performance','样本组合期末资产净值或金额','万元',0);
INSERT INTO field_def VALUES ('total_count','scale_total','组合数合计','个',0);
INSERT INTO field_def VALUES ('total_assets_wan','scale_total','组合资产金额合计','万元',0);
INSERT INTO field_def VALUES ('aggregate_return_pct','return_total','同类别表列合计','%',1);
INSERT INTO field_def VALUES ('plan_count','national_aux','建立计划数或分项','个',0);
INSERT INTO field_def VALUES ('national_portfolio_count','national_aux','全国建立组合数','个',0);
INSERT INTO field_def VALUES ('income_yi','national_aux','全国投资收益','亿元',1);
INSERT INTO field_def VALUES ('national_return_pct','national_aux','全国收益率','%',1);
CREATE VIEW national_snapshot AS
SELECT record_id,batch_id,report_id,report_q,manager_id,plan_type,portfolio_type,return_kind,
       period_start,period_end,basis_id,max(CASE WHEN field_name='enterprise_count' THEN coefficient END) AS enterprise_count, max(CASE WHEN field_name='enterprise_count' THEN value_status END) AS enterprise_count_status, max(CASE WHEN field_name='employee_wan' THEN decimal_text END) AS employee_wan, max(CASE WHEN field_name='employee_wan' THEN value_status END) AS employee_wan_status, max(CASE WHEN field_name='accumulated_yi' THEN decimal_text END) AS accumulated_yi, max(CASE WHEN field_name='accumulated_yi' THEN value_status END) AS accumulated_yi_status, max(CASE WHEN field_name='operating_assets_yi' THEN decimal_text END) AS operating_assets_yi, max(CASE WHEN field_name='operating_assets_yi' THEN value_status END) AS operating_assets_yi_status
FROM published_value WHERE topic='national_snapshot' GROUP BY record_id;
CREATE VIEW manager_scale AS
SELECT record_id,batch_id,report_id,report_q,manager_id,plan_type,portfolio_type,return_kind,
       period_start,period_end,basis_id,max(CASE WHEN field_name='portfolio_count' THEN coefficient END) AS portfolio_count, max(CASE WHEN field_name='portfolio_count' THEN value_status END) AS portfolio_count_status, max(CASE WHEN field_name='assets_wan' THEN decimal_text END) AS assets_wan, max(CASE WHEN field_name='assets_wan' THEN value_status END) AS assets_wan_status
FROM published_value WHERE topic='manager_scale' GROUP BY record_id;
CREATE VIEW manager_check AS
SELECT record_id,batch_id,report_id,report_q,manager_id,plan_type,portfolio_type,return_kind,
       period_start,period_end,basis_id,max(CASE WHEN field_name='all_count' THEN coefficient END) AS all_count, max(CASE WHEN field_name='all_count' THEN value_status END) AS all_count_status, max(CASE WHEN field_name='all_nav_wan' THEN decimal_text END) AS all_nav_wan, max(CASE WHEN field_name='all_nav_wan' THEN value_status END) AS all_nav_wan_status, max(CASE WHEN field_name='income_q_wan' THEN decimal_text END) AS income_q_wan, max(CASE WHEN field_name='income_q_wan' THEN value_status END) AS income_q_wan_status, max(CASE WHEN field_name='income_ytd_wan' THEN decimal_text END) AS income_ytd_wan, max(CASE WHEN field_name='income_ytd_wan' THEN value_status END) AS income_ytd_wan_status
FROM published_value WHERE topic='manager_check' GROUP BY record_id;
CREATE VIEW performance AS
SELECT record_id,batch_id,report_id,report_q,manager_id,plan_type,portfolio_type,return_kind,
       period_start,period_end,basis_id,max(CASE WHEN field_name='return_pct' THEN decimal_text END) AS return_pct, max(CASE WHEN field_name='return_pct' THEN value_status END) AS return_pct_status, max(CASE WHEN field_name='sample_count' THEN coefficient END) AS sample_count, max(CASE WHEN field_name='sample_count' THEN value_status END) AS sample_count_status, max(CASE WHEN field_name='sample_assets_wan' THEN decimal_text END) AS sample_assets_wan, max(CASE WHEN field_name='sample_assets_wan' THEN value_status END) AS sample_assets_wan_status
FROM published_value WHERE topic='performance' GROUP BY record_id;
CREATE VIEW scale_total AS
SELECT record_id,batch_id,report_id,report_q,manager_id,plan_type,portfolio_type,return_kind,
       period_start,period_end,basis_id,max(CASE WHEN field_name='total_count' THEN coefficient END) AS total_count, max(CASE WHEN field_name='total_count' THEN value_status END) AS total_count_status, max(CASE WHEN field_name='total_assets_wan' THEN decimal_text END) AS total_assets_wan, max(CASE WHEN field_name='total_assets_wan' THEN value_status END) AS total_assets_wan_status
FROM published_value WHERE topic='scale_total' GROUP BY record_id;
CREATE VIEW return_total AS
SELECT record_id,batch_id,report_id,report_q,manager_id,plan_type,portfolio_type,return_kind,
       period_start,period_end,basis_id,max(CASE WHEN field_name='aggregate_return_pct' THEN decimal_text END) AS aggregate_return_pct, max(CASE WHEN field_name='aggregate_return_pct' THEN value_status END) AS aggregate_return_pct_status
FROM published_value WHERE topic='return_total' GROUP BY record_id;
CREATE VIEW national_aux AS
SELECT record_id,batch_id,report_id,report_q,manager_id,plan_type,portfolio_type,return_kind,
       period_start,period_end,basis_id,max(CASE WHEN field_name='plan_count' THEN coefficient END) AS plan_count, max(CASE WHEN field_name='plan_count' THEN value_status END) AS plan_count_status, max(CASE WHEN field_name='national_portfolio_count' THEN coefficient END) AS national_portfolio_count, max(CASE WHEN field_name='national_portfolio_count' THEN value_status END) AS national_portfolio_count_status, max(CASE WHEN field_name='income_yi' THEN decimal_text END) AS income_yi, max(CASE WHEN field_name='income_yi' THEN value_status END) AS income_yi_status, max(CASE WHEN field_name='national_return_pct' THEN decimal_text END) AS national_return_pct, max(CASE WHEN field_name='national_return_pct' THEN value_status END) AS national_return_pct_status
FROM published_value WHERE topic='national_aux' GROUP BY record_id;
COMMIT;
