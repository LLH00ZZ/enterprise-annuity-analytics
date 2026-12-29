"""Replay *before SQL*. Timing measures elapsed wall clock per turn, including both requests."""
from experiment import *
from resolve import decision
from build_corpus import family
from normalize import label_plan
from index import DATA
from clients import MODELS
def pre_sql(split,ix,cache):
    sessions={};records=[]
    meta=load(KNOW/'manifest.json');aliases=load(KNOW/'aliases.json')
    for c in dataset(split):
        state=dict(mode='enhanced',trace={},ix=ix,cache=cache,live=False)
        sid=c['session'];last,pending,prior=sessions.get(sid,(None,None,None))
        try:
            p=decision(state,c['question'],meta,aliases,last,pending,prior)
            sessions[sid]=p,None,list(dict.fromkeys((last or {}).get('ids',[])+p['ids']))[-2:]
        except intent.Clarify as e:
            if e.status=='need_clarification':sessions[sid]=last,e.pending,prior
        tr=state['trace']
        candidates=list(dict.fromkeys(tr.get('labels',[])+tr.get('pool',[])))
        records.append(dict(id=c['id'],target=c['required'],candidates=candidates,route=tr.get('route'),cache=tr.get('hits_cache',0)))
    return dict(rows=records,coverage=stats(records,'candidates',3))
def sql_experiment(split,ix,cache,online):
    # Compare one candidate per family on the same view; fixed annotated filters intentionally isolate ranking.
    docs=ix['corpus']['docs'];out=[];logs=[]
    qs={r['id']:r['query'] for r in load(REPORT/(split+'-candidates.json'))['rows']}
    for c in dataset(split):
        if c['path']!='sql':continue
        p={k:c[k] for k in ('metric','ids','topic','end','op','cut','limit') if k in c}
        p.update(start=p['end'],asc=False)
        target=family(p)
        _,params,v,*_=engine.compile_sql(p)
        keys=[k for k,d in docs.items() if d['type']=='template' and d['view']==v]
        if target not in keys:
            out.append(dict(id=c['id'],covered=False,expected=target));continue
        def distance(k):return len(set(docs[k]['slots'])^set(params))
        client=Client('build' if online else 'offline',cache)
        q=qs[c['id']]
        r=ranked(ix,q,client,'template',keys)
        pool=r['rrf']
        rank,scores=rerank(ix,q,pool,client)
        logs.extend(client.calls)
        out.append(dict(id=c['id'],covered=True,expected=target,slot_distance=sorted(keys,key=distance),pool=pool,rerank=rank,scores=scores,compatible=[k for k in keys if k==target],bm25=r['bm25'],dense=r['dense']))
    return dict(rows=out,logs=logs)
def timing(split,ix,cache,online):
    rows=load(REPORT/(split+'-candidates.json'))['rows']
    table=[];local={}
    for row in rows:
        if not row['target']:continue
        q=row['query']
        for group in ['cold','warm'] if online else ['replay']:
            t=time.perf_counter()
            c=Client('cold' if group=='cold' else 'offline',local if online else cache)
            r=ranked(ix,q,c)
            ordered,_=rerank(ix,q,r['rrf'][:10],c)
            ms=round((time.perf_counter()-t)*1000,2)
            table.append(dict(id=row['id'],group=group,ms=ms,hits=c.hits,calls=c.calls,first=ordered[:1]))
    return table
if __name__=='__main__':
    online='--live' in sys.argv
    ix=open_index()
    for split in ('dev','sealed'):
        cache=load(DATA/(split+'-cache.json'))
        path=DATA/(split+'-control-cache.json')
        if path.exists():cache.update(load(path))
        saved=set(load(DATA/(split+'-cache.json')))
        res=pre_sql(split,ix,cache)
        print(split,res['coverage'],flush=True)
        save(REPORT/(split+'-pre-sql.json'),res)
        sql=sql_experiment(split,ix,cache,online)
        save(path,{k:v for k,v in cache.items() if k not in saved})
        save(REPORT/(split+'-templates'+('-live' if online else '')+'.json'),sql)
        if split=='sealed':
            perf=timing(split,ix,cache,online)
            save(REPORT/('timing-live.json' if online else 'timing.json'),perf)
            print('timing',len(perf))
