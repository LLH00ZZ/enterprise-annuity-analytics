"""目标二 2.4 的离线入口。只创建新库或核对已有库，不删除数据库。"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import workspace
import argparse
import csv
import hashlib
import json
import sqlite3
import unittest
from contextlib import closing

import schema24 as sc
from clean24 import norm,quarter_dates

ROOT=workspace.ROOT
OUT=ROOT/"05-数据库与查询"
DB=OUT/"annuity.sqlite"
SQL=OUT/"schema.sql"
DOC=ROOT/"2.4-数据库设计、数据字典与清洗规则.md"
QA=ROOT/"06-验收"/"2.4-数据库验收.json"
SCOPE=ROOT/"01-来源清单"/"2.1-应采报告明细.csv"
BOOK=ROOT/"01-来源清单"/"2.2-来源登记表.csv"
INVENTORY=ROOT/"04-中间数据"/"2.3"/"inventory.csv"
SEED=("manager","manager_alias","quarter","roster","report","report_version","field_def","expected_slot")

def require(ok,message):
    if not ok: raise ValueError(message)

def read(path):
    with path.open(encoding="utf-8-sig",newline="") as f: return list(csv.DictReader(f))

def connect(path=None,readonly=False):
    if path is None: db=sqlite3.connect(":memory:")
    elif readonly: db=sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True)
    else: db=sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA temp_store=MEMORY")
    db.execute("PRAGMA busy_timeout=5000")
    db.row_factory=sqlite3.Row
    require(db.execute("PRAGMA foreign_keys").fetchone()[0]==1,"连接未开启外键")
    return db

def register(db,r,meta,ocr):
    """上游已验证字节。相同任务与哈希重入时返回已有键。"""
    key=r["任务ID"]
    oid=db.execute("SELECT version_id FROM report_version WHERE report_id=? AND sha256=?",
                   (key,r["SHA256"])).fetchone()
    if oid: return oid[0]
    return db.execute("""INSERT INTO report_version
        (report_id,version,sha256,path,byte_size,format,source_url,entry_url,published_at,fetched_at,requires_ocr)
        VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(key,int(r["版本号"]),r["SHA256"],r["相对路径"],int(r["字节"]),
        r["载体"],r["原始链接"],r["公告入口"] or None,meta["公告发布日期"] or None,r["获取时间"],int(ocr))).lastrowid

def seed(db):
    source=read(SCOPE)
    tasks={r["任务ID"]:r for r in source}
    book=read(BOOK)
    inventory={r["任务ID"]:r for r in read(INVENTORY)}
    require(len(tasks)==len(source) and set(tasks)==set(inventory)=={r["任务ID"] for r in book},"范围清单不一致")
    periods=sorted(r["报告期"] for r in source if r["任务ID"].startswith("N-"))
    ids={}
    for k,r in tasks.items():
        if k.startswith("M"):
            code=r["机构代码"]
            names=r["发布方全称"],r["发布方简称"]
            require(ids.setdefault(code,names)==names,"请核准更名 "+code)
    require(len(periods)==21 and len(ids)==22,"2.3 范围已改变，先复核数据字典")
    quarters=[int(q[:4])*4+int(q[-1]) for q in periods]
    require(quarters==list(range(quarters[0],quarters[0]+21)),"季度断档")
    for q in periods:
        r=tasks["N-"+q]
        end=quarter_dates(q)[1]
        require(r["期末日"]==end and (r["展示范围"]=="前置")==(q==periods[0]),"报告期不一致")
        db.execute("INSERT INTO quarter VALUES(?,?,?)",(q,end,int(q!=periods[0])))
    for code,(full,short) in sorted(ids.items()):
        db.execute("INSERT INTO manager VALUES(?,?,?,NULL)",(code,full,short))
        for alias in dict.fromkeys([full,short]):
            db.execute("INSERT INTO manager_alias VALUES(?,?,?,?,?)",(alias,norm(alias),code,periods[0],periods[-1]))
        db.executemany("INSERT INTO roster(report_q,manager_id) VALUES(?,?)",[(q,code) for q in periods])
    for key,r in sorted(tasks.items()):
        db.execute("INSERT INTO report VALUES (?,?,?)",(key,r["报告期"],None if key.startswith("N-") else r["机构代码"]))
    for r in sorted(book,key=lambda a:(a["任务ID"],int(a["版本号"]))):
        key=r["任务ID"]
        inv=inventory[key]
        path=(ROOT/r["相对路径"]).resolve()
        require(path.is_relative_to((ROOT/"02-原始报告").resolve()) and path.stat().st_size==int(r["字节"]),key+" 路径或大小异常")
        require(hashlib.sha256(path.read_bytes()).hexdigest()==r["SHA256"],key+" 原件变动")
        require(r["报告期"]==tasks[key]["报告期"]==inv["期间"] and r["载体"]==inv["格式"],key+" 版本元数据错误")
        require(inv["SHA256"]==r["SHA256"],key+" 清单版本变化，须单独复核迁移")
        register(db,r,tasks[key],inv["处理"]=="OCR复核")
    def slot(report,q,topic,manager=None,kind="POINT",pair=("","")):
        db.execute("""INSERT INTO expected_slot
          (report_id,report_q,topic,manager_id,plan_type,portfolio_type,return_kind,period_start,period_end)
          VALUES(?,?,?,?,?,?,?,?,?)""",(report,q,topic,manager,*pair,kind,*quarter_dates(q,kind)))
    for q in periods:
        nat="N-"+q
        slot(nat,q,"national_snapshot")
        slot(nat,q,"scale_total")
        recent=q>="2025Q1"
        if q!=periods[0]:
            for pair in sc.SIX:
                slot(nat,q,"return_total",None,"ROLL3_CUM" if recent else "YTD",pair)
        for code in sorted(ids):
            slot(nat,q,"manager_scale",code)
            if q==periods[0]:continue
            pub=code+"-"+q if recent else nat
            if recent: slot(pub,q,"manager_check",code)
            for pair in sc.SIX:
                slot(pub,q,"performance",code,"YTD",pair)
                if recent: slot(nat,q,"performance",code,"ROLL3_CUM",pair)
    db.commit()

def build(db):
    db.executescript(sc.ddl())
    seed(db)

def integrity(db):
    require([r[0] for r in db.execute("PRAGMA integrity_check")]==["ok"],"数据库完整性异常")
    require(not db.execute("PRAGMA foreign_key_check").fetchall(),"外键异常")
    for name in [*sc.TOPICS,"field_trace","coverage","published_value"]:
        db.execute("SELECT * FROM "+name+" LIMIT 0")

def same_structure(a,b):
    sql="SELECT type,name,sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY type,name"
    require(list(a.execute(sql))==list(b.execute(sql)),"数据库结构与脚本不一致，拒绝覆盖")
    require(a.execute("PRAGMA user_version").fetchone()[0]==sc.VERSION,"版本不一致")
    for t in SEED:
        # 后续补充的已核别名、可选位置、修订版等允许增加。只核对本批初始化必需列。
        ignore={"manager":["org_type"],"roster":["verified"],"report_version":["title_raw","published_at"]}
        cols=",".join(r[1] for r in b.execute("PRAGMA table_info("+t+")") if r[1] not in ignore.get(t,[]))
        sql=f"SELECT {cols} FROM {t}"
        require(set(map(tuple,b.execute(sql)))<=set(map(tuple,a.execute(sql))),t+" 既有数据与清单不一致")

def validate(db):
    integrity(db)
    counts={t:db.execute("SELECT count(*) FROM "+t).fetchone()[0] for t in [*sc.TABLES,*sc.TOPICS]}
    slots={r[0]:r[1] for r in db.execute("""SELECT topic||'/'||return_kind,count(*) FROM expected_slot
             GROUP BY topic,return_kind ORDER BY 1""")}
    for k,n in {"performance/YTD":2640,"performance/ROLL3_CUM":924,"manager_scale/POINT":462,
                "manager_check/POINT":154,"national_snapshot/POINT":21}.items():
        require(slots.get(k)==n,"应核范围不符 "+k)
    return dict(counts=counts,slots=slots,ocr=db.execute("SELECT sum(requires_ocr) FROM report_version").fetchone()[0],
                foreign_key_check="ok",integrity_check="ok")

def tests():
    import test_db24
    suite=unittest.defaultTestLoader.loadTestsFromModule(test_db24)
    labels=[t.shortDescription() or t.id() for group in suite for t in group]
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    require(result.wasSuccessful() and not result.skipped and result.testsRun==len(labels)>0,"回归失败")
    return labels

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command",choices=["all","init","check","docs","test"],nargs="?",default="all")
    cmd=ap.parse_args().command
    if cmd=="test": tests(); return
    if cmd in ("init","all"): OUT.mkdir(parents=True,exist_ok=True)
    with closing(connect()) as ref:
        build(ref)
        validate(ref)
        if cmd in ("init","all") and not DB.exists():
            # 只在创建新文件成功后写入，不替换已有 SQLite 文件。
            with DB.open("xb"): pass
            with closing(connect(DB)) as disk: ref.backup(disk)
        with closing(connect(DB,readonly=True)) as db:
            same_structure(db,ref)
            summary=validate(db)
            if cmd in ("all","docs","init"):
                SQL.write_text(sc.ddl(),encoding="utf-8",newline="\n")
            require(SQL.read_text(encoding="utf8")==sc.ddl(),"SQL 产物需重新生成")
            with closing(connect()) as empty:
                empty.executescript(SQL.read_text(encoding="utf8"))
                integrity(empty)
                require(empty.execute("SELECT count(*) FROM report_version").fetchone()[0]==0,"空库异常")
            if cmd in ("all","docs","check"):
                summary["tests"]=tests()
                summary["sqlite"]=sqlite3.sqlite_version
                summary["schema_sha256"]=hashlib.sha256(SQL.read_bytes()).hexdigest()
                if cmd!="check":
                    import docs24
                    text=docs24.render(db,summary)
                    DOC.write_text(text,encoding="utf8")
                    QA.write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
            print("离线核验通过",summary["slots"],"正式业绩",summary["counts"]["performance"])
            print(DB)
if __name__=="__main__":
    main()
