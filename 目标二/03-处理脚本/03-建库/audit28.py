"""2.8 只读正式库，并在独立内存库按本地归档重建；异常演示只写内存。"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import workspace
from workspace import check,QA,LOG,DATA,GRIDS,OCR,ROOT,get,put,writecsv,digest,stable,index
import db24 as d
import clean24 as c
import query27 as q
import publish26 as p
from decimal import Decimal as D
from collections import Counter
from contextlib import closing
import unittest,io,json,sys
import test_db24,test_crawler,test_clean

def regress():
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromModule(t) for t in (test_db24,test_crawler,test_clean))
    passed=set()
    class CaseResults(unittest.TextTestResult):
        def addSuccess(self,test):
            super().addSuccess(test)
            passed.add(test.id().split(".")[-1])
    log=io.StringIO()
    res=unittest.TextTestRunner(stream=log,verbosity=2,resultclass=CaseResults).run(suite)
    (QA/'2.8-异常与单元测试.log').write_text(log.getvalue(),encoding="utf8")
    check(res.wasSuccessful() and not res.skipped and res.testsRun>=32,log.getvalue())
    return res.testsRun,passed

def coverage(db):
    reports=q.select(db,"""SELECT r.report_id,r.report_q,v.version,v.path,v.format,v.sha256,v.requires_ocr,
       b.status,count(distinct l.record_id) records,count(l.field_name) fields
       FROM report r LEFT JOIN batch b ON r.report_id=b.report_id AND b.status='ACTIVE'
       LEFT JOIN report_version v ON b.version_id=v.version_id LEFT JOIN evidence_link l ON b.batch_id=l.batch_id
       GROUP BY r.report_id ORDER BY r.report_q,r.report_id""")
    check(len(reports)==175 and all(r["status"]=="ACTIVE" and r["fields"]>0 for r in reports),"未发布报告")
    writecsv(QA/"2.6-报告覆盖.csv",reports)
    cells=q.select(db,"""SELECT c.report_q,c.return_kind,c.manager_id,c.plan_type,c.portfolio_type,
        c.state,p.return_pct,p.sample_count,p.sample_assets_wan,e.raw_text,e.reason_code,c.report_id,
        e.version,e.page,e.table_no,e.row_no,e.col_no,e.path,c.record_id
        FROM coverage c LEFT JOIN performance p USING(record_id)
        LEFT JOIN field_trace e ON e.record_id=c.record_id AND e.field_name='return_pct'
        ORDER BY c.report_q,c.return_kind,c.manager_id,c.plan_type,c.portfolio_type""")
    check(all(x['state'] in ("VALID","NO_SAMPLE","NOT_DISCLOSED","DASH") and
              (x["state"]=="VALID")==bool(x["return_pct"] is not None) for x in cells),"未解决的业绩格")
    writecsv(QA/"2.6-数值覆盖.csv",cells)
    missing=[x for x in cells if x["state"]!="VALID"]
    writecsv(QA/"2.6-缺失明细.csv",missing)
    per=q.select(db,"""SELECT report_q,return_kind,count(*) AS expected,sum(state='VALID') AS valid,
        sum(state='DASH') AS dash,sum(state='NO_SAMPLE') AS no_sample,sum(state='NOT_DISCLOSED') AS not_disclosed,
        round(100.0*sum(state='VALID')/count(*),2) AS valid_pct FROM coverage GROUP BY 1,2 ORDER BY 1,2""")
    check(len(per)==27 and all(x["expected"]==132 for x in per),"季度矩阵未覆盖")
    writecsv(QA/"2.6-逐季有效率.csv",per)
    totals=q.select(db,"""SELECT b.report_id,r.rule_id,r.actual,r.expected,r.tolerance,r.result,r.review_note
        FROM reconciliation r JOIN batch b USING(batch_id) WHERE b.status='ACTIVE' ORDER BY 1,2""")
    for r in totals:r["delta"]=str(D(r["actual"])-D(r["expected"]))
    check(len(totals)==42 and all(abs(D(r['delta']))<=D(r['tolerance']) and 
          (not D(r['delta']) or r['review_note']) for r in totals),"规模对账")
    writecsv(QA/"2.6-逐季对账.csv",totals)
    cross=q.select(db,"""SELECT a.report_q,a.manager_id,a.portfolio_count,b.all_count,a.assets_wan,b.all_nav_wan,
         a.report_id national_report,b.report_id manager_report FROM manager_scale a
         JOIN manager_check b USING(report_q,manager_id) ORDER BY 1,2""")
    check(len(cross)==154 and all(r['portfolio_count']==r['all_count'] and D(r['assets_wan'])==D(r['all_nav_wan']) for r in cross),"跨来源冲突")
    writecsv(QA/"2.6-机构交叉核对.csv",cross)
    issues=q.select(db,"SELECT * FROM issue")
    writecsv(QA/"2.6-异常清单.csv",issues,["issue_id","batch_id","slot_id","code","detail","owner","resolution"])
    check(not [i for i in issues if not i["resolution"]],"未决异常")
    writecsv(QA/"2.6-补采记录.csv",[dict(report_id=x["report_id"],report_q=x["report_q"],format=x["format"],
         source=x["path"],result="已从机构报告核实当年业绩六格") for x in reports if x['report_id'].startswith('M')])
    stats={t:dict(Counter(x["state"] for x in cells if x["return_kind"]==t)) for t in ("YTD","ROLL3_CUM")}
    return dict(reports=len(reports),published_fields=sum(x["fields"] for x in reports),performance=stats,
        rounded=sum(x["result"]=="ROUNDING_CANDIDATE" for x in totals),cross_checked=len(cross),pending=0)

def snapshot(db):
    out={}
    for table in ["quarter","manager","manager_alias","roster","report","report_version","expected_slot","basis",
                  "national_snapshot","manager_scale","manager_check","performance","national_aux","scale_total",
                  "return_total","reconciliation","field_trace","coverage"]:
        data=db.execute("SELECT * FROM "+table)
        lines=sorted(stable(list(r)) for r in data)
        out[table]=[len(lines),digest("\n".join(lines).encode())]
    return out

def sample(db):
    return dict(overview=q.overview(db),scale=q.scale(db,"2024Q4",["M04","M02"]),
        performance=q.performance(db,"2025Q1",ids=["M02","M06"]),latest=q.scale(db,"2026Q3"),
        negative=q.performance(db,"2024Q4"),rolling=q.performance(db,"2025Q1",kind="ROLL3_CUM"))

def audit():
    before=digest(d.DB.read_bytes())
    stats,passed=regress()
    findings={}
    def record(code,passed,result):
        check(passed,code+" 回归失败 "+str(result)[:240])
        findings[code]=result
        print(code,"通过",flush=True)
    with closing(d.connect(d.DB,True)) as db:
        d.validate(db)
        sample1=sample(db)
        a=next(x for x in sample1["overview"]["items"] if x["report_q"]=="2024Q4")
        vals=[a[f] for f in sample1['overview']['units']]
        record("A",vals==[159287,"3241.84","36421.88","36054.50"],vals)
        b=sample1["scale"]["items"][0]
        record("B",b["manager_id"]=="M04" and b["portfolio_count"]==416 and b["previous_count"]==410 and
          b["previous_wan"]=="29203060.65" and b["assets_wan"]=="30320606.62" and b["delta_wan"]=="1117545.97" and
          b["delta_yi"]=="111.754597",[b["previous_count"],b["portfolio_count"],b["delta_wan"],b["delta_yi"]])
        diffs=[q.performance(db,"2024Q4",category=cat,ids=pair)["difference_pp"] for cat,pair in
               [("FI",["M04","M02"]),("FI",["M02","M04"]),("EQ",["M04","M02"])]]
        record("C",diffs==["1.66","-1.66","0.59"],diffs)
        one=q.performance(db,"2025Q3",ids=["M04"])
        dvals=[q.scale(db,"2025Q3",["M04"])["items"][0]["portfolio_count"],one["items"][0]["sample_count"],
               one["items"][0]["return_pct"],q.performance(db,"2025Q3",category="EQ",ids=["M04"])["items"][0]["return_pct"]]
        record("D",dvals==[428,29,"1.64","6.27"] and one["difference_pp"] is None,dvals)
        e=sample1["performance"]
        ev=[(r["sample_count"],r["return_pct"]) for r in e["items"]]
        record("E",ev==[(16,"0.56"),(15,"0.31")] and e["difference_pp"]=="0.25",[ev,e["difference_pp"]])
        f=q.performance(db,"2025Q1",plan="OTHER",ids=["M02","M06"])
        raw=[q.trace(db,x["source"]["record_id"],"return_pct")[0]["raw_text"] for x in f["items"]]
        record("F",f["difference_pp"] is None and f["unavailable"]=={"M02":"DASH","M06":"NO_SAMPLE"}
               and raw[1]=="0.00" and not any(x["rank"] for x in f["items"]),[f["unavailable"],raw])
        g=q.scale(db,"2024Q4")
        num=db.execute("SELECT count(*),sum(state='VALID'),sum(state='DASH') FROM coverage WHERE report_q='2024Q4'").fetchone()
        gvals=[len(g["items"]),sum(r['portfolio_count'] for r in g["items"]),g["total_wan"],*num,
             q.performance(db,"2024Q4",ids=["M05"])["items"][0]['return_pct']]
        record("G",gvals==[22,5632,"357354809.87",132,93,39,"-4.27"],gvals)
        record("H",{"test_duplicate_revision","test_rollback"}<=passed,"修订版隔离、去重、回滚与旧版回查通过")
        record("I",{"test_unique","test_fake_pdf","test_block_missing","test_reject","test_rollback"}<=passed,
               "错列、别名冲突、缺字段和伪 PDF 均已拦截")
        with closing(d.connect()) as simulated:
            db.backup(simulated)
            j1=q.scale(simulated,"2025Q1",["M04"])["items"][0]
            simulated.execute("UPDATE batch SET status='RETIRED' WHERE report_id='N-2024Q4' AND status='ACTIVE'")
            j2=q.scale(simulated,"2025Q1",["M04"])["items"][0]
            record("J",j1['previous_wan']==b["assets_wan"] and j2["previous_wan"] is None and j2["delta_wan"] is None
                   and j1["assets_wan"]==j2["assets_wan"],[j1["previous_wan"],j2["previous_wan"],j2["reason"]])
        zero=q.performance(db,"2025Q1",plan="COLLECTIVE",ids=["M22"])["items"][0]
        blocked=[]
        item=q.fetch(db,"performance","WHERE x.report_q=? AND x.manager_id='M06' AND x.plan_type='SINGLE' AND x.portfolio_type='FI' AND x.return_kind='YTD'",("2025Q1",))[0]
        for field in ["period_start","period_end","plan_type","portfolio_type","return_kind","basis_id","method","sample_rule_id","weight_dates","passive_included","eligibility_date"]:
            try:c.compare(item,dict(item,**{field:"DIFFERENT"}))
            except ValueError:blocked.append(field)
        record("K",len(blocked)==11 and zero["return_pct"]=="0.00" and zero["sample_count"]==1 and zero["rank"] is not None,
               {"blocked":blocked,"valid_zero":zero["return_pct"]})
        traces=[q.trace(db,x["record_id"],field)[0] for x,field in [(e["items"][1]["source"],"return_pct"),
            (b["source"],"assets_wan"),(b["previous_source"],"assets_wan")]]
        record("L",[x["page"] for x in traces]==[1,12,11] and traces[0]["raw_text"]=="0.31" and
               D(traces[1]["raw_text"].replace(",",""))-D(traces[2]["raw_text"].replace(",",""))==D(b["delta_wan"]),
               [x["report_id"] for x in traces])
        put(QA/"2.7-查询样例.json",dict(**sample1,excluded=f,trace=traces))
        m=coverage(db)
        record("M",len(sample1['overview']['items'])==20 and sum(m["performance"]["YTD"].values())==2640
            and sum(m["performance"]["ROLL3_CUM"].values())==924 and m["pending"]==0,m)
        with closing(d.connect()) as second:
            d.build(second)
            pkg=p.fetch_package()
            result=p.load(second,pkg)
            left=snapshot(db);right=snapshot(second)
            rerun=p.load(second,pkg)
            record("N",result['added']==175 and left==right==snapshot(second) and rerun['skipped']==175 and sample1==sample(second),
                   dict(first=result,repeat=rerun,logical_sha256=right))
    check(before==digest(d.DB.read_bytes()),"验收期间正式库变更")
    put(QA/"2.8-回归结果.json",dict(results=findings,tests=stats,sha256=before,version=c.RULE_VERSION))
    from report28 import render
    render()
    print("A–N 通过",m)
    return findings

if __name__=="__main__":audit()
