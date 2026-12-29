"""2.4 仅处理已定位的原格。解析失败和未知口径不自动放行。"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import workspace
import calendar
import re
import unicodedata
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import NamedTuple

from schema24 import FIELDS, SIGNED, BAD, OK, PLANS, KINDS

RULE_VERSION = "2.4.1"

def norm(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC",s)).replace("−","-")

def quarter_dates(q,kind="POINT"):
    if not re.fullmatch(r"[0-9]{4}Q[1-4]",q):
        raise ValueError("报告季度格式错误")
    y,m=int(q[:4]),int(q[-1])*3
    end=date(y,m,calendar.monthrange(y,m)[1])
    starts={"POINT":end,"YTD":date(y,1,1),"QTR":date(y,m-2,1),
            "ROLL3_CUM":date(y-3+(m==12),m%12+1,1)}
    starts["ROLL3_AVG"]=starts["ROLL3_CUM"]
    return starts[kind].isoformat(),end.isoformat()

def classify(q,header):
    """返回时间类型。是否具备可比性另核 basis。"""
    quarter_dates(q)
    s=norm(header)
    matches=set()
    if "近三年累计收益率" in s: matches.add("ROLL3_CUM")
    if "近三年年平均收益率" in s: matches.add("ROLL3_AVG")
    if "当年加权平均收益率" in s or "本年以来加权平均收益率" in s: matches.add("YTD")
    for word,n in [("上半年",2),("前三季度",3)]:
        if word+"加权平均收益率" in s:
            matches.add("YTD" if int(q[-1])==n else "UNKNOWN_BASIS")
    if "本季度加权平均收益率" in s: matches.add("YTD" if q[-1]=="1" else "QTR")
    return matches.pop() if len(matches)==1 else "UNKNOWN_BASIS"

def category(plan,portfolio):
    def code(raw,names):
        possible=[k for k,v in names.items() if norm(raw) in (v,v+"组合" if names is KINDS else v)]
        if len(possible)!=1: raise ValueError("计划或组合类型待核")
        return possible[0]
    return code(plan,PLANS),code(portfolio,KINDS)

def resolve_manager(db,q,raw):
    rows=db.execute("""SELECT a.manager_id FROM manager_alias a JOIN roster r USING(manager_id)
        WHERE alias_key=? AND ? BETWEEN valid_from AND valid_to AND report_q=?""",(norm(raw),q,q)).fetchall()
    if len(rows)!=1: raise ValueError("名称缺失或别名冲突")
    return rows[0][0]

class Value(NamedTuple):
    coefficient: int | None
    decimals: int | None
    status: str
    reason: str | None

    @property
    def number(self):
        return None if self.coefficient is None else Decimal(self.coefficient).scaleb(-self.decimals)

def missing(status,reason=None):
    return Value(None,None,status,reason or status)

def clean(field,raw,unit,sample=None,*,source="",verified_blank=False):
    """仅接收一个单元格的原文。sample 为已解析的样本数 Value。"""
    _,want,_=FIELDS[field]
    if not isinstance(raw,str) or not isinstance(unit,str):
        return missing("PARSE_FAILED","EXPECTED_TEXT")
    s=unicodedata.normalize("NFKC",raw).strip().replace("−","-")
    if source=="N-2021Q4":
        s=s.strip("·").strip()
    if source=="M03-2025Q4" and verified_blank and not s:
        return missing("NOT_DISCLOSED","EMPTY_ORIGINAL_CELL")
    u=norm(unit).removeprefix("(").removesuffix(")")
    if not s: return missing("BLANK")
    if re.fullmatch(r"[-—–―]+",s): return missing("DASH")
    if s in ("未披露","不适用","无样本"):
        return missing({"未披露":"NOT_DISCLOSED","不适用":"NOT_APPLICABLE","无样本":"NO_SAMPLE"}[s])
    if re.search(r"[0-9]\s+[0-9]",s): return missing("PARSE_FAILED","SPLIT_DIGITS")
    s=norm(s)
    if s.endswith("%") and want=="%": s=s[:-1]
    powers={"元":0,"万元":4,"亿元":8}
    if want==u: shift=0
    elif want in powers and u in powers: shift=powers[u]-powers[want]
    elif (want,u)==("万人","人"): shift=-4
    else: return missing("CONFLICT","UNIT")
    if not re.fullmatch(r"[+-]?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?",s):
        return missing("PARSE_FAILED","NUMBER")
    n=Decimal(s.replace(",",""))
    if n<0 and field not in SIGNED: return missing("CONFLICT","NEGATIVE")
    if want=="个" and n!=n.to_integral_value(): return missing("CONFLICT","FRACTION_COUNT")
    if u=="人" and n!=n.to_integral_value(): return missing("CONFLICT","FRACTION_PEOPLE")
    places=0 if want=="个" else max(0,-n.as_tuple().exponent-shift)
    if places>12 or n.adjusted()+shift+places>18: return missing("PARSE_FAILED","PRECISION")
    coef=int(n.scaleb(shift+places))
    if abs(coef)>2**63-1: return missing("PARSE_FAILED","OVERFLOW")
    if field=="return_pct" and sample is not None:
        if sample.status!="VALID": return missing("UNKNOWN_BASIS","SAMPLE_UNKNOWN")
        if sample.number==0:
            return missing("NO_SAMPLE" if n==0 else "CONFLICT","ZERO_SAMPLE")
    return Value(coef,places,"VALID",None)

def reconcile(parts,total,counts=False):
    """明细求和与表列合计，所有输入为同单位 Decimal。"""
    if not parts or any(not isinstance(x,Decimal) or not x.is_finite() for x in [*parts,total]):
        raise ValueError("缺项或非 Decimal 输入")
    delta=sum(parts)-total
    cap=Decimal(0) if counts else sum(Decimal(1).scaleb(x.as_tuple().exponent) for x in [*parts,total])/2
    return ("PASS" if delta==0 else "ROUNDING_CANDIDATE" if abs(delta)<=cap else "CONFLICT",delta,cap)

def compare(a,b):
    """输入为已发布视图行，值为百分点原数。"""
    for k in ("period_start","period_end","return_kind","plan_type","portfolio_type","basis_id"):
        if not a[k] or a[k]!=b[k]: raise ValueError("不可比 "+k)
    for k in ("method","sample_rule_id","weight_dates","passive_included","eligibility_date"):
        if k in a.keys() or k in b.keys():
            if k not in a.keys() or k not in b.keys() or a[k]!=b[k]: raise ValueError("不可比 "+k)
    if any(x["return_pct_status"]!="VALID" for x in (a,b)): raise ValueError("无有效收益")
    return Decimal(a["return_pct"])-Decimal(b["return_pct"])

LABELS={
 "enterprise_count":("建立企业",),"employee_wan":("参加职工",),"accumulated_yi":("积累基金",),
 "portfolio_count":("组合数",),"total_count":("组合数",),
 "assets_wan":("组合资产金额",),"total_assets_wan":("组合资产金额",),
 "all_count":("期末组合数",),"all_nav_wan":("期末组合资产净值","期末组合资产金额"),
 "income_q_wan":("本期投资收益","本季度投资收益"),"income_ytd_wan":("本年累计投资收益","本年以来累计收益"),
 "sample_count":("样本组合数",),"sample_assets_wan":("样本组合期末资产净值","样本组合期末资产金额"),
 "plan_count":("建立计划数",),"national_portfolio_count":("建立组合数",),
 "income_yi":("本季度投资收益","本年以来累计收益","当年投资收益")}

def save_value(db,record_id,field,evidence_id):
    """从同批证据取数，不接受调用方传入标准值。异常保留在暂存层。"""
    row=db.execute("""SELECT r.batch_id,r.topic,s.report_q,s.return_kind,e.raw_text,e.unit_raw,
        e.header_path,s.report_id FROM stage_record r JOIN expected_slot s USING(slot_id)
        JOIN evidence e USING(batch_id) WHERE r.record_id=? AND e.evidence_id=?""",(record_id,evidence_id)).fetchone()
    if row is None: raise ValueError("证据与批次不匹配")
    batch,topic,q,kind,raw,unit,header,report=row
    sample=None
    if field=="return_pct":
        prev=db.execute("""SELECT coefficient,decimals,value_status,reason_code FROM evidence_link
               WHERE record_id=? AND field_name='sample_count'""",(record_id,)).fetchone()
        if prev: sample=Value(*prev)
        elif not report.startswith("N-"): raise ValueError("请先写入样本数")
    blank=db.execute("SELECT checked FROM evidence WHERE evidence_id=?",(evidence_id,)).fetchone()[0] if not raw.strip() else False
    value=clean(field,raw,unit,sample,source=report,verified_blank=blank)
    key=norm(header)
    if field in LABELS and (not any(w in key for w in LABELS[field]) or
            ("样本" in key and not field.startswith("sample_")) or
            ("收益率" in key and field.startswith("income_"))):
        value=missing("CONFLICT","WRONG_HEADER")
    if field.endswith("_pct") and classify(q,header)!=kind:
        value=missing("UNKNOWN_BASIS","PERIOD_HEADER")
    if field=="operating_assets_yi":
        label="实际运作资产金额" if q<"2022Q4" else "投资资产净值"
        if label not in norm(header): value=missing("UNKNOWN_BASIS","ASSET_HEADER")
    db.execute("INSERT INTO evidence_link VALUES (?,?,?,?,?,?,?,?,?)",
               (batch,record_id,topic,field,evidence_id,*value))
    if value.status in BAD:
        db.execute("""INSERT INTO issue(batch_id,slot_id,code,detail,owner)
            SELECT batch_id,slot_id,?,?,? FROM stage_record WHERE record_id=?""",
            (value.status,field+" "+value.reason,"待复核",record_id))
    return value

def scale_results(db,batch_id):
    """对暂存的全国表 4 做总量核对，任何缺行或缺值都不能按零汇总。"""
    rows=db.execute("""SELECT l.field_name,l.coefficient,l.decimals FROM evidence_link l
      JOIN stage_record r ON l.record_id=r.record_id
      WHERE r.batch_id=? AND r.topic IN ('manager_scale','scale_total') AND l.value_status='VALID'""",
      (batch_id,)).fetchall()
    n=db.execute("""SELECT count(*) FROM expected_slot s JOIN batch b ON s.report_id=b.report_id
       WHERE b.batch_id=? AND s.topic='manager_scale'""",(batch_id,)).fetchone()[0]
    data={}
    for field,coef,places in rows:
        data.setdefault(field,[]).append(Decimal(coef).scaleb(-places))
    checks=[]
    for field,field_total in (("portfolio_count","total_count"),("assets_wan","total_assets_wan")):
        parts=data.get(field,[])
        totals=data.get(field_total,[])
        if not n or len(parts)!=n or len(totals)!=1: raise ValueError("表4缺失 "+field)
        result,_,cap=reconcile(parts,totals[0],field=="portfolio_count")
        checks.append((batch_id,field,str(sum(parts)),str(totals[0]),str(cap),result))
    return checks

def scale_checks(db,batch_id):
    if db.execute("SELECT 1 FROM reconciliation WHERE batch_id=? AND rule_id IN ('portfolio_count','assets_wan')",
                  (batch_id,)).fetchone(): raise ValueError("已有对账结果，请用新批次重核")
    checks=scale_results(db,batch_id)
    db.executemany("""INSERT INTO reconciliation(batch_id,rule_id,actual,expected,tolerance,result)
                     VALUES(?,?,?,?,?,?)""",checks)
    return checks

def revision_diff(db,batch_id):
    """新旧版按同一位置、字段比对，新增与撤回均显示，缺失符号也参与比对。"""
    def snapshot(bid):
        return {(r[0],r[1]):tuple(r[2:]) for r in db.execute("""
          SELECT slot_id,field_name,basis_id,coefficient,decimals,value_status,raw_text,unit_raw,header_path,
                 note_raw,reason_code FROM field_trace WHERE batch_id=?""",(bid,))}
    previous=db.execute("""SELECT old.batch_id FROM batch old JOIN batch new USING(report_id)
           WHERE old.status='ACTIVE' AND new.batch_id=? AND new.status='STAGED'""",(batch_id,)).fetchone()
    if previous is None: return []
    old,new=snapshot(previous[0]),snapshot(batch_id)
    return [dict(slot_id=key[0],field_name=key[1],old=old.get(key),new=new.get(key))
            for key in sorted(old.keys()|new.keys()) if old.get(key)!=new.get(key)]

def cross_check(db,batch_id):
    """比较当前暂存报告与已生效对手方。先入库的一侧返回 WAIT，不阻断独立提取。"""
    pair={"portfolio_count":"all_count","assets_wan":"all_nav_wan"}
    pair.update({v:k for k,v in pair.items()})
    result=[]
    for row in db.execute("""SELECT s.slot_id,s.report_q,s.manager_id,l.field_name,l.coefficient,l.decimals
        FROM stage_record r JOIN expected_slot s USING(slot_id) JOIN evidence_link l USING(record_id)
        WHERE r.batch_id=? AND s.topic IN ('manager_scale','manager_check')
        AND l.field_name IN ('portfolio_count','assets_wan','all_count','all_nav_wan')
        AND s.report_q>='2025Q1'""",(batch_id,)):
        slot,q,manager,field,coef,places=row
        other=db.execute("""SELECT decimal_text,batch_id FROM published_value
          WHERE report_q=? AND manager_id=? AND field_name=?""",(q,manager,pair[field])).fetchone()
        state="WAIT"
        if other and other[0] is not None and coef is not None:
            value=Decimal(coef).scaleb(-places)
            state="PASS" if value==Decimal(other[0]) else "CONFLICT"
            if state=="CONFLICT":
                detail=f"{field}={value}, {other[1]} {pair[field]}={other[0]}"
                if not db.execute("""SELECT 1 FROM issue WHERE batch_id=? AND slot_id=? AND detail=?""",
                                  (batch_id,slot,detail)).fetchone():
                    db.execute("""INSERT INTO issue(batch_id,slot_id,code,detail,owner)
                        VALUES(?,?,'CONFLICT',?,'跨来源复核')""",(batch_id,slot,detail))
        result.append((slot,field,state))
    return result

def publish(db,batch_id,reviewer,reason):
    """调用前提交暂存事务。任何失败都要恢复原生效批次。"""
    if db.in_transaction: raise ValueError("先提交暂存事务")
    with db:
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT report_id,status FROM batch WHERE batch_id=?",(batch_id,)).fetchone()
        if not row or row[1]!="STAGED": raise ValueError("批次不存在或已处理")
        report=row[0]
        cross_check(db,batch_id)
        if report.startswith("N-"):
            if db.execute("""SELECT count(*) FROM roster WHERE report_q=? AND verified=0""",(report[2:],)).fetchone()[0]:
                raise ValueError("当季名册未核")
            recorded=list(map(tuple,db.execute("""SELECT batch_id,rule_id,actual,expected,tolerance,result
                 FROM reconciliation WHERE batch_id=? AND rule_id IN ('portfolio_count','assets_wan')
                 ORDER BY rule_id""",(batch_id,))))
            if recorded!=sorted(scale_results(db,batch_id)):
                raise ValueError("缺少对账或对账结果已变化")
        db.execute("UPDATE batch SET status='RETIRED' WHERE status='ACTIVE' AND report_id=?",(report,))
        db.execute("""UPDATE batch SET status='ACTIVE',reviewer=?,reason=?,published_at=?
                   WHERE batch_id=?""",(reviewer,reason,datetime.now(timezone.utc).isoformat(),batch_id))
