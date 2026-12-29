"""在隔离库装载标准化包。全批复核后才提交正式库，禁止覆盖不关联的业务批次。"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import workspace
from workspace import ROOT,DATA,QA,LOG,check,digest,stable,get,put,writecsv
import sqlite3,sys,argparse
from contextlib import closing
from collections import Counter,defaultdict
from decimal import Decimal
import db24 as db
import clean24 as clean
import schema24 as sc

def fetch_package():
    pkg=get(DATA/"records.json")
    manifest=get(DATA/"manifest.json")
    check(digest(stable(pkg).encode())==manifest['sha256'],"清洗结果变动")
    check(manifest["reports"]==175 and len(pkg['rows'])==manifest["rows"],"批次不完整")
    return pkg

def slot_key(r):
    return (r["report"],r['topic'],r['manager'],r['plan'],r['category'],r['kind'])

def insert(dbx,sql,args):return dbx.execute(sql,args).lastrowid

def append_batch(con,batch,report,meta,rows,pkg,slots):
    version=con.execute("SELECT version_id,format,requires_ocr FROM report_version WHERE report_id=? AND sha256=?",
                      (report,meta["sha256"])).fetchone()
    check(version and version[1]==meta["format"] and version[2]==int(meta["ocr"]),report+" 原件信息不匹配")
    con.execute("INSERT INTO batch(batch_id,report_id,version_id,parser_version,rule_version) VALUES(?,?,?,?,?)",
                (batch,report,version[0],pkg["parser"],clean.RULE_VERSION))
    if report[0]=='N':
        actual={r['manager'] for r in rows if r['topic']=='manager_scale'}
        expected={r[0] for r in con.execute("SELECT manager_id FROM roster WHERE report_q=?",(report[2:],))}
        check(actual==expected and len(actual)==22,report+" 名册冲突")
        con.execute("UPDATE roster SET verified=1 WHERE report_q=?",(report[2:],))
    for r in rows:
        key=slot_key(r)
        if r["topic"]=="national_aux" and key not in slots:
            slots[key]=insert(con,"""INSERT INTO expected_slot(report_id,topic,manager_id,plan_type,portfolio_type,
                return_kind,report_q,period_start,period_end) VALUES(?,?,?,?,?,?,?,?,?)""",
                (*key,r['report_q'],r['start'],r['end']))
        check(key in slots and r['report_q']==report.split("-")[1] and
              (r['start'],r['end'])==clean.quarter_dates(r['report_q'],r['kind']),str(key)+" 非预期位置")
        basis=r['basis']
        con.execute("INSERT OR IGNORE INTO basis VALUES(?,?,?,?,?,?,?,?)",basis)
        check(list(con.execute("SELECT * FROM basis WHERE basis_id=?",(basis[0],)).fetchone())==basis,report+" 口径冲突")
        rid=insert(con,"INSERT INTO stage_record VALUES(NULL,?,?,?,?,?)",(batch,report,r["topic"],slots[key],basis[0]))
        for field,cell in sorted(r["cells"].items(),key=lambda it:it[0]=='return_pct'):
            p=cell['position']
            title={"national_snapshot":"全国企业年金基本情况一览表","national_aux":"全国企业年金基本情况一览表",
                   "manager_check":"投资管理基本情况"}.get(r["topic"],
                   "表4 企业年金基金投资管理情况" if report[0]=="N" else "投资管理收益情况")
            note=meta["note"]+("\n复核 "+cell['review'] if cell['review'] else "")
            eid=insert(con,"""INSERT INTO evidence(batch_id,page,table_no,table_title,row_no,col_no,bbox,dom_path,
                  xml_path,header_path,row_label,raw_text,unit_raw,note_raw,note_ref,mapping_id,checked)
                  VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)""",(batch,p["page"],p["table_no"],title,p["row_no"],
                  p["col_no"],p["bbox"],p["dom_path"],p["xml_path"],cell["header"],cell["label"],cell["raw"],
                  cell["unit"],note,report+("/表4或一览表脚注" if report[0]=="N" else "/第二表注3–4"),pkg["mapping"]))
            val=clean.save_value(con,rid,field,eid)
            check(list(val)==cell['clean'] and val.status in sc.OK and
                  (None if val.number is None else str(val.number))==cell['number'],f"{key} {field} 两次规范化不一致 {val}")
    if report.startswith("N-"):
        for bid,field,actual,expected,cap,status in clean.scale_checks(con,batch):
            check(status!="CONFLICT",f"{report} {field} {actual} != {expected}")
            if status=="ROUNDING_CANDIDATE":
                # 本批金额原表全为万元两位。每行和合计的舍入边界独立验证。
                vals=[cell for r in rows for name,cell in r["cells"].items() if name in ("assets_wan","total_assets_wan")]
                check(len(vals)==23 and all(v["unit"]=="万元" and v['clean'][1]==2 for v in vals) and
                      Decimal(cap)==Decimal('0.115') and abs(Decimal(actual)-Decimal(expected))<=Decimal(cap),report+" 舍入假设不成立")
                con.execute("UPDATE reconciliation SET review_note=? WHERE batch_id=? AND rule_id=?",
                        ("22家唯一，无缺行，单位均为万元，两位小数，逐行核对后在舍入上限内，保留原差额。",batch,field))
    else:
        checks=clean.cross_check(con,batch)
        check(len(checks)==2 and all(state=="PASS" for _,_,state in checks),report+" 跨来源冲突或缺同季对照")
    con.commit()
    clean.publish(con,batch,"规则复核 "+pkg["parser"],"登记指纹、覆盖位置、表头、单位与对账通过，扫描件复用逐格核验清单")

def load(con,pkg):
    matched={r[0]:r[1] for r in con.execute("SELECT report_id,batch_id FROM batch WHERE status='ACTIVE'")}
    slots={(r[0],r[1],r[2],r[3],r[4],r[5]):r[6] for r in con.execute("""SELECT report_id,topic,
          manager_id,plan_type,portfolio_type,return_kind,slot_id FROM expected_slot""")}
    by_id=defaultdict(list)
    for r in pkg['rows']:by_id[r['report']].append(r)
    check(set(by_id)==set(pkg['reports'])=={r[0] for r in con.execute("SELECT report_id FROM report")},"来源不完整")
    if not con.execute("SELECT 1 FROM manager_alias WHERE alias_key='富国基金有限公司'").fetchone():
        con.execute("INSERT INTO manager_alias VALUES('富国基金有限公司','富国基金有限公司','M07','2025Q1','2026Q3')")
    order=["N-2024Q4","N-2024Q3","N-2025Q3","N-2025Q1","M04-2025Q3","M02-2025Q1","M06-2025Q1"]
    order+=sorted(set(by_id)-set(order),key=lambda k:(k[0]!='N',k))
    skipped=0
    for report in order:
        rows=by_id[report];meta=pkg["reports"][report]
        token=digest(stable([pkg['parser'],pkg["mapping"],clean.RULE_VERSION,meta,rows]).encode())[:20]
        bid=report+"-"+token
        if report in matched:
            check(matched[report]==bid,"已发布内容不同，须走修订流程 "+report)
            skipped+=1;continue
        append_batch(con,bid,report,meta,rows,pkg,slots)
    con.commit()
    db.integrity(con)
    check(con.execute("SELECT count(*) FROM published_value").fetchone()[0]==sum(len(r["cells"]) for r in pkg["rows"]),"值覆盖异常")
    return dict(added=len(order)-skipped,skipped=skipped)

def run():
    pkg=fetch_package()
    with closing(db.connect()) as con:
        db.build(con)
        if db.DB.exists():
            with closing(db.connect(db.DB,True)) as official:
                db.same_structure(official,con)
                db.integrity(official)
                official.backup(con)
        res=load(con,pkg)
        if res['added']:
            with closing(db.connect(db.DB)) as disk:
                con.backup(disk)
        print("建库",res)
        with closing(db.connect(db.DB,True)) as official:
            db.validate(official)
            check(official.execute("SELECT count(*) FROM batch WHERE status='ACTIVE'").fetchone()[0]==175,"发布不完整")
        return res

if __name__=="__main__":run()
