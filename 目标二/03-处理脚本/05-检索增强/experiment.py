"""Stage A reports candidate recall before any rerank or SQL. Stage B reuses identical pools."""
from evaluate import *
from normalize import transform,rules,label_plan
from retrieve import ranked,rerank
from clients import Client
from index import open_index,DATA
def stats(rows,key,k):
    single=[r for r in rows if len(r['target'])==1]
    multi=[r for r in rows if len(r['target'])>1]
    found=lambda r:set(r['target'])&set(r[key][:k])
    scores=[1/(r[key].index(r['target'][0])+1) if found(r) else 0 for r in single]
    return dict(hit=sum(bool(found(r)) for r in single),n=len(single),multi=sum(len(found(r)) for r in multi),total=sum(len(r['target']) for r in multi),mrr=round(statistics.mean(scores),4))
def run_exp(split,stage):
    ix=open_index();meta=ix['corpus'];cachefile=DATA/(split+'-cache.json')
    cache=load(cachefile) if cachefile.exists() else {}
    cases=dataset(split);manifest=load(KNOW/'manifest.json');aliases=load(KNOW/'aliases.json')
    out=REPORT/(split+'-candidates.json')
    logs=[];rows=[];sessions={}
    if stage=='recall':
        for c in cases:
            args=[manifest,aliases,*sessions.get(c['session'],(None,None,None))]
            try:
                f=transform(c['question'],*args)
                try:sessions[c['session']]=(rules(f,*args),None,None)
                except intent.Clarify as e:sessions[c['session']]=(args[2],e.pending,None)
            except intent.Clarify:continue
            if c['status'] not in ('ok','no_data','need_clarification'):continue
            rows.append(dict(id=c['id'],query=f['query'],target=c['required']))
    else:rows=load(out)['rows']
    def one(r):
        client=Client('build',cache)
        if stage=='recall':r.update(ranked(ix,r['query'],client))
        else:
            for n in [4,6,10]:
                pool=r['rrf'][:n]
                result,scores=rerank(ix,r['query'],pool,client)
                r['rank'+str(n)]=result;r['scores'+str(n)]=scores
        logs.extend(client.calls)
    with ThreadPoolExecutor(2) as pool:list(pool.map(one,rows))
    save(cachefile,cache)
    keys=['bm25','dense','rrf']+(['rank4','rank6','rank10'] if stage!='recall' else [])
    scores={k:{str(n):stats(rows,k,n) for n in (1,3,4,6,10)} for k in keys}
    for k in keys:print(k,[(v['hit'],v['multi']) for v in scores[k].values()],scores[k]['6']['mrr'])
    print('requests',len(logs),'failed',sum(not x['ok'] for x in logs))
    save(out if stage=='recall' else REPORT/(split+'-ranked.json'),dict(index=ix['id'],scores=scores,logs=logs,rows=rows))
if __name__=='__main__':run_exp(*sys.argv[1:])
