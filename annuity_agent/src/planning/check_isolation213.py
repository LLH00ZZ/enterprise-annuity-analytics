"""Diagnostic only. Replay each missed turn once with independently verified prior results."""
import json
from concurrent.futures import ThreadPoolExecutor
from . import coordinator,adapter as ad
from .coordinator import Coordinator,key,response
from .bench213 import load,grade,code_id
from .audit213 import OUT,save
from .planner import bind_plan
from .executor import execute
from .schema213 import MATRIX
from .contracts import Budget,CFG
def run():
    archive=json.loads((OUT/'paired.json').read_text('utf8'))
    assert archive['code']==code_id()
    failed={r['id'] for r in archive['rows'] if r['strategy']=='unified' and r['errors']}
    coordinator.LOG=OUT/'isolated.traces'
    inner=ad.configured(False)
    service=Coordinator(ad.configured(True),False,planner_strategy='unified')
    cases={c['id']:c['turns'] for c in load('blind')}
    def one(k):
        cid,n=k.split('-')
        sid=key()
        ts=cases[cid]
        for i,t in enumerate(ts[:int(n)-1]):
            token=dict(question=t['question'])
            ticket,_=service.store.begin(sid,service.dbstate,token)
            plans=[]
            for x in t['expect']:
                m=x['metric']
                p=dict(metric=m,topic=MATRIX[m]['topic'],ids=x['ids'],start=x['quarter'],end=x['quarter'],asc=False,chart='bar',explain=False)
                if m=='return_pct':
                    p['plan'],p['category'],p['kind']=x.get('basis',['SINGLE','FI','YTD'])
                    p['negative']=False
                plans.append(p)
            if plans:
                tr={}
                tasks=bind_plan(plans,service.meta,tr,None)
                groups=execute(tasks,inner,Budget(CFG),None,inner.dbstate,tr)
                r=response(groups,tr)
                assert not grade(t,r),(cid,i,grade(t,r))
            else:r=dict(status=t['stop'],answer='未形成可继承的新结果')
            r.update(request_id=key(),data_version=service.meta['version'],turn_id='t'+str(i+1),understanding=dict(fields=[]),_unified=True)
            service.store.finish(sid,ticket,r,t['question'],None,token)
        t=ts[int(n)-1]
        r=service.ask(t['question'],sid,True)
        return dict(id=k,question=t['question'],answer=r['answer'],errors=grade(t,r),trace=r['trace'])
    with ThreadPoolExecutor(5) as pool:results=list(pool.map(one,sorted(failed)))
    service.close()
    save('isolation.json',results)
    print('with clean prefix',[(r['id'],r['errors'][:1]) for r in results])
if __name__=='__main__':run()
