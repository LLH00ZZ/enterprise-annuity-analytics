"""正式库只读查询。金额为十进制字符串，收益率数值的单位为百分数。"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import workspace
from workspace import DBDIR,check,put,QA
from contextlib import closing
from decimal import Decimal as D, ROUND_HALF_UP
import argparse,calendar,json,statistics
import clean as c
import db

def prev(q,steps=1):
    c.quarter_dates(q)
    y,i=divmod(int(q[:4])*4+int(q[-1])-1-steps,4)
    return str(y)+"Q"+str(i+1)

def fmt(v,places=None):
    if v is None:return None
    return str(v if places is None else v.quantize(D(1).scaleb(-places),rounding=ROUND_HALF_UP))

def select(db,sql,args=()):
    return [dict(r) for r in db.execute(sql,args)]

def period(db,q):
    check(db.execute("SELECT 1 FROM quarter WHERE report_q=? AND is_display=1",(q,)).fetchone(),"季度不在展示范围 "+q)

def proof(r):
    if r is None:return None
    return {f:r[f] for f in ('report_id','version','record_id','report_q','path')}

def delta(r,p,f):
    if not p or p.get(f) is None or r.get(f) is None:return dict(delta=None,pct=None,reason="MISSING_PERIOD_OR_VALUE",base=proof(p))
    if f=="operating_assets_yi" and r["asset_basis_id"]!=p["asset_basis_id"]:
        return dict(delta=None,pct=None,reason="ASSET_BASIS_CHANGED",base=proof(p))
    a,b=D(r[f]),D(p[f])
    return dict(delta=fmt(a-b),pct=fmt((a-b)*100/b,4) if b>0 else None,base=proof(p),
                reason=None if b>0 else "NONPOSITIVE_BASE")

def fetch(db,view,where="",args=()):
    return select(db,f"""SELECT x.*,v.version,v.path,t.asset_basis_id,t.method,t.sample_rule_id,t.weight_dates,t.passive_included,t.eligibility_date
     FROM {view} x JOIN batch b ON x.batch_id=b.batch_id
     JOIN report_version v ON b.version_id=v.version_id JOIN basis t ON t.basis_id=x.basis_id {where}""",args)

def overview(db,start="2021Q4",end="2026Q3"):
    period(db,start);period(db,end);check(start<=end,"起止季倒置")
    units={"enterprise_count":"个","employee_wan":"万人","accumulated_yi":"亿元","operating_assets_yi":"亿元"}
    data={r["report_q"]:r for r in fetch(db,"national_snapshot")}
    out=[]
    for (q,) in db.execute("SELECT report_q FROM quarter WHERE report_q BETWEEN ? AND ? ORDER BY report_q",(start,end)):
        r=data.get(q)
        if not r:
            out.append(dict(report_q=q,reason="MISSING_REPORT"));continue
        item={f:r[f] for f in units}
        item.update(report_q=q,source=proof(r),asset_label=r["asset_basis_id"])
        for step,k in [(1,"qoq"),(4,"yoy")]:
            item[k]={f:delta(r,data.get(prev(q,step)),f) for f in units}
        if D(r['employee_wan'] or 0)>0:item["per_employee_wan"]=fmt(D(r["accumulated_yi"])/D(r['employee_wan']),4)
        if D(r["enterprise_count"] or 0)>0:item["staff_per_enterprise"]=fmt(D(r["employee_wan"])*10000/D(r['enterprise_count']),2)
        out.append(item)
    return {"units":units,"items":out}

def subset(ids,pool):
    if ids is None:return list(pool)
    check(bool(ids) and len(ids)==len(set(ids)) and not set(ids)-set(pool),"机构不在名单中或重复")
    return ids

def roster(db,q):
    return dict(db.execute("SELECT manager_id,short_name FROM roster JOIN manager USING(manager_id) WHERE report_q=? ORDER BY manager_id",(q,)))

def scale(db,q,ids=None,sort="assets"):
    period(db,q)
    names=roster(db,q);targets=subset(ids,names)
    allrows={k:{} for k in (q,prev(q),prev(q,4))}
    for r in fetch(db,"manager_scale","WHERE x.report_q IN (?,?,?)",tuple(allrows)):
        allrows[r["report_q"]][r["manager_id"]]=r
    def totals(rows):
        if set(rows)!=set(names) or any(r['assets_wan'] is None for r in rows.values()):return None
        return sum(D(r["assets_wan"]) for r in rows.values())
    def rank(rows,a):
        return 1+sum(D(y["assets_wan"])>a for y in rows.values())
    curr,old=allrows[q],allrows[prev(q)]
    total,t0=totals(curr),totals(old)
    out=[]
    for mid in targets:
        r=curr.get(mid);p=old.get(mid)
        if not r or r['assets_wan'] is None:
            out.append(dict(manager_id=mid,reason="MISSING_VALUE",assets_wan=None,delta_wan=None));continue
        a=D(r["assets_wan"]);n=r["portfolio_count"]
        change=delta(r,p,"assets_wan");dy=delta(r,allrows[prev(q,4)].get(mid),"assets_wan")
        item=dict(manager_id=mid,name=names[mid],assets_wan=str(a),assets_yi=fmt(a/10000),portfolio_count=n,
            previous_wan=p["assets_wan"] if p else None,previous_count=p["portfolio_count"] if p else None,
            delta_wan=change["delta"],delta_yi=fmt(D(change["delta"])/10000) if change["delta"] is not None else None,
            qoq_pct=change["pct"],reason=change["reason"],yoy=dy,source=proof(r),previous_source=proof(p),
            rank=rank(curr,a) if total else None,share_pct=fmt(a*100/total,6) if total else None,
            mean_wan=fmt(a/n,2) if n else None,share_change_pp=None,rank_gain=None)
        if total and t0:
            b=D(p["assets_wan"])
            item.update(share_change_pp=fmt((a/total-b/t0)*100,6),rank_gain=rank(old,b)-rank(curr,a),
                previous_share_pct=fmt(b*100/t0,6),industry_effect_wan=fmt((total-t0)*b/t0,4),
                share_effect_wan=fmt(a-total*b/t0,4))
        out.append(item)
    field={"assets":"assets_wan","change":"delta_wan"}[sort]
    out.sort(key=lambda x:(x[field] is None,-D(x[field] or 0),x['manager_id']))
    cr=fmt(sum(sorted([D(x["assets_wan"]) for x in curr.values()],reverse=True)[:5])*100/total,6) if total and len(curr)>=5 else None
    return dict(report_q=q,previous_q=prev(q),total_wan=fmt(total),cr5_pct=cr,universe=len(names),items=out)

def performance(db,q,plan="SINGLE",category="FI",kind="YTD",ids=None):
    period(db,q)
    check(plan in c.PLANS and category in c.KINDS and kind in ("YTD","ROLL3_CUM"),"计划、组合或收益类型不支持")
    check(kind!="ROLL3_CUM" or q>="2025Q1","本批近三年累计序列始于2025Q1")
    names=roster(db,q);targets=subset(ids,names)
    start,end=c.quarter_dates(q,kind)
    results=fetch(db,"performance","WHERE x.report_q=? AND x.plan_type=? AND x.portfolio_type=? AND x.return_kind=?",(q,plan,category,kind))
    by_id={r['manager_id']:r for r in results}
    excluded={};valid={}
    for m in names:
        r=by_id.get(m)
        if not r:excluded[m]="MISSING_VALUE"
        elif r["return_pct_status"]!="VALID":excluded[m]=r["return_pct_status"]
        elif (r["period_start"],r["period_end"])!=(start,end) or not r["basis_id"]:excluded[m]="UNKNOWN_BASIS"
        else:valid[m]=r
    bases={v['basis_id'] for v in valid.values()}
    check(len(bases)<=1,"比较组存在多种样本或加权规则")
    items=[]
    for m in targets:
        r=by_id.get(m)
        item=dict(manager_id=m,name=names[m],excluded=excluded.get(m),source=proof(r),rank=None,return_pct=None)
        if r:
            item.update({f:r[f] for f in ("sample_count","sample_assets_wan","sample_count_status","sample_assets_wan_status","method","sample_rule_id","basis_id","weight_dates")})
        if m in valid:
            value=D(r['return_pct'])
            peers=[D(x['return_pct']) for j,x in valid.items() if j!=m]
            item.update(return_pct=str(value),rank=1+sum(v>value for v in peers) if peers else None,
                peer_median_pct=fmt(statistics.median(peers)) if peers else None,
                vs_median_pp=fmt(value-statistics.median(peers)) if peers else None)
        items.append(item)
    if ids is None:items.sort(key=lambda x:(x["rank"] or 999,x["manager_id"]))
    diff=None;why=None
    if len(targets)==2:
        if all(m in valid for m in targets):diff=fmt(c.compare(*(valid[m] for m in targets)))
        else:why={m:excluded[m] for m in targets if m in excluded}
    return dict(report_q=q,period_start=start,period_end=end,plan=plan,category=category,kind=kind,unit="%",
        valid_count=len(valid),expected_count=len(names),excluded=excluded,items=items,
        comparison=targets if len(targets)==2 else None,difference_pp=diff,unavailable=why)

def trace(db,rid,field):
    return select(db,"SELECT * FROM field_trace WHERE record_id=? AND field_name=? AND status='ACTIVE'",(rid,field))

def cli():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("topic",choices=("overview","scale","performance","trace"))
    p.add_argument("--start",default="2021Q4");p.add_argument("--end",default="2026Q3")
    p.add_argument("--quarter",default="2026Q3")
    p.add_argument("--ids",nargs="+");p.add_argument("--sort",choices=("assets","change"),default="assets")
    p.add_argument("--plan",choices=c.PLANS,default="SINGLE")
    p.add_argument("--category",choices=c.KINDS,default="FI")
    p.add_argument("--kind",choices=("YTD","ROLL3_CUM"),default="YTD")
    p.add_argument("--record",type=int);p.add_argument("--field",default="return_pct")
    args=p.parse_args()
    import db as storage
    with closing(storage.connect(storage.DB,True)) as db:
        if args.topic=="overview":res=overview(db,args.start,args.end)
        elif args.topic=="scale":res=scale(db,args.quarter,args.ids,args.sort)
        elif args.topic=="performance":res=performance(db,args.quarter,args.plan,args.category,args.kind,args.ids)
        else:
            if not args.record:p.error("trace 需要 --record")
            res=trace(db,args.record,args.field)
        print(json.dumps(res,ensure_ascii=False,indent=2))

if __name__=="__main__":cli()
