"""Two-phase business validation. Operate only on the local plan and published values."""
from .contracts214 import open_seal,seal
from .contracts import require,pack
from .schema213 import NAT
from metrics.catalog import CATALOG as MATRIX,EXTRA
from .memory import digest
from .executor import signature,E
from .evidence214 import hit
from . import adapter as ad
from decimal import Decimal as D
import copy
from intent import ask

def validate_request(s,verified,tr,meta,catalog=MATRIX):
    plans=verified['targets']
    from .overview215 import limit
    require(len(plans)==len(verified['origins']) and 0<len(plans)<=limit(plans),'task_limit')
    identities=set()
    for p in plans:
        k=p['metric'];spec=catalog[k]
        require(spec['topic']==p['topic'],'topic')
        require(not p['ids'] or spec['grain']=='manager','national_scope')
        require(p['start']<=p['end'] and p['start'] in meta['quarters'] and p['end'] in meta['quarters'],'period')
        require(len(p['ids'])==len(set(p['ids'])),'duplicate_actor')
        if spec['basis']:
            for key in ('plan','category','kind'):require(p.get(key) in ad.cat.DIM[key],'basis')
        if p.get('relative'):require(len(p['ids'])==2 and k in ('assets_wan','assets_yi'),'denominator')
        if p.get('limit'):require(not p['ids'] and spec['grain']=='manager' and 1<=p['limit']<=22,'rank_scope')
        key=pack(p)
        require(key not in identities,'duplicate_task');identities.add(key)
    if tr.get('reference'):return
    required_time=tr.get('scope_hints',{}).get('日期边界')
    if required_time and not tr.get('different_periods'):
        for p in plans:
            times=list(required_time)
            if tr.get('overview_spec') and p['metric']=='return_pct':
                available=[q for q in meta['quarters'] if times[0]<=q<=times[1] and q in meta['kinds'][p['kind']]]
                require(available,'date_mismatch')
                times=[available[0],available[-1]]
            require([p['start'],p['end']]==times,'date_mismatch')
    if hit(s,'前五家.*(?:合计|加起来|之和)|CR5'):require(any(p['metric']=='cr5_pct' for p in plans),'aggregate_shape')
    if hit(s,'亿元|折成亿|单位用亿'):require(not any(p['metric']=='assets_wan' for p in plans),'money_unit')
    if hit(s,'环比') and not hit(s,'同比'):require(not any(p['metric'].startswith('yoy_') for p in plans),'wrong_base')
    if hit(s,'同比') and not hit(s,'环比'):require(not any(p['metric'] in ('qoq_pct','delta_wan') for p in plans),'wrong_base')
    if verified['dependent']:
        require(plans[0].get('limit') and len(plans)>1 and not any(p['ids'] for p in plans),'dependency')
    if hit(s,'相差|差多少|差几|比较|分别') and any(p.get('relative') for p in plans):
        require(hit(s,'分母|相对|为基准|百分之'),'relative_not_requested')

def forecast(tasks,meta,budget):
    batches={}
    for t in tasks:
        p=t['plan'];n=0
        for q in meta['quarters']:
            if p['start']<=q<=p['end']:
                count=1 if p['topic']=='overview' else len(p['ids']) or len(meta['rosters'][q])
                if t['depends_on'] and not tasks[0]['plan'].get('include_ties'):count=tasks[0]['plan']['limit']
                elif E.top_order(p) and not p.get('include_ties'):count=p['limit']
                n+=count
        batches[signature(p),tuple(t['depends_on'])]=n
    require(len(batches)<=budget.cfg['batch_limit'],'batch_limit')
    require(sum(batches.values())<=budget.cfg['row_limit'],'row_limit')
    return sum(batches.values())

def check_delivery(tasks,groups,tr,meta,catalog=MATRIX):
    from .compiler import receipt
    receipt(tasks,groups,tr)
    checked=open_seal(tr['verified_v3'],'verified',meta['version'])
    require([t['plan'] for t in tasks]==checked['targets'],'changed_tasks')
    signatures=[]
    for g in groups:
        if g['status'] not in ('ok','no_data'):continue
        p=g['filters'];k=p['metric'];spec=catalog[k];rr=g['rows']
        periods=ad.base_service.all_quarters(p)
        require(g['quarters']==periods,'axis')
        if k!='overview':
            require(any(c['key']==k and c['unit']==spec['unit'] for c in g['columns']),'unit')
        keys=[(r['report_q'],r.get('manager_id')) for r in rr]
        if spec['grain']=='national':require(keys==[(q,None) for q in periods],'aggregate_shape')
        elif p['ids'] and not p.get('negative'):
            require(keys==[(q,m) for q in periods for m in p['ids']],'ordered_coverage')
        elif not p['ids'] and not p.get('negative') and 'cut' not in p:
            for q in periods:
                subset=[r for r in rr if r['report_q']==q]
                valid=len(meta['rosters'][q]) if p['topic']=='scale' else next((r['valid_count'] for r in subset),0)
                if p.get('limit'):
                    require(len(subset)>=min(valid,p['limit']),'missing_top')
                    if not p.get('include_ties'):require(len(subset)<=p['limit'],'too_many_top')
                    values=[D(x[k]) for x in subset if x[k]!=None]
                    require(values==sorted(values,reverse=not p.get('asc')),'rank_order')
                else:require({x['manager_id'] for x in subset}==set(meta['rosters'][q]),'incomplete_roster')
        by={(x['record_id'],x['field_name']) for x in g['sources']}
        for r in rr:
            fields=ad.cat.NAT if k=='overview' else ([k] if p['topic']=='overview' else ['assets_wan'] if p['topic']=='scale' else ['return_pct'])
            if k in ('portfolio_count','mean_wan'):fields=fields+['portfolio_count']
            require(all((r['record_id'],f) in by for f in fields),'source_field')
            if p['topic']=='performance':require((r['return_pct'] is not None)==(r['return_pct_status']=='VALID'),'missing_status')
        signatures.append(dict(group=g['id'],keys=keys,unit=spec['unit'],hash=digest(rr),evidence=len(by)))
    tr['delivery']=seal('bundle',meta['version'],result_groups=signatures,plan=tr['verified_v3']['checksum'])
