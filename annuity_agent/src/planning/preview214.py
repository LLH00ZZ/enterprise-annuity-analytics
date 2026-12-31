"""Read only the answerable part of a pending request. No conversation commit."""
from .contracts214 import seal
from .contracts import require
from .strategy214 import compile_bound
from .receipt214 import check_delivery,forecast
from .executor import execute
from .memory import digest
from metrics.catalog import CATALOG
def preview(s,tr,svc,budget,version):
    spec=tr['preview']
    parts=[]
    for k in spec['metrics']:
        d=CATALOG[k]
        require(not d['basis'] and d['grain']=='manager' and spec['ids'],'preview')
        parts.append(dict(topic=d['topic'],metric=k,start=spec['start'],end=spec['end'],ids=spec['ids'],asc=False,chart='line' if spec['start']!=spec['end'] else 'bar',explain=False))
    tx=dict(fields=[dict(metric='input') for _ in parts])
    tx['verified_v3']=seal('verified',svc.meta['version'],base=tr['anchor'],targets=parts,origins=tx['fields'],dependent=False,changes=[])
    tasks=compile_bound(s,tx,svc)
    forecast(tasks,svc.meta,budget)
    budget.compiled_only=True
    data=execute(tasks,svc,budget,None,version,tx)
    check_delivery(tasks,data,tx,svc.meta)
    require(all(g['status']=='ok' for g in data),'preview')
    tr['main_queries']=tx['main_queries']
    tr['preview_receipt']=tx['delivery']
    return dict(summary='\n'.join(g['answer'] for g in data),groups=data,version=svc.meta['version'],hash=digest(data))
