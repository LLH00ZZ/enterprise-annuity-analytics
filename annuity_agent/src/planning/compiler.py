"""Compile only verified targets. Check physical result membership and basis on return."""
import copy
from .contracts import require,graph
from .schema213 import frozen
from .planner import bind_plan
from .memory import digest
from .executor import delta
def compile_tasks(plans,meta,tr,dependent=False):
    origin=tr['fields']
    require(digest(frozen(plans,origin))==tr['plan_hash'],'plan_changed')
    tasks=bind_plan(copy.deepcopy(plans),meta,tr,None,dependent)
    tr['fields']=origin
    if dependent:
        require(plans[0].get('limit') and all(not p['ids'] for p in plans),'UNBOUND_DEPENDENCY')
    return tasks
def check_graph(tasks):
    graph(tasks)
    for t in tasks:
        require(len(t['depends_on'])<=1,'UNBOUND_DEPENDENCY')
def receipt(tasks,groups,tr):
    require(len(groups)==len(tasks),'RECEIPT_MISMATCH')
    byid={g['id']:g for g in groups}
    data=[]
    for task,g in zip(tasks,groups):
        p=copy.deepcopy(task['plan'])
        require(g['id']==task['id'],'RECEIPT_MISMATCH')
        if g['status'] not in ('ok','no_data'):
            data.append(dict(task=task['id'],status=g['status']));continue
        if task['depends_on']:
            parent=byid[task['depends_on'][0]]
            require(parent['status']=='ok' and parent['rows'],'UNBOUND_DEPENDENCY')
            p['ids']=[z['manager_id'] for z in parent['rows']]
            p.pop('limit',None)
            p.pop('include_ties',None)
        require(p==g['filters'],'RECEIPT_MISMATCH')
        rows=g['rows']
        records=[r.get('record_id') for r in rows]
        keys=[(r.get('manager_id'),r['report_q']) for r in rows]
        require(len(keys)==len(set(keys)),'duplicate_row')
        require(all(p['start']<=q<=p['end'] for _,q in keys),'wrong_period')
        if p['ids'] and not p.get('negative') and not p.get('limit') and 'cut' not in p:
            expect={(k,q) for k in p['ids'] for q in g['quarters']}
            require(set(keys)==expect,'coverage')
            if p['start']==p['end']:require([i for i,q in keys]==p['ids'],'WRONG_ORDER')
        if p['topic']=='performance':
            require(all((r['plan_type'],r['portfolio_type'],r['return_kind'])==(p['plan'],p['category'],p['kind']) for r in rows),'BASIS_CONFLICT')
        if p['metric']!='overview':require(all(p['metric'] in r for r in rows),'wrong_field')
        require(set(records)<={s['record_id'] for s in g['sources']},'source')
        require(delta(p,rows,g['comparisons'])==g['delta'],'difference')
        data.append(dict(task=task['id'],filters=p,status=g['status'],records=records))
    tr['receipt']=dict(schema='receipt.v2',plan=tr['plan_hash'],results=data)
