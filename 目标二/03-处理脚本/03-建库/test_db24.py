"""独立内存库回归。不得对正式库执行任何演示写入。"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import workspace
from contextlib import closing
from decimal import Decimal as D
import json
import sqlite3
import unittest

import db24 as app
import schema24 as sc
import clean24 as c

REPORT="M06-2025Q1"
SAMPLES=app.ROOT/"04-中间数据"/"2.3"

class TestRules(unittest.TestCase):
    def test_numbers(self):
        """负号、全角、百分号、千分位、四位小数与倍率"""
        self.assertEqual(c.clean("return_pct","−４．２７％","％").number,D("-4.27"))
        self.assertEqual(c.clean("return_pct","3.3500","%")[:2],(33500,4))
        self.assertEqual(c.clean("assets_wan","1,117,545.97","万元").number,D("1117545.97"))
        self.assertEqual(c.clean("assets_wan","1.25","亿元").number,D("12500"))
        self.assertEqual(c.clean("employee_wan","31,200","人").number,D("3.12"))
        self.assertEqual(c.clean("income_q_wan","-12","万元").number,D("-12"))

    def test_bad_numbers(self):
        """拒绝错单位、错误分组、小数个数、精度溢出与负规模"""
        for raw in ("1,23.00","1 2","1.2.3","123%","-0.02","NaN","1e10","9999999999999999999","1.0000000000001"):
            self.assertIn(c.clean("assets_wan",raw,"万元").status,sc.BAD,raw)
        self.assertEqual(c.clean("portfolio_count","1.2","个").status,"CONFLICT")
        self.assertEqual(c.clean("return_pct","1.2","万元").status,"CONFLICT")

    def test_missing(self):
        """横线、空白、未披露、无样本和真实零值分别处理"""
        for raw,status in [("--","DASH"),("—","DASH"),(" ","BLANK"),("未披露","NOT_DISCLOSED"),("不适用","NOT_APPLICABLE"),("无样本","NO_SAMPLE")]:
            val=c.clean("return_pct",raw,"%")
            self.assertEqual((val.status,val.number),(status,None))
        for n,r,expected in [("0","0.00","NO_SAMPLE"),("1","0.00","VALID"),("0","1.00","CONFLICT"),("—","0","UNKNOWN_BASIS")]:
            self.assertEqual(c.clean("return_pct",r,"%",c.clean("sample_count",n,"个")).status,expected)

    def test_period(self):
        """季度标题、滚动窗口、三年年平均及未知标题分离"""
        for i,prefix in enumerate(["本季度","上半年","前三季度","当年"],1):
            self.assertEqual(c.classify(f"2024Q{i}",prefix+"加权平均收益率"),"YTD")
        self.assertEqual(c.classify("2024Q2","本季度加权平均收益率"),"QTR")
        self.assertEqual(c.classify("2024Q4","近三年年平均收益率"),"ROLL3_AVG")
        self.assertEqual(c.classify("2025Q1","近三年累计收益率"),"ROLL3_CUM")
        self.assertEqual(c.classify("2025Q2","累计收益率"),"UNKNOWN_BASIS")
        self.assertEqual(c.quarter_dates("2025Q1","ROLL3_CUM"),("2022-04-01","2025-03-31"))
        self.assertEqual(c.quarter_dates("2025Q4","ROLL3_CUM")[0],"2023-01-01")
        with self.assertRaises(ValueError): c.category("企业计划","股票")

    def test_compare(self):
        """同口径业绩差反向变号，期间或类别不一致拒算"""
        a=dict(period_start="2024-01-01",period_end="2024-12-31",return_kind="YTD",plan_type="SINGLE",
               portfolio_type="FI",basis_id="x",return_pct="5.70",return_pct_status="VALID")
        b=dict(a,return_pct="4.04")
        self.assertEqual((c.compare(a,b),c.compare(b,a)),(D("1.66"),D("-1.66")))
        for key in ["period_start","period_end","return_kind","plan_type","portfolio_type","basis_id","return_pct_status"]:
            with self.assertRaises(ValueError): c.compare(a,dict(b,**{key:"other"}))

    def test_rounding(self):
        """22 行金额舍入上限、超限、计数零容差"""
        parts=[D("1.00")]*22
        self.assertEqual(c.reconcile(parts,D("21.98")),("ROUNDING_CANDIDATE",D("0.02"),D("0.115")))
        self.assertEqual(c.reconcile(parts,D("21.88"))[0],"CONFLICT")
        self.assertEqual(c.reconcile([D("3"),D("4")],D("7"),True)[0],"PASS")
        self.assertEqual(c.reconcile([D("3"),D("4")],D("6"),True)[0],"CONFLICT")

    def test_real_formats(self):
        """用 2.3 真实 HTML、PDF、DOCX 小样核查 9 个原格"""
        rows=json.loads((SAMPLES/"sample_rows.json").read_text(encoding="utf8"))
        self.assertEqual(len(rows),3)
        for row in rows:
            for f,v in row["values"].items():
                field={"sample_nav":"sample_assets_wan","return_ytd":"return_pct"}.get(f,f)
                self.assertEqual(str(c.clean(field,v["raw"],sc.FIELDS[field][1]).number),v["decimal"])

class TestDB(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=app.connect()
        app.build(cls.base)
        cls.addClassCleanup(cls.base.close)
        cls.tables=json.loads((SAMPLES/"sample_tables.json").read_text(encoding="utf8"))

    def setUp(self):
        self.db=app.connect()
        self.addCleanup(self.db.close)
        self.base.backup(self.db)
        self.db.execute("INSERT INTO basis VALUES('test','合资格样本','规模加权','样例规则',NULL,1,NULL,NULL)")
        self.db.execute("INSERT INTO basis VALUES('all','全部组合','期末','全部',NULL,NULL,NULL,NULL)")

    def one(self,sql,*args):
        return self.db.execute(sql,args).fetchone()[0]

    def stage(self,batch="b1",version=1,edited=None,wrong=False):
        db=self.db
        vid=self.one("SELECT version_id FROM report_version WHERE report_id=? AND version=?",REPORT,version)
        db.execute("""INSERT INTO batch(batch_id,report_id,version_id,parser_version,rule_version)
                   VALUES(?,?,?,'sample',?)""",(batch,REPORT,vid,c.RULE_VERSION))
        for table_num in (1,2):
            table=self.tables[f"{REPORT}/p1/t{table_num}"]
            topic="manager_check" if table_num==1 else "performance"
            fields=["all_count","all_nav_wan","income_q_wan","income_ytd_wan"] if table_num==1 else ["sample_count","sample_assets_wan","return_pct"]
            for i,row in enumerate(table[1:],2):
                if table_num==2 and row[1]: plan=row[1]
                pair=("","") if table_num==1 else c.category(plan,row[2])
                slot=self.one("""SELECT slot_id FROM expected_slot WHERE report_id=? AND topic=?
                              AND plan_type=? AND portfolio_type=?""",REPORT,topic,*pair)
                rid=db.execute("""INSERT INTO stage_record(batch_id,report_id,topic,slot_id,basis_id)
                               VALUES(?,?,?,?,?)""",(batch,REPORT,topic,slot,"test" if table_num==2 else "all")).lastrowid
                for col,field in enumerate(fields,1 if table_num==1 else 4):
                    raw=row[col-1]
                    if edited and field=="return_pct" and i==2: raw=edited
                    header=table[0][col-1]
                    if wrong and field=="return_pct" and i==2:header="近三年累计收益率（%）"
                    eid=db.execute("""INSERT INTO evidence(batch_id,page,table_no,table_title,row_no,col_no,header_path,
                       row_label,raw_text,unit_raw) VALUES(?,1,?,'样例',?,?,?,?,?,?)""",
                       (batch,table_num,i,col,header,REPORT,raw,sc.FIELDS[field][1])).lastrowid
                    c.save_value(db,rid,field,eid)
        db.commit()

    def test_seed(self):
        """从 175 份本地原件重建，正式业务层为空，切换季与前置季正确"""
        self.assertEqual(app.validate(self.db)["counts"]["report_version"],175)
        self.assertEqual(self.one("SELECT count(*) FROM coverage WHERE state='OCR_PENDING' AND return_kind='YTD'"),174)
        self.assertEqual(self.one("SELECT count(*) FROM coverage WHERE report_id LIKE 'N-%' AND return_kind='YTD'"),1716)
        self.assertEqual(self.one("SELECT count(*) FROM coverage WHERE report_q='2021Q3'"),0)
        self.assertEqual(self.one("SELECT count(*) FROM published_value"),0)
        self.assertEqual(self.one("SELECT count(*) FROM coverage WHERE report_id='M06-2025Q1'"),6)
        self.assertEqual(self.one("SELECT count(*) FROM roster"),462)

    def test_unique(self):
        """业务位置去重、外键及机构别名区间冲突"""
        self.assertEqual(c.resolve_manager(self.db,"2025Q1","招 商 基 金"),"M06")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO manager_alias VALUES('招商基金','招商基金','M01','2025Q1','2026Q3')")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO roster VALUES('2027Q4','M01',0)")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO expected_slot SELECT NULL,report_id,report_q,topic,manager_id,plan_type,portfolio_type,return_kind,period_start,period_end FROM expected_slot LIMIT 1")

    def test_publish(self):
        """招商真实样表暂存、发布、证据追溯与发布后只读"""
        self.stage()
        self.assertEqual(self.one("SELECT count(*) FROM performance"),0)
        c.publish(self.db,"b1","测试","首版")
        self.assertEqual(self.one("SELECT count(*) FROM performance"),6)
        self.assertEqual(self.one("SELECT count(*) FROM performance WHERE return_pct_status='NO_SAMPLE' AND return_pct IS NULL"),2)
        self.assertEqual(self.one("SELECT all_nav_wan FROM manager_check"),"8311514.72")
        self.assertEqual(self.one("SELECT count(*) FROM published_value"),22)
        self.assertEqual(self.one("SELECT raw_text FROM field_trace WHERE row_no=2 AND field_name='return_pct'"),"0.31")
        self.assertEqual(self.one("SELECT return_pct FROM performance WHERE plan_type='SINGLE' AND portfolio_type='FI'"),"0.31")
        with self.assertRaises(sqlite3.IntegrityError): self.db.execute("DELETE FROM evidence_link")

    def test_duplicate_revision(self):
        """同哈希重入、修订版隔离、原子切换与历史留存"""
        self.stage()
        c.publish(self.db,"b1","测试","首版")
        r=next(row for row in app.read(app.BOOK) if row["任务ID"]==REPORT)
        meta={"公告发布日期":""}
        app.register(self.db,r,meta,False)
        self.assertEqual(self.one("SELECT count(*) FROM report_version"),175)
        r.update({"版本号":"2","SHA256":"a"*64,"相对路径":"test-only-v2.pdf"})
        app.register(self.db,r,meta,False)
        self.stage("b2",2,"-0.1234")
        diff=c.revision_diff(self.db,"b2")
        self.assertEqual([v["field_name"] for v in diff],["return_pct"])
        self.assertEqual((diff[0]["old"][4],diff[0]["new"][4]),("0.31","-0.1234"))
        self.assertEqual(self.one("SELECT DISTINCT batch_id FROM performance"),"b1")
        c.publish(self.db,"b2","测试","模拟修订")
        self.assertEqual(self.one("SELECT DISTINCT batch_id FROM performance"),"b2")
        self.assertEqual(self.one("SELECT status FROM batch WHERE batch_id='b1'"),"RETIRED")
        self.assertEqual(self.one("SELECT count(*) FROM field_trace WHERE status='RETIRED'"),22)
        self.assertEqual(self.one("SELECT return_pct FROM performance WHERE plan_type='SINGLE' AND portfolio_type='FI'"),"-0.1234")

    def test_cross_source(self):
        """机构先到暂等，全国与机构数值冲突入队且不重复登记"""
        self.stage()
        d=self.db
        self.assertEqual([v[2] for v in c.cross_check(d,"b1")],["WAIT","WAIT"])
        c.publish(d,"b1","测试","首版")
        d.execute("""INSERT INTO batch(batch_id,report_id,version_id,parser_version,rule_version)
          SELECT 'n',report_id,version_id,'demo','demo' FROM report_version WHERE report_id='N-2025Q1'""")
        rid=d.execute("""INSERT INTO stage_record(batch_id,report_id,topic,slot_id,basis_id)
          SELECT 'n',report_id,topic,slot_id,'all' FROM expected_slot
          WHERE report_id='N-2025Q1' AND manager_id='M06' AND topic='manager_scale'""").lastrowid
        sample=self.tables['M06-2025Q1/p1/t1'][1]
        for col,(field,unit,label) in enumerate(sc.TOPICS["manager_scale"][1],1):
            raw=str(int(sample[0])+1) if col==1 else sample[1]
            eid=d.execute("""INSERT INTO evidence(batch_id,page,table_no,table_title,row_no,col_no,header_path,row_label,raw_text,unit_raw)
              VALUES('n',1,1,'测试',1,?,?,'测试',?,?)""",(col,label,raw,unit)).lastrowid
            c.save_value(d,rid,field,eid)
        for _ in range(2):
            self.assertEqual(sorted(v[2] for v in c.cross_check(d,"n")),["CONFLICT","PASS"])
        self.assertEqual(self.one("SELECT count(*) FROM issue WHERE batch_id='n'"),1)

    def test_rollback(self):
        """错列、未核口径与事务回滚，旧版仍可查"""
        self.stage()
        c.publish(self.db,"b1","测试","首版")
        self.stage("b2",wrong=True)
        self.assertEqual(self.one("SELECT code FROM issue"),"UNKNOWN_BASIS")
        with self.assertRaises(sqlite3.IntegrityError): c.publish(self.db,"b2","测试","失败演示")
        self.assertEqual(self.one("SELECT DISTINCT batch_id FROM performance"),"b1")
        self.assertEqual(self.one("SELECT status FROM batch WHERE batch_id='b2'"),"STAGED")

    def test_block_missing(self):
        """阻止缺证据、未复核模型映射、缺字段与无签核发布"""
        self.stage()
        with self.assertRaises(sqlite3.IntegrityError): c.publish(self.db,"b1","","")
        for sql,err in [("UPDATE evidence SET page=NULL","证据位置"),("UPDATE evidence SET mapping_id='new'","复核缺失"),
                    ("DELETE FROM evidence_link WHERE field_name='sample_count'","字段缺失"),
                    ("INSERT INTO issue(batch_id,code,detail,owner) VALUES('b1','CONFLICT','测试','复核')","异常")]:
            with self.subTest(sql=sql), closing(app.connect()) as temp:
                self.db.backup(temp)
                temp.execute(sql)
                temp.commit()
                with self.assertRaisesRegex(sqlite3.IntegrityError,err): c.publish(temp,"b1","测试","异常")

    def test_national_checks(self):
        """独立模拟 22 家规模与合计，自动记录金额和组合数对账"""
        d=self.db
        d.execute("""INSERT INTO batch(batch_id,report_id,version_id,parser_version,rule_version)
          SELECT 'n',report_id,version_id,'demo','demo' FROM report_version WHERE report_id='N-2024Q3'""")
        for idx,(sid,topic) in enumerate(d.execute("SELECT slot_id,topic FROM expected_slot WHERE report_id='N-2024Q3' AND topic IN ('scale_total','manager_scale')"),1):
            rid=d.execute("INSERT INTO stage_record VALUES(NULL,'n','N-2024Q3',?,?,'all')",(topic,sid)).lastrowid
            for col,(field,unit,label) in enumerate(sc.TOPICS[topic][1],1):
                raw=(["22","21.98"] if topic=="scale_total" else ["1","1.00"])[col-1]
                eid=d.execute("""INSERT INTO evidence(batch_id,page,table_no,table_title,row_no,col_no,header_path,row_label,raw_text,unit_raw)
                        VALUES('n',1,1,'测试',?,?,?,'测试',?,?)""",(idx,col,label,raw,unit)).lastrowid
                c.save_value(d,rid,field,eid)
        self.assertEqual([x[-1] for x in c.scale_checks(d,"n")],["PASS","ROUNDING_CANDIDATE"])

if __name__=="__main__":
    unittest.main(verbosity=2)
