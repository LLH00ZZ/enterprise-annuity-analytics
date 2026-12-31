"""Reconcile proactive manager indicators against the original manager_scale table."""
from collections import defaultdict,Counter
from contextlib import closing
from decimal import Decimal as D
from .panel import ad
from .baseline import OUT,save,DB,digest
from .replay import code
from calculations216 import candidates


def run():
    dest=OUT.parent/'v216'/'census'
    dest.mkdir(parents=True,exist_ok=True)
    quarters=defaultdict(dict)
    with closing(ad.cat.ro()) as db:
        for r in db.execute('select report_q, manager_id, record_id, assets_wan, portfolio_count from manager_scale order by report_q,manager_id'):
            row=dict(r)
            quarters[row['report_q']][row['manager_id']]=row
    with closing(ad.cat.ro(ad.cat.CACHE)) as db:
        rows=list(map(dict,db.execute('select * from v_manager_scale_rank order by report_q, manager_id')))
    totals={q:sum(D(r['assets_wan']) for r in group.values()) for q,group in quarters.items()}
    def values(q,m):
        group=quarters[q]
        target=group[m]
        amount=D(target['assets_wan'])
        rank=1+sum(D(x['assets_wan'])>amount for x in group.values())
        return dict(assets_yi=amount/10000, portfolio_count=D(target['portfolio_count']),
                    share_pct=amount*100/totals[q],scale_rank=D(rank))
    def prev(q,years):
        y,k=map(int,q.split('Q'))
        if years:return f'{y-1}Q{k}'
        return f'{y}Q{k-1}' if k>1 else f'{y-1}Q4'
    def same(a,b):
        assert abs(D(a)-b)<D('1e-18'),(a,b)
    version=ad.configured(False).meta['version']
    checks=Counter()
    for row in rows:
        q,m=row['report_q'],row['manager_id']
        cur=values(q,m)
        row['scale_rank']=row['rank']
        bases=[b for b in [prev(q,0),prev(q,1)] if m in quarters.get(b,{})]
        for k,value in cur.items():
            g=dict(status='ok',rows=[row],filters=dict(topic='scale',metric=k,ids=[m],start=q,end=q))
            facts,notes=candidates(g,version)
            assert not notes and len(facts)==1+(k=='assets_yi'),(q,m,k,notes)
            actual=facts[0]
            assert [r['start'] for r in actual['results']]==bases
            expected_refs={quarters[t][mid]['record_id'] for t in [q,*bases] for mid in
                           (quarters[t] if k in ('share_pct','scale_rank') else [m])}
            assert {r['record_id'] for r in actual['refs']}==expected_refs
            for result in actual['results']:
                base=result['start']
                old=values(base,m)[k]
                if k=='share_pct':
                    same(result['delta_pp'],value-old)
                elif k=='scale_rank':
                    same(result['gain'],old-value)
                else:
                    same(result['delta'],value-old)
                    if old>0:same(result['rate'],100*(value/old-1))
                    else:assert result['rate'] is None
                checks[k]+=1
            if k=='assets_yi':
                base=bases[0]
                same(facts[1]['results'][0]['gap_pp'],100*(value/values(base,m)[k]-totals[q]/totals[base]))
                checks['market_gap']+=1
    doc=dict(source=code(),db=digest(DB),rows=len(rows),counts=checks,checks=sum(checks.values()))
    save(dest/'metrics.json',doc)
    print(doc)


if __name__=='__main__':
    run()
