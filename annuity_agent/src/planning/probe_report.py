"""Offline inspection of frozen inputs, all responses, and independently expected outputs."""
from .probe_intent import DIR,SHA,C
import json,hashlib,statistics
from collections import Counter
from pathlib import Path
def read(f):return json.loads((DIR/(f+'.json')).read_text('utf8'))
def rows(f):
    x=read(f)
    assert x['sha']==SHA and x['db']==C.digest(C.DB) and x['live']
    return {r['id']:r for r in x['rows']}
def score(rs):
    groups={r['id'][:3] for r in rs}
    bad=[r for r in rs if r['errors']]
    return dict(total=len(rs),passed=len(rs)-len(bad),groups=len(groups),passed_groups=len(groups-{r['id'][:3] for r in bad}),
                incorrect_answer=sum(r['status']=='ok' for r in bad),median_ms=statistics.median(r['ms'] for r in rs))
def main():
    assert hashlib.sha256((DIR/'questions.json').read_bytes()).hexdigest()==SHA
    data=read('questions')
    old={**rows('before'),**rows('reserve_before')}
    initial={**rows('after'),**rows('reserve_after')}
    new=rows('release')
    assert len(old)==len(initial)==len(new)==data['count']==89
    for name in ['planner','router','revision','metric_choice','understanding','coordinator','executor','memory']:
        assert read('release')['src'][name+'.py']==C.digest(Path(__file__).with_name(name+'.py'))
    groups=[];cats={}
    for c in data['cases']:
        turns=[]
        for i,t in enumerate(c['turns'],1):
            k=c['id']+'-'+str(i)
            results=[]
            for x in [old[k],initial[k],new[k]]:
                assert x['question']==t['question'] and x['expected']==t['expect']
                trace=x['trace']
                results.append(dict(answer=x['answer'],errors=x['errors'],ms=x['ms'],status=x['status'],plans=x['filters'],
                    detail={key:trace[key] for key in ('proposal','edit','edit_rejected','edit_retry','order_conflict','order_verified','resolved_reference','rewrite','attempted','selected','main_queries','sql_overlap','events') if key in trace}))
            turns.append(dict(**t,results=results))
            cats.setdefault(c['cat'],[]).append(k)
        groups.append(dict(id=c['id'],cat=c['cat'],split=c['split'],turns=turns))
    stats={k:[score([items[i] for i in ids]) for items in (old,initial,new)] for k,ids in [('全部',old.keys()),('开发',list(old)[:67]),('预留',list(old)[67:]),*cats.items()]}
    print(stats['全部'],[(k,r[0]['passed'],r[2]['passed'],r[0]['total']) for k,r in stats.items()])
    (DIR/'scores.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2),'utf8')
    page=Path(__file__).with_name('probe.html').read_text('utf8')
    payload=json.dumps(dict(groups=groups,stats=stats),ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    (DIR/'index.html').write_text(page.replace('/*RESULT*/null',payload),'utf8')
if __name__=='__main__':main()
