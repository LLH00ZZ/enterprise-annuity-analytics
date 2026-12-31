"""Expand a verified return request along missing dimensions, with provenance for every cell."""
from collections import defaultdict
from itertools import product
from decimal import Decimal
from . import adapter as ad
from .contracts import require
from .schema213 import BASIS
from intent import absent,hit,ask

AXES=('plan','category','kind')
EMPTY={'NO_SAMPLE':'无样本','DASH':'原表为横线','NOT_DISCLOSED':'未披露'}
DIM=ad.cat.DIM

def inheritance(plans,index,stored):
    if index:
        return [plans[index-1].get(k,'') for k in AXES]
    if stored is not None:return list(stored)
    perf=[p for p in plans if p.get('topic')=='performance']
    return [next(iter(v)) if len(v)==1 else '' for v in ({p.get(k,'') for p in perf} for k in AXES)]

def resolve_scope(s,base,explicit,full):
    """Explicit changes override only the respective axes. The first result is never a default."""
    out=list(base)
    if full or hit(s,'全部口径|所有口径|不限口径|重看全部|恢复全部|全部收益率|所有收益率|所有类型|所有类别都|完整总览|全部都看|都展开'):
        out=['','','']
    for i,label in enumerate(('计划','组合','收益期间|期间')):
        if hit(s,'(?:所有|全部|不限|不分|各类|各种|各个|各)(?:的)?(?:'+label+')|(?:'+label+')(?:全部|不限|都看|不限制|都要)'):
            out[i]=''
    return [x or out[i] for i,x in enumerate(explicit)]

def expand(plans,origins,dims,meta,tr):
    """Only materialize published periods. Omit unsupported dates with a visible note."""
    keys=[p for p in plans if p['metric']=='return_pct']
    if not keys or all(dims):return plans,origins
    if len(keys)>1 or tr.get('different_periods'):
        ask('两家报告期不同，请先选同一报告季，或补充同一计划、组合和收益期间。',[],{'blocked':['basis']})
    master=keys[0]
    periods=[q for q in meta['quarters'] if master['start']<=q<=master['end']]
    variants=[];notes=[]
    for kind in ([dims[2]] if dims[2] else BASIS[2]):
        valid=[q for q in periods if q in meta['kinds'][kind]]
        if not valid:
            if dims[2]:absent(f"所选报告季未披露{DIM['kind'][kind]}收益率。")
            notes.append(DIM['kind'][kind]+'收益率在所选季度未披露。')
            continue
        if valid!=periods:
            notes.append(f"{DIM['kind'][kind]}收益率仅覆盖 {valid[0]} 至 {valid[-1]}。")
        require(valid==[q for q in periods if valid[0]<=q<=valid[-1]],'discontinuous_basis')
        for plan,category in product(*([v] if v else a for v,a in zip(dims[:2],BASIS[:2]))):
            variants.append(dict(master,plan=plan,category=category,kind=kind,start=valid[0],end=valid[-1]))
    if not variants:absent('所选期间没有适用的收益率记录。')
    result=[];provenance=[]
    for p,o in zip(plans,origins):
        for target in (variants if p is master else [p]):
            fields=o.copy()
            if p is master:
                for axis,value in zip(AXES,dims):
                    if not value:fields[axis]='catalog'
                if target['start']!=master['start']:fields['start']='catalog'
                if target['end']!=master['end']:fields['end']='catalog'
            result.append(target);provenance.append(fields)
    tr['overview_spec']=dict(scope=dims,start=master['start'],end=master['end'],notes=notes,groups=len(variants))
    return result,provenance

def limit(plans):
    """Keep the ordinary limit at 8. One return grid adds up to 11 projected cells."""
    groups=[p for p in plans if p.get('metric')=='return_pct']
    if len(groups)<2 or len(groups)>12:return 8
    varying={tuple(g.get(k) for k in AXES) for g in groups}
    if len(varying)!=len(groups) or any(g.get('ids')!=groups[0].get('ids') for g in groups):return 8
    return 7+len(groups)

def describe(g):
    p=g['filters']
    return ' · '.join(DIM[k][p[k]] for k in AXES)

def attach(r,groups,tr):
    spec=tr['overview_spec']
    perf=[g for g in groups if g['filters']['metric']=='return_pct']
    if (not perf or len(perf)!=spec['groups'] or any(g['status'] not in ('ok','no_data') or not g['rows'] for g in groups)
            or any(g['status']!='ok' or g['valid']!=len(g['rows']) for g in groups if g['filters']['metric']!='return_pct')):
        return
    items=[];seen=set();bykind=defaultdict(list)
    for g in perf:
        p=g['filters']
        g['title']=describe(g)+'收益率'
        for row in g['rows']:
            status=row['return_pct_status']
            require(status in EMPTY or status=='VALID','return_state')
            key=tuple(row[k] for k in ('manager_id','report_q','plan_type','portfolio_type','return_kind'))
            require(key not in seen,'duplicate_return')
            seen.add(key)
            x=dict(group=g['id'],record_id=row['record_id'],manager_id=row['manager_id'],name=row['name'],
                   report_q=row['report_q'],plan=p['plan'],category=p['category'],kind=p['kind'],
                   value=row['return_pct'],status=status,missing=EMPTY.get(status,''),rank=row.get('rank'),
                   valid_count=row.get('valid_count'),sample_count=row.get('sample_count'),
                   start=row.get('period_start'),end=row.get('period_end'),peer=row.get('peer_median_pct'))
            items.append(x)
            bykind[x['kind']].append(x)
    good=sum(x['status']=='VALID' for x in items)
    # Explicit empty cells are published evidence, not a failure of a subquery.
    # A completely empty response remains uncommitted.
    r['partial']=False
    r['warnings']=[w for w in r['warnings'] if not w.startswith('部分任务缺失或未完成')]
    r['warnings'].extend(spec['notes'])
    r['return_overview']=dict(**spec,items=items,valid=good,missing=len(items)-good)
    other=[g for g in groups if g['filters']['metric']!='return_pct']
    if not good and not other:r['status']='no_data'
    first=perf[0]['filters']
    actors=first['ids']
    period=' 至 '.join(dict.fromkeys((spec['start'],spec['end'])))
    names='、'.join(dict.fromkeys(x['name'] for x in items)) if 0<len(actors)<=3 else ''
    lines=[g['answer'] for g in other]
    if names and len(actors)==1 and spec['start']==spec['end']:
        for kind,rows in bykind.items():
            valid=[x for x in rows if x['status']=='VALID']
            values='，'.join(DIM['plan'][x['plan']]+DIM['category'][x['category']]+' '+format(Decimal(x['value']),'.2f')+'%' for x in valid)
            lines.append(DIM['kind'][kind]+'收益率'+('　'+values+'。' if values else '暂无有效值。'))
        lines[0]=period+' '+names+'　'+lines[0] if not other else lines[0]
    else:
        lines.append(f"{period} {names or '各投管人'}共 {len(items)} 条收益率记录，其中 {good} 条有有效值。")
        for g in perf:
            d=g.get('delta')
            if d:
                lines.append(f"{describe(g)}，{d['first']}减{d['second']}为 {Decimal(d['value']):+.2f} 个百分点。")
    if good<len(items):
        missing='、'.join(label for code,label in EMPTY.items() if any(x['status']==code for x in items))
        lines.append(f"有 {len(items)-good} 条标为{missing}，不计为零。")
    r['answer']='\n'.join(lines)
    r['coverage']['reported_missing']=len(items)-good
    r['method']='按计划、组合及收益期间分别列示原报告收益率，同类排名仅计有效样本。'
    r['scope']='报告季和收益期间分别展示，各口径独立计算。'
