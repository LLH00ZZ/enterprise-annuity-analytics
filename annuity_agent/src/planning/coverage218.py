"""Reuse complete raw scale observations. Missing rectangles go through the same executor."""
import copy
from .contracts import require
FIELDS={'assets_yi','assets_wan','share_pct','portfolio_count'}
def supplement(tasks,snap,service,budget,version,tr):
    from .executor import run_batch,group
    if not snap or not tasks or any(t['depends_on'] for t in tasks):return
    plans=[t['plan'] for t in tasks]
    p=plans[0]
    if not p['ids'] or any(f['metric'] not in FIELDS or f.get('limit') or f.get('combined') or
        any(p[k]!=f[k] for k in ('ids','start','end','topic')) for f in plans):return
    quarters=[q for q in service.meta['quarters'] if p['start']<=q<=p['end']]
    keys=[(q,m) for q in quarters for m in p['ids']]
    raw={}
    for g in snap:
        f=g['filters']
        if f['topic']!='scale' or f['metric'] not in FIELDS or g['status']!='ok':continue
        for r in g['rows']:
            if not all(field in r for field in FIELDS):continue
            if not any(x['record_id']==r['record_id'] for x in g['sources']):continue
            raw[r['report_q'],r['manager_id']]=r
    hit=[k for k in keys if k in raw]
    if not hit:return
    gaps=[]
    for q in quarters:
        missing=[m for m in p['ids'] if (q,m) not in raw]
        if not missing:continue
        if gaps and gaps[-1]['ids']==missing and quarters.index(q)==quarters.index(gaps[-1]['end'])+1:gaps[-1]['end']=q
        else:gaps.append(dict(p,ids=missing,start=q,end=q))
    if len(gaps)>budget.cfg['batch_limit']:return
    for gap in gaps:
        result,log=run_batch([dict(tasks[0],plan=gap)],service,budget,version)
        log['gap']={k:gap[k] for k in ('start','end','ids')};tr['batches'].append(log)
        require(result[0]['status']=='ok','gap_unavailable')
        for r in result[0]['rows']:raw[r['report_q'],r['manager_id']]=r
    require(set(keys)<=raw.keys(),'partial_snapshot')
    tr.update(reused=[t['id'] for t in tasks],main_queries=sum(b['main'] for b in tr['batches']),
              overlap=False,cache_coverage=dict(hit=len(hit),expected=len(keys)))
    return [group(t,copy.deepcopy([raw[k] for k in keys]),{}) for t in tasks]
