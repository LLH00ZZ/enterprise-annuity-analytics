"""Pure arithmetic shared by the legacy query entry and the planner."""
from decimal import Decimal as D

RANKS=frozenset(('scale_rank','performance_rank','rank'))
def difference(metric,left,right):
    a,b=D(str(left)),D(str(right))
    return b-a if metric in RANKS else a-b

def operand(metric,row):
    if metric=='share_pct' and row.get('assets_wan') is not None and D(str(row.get('total_wan') or 0))>0:
        return D(str(row['assets_wan']))*100/D(str(row['total_wan']))
    if metric=='assets_yi' and row.get('assets_wan') is not None:
        return D(str(row['assets_wan']))/10000
    return D(str(row[metric]))

def compare(p,rows,title,unit):
    k=p['metric']
    if len(rows)!=2 or p['start']!=p['end'] or len(p['ids'])!=2:return
    a,b=rows
    if [a.get('manager_id'),b.get('manager_id')]!=list(p['ids']):return
    if any(r.get('report_q')!=p['end'] or r.get(k) is None for r in rows):return
    if p['topic']=='performance':
        if any(r.get('return_pct_status')!='VALID' for r in rows):return
        if any(a.get(f)!=b.get(f) for f in ('plan_type','portfolio_type','return_kind','period_start','period_end')):return
    x,y=operand(k,a),operand(k,b)
    v=difference(k,x,y)
    ranked=k in RANKS
    formula=title+('，领先名次 = B 名次 − A 名次' if ranked else '，按提问顺序 A − B')
    if unit=='%':unit='个百分点'
    if p.get('relative'):
        if ranked or y<=0:return
        v=v*100/y
        unit='%'
        formula='(A − B) / B × 100%，以'+b['name']+'为基准'
    words=('领先','落后','并列') if ranked else ('高于','低于','持平')
    direction=words[0 if v>0 else 1 if v<0 else 2]
    value=v.quantize(D('.000001')) if v.as_tuple().exponent < -6 else v
    if ranked:value=value.quantize(D(1))
    if not value and v:value=v
    num=format(abs(value),',f')
    if '.' in num:num=num.rstrip('0').rstrip('.')
    prefix=f"{a['name']}的{title}"
    text=(prefix+direction+b['name']+' '+num+' '+unit if v else a['name']+'与'+b['name']+'的'+title+direction)
    if p.get('relative'):text=f"以{b['name']}为基准，{prefix}相对差为 {value:f}%"
    return dict(metric=k,first=a['name'],second=b['name'],ids=list(p['ids']),report_q=p['end'],
                basis={f:p[f] for f in ('plan','category','kind','period') if f in p},
                unit=unit,value=format(value,'f'),exact=format(v,'f'),direction=direction,formula=formula,
                text=text,missing_reason=None,operands=[str(x),str(y)],records=[a['record_id'],b['record_id']])
