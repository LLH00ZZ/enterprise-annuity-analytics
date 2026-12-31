"""Structured input compiles to the same verified plans, without invoking inference."""
from flask import request,abort,jsonify
from planning import adapter as ad
from planning.contracts214 import seal
from planning.strategy214 import compile_bound
from metrics.catalog import CATALOG

FIELDS={'manager_ids','period','series','view','session_id','expected_revision','client_request_id'}
def check(x):
    if not x:raise ValueError('无效的筛选条件')
def validate(o,service):
    from planning.webapp import valid_id
    check(type(o)==dict and set(o) in (FIELDS,FIELDS|{"thresholds"}))
    check(valid_id(o['session_id']) and valid_id(o['client_request_id']) and type(o['expected_revision'])==int and o['expected_revision']>=0)
    ids=o['manager_ids'];pr=o['period'];qs=service.meta['quarters']
    check(type(ids)==list and len(ids)<=22 and all(type(i)==str and i in service.meta['rosters'][qs[-1]] for i in ids) and len(set(ids))==len(ids))
    check(type(pr)==dict and set(pr)=={'start','end'} and all(v in [*qs,'latest'] for v in pr.values()))
    start,end=(qs[-1] if pr[k]=='latest' else pr[k] for k in ('start','end'))
    check(start<=end and o['view'] in ('auto','line','bar','horizontal','table','heat','scatter','card','dot','rankbar','range','slope','facets'))
    check(type(o['series'])==list and 0<len(o['series'])<=service.cfg['task_limit'])
    plans=[]
    for row in o['series']:
        check(type(row)==dict and type(row.get('metric'))==str and row['metric'] in CATALOG)
        metric=row['metric'];spec=CATALOG[metric];basis=spec['basis']
        check(set(row)==({'metric',*ad.cat.DIM} if basis else {'metric'}))
        check(all(type(row[k])==str and (row[k] in d or (metric=='return_pct' and row[k]=='')) for k,d in ad.cat.DIM.items()) if basis else True)
        check(metric!='annualized_pct' or row['kind']=='ROLL3_CUM')
        check(not ids or spec['grain']=='manager')
        p=dict(row,topic=spec['topic'],ids=ids,start=start,end=end,asc=False,chart='line' if start!=end else 'bar',explain=False)
        if basis:p['negative']=False
        check(p not in plans)
        plans.append(p)
    if any(p['metric']=='return_pct' and not all(p[k] for k in ad.cat.DIM) for p in plans):
        check(sum(p['metric']=='return_pct' for p in plans)==1)
    limits=o.get('thresholds',[])
    check(type(limits)==list and len(limits)<=6)
    compiled=[]
    if limits:
        import re
        from planning.selection218 import conditions,TEST
        check(start==end and all(p['metric'] in ('assets_yi','assets_wan','share_pct','portfolio_count') for p in plans))
        dimensions={'assets_wan':('规模','万元'),'assets_yi':('规模','亿元'),'share_pct':('份额','%'),'portfolio_count':('组合数','个')}
        for x in limits:
            check(type(x)==dict and set(x)=={'metric','op','raw'} and x['metric'] in dimensions and x['op'] in TEST)
            check(type(x['raw'])==str and re.fullmatch(r'[0-9]{1,16}(?:\.[0-9]{1,10})?',x['raw']))
            name,unit=dimensions[x['metric']]
            c=conditions(name+x['op']+x['raw']+unit)
            check(len(c)==1)
            compiled.extend(c)
    return dict(targets=plans,view=o['view'],conditions=compiled)
def compile_series(spec,mem,svc,tr):
    plans=spec['targets'];origin=[{k:'input' for k in p} for p in plans]
    if spec.get('conditions'):
        from planning.selection218 import prepare
        tr['conditions']=spec['conditions']
        f=plans[0]
        chosen,_,_=prepare('',f['start'],f['end'],f['ids'],[p['metric'] for p in plans],None,svc,tr)
        plans=[dict(p,ids=chosen) for p in plans]
    from planning.overview215 import expand,AXES
    returns=next((p for p in plans if p['metric']=='return_pct'),None)
    if returns:
        plans,origin=expand(plans,origin,[returns[k] for k in AXES],svc.meta,tr)
    tr.update(owner='panel',anchor=mem.focus or '',fields=origin,verified=plans,fresh=True)
    tr['verified_v3']=seal('verified',svc.meta['version'],base=tr['anchor'],targets=plans,origins=origin,dependent=False,changes=[])
    return compile_bound('',tr,svc)
def install(app,s):
    @app.post('/api/plots')
    def plot():
        from .draw import scene
        import time
        o=request.get_json(silent=True)
        if type(o)!=dict or set(o)!={'session_id','result_id','id','kind','peer'} or type(o['peer'])!=bool or any(type(v)!=str for k,v in o.items() if k!='peer'):abort(400)
        with s.store.guard:
            session=s.store.sessions.get(o['session_id'])
            if not session or session.until<=time.monotonic() or session.version!=s.signature():abort(410)
            items=getattr(session,'plots',{}).get(o['result_id'],[])
            spec=next((c for c in items if c['id']==o['id']),None)
            if not spec and hasattr(session,'materials'):spec=session.materials.lookup(o['result_id'],o['id'])
            if not spec:abort(410)
            if o['kind'] not in spec['kinds']:abort(400)
            pic=scene(spec,o['kind'],o['peer'])
            spec.update(kind=o['kind'],peer_visible=o['peer'])
            pic['material_changed']=hasattr(session,'materials') and session.materials.preference(spec)
        return jsonify(pic)
    @app.get('/api/series/catalog')
    def series_catalog():
        import os
        return jsonify(selection=os.getenv('ANNUITY_DECK_SELECTION')!='0',sessions=os.getenv('ANNUITY_SESSIONS')!='off',metrics=CATALOG,dimensions=ad.cat.DIM,quarters=s.meta['quarters'],managers=s.meta['rosters'][s.meta['quarters'][-1]],
                       version=s.meta['version'],limit=s.cfg['task_limit'],live=s.live,analysis=bool(s.analysis and s.analysis.enabled))
    @app.post('/api/series')
    def series():
        o=request.get_json(silent=True)
        try:spec=validate(o,s)
        except (ValueError,KeyError,TypeError):return jsonify(answer='请核对机构、起止季、指标和收益口径。阈值仅支持单季规模、份额和组合数。全国或行业指标请单独选择全体。'),400
        r=s.ask('按面板条件取数',o['session_id'],_series=spec,client_request_id=o['client_request_id'],expected_revision=o['expected_revision'])
        r['session_id']=o['session_id']
        return jsonify(r),409 if r['status']=='stale' else 200
