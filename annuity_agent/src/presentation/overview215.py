"""Page a return overview by observed business scope, not by individual query task."""
from collections import defaultdict
from decimal import Decimal
from planning import adapter as ad
from planning.contracts import require
from charts.binding import MISSING

DIM=ad.cat.DIM

def checked(groups,overview,charts):
    """Only an explicitly complete receipt can admit legitimate missing return records."""
    rows={}
    ids=set()
    for g in groups:
        p=g['filters']
        require(g['sources'] and g['status'] in ('ok','no_data'),'incomplete')
        if p['metric']!='return_pct':
            require(g['status']=='ok','incomplete')
            continue
        require(p['topic']=='performance' and g['rows'] and g['id'] not in ids,'overview_group')
        ids.add(g['id'])
        sources={s['record_id']:s for s in g['sources'] if s['field_name']=='return_pct'}
        valid=0
        for r in g['rows']:
            rid=r['record_id']
            key=g['id'],rid
            status=r['return_pct_status']
            require(key not in rows and rid in sources and status==sources[rid]['value_status'],'overview_proof')
            require((r['plan_type'],r['portfolio_type'],r['return_kind'])==(p['plan'],p['category'],p['kind']),'overview_basis')
            if status=='VALID':
                require(r['return_pct'] is not None and Decimal(r['return_pct']).is_finite(),'overview_value')
                valid+=1
            else:
                require(status in MISSING and status not in ('MISSING','NO_BASE') and r['return_pct'] is None,'overview_missing')
            rows[key]=dict(group=g['id'],record_id=rid,manager_id=r['manager_id'],name=r['name'],report_q=r['report_q'],
                           plan=p['plan'],category=p['category'],kind=p['kind'],value=r['return_pct'],status=status,
                           rank=r['rank'],valid_count=r['valid_count'],sample_count=r.get('sample_count'),
                           period_start=r['period_start'],period_end=r['period_end'])
        require(g['valid']==valid and g['status']==('ok' if valid else 'no_data'),'overview_count')
    require(rows and any(g['valid'] for g in groups),'overview_empty')
    items=overview['items'];seen=set()
    for item in items:
        key=item['group'],item['record_id']
        require(key not in seen and key in rows,'overview_identity')
        seen.add(key)
        require(all(item.get(k)==v for k,v in rows[key].items() if k not in ('period_start','period_end')),'overview_mismatch')
    require(seen==rows.keys(),'overview_coverage')
    plotted=set()
    for c in charts:
        if c['group'] not in ids or c['kind']=='scatter':continue
        require(c['field']=='return_pct' and c['unit']=='%','overview_chart')
        for pt in c['points']:
            key=c['group'],pt['record']
            require(key in rows and key not in plotted,'overview_point')
            row=rows[key]
            require((pt['q'],pt['actor'],pt['value'])==(row['report_q'],row['manager_id'],row['value']),'overview_point')
            plotted.add(key)
    require(plotted==seen,'overview_points')
    return list(rows.values())

def _value(item):
    if item is None:return '未查询'
    if item['status']!='VALID':return MISSING[item['status']]
    v=Decimal(item['value'])
    return format(v,'.2f' if v==v.quantize(Decimal('.01')) else 'f')+'%'

def _rank(item):
    if not item or item['status']!='VALID' or item['rank'] is None:return '—'
    return f"{item['rank']} / {item['valid_count']}"

def _brief(records):
    valid=[r for r in records if r['status']=='VALID']
    if not valid:return '本页各项均无可用收益数值，缺失原因见表。'
    who={(r['manager_id'],r['report_q']) for r in records}
    if len(who)>1:
        names={r['name'] for r in records}
        dates={r['report_q'] for r in records}
        scope=next(iter(names)) if len(names)==1 else f'{len(names)} 家投管人'
        return f"{scope}在 {len(dates)} 个报告季有 {len(valid)} 项有效收益率。只在同一计划、组合类别和报告期内比较。"
    first=valid[0]
    return (f"{first['report_q']} {first['name']}有 {len(valid)} 项有效收益率。"
            f"{DIM['plan'][first['plan']]}{DIM['category'][first['category']]}{DIM['kind'][first['kind']]}为 {_value(first)}。")

def _time(items):
    return '    '.join(f"{DIM['kind'][k]}  {a} 至 {b}" for k,a,b in
                       dict.fromkeys((r['kind'],r['period_start'],r['period_end']) for r in items))

def _pages(records):
    scope=defaultdict(dict)
    combos=[(p,c) for p in DIM['plan'] for c in DIM['category']]
    for r in records:
        row=scope[(r['name'],r['report_q'])]
        key=(r['kind'],r['plan'],r['category'])
        require(key not in row,'overview_duplicate')
        row[key]=r
    # In a single report, place horizons in separate, labelled columns beside their own rank.
    if len(scope)<=2:
        for (name,q),row in scope.items():
            names=list(row.values())
            kinds=[k for k in DIM['kind'] if any(r['kind']==k for r in names)]
            headings=['计划','组合类别']
            for k in kinds:headings.extend((DIM['kind'][k]+'收益率','同类名次'))
            body=[]
            for p,c in combos:
                rr=[row.get((k,p,c)) for k in kinds]
                if not any(rr):continue
                body.append([DIM['plan'][p],DIM['category'][c]]+[val for t in rr for val in (_value(t),_rank(t))])
            yield dict(label=name+'  '+q+'  收益率明细',header=headings,body=body,detail=True,
                       legend=_time(names),description='名次分母为该季同一口径下有有效收益率的投管人数。缺失值不参与排名。'),names
        return
    for kind in DIM['kind']:
        pairs=[(p,c) for p,c in combos if any((kind,p,c) in s for s in scope.values())]
        if not pairs:continue
        labels=[DIM['plan'][p][:2]+' · '+('固收' if c=='FI' else '含权') for p,c in pairs]
        selected=[(k,v) for k,v in scope.items() if any((kind,p,c) in v for p,c in pairs)]
        for start in range(0,len(selected),12):
            body=[];items=[]
            for (name,q),row in selected[start:start+12]:
                rr=[row.get((kind,p,c)) for p,c in pairs]
                items.extend(t for t in rr if t is not None)
                body.append([name,q]+[_value(t) for t in rr])
            periods=sorted({t['report_q'] for t in items})
            suffix=' 至 '.join(dict.fromkeys((periods[0],periods[-1])))
            legend='每个报告季从当年 1 月起算。' if kind=='YTD' else '各报告季分别回看三年，累计期间有重叠。'
            yield dict(label=suffix+'  '+DIM['kind'][kind]+'收益率',header=['投管人','报告季']+labels,body=body,detail=False,
                       legend=legend+'完整起止日及原表位置见备注。',description='固收为固定收益类，含权为含权益类。原表横线、未披露及无样本均不计为零。'),items

def add(topics,entry,groups,book,records,loc):
    """Reference original values and peer records for the exact scopes on each page."""
    label=entry['turn']+'_overview'
    pages=[]
    for idx,(table,items) in enumerate(_pages(records),1):
        require(items,'overview_empty')
        origins={t['group'] for t in items}
        visible={(t['group'],t['record_id']) for t in items}
        refs=set();primary=set();periods={r['report_q'] for r in items}
        for key in origins:
            for source in groups[key]['sources']:
                if source['field_name']!='return_pct':continue
                if (key,source['record_id']) in visible:
                    primary.add(source['report_id'])
                    refs.add(loc(source))
                elif table['detail'] and source['report_id'].rsplit('-',1)[-1] in periods:
                    refs.add(loc(source))
        prefix='/'.join((book['journal'],book['data_version'],entry['turn'],'returns',str(idx)))
        method='按计划、组合类别及收益期间分别读取披露值，不对不同口径求平均。'
        ref=dict(ref=prefix,method=method,turns=entry['turns'],sources=sorted(refs),primary=sorted(primary),limits=entry['facts'].get('limitations',[]))
        pages.append(dict(label=table['label'],table=table,claim=_brief(items),ref=ref,turn=entry['turn'],records=items))
    require(pages,'overview_empty')
    topics[label]=dict(label='收益率口径对照',pages=pages)
