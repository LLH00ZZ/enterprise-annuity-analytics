"""State changes take effect only inside the session commit lock."""
import time,copy
from .contracts import require
from .memory import key,digest
def draft(mem,tr,text,blocked,options=None,now=None):
    prev=mem.pending or {}
    if tr.get('fresh') or prev.get('expires',0)<time.monotonic():prev={}
    count=prev.get('attempts',0)+1
    requests=(prev.get('requests',[])+[text])[-3:]
    return dict(id=key(),base=mem.focus,revision=mem.revision+1,
        expires=(now or time.monotonic())+600,blocked=blocked,attempts=count,
        requests=requests,draft=copy.deepcopy(tr.get('draft') or prev.get('draft',{})),
        groups=tr.get('rewrite',prev.get('groups',[])),choices=options or {})
def selection(mem,req):
    p=mem.pending or {}
    require(p.get('id')==req.get('clarification_id') and req.get('choice_id') in p.get('choices',{})
        and p.get('revision')==mem.revision and p.get('base')==mem.focus and p.get('expires',0)>time.monotonic(),'stale')
    return p['choices'][req['choice_id']]
def commit(mem,r,pending):
    tr=r.get('understanding',{})
    ok=bool(r.get('groups') and r['status']=='ok' and not r.get('partial') and not r.get('reference')
       and not r.get('_display') and all(g['status']=='ok' or
           (r.get('return_overview') and g['status']=='no_data' and g['filters']['metric']=='return_pct'
            and g.get('sources') and g['rows'] and all(row.get('return_pct_status') in ('NO_SAMPLE','DASH','NOT_DISCLOSED') for row in g['rows']))
           for g in r['groups']))
    if r.get('_known_gap') and not r.get('_display') and not r.get('reference'):ok=True
    if ok:
        mem.confirmed=dict(turn=r['turn_id'],request=r['request_id'],version=r['data_version'],
            hash=digest([g['filters'] for g in r['groups']]))
        mem.pending=None
    elif pending:mem.pending=copy.deepcopy(pending)
    elif r['status']=='reset' or r.get('_cancel'):mem.pending=None
    mem.last_attempt=dict(turn=r['turn_id'],status=r['status'],committed=ok,action=tr.get('action'))
    return ok
