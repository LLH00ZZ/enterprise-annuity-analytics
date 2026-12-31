"""One bounded DAG per request. Workers own no mutable conversation or analysis state."""
import copy,time,threading,sqlite3
from concurrent.futures import ThreadPoolExecutor,wait,FIRST_COMPLETED
from decimal import Decimal as D
from . import adapter as ad
from .contracts import require,pack,Invalid
from .understanding import Gateway
from .planner import short
from intent import Clarify
from build_corpus import family
C=ad.cat
E=ad.engine
S=ad.srv
POOL=ThreadPoolExecutor(8,thread_name_prefix='annuity-read')
def signature(p,cache=False):
    ignored={'chart','explain','relative','trace'}
    if not (p.get('limit') or p.get('combined') or p['metric'] in ('cr5_pct','total_wan')):ignored.add('metric')
    return tuple((k,pack(sorted(v) if k=='ids' else v)) for k,v in sorted(p.items()) if k not in ignored)
def delta(p,rows,diffs):
    from comparison218 import compare
    from metrics.catalog import label
    if p['topic']=='performance' and (not diffs or diffs[0].get('reason')):return None
    d=compare(p,rows,*label(p['metric']))
    if d and p['metric']=='return_pct' and not p.get('relative'):
        require(D(d['exact'])==D(str(diffs[0]['difference_pp'])),'return_delta')
    return d
def proof(p,rows):
    refs=ad.base_service.sources(p,rows)
    if p['topic']=='overview' and p.get('second_period'):
        refs+=ad.base_service.sources(dict(p,period=p['second_period']),rows)
    if p['metric'] in ('share_pct','share_change_pp'):
        allrows=[dict(record_id=x['record_id'],report_q=x['report_q']) for x in rows]
        refs=ad.base_service.sources(dict(p,metric='total_wan'),allrows)+refs
    return list({(x['record_id'],x['field_name']):x for x in refs}.values())

def national_summary(p,rows):
    """Keep both comparisons on the same verified row, never a second metric series."""
    periods=[p['period']]+([p['second_period']] if p.get('second_period') else [])
    fields=C.NAT if p['metric']=='overview' else [p['metric']]
    lines=[]
    for row in rows if len(rows)<3 else [rows[0],rows[-1]]:
        for field in fields:
            title=row['asset_label'] if field=='operating_assets_yi' else S.label(field)[0]
            parts=[f"{row['report_q']} 全国{title} {S.show(row,field)}"]
            for period in periods:
                prefix=field+'_'+period+'_'
                reason=row[prefix+'reason']
                if reason:
                    parts.append(('同比' if period=='yoy' else '环比')+S.why(reason))
                else:
                    for suffix in ('delta','pct'):
                        key=prefix+suffix
                        parts.append(S.label(key)[0]+' '+S.show(row,key))
            lines.append('，'.join(parts))
    if len(rows)>2:lines.insert(0,f"{p['start']} 至 {p['end']} 共 {len(rows)} 季，完整明细见表格")
    return lines

def group(t,rows,excluded):
    p=t['plan'];k=p['metric']
    diff=E.verify(p,rows)
    refs=proof(p,rows)
    require(bool(refs),'proof')
    if p['ids'] and not (p.get('negative') or p.get('limit') or 'cut' in p):
        require(set(p['ids'])=={r['manager_id'] for r in rows},'coverage')
    lines,warnings=ad.base_service.summarize(p,rows,diff)
    fields=ad.base_service.cols(p)
    if p['topic']=='overview' and p.get('period'):
        lines=national_summary(p,rows)
        if p.get('second_period'):
            other=dict(p,period=p['second_period'])
            fields=list(dict.fromkeys(fields+ad.base_service.cols(other)))
            warnings=list(dict.fromkeys(warnings+ad.base_service.summarize(other,rows,diff)[1]))
    d=delta(p,rows,diff)
    if d and d['text'] not in lines:lines.append(d['text'])
    if k=='share_pct':lines.append('行业分母 '+format(D(rows[-1]['total_wan']),',f')+' 万元')
    if k=='overview':valid=len(rows)
    else:valid=sum(r.get(k) is not None and (k!='return_pct' or r.get('return_pct_status')=='VALID') for r in rows)
    cols=[dict(key=f,label=S.label(f)[0],unit=S.label(f)[1]) for f in fields]
    return S.base('ok' if valid else 'no_data','。'.join(lines)+'。',id=t['id'],title=S.label(k)[0] if k!='overview' else '全国概况',
                  rows=rows,columns=cols,filters=p,exclusions=excluded,comparisons=diff,delta=d,
                  warnings=warnings,chart_type=p['chart'],sources=refs,quarters=S.all_quarters(p),valid=valid,
                  method=d['formula'] if d else C.FORMULAS.get(k,'原表披露'),scope=C.FORMULAS['rank'] if p['topic']!='overview' else '全国汇总')
def failed(t,why):
    return S.base('error','该项未完成，'+why+'。',id=t['id'],title=short(t['plan']),filters=t['plan'],valid=0,delta=None)
def cached(t,snap,version=None):
    p=t['plan']
    from metrics.catalog import EXTRA
    for g in snap or []:
        if dict(g['filters'],chart=p.get('chart'))==p and g['status']=='ok':
            return dict(copy.deepcopy(g),id=t['id'],filters=copy.deepcopy(p),chart_type=p['chart'])
        if version and p['metric'] in ('scale_rank','performance_rank') and p['metric']==g['filters']['metric'] and p['ids'] and signature(p)==signature(g['filters']) and g['status']=='ok':
            from metrics.catalog import wire
            from metrics.projection import enhance_group
            raw=wire(p)
            rows=sorted(copy.deepcopy(g['rows']),key=lambda r:(r['report_q'],p['ids'].index(r['manager_id'])))
            verified=group(dict(t,plan=raw),rows,g['exclusions'])
            return enhance_group(verified,p,raw,version)
        if g['filters']['metric'] in EXTRA or p['metric'] in EXTRA:
            if p==g['filters'] and g['status']=='ok':
                return dict(copy.deepcopy(g),id=t['id'])
            continue
        if signature(p)!=signature(g['filters']) or not g['rows']:continue
        if p['metric']!=g['filters']['metric'] and p['metric'] not in ('assets_wan','assets_yi','share_pct'):continue
        rr=copy.deepcopy(g['rows'])
        if p['ids'] and p['ids']!=g['filters']['ids']:
            if len(rr)!=len(p['ids']):continue
            rr.sort(key=lambda r:p['ids'].index(r['manager_id']))
        return group(t,rr,g['exclusions'])
def run_batch(batch,service,budget,version,gate=None):
    p=batch[0]['plan'];gw=Gateway(budget)
    trace=dict(ids=[t['id'] for t in batch],start=time.perf_counter_ns(),thread=threading.get_ident(),events=gw.events,main=0)
    try:
        budget.left()
        require(service.signature()==version,'version')
        if getattr(budget,'compiled_only',False):
            from metrics.catalog import wire,EXTRA
            from metrics.projection import enhance_group
            p=wire(p)
        if p.get('include_ties') and p.get('limit'):
            p={k:v for k,v in p.items() if k!='limit'}
        stmt,params,*_=E.compile_sql(p)
        path='compiled'
        if not getattr(budget,'compiled_only',False) and service.live and E.route(p) in ('sql','combined') and not budget.table_only:
            ctx=dict(mode='enhanced',ix=service.settings.get('ix'),trace=dict(plan_sha=ad.sha(p)))
            if ctx['ix'] and family(p) in ctx['ix']['corpus']['docs']:ctx['trace']['template']=family(p)
            token=ad.ctx.set(ctx)
            try:stmt,params,path=ad.generate(gw,short(p),p,None,service.meta)
            finally:ad.ctx.reset(token)
        if gate:
            try:gate.wait(timeout=min(4,budget.left()))
            except threading.BrokenBarrierError:pass
        trace.update(path=path,sql_start=time.perf_counter_ns())
        for attempt in range(2):
            try:
                trace['main']+=1
                records=E.execute(stmt,params,p,min(.6,budget.left()))
                budget.charge(len(records));trace['sql_end']=time.perf_counter_ns()
                result=[]
                for t in batch:
                    budget.left()
                    analytic=getattr(budget,'compiled_only',False)
                    target=wire(t['plan']) if analytic else t['plan']
                    if target.get('include_ties') and target.get('limit'):
                        raw={k:v for k,v in target.items() if k!='limit'}
                        rows,excluded=E.details(raw,records)
                        from itertools import groupby
                        selected=[]
                        for _,rs in groupby(rows,key=lambda r:r['report_q']):
                            k=target['metric']
                            vals=[r for r in rs if r[k] is not None and r.get('return_pct_status','VALID')=='VALID']
                            stop=min(len(vals),target['limit'])
                            while 0<stop<len(vals) and D(vals[stop][k])==D(vals[stop-1][k]):stop+=1
                            selected.extend(vals[:stop])
                        if not selected:raise Clarify('unavailable','本期没有可参与排名的有效值。')
                        rows=selected
                    else:rows,excluded=E.details(target,records)
                    verified=group(dict(t,plan=target),rows,excluded)
                    if analytic:
                        verified=enhance_group(verified,t['plan'],target,service.meta['version'])
                        if target['topic']=='overview' and target['metric']=='overview':
                            extra=ad.base_service.sources(dict(target,period='yoy'),rows)+ad.base_service.sources(dict(target,period='qoq'),rows)
                            verified['sources']=list({(x['record_id'],x['field_name']):x for x in verified['sources']+extra}.values())
                    result.append(verified)
                break
            except (E.Rejected,sqlite3.Error):
                if attempt or path!='model_sql':raise
                stmt,params,*_=E.compile_sql(p);trace['path']='fallback'
        budget.left()
        require(service.signature()==version,'version')
        trace.update(status='ok',rows=len(records))
        return result,trace
    except Exception as e:
        trace.update(status='error',reason=str(e) if isinstance(e,(Invalid,E.Rejected)) else type(e).__name__)
        if isinstance(e,Clarify) and len(batch)==1:
            r=failed(batch[0],e.msg);r.update(status=e.status,answer=e.msg);return [r],trace
        return [failed(t,'超时' if isinstance(e,TimeoutError) else '未通过核验') for t in batch],trace
    finally:trace['end']=time.perf_counter_ns()

def execute(tasks,service,budget,snap,version,tr):
    from .compiler import check_graph
    check_graph(tasks)
    out={};todo=copy.deepcopy(tasks);active={};tr['batches']=[];tr['reused']=[]
    if getattr(budget,'compiled_only',False):
        from .coverage218 import supplement
        merged=supplement(tasks,snap,service,budget,version,tr)
        if merged:return merged
    parallel=4 if budget.cfg['parallel'] else 1
    require(len({(signature(t['plan']),tuple(t['depends_on'])) for t in tasks})<=budget.cfg['batch_limit'],'batch_limit')
    while todo or active:
        ready={}
        for t in list(todo):
            if not all(x in out for x in t['depends_on']):continue
            if t['depends_on']:
                g=out[t['depends_on'][0]]
                if g['status']!='ok' or not g['rows'] or g.get('valid')!=len(g['rows']) or not all(r.get('manager_id') for r in g['rows']):
                    out[t['id']]=failed(t,'前置查询失败');todo.remove(t);continue
                t['plan']['ids']=[r['manager_id'] for r in g['rows']]
                t['plan'].pop('limit',None)
                t['plan'].pop('include_ties',None)
            g=cached(t,snap,service.meta['version'] if getattr(budget,'compiled_only',False) else None)
            if g:
                tr['reused'].append(t['id']);out[t['id']]=g;todo.remove(t);continue
            ready.setdefault(signature(t['plan']),[]).append(t)
        wave=list(ready.values())[:parallel-len(active)]
        # Concurrent cold reads start after preparation of LLM SQL in the same wave.
        gate=threading.Barrier(len(wave)) if len(wave)>1 else None
        for batch in wave:
            if time.monotonic()>=budget.end:break
            for t in batch:todo.remove(t)
            active[POOL.submit(run_batch,batch,service,budget,version,gate)]=batch
        if time.monotonic()>=budget.end:break
        if not active:continue
        done,_=wait(active,timeout=max(0,budget.end-time.monotonic()),return_when=FIRST_COMPLETED)
        for f in done:
            active.pop(f)
            groups,log=f.result();tr['batches'].append(log)
            for g in groups:out[g['id']]=g
    for f in active:f.cancel()
    tr['main_queries']=sum(x['main'] for x in tr['batches'])
    tr['overlap']=any(a['start']<b['end'] and b['start']<a['end'] for i,a in enumerate(tr['batches']) for b in tr['batches'][:i])
    tr['sql_overlap']=any(a['sql_start']<b['sql_end'] and b['sql_start']<a['sql_end'] for i,a in enumerate(tr['batches']) for b in tr['batches'][:i] if 'sql_end' in a and 'sql_end' in b)
    require(budget.rows<=budget.cfg['row_limit'],'row_limit')
    require(service.signature()==version,'version')
    return [out.get(t['id']) or failed(t,'超过查询时限') for t in tasks]
