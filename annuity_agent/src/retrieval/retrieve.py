"""Typed, inspectable rank lists. No SQL execution."""
from clients import Client
from retrieval_probe import Counter,tokens,math,order
from concurrent.futures import ThreadPoolExecutor
import re
LEX=ThreadPoolExecutor(4)
def bm(index,keys,q):
    fs={k:index['terms'][k] for k in keys}
    df=Counter(t for f in fs.values() for t in f)
    n=len(fs);avg=sum(sum(f.values()) for f in fs.values())/n
    weights={t:math.log(1+(n-df[t]+.5)/(df[t]+.5)) for t in sorted(set(tokens(q)))}
    out={}
    for k,f in fs.items():
        b=1.2*(.25+.75*sum(f.values())/avg)
        score=sum(v*2.2*f[t]/(f[t]+b) for t,v in weights.items() if t in f)
        if score:out[k]=score
    return out
def ranked(index,q,client,typ='metric',scope=None):
    docs=index['corpus']['docs']
    keys=[k for k,d in docs.items() if d['type']==typ and (scope is None or k in scope)]
    if not keys:return {}
    local=LEX.submit(bm,index,keys,q)
    vv=client.call('embeddings',[q])
    ds={k:sum(x*y for x,y in zip(vv[0],index['vectors'][k])) for k in keys} if vv else {}
    bs=local.result();a=order(bs)[:10];b=order(ds)[:10]
    scores={k:sum(1/(61+l.index(k)) for l in (a,b) if k in l) for k in set(a+b)}
    fusion=order(scores)
    return dict(bm25=a,dense=b,rrf=fusion,details={k:dict(bm25=a.index(k)+1 if k in a else None,dense=b.index(k)+1 if k in b else None,lex=bs.get(k),cosine=ds.get(k),rrf=scores[k],rank=i+1,dedup=k in a and k in b) for i,k in enumerate(fusion)})
def rerank(index,q,pool,client):
    if len(pool)<2:return pool,{}
    result=client.call('rerank',[index['corpus']['docs'][k]['text'] for k in pool],q)
    if not result:return pool,{}
    scores=dict(zip(pool,result))
    return sorted(pool,key=lambda k:-scores[k]),scores
def constrain(raw,f,docs):
    s=f['s'];allowed=[];excluded={}
    for k in raw:
        d=docs[k];reason=None
        if f['ids'] and d['topic']=='overview':reason='single_manager'
        elif '全国' in s and not f['ids'] and not re.search('投管|机构|排名',s) and d['topic']!='overview':reason='national'
        elif f['relation']=='环比' and k in ('yoy_pct','yoy_wan'):reason='previous_quarter'
        elif f['relation']=='同比' and k in ('qoq_pct','delta_wan'):reason='previous_year'
        elif f['unit']=='pct' and k in ('delta_wan','yoy_wan','assets_wan'):reason='rate'
        elif f['unit']=='money' and k in ('share_pct','yoy_pct','qoq_pct'):reason='money'
        elif '近三年累计' in s and k=='ytd' or '当年' in s and k=='roll3':reason='period'
        elif re.search('纳入|入样|样本',s) and k in ('assets_wan','portfolio_count'):reason='sample'
        elif len(f['ids'])==2 and k=='vs_median_pp':reason='ordered_pair'
        if reason:excluded[k]=reason
        else:allowed.append(k)
    return allowed,excluded
