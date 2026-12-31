"""内部 Embedding/Reranker 能力摸底。仅发送脚本生成的公开业务短句。"""
import argparse, sys, os, re, json, time, math, hashlib, statistics, random
from pathlib import Path
from datetime import datetime
from collections import Counter
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
OLDER=HERE.parent/'query'
KNOW=OLDER/'knowledge'
OUT=HERE/'results'
TMP=HERE/'.tmp'
for d in [OUT,TMP]:d.mkdir(exist_ok=True)
os.environ['TMP']=os.environ['TEMP']=str(TMP)
sys.path.insert(0,str(ROOT.parent/'environment'/'checks'))
import requests
from local_config import load_config
from check import build_request
from api_test import post
MODELS={'embeddings':'EFundGPT-emb-qwen3-0.6b','rerank':'EFundGPT-reranker'}
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,x):
    tmp=p.with_suffix('.part')
    tmp.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
    tmp.replace(p)
def sha(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def check(ok,code):
    if not ok:raise ValueError(code)
def norm(v):return math.sqrt(sum(x*x for x in v))
def cosine(a,b):
    check(len(a)==len(b),'dimension')
    return sum(x*y for x,y in zip(a,b))/(norm(a)*norm(b))
def finite(x):return type(x) in (float,int) and math.isfinite(x)
class API:
    def __init__(self):
        self.cfg=load_config()
        self.header=build_request(self.cfg).headers
        self.logs=[]
    def send(self,task,inputs,key,q=None):
        check(task in MODELS,'task')
        body={'model':MODELS[task]}
        if task=='embeddings':body['input']=inputs
        else:body.update(query=q,documents=inputs)
        entry=dict(task=task,key=key,n=len(inputs),input_sha=sha(body),at=datetime.now().astimezone().isoformat(timespec='seconds'))
        self.logs.append(entry)
        t=time.perf_counter()
        try:
            headers={k:v for k,v in self.header.items() if k.lower() in ('efunds-user-name','efunds-source','authorization')}
            req=requests.Request('POST',self.cfg['ANNUITY_BASE_URL'].rstrip('/')+'/'+task,headers=headers,json=body).prepare()
            status,raw=post(req)
            entry['http']=status
            if status!=200:raise ValueError('http_'+str(status))
            obj=json.loads(raw)
            tokens=(obj.get('usage') or {}).get('total_tokens')
            if type(tokens)==int:entry['tokens']=tokens
            rows=obj['data' if task=='embeddings' else 'results']
            idx=[r['index'] for r in rows]
            check(all(type(i)==int for i in idx) and sorted(idx)==list(range(len(inputs))),'index_or_size')
            rows=sorted(rows,key=lambda x:x['index'])
            if task=='embeddings':
                vectors=[z['embedding'] for z in rows]
                check(len({len(x) for x in vectors})==1 and all(all(map(finite,x)) and norm(x)>0 for x in vectors),'vector')
                entry.update(dimension=len(vectors[0]),ok=True)
                return vectors
            scores=[r['relevance_score'] for r in rows]
            check(all(map(finite,scores)),'score')
            for i,r in enumerate(rows):
                if isinstance(r.get('document'),dict) and 'text' in r['document']:
                    check(r['document']['text']==inputs[i],'doc_mismatch')
            entry.update(ok=True)
            return scores
        except Exception as e:
            code=str(e)
            entry['error']=code if re.fullmatch('http_[0-9]+|index_or_size|score|doc_mismatch|vector',code) else type(e).__name__
            raise RuntimeError(entry['error']) from None
        finally:
            entry['ms']=round(1000*(time.perf_counter()-t),1)
def smoke():
    api=API()
    docs=['投管人管理规模，全部组合的期末资产金额。','当年累计收益率，从本年初至报告季末。','全国参加企业年金的职工人数。','近三年累计收益率，滚动三年区间。']
    query='招商基金从今年年初到季末的回报率是多少？'
    result=dict(question=query,documents=docs,requests=api.logs)
    for task in MODELS:
        try:
            if task=='embeddings':
                batch=api.send(task,[query,*docs,query],'batch')
                single=api.send(task,[query],'single')[0]
                result[task]=dict(dim=len(single),norm=round(norm(single),6),
                    duplicate=round(cosine(batch[0],batch[-1]),8),across_requests=round(cosine(batch[0],single),8),
                    cosine=[round(cosine(single,v),6) for v in batch[1:-1]])
            else:
                score=api.send(task,docs,'standard',query)
                perm=api.send(task,docs[::-1],'reverse',query)[::-1]
                result[task]=dict(scores=score,reversed_scores=perm,top=score.index(max(score)),reverse_top=perm.index(max(perm)))
        except RuntimeError as e:result[task]={'error':str(e)}
        save(OUT/'smoke.json',result)
        print(task,result[task],flush=True)
    print([(x['key'],x.get('http'),x['ms']) for x in api.logs])


from retrieval_cases import fixtures
def tokens(text):
    parts=re.findall(r'[\u4e00-\u9fff]+|[a-z]+|\d+(?:\.\d+)?',text.lower())
    words=[]
    for t in parts:
        if '\u4e00'<=t[0]<='\u9fff':
            words.extend(t)
            words.extend(t[i:i+2] for i in range(len(t)-1))
        else:words.append(t)
    return words

def bm25(docs,query):
    fs={k:Counter(tokens(t)) for k,t in docs.items()}
    df=Counter(t for f in fs.values() for t in f)
    n=len(fs);avg=sum(sum(f.values()) for f in fs.values())/n
    k1,b=1.2,.75
    weights={t:math.log(1+(n-df[t]+.5)/(df[t]+.5)) for t in set(tokens(query))}
    def score(f):
        bias=k1*(1-b+b*sum(f.values())/avg)
        return sum(v*(k1+1)*f[t]/(f[t]+bias) for t,v in weights.items() if f[t])
    vals={k:score(f) for k,f in fs.items()}
    return {k:v for k,v in vals.items() if v>0}

def order(scores):
    return sorted(scores,key=lambda key:(-scores[key],key))
def rrf(*lists):
    scores=Counter()
    for ranked in lists:
        for i,k in enumerate(ranked[:10],1):scores[k]+=1/(60+i)
    return order(scores)
def measure(rows):
    pos=[r for r in rows if r['target']]
    def metrics(xs,k):
        a=[x['ranks'].get(k,0) for x in xs]
        return {'n':len(a),**{'hit'+str(i):sum(0<v<=i for v in a) for i in (1,3,6)},
          'mrr6':round(sum(1/v for v in a if 0<v<=6)/len(a),4)}
    return {kind:{k:metrics([r for r in pos if kind=='all' or r['kind']==kind],k)
                   for k in pos[0]['ranks']} for kind in ('all','规范','口语')}
def perf(logs):
    metrics={}
    for task in MODELS:
        batch=[x for x in logs if x['task']==task]
        ms=sorted(x['ms'] for x in batch if x.get('ok'))
        metrics[task]=dict(n=len(batch),passed=len(ms),p50=round(statistics.median(ms),1) if ms else None,
             p95=ms[math.ceil(.95*len(ms))-1] if ms else None,reported_tokens=sum(x.get('tokens',0) for x in batch),
             usage_count=sum('tokens' in x for x in batch),sizes=sorted(set(x['n'] for x in batch)))
    return metrics
def search(live=False,tag='run1'):
    check(re.fullmatch(r'[a-zA-Z0-9_-]{1,24}',tag),'tag')
    out=OUT/tag;out.mkdir(exist_ok=True)
    docs,cases=fixtures()
    examples=load(KNOW/'sql_examples.json')
    check(not {e['question'] for e in examples}&{x['text'] for x in cases},'duplicate_examples')
    extra={f"SQL{i:02}":x['question'] for i,x in enumerate(examples)}
    profile=sha([docs,cases,extra,MODELS,'bm25-1.2-.75-rrf60-10-6-v1'])
    manifest=out/'inputs.json'
    if manifest.exists():check(load(manifest)['sha']==profile,'changed_inputs_choose_new_run')
    else:
        check(live,'no_record')
        save(manifest,dict(sha=profile,models=MODELS,docs=docs,cases=cases,sql_questions=extra))
    journal=out/'calls.json'
    logs=load(journal) if journal.exists() else []
    api=API() if live else None
    def call(task,inputs,key,query=None):
        if not api:raise RuntimeError('missing_live_record')
        try:return api.send(task,inputs,key,query)
        finally:
            logs.append(api.logs[-1]);save(journal,logs)
    # 不保存长向量。只保存复核召回所需的余弦分和精排分。
    pairs=out/'similarity.json'
    if not pairs.exists():
        embeddings={}
        for name,items in [('doc',docs),('question',{x['id']:x['text'] for x in cases}),('examples',extra)]:
            keys=list(items)
            for i in range(0,len(keys),8):
                sub=keys[i:i+8]
                v=call('embeddings',[items[k] for k in sub],name+str(i))
                embeddings.update(zip(sub,v))
        check(len({len(v) for v in embeddings.values()})==1,'mixed_model')
        sims={c['id']:{k:round(cosine(embeddings[c['id']],embeddings[k]),9) for k in [*docs,*extra]} for c in cases}
        save(pairs,sims)
    sims=load(pairs)
    results=out/'rerank.json'
    reranked=load(results) if results.exists() else {}
    def rank(corpus,c,code):
        key=code+c['id']
        dense=order({k:sims[c['id']][k] for k in corpus})
        lexical=order(bm25(corpus,c['text']))
        blend=rrf(lexical,dense)
        sample=blend[:6]
        if key not in reranked:
            scores=call('rerank',[corpus[k] for k in sample],key,c['text'])
            reranked[key]=dict(zip(sample,scores))
            save(results,reranked)
            if len(reranked)%10==0:print('完成精排',len(reranked),flush=True)
        check(list(reranked[key])==sample,'candidate_change')
        return dict(bm25=lexical,embedding=dense,rrf=blend,rerank=order(reranked[key]))
    def row(c,orders,targets,code):
        ranks={k:next((i for i,x in enumerate(a,1) if x in targets),0) for k,a in orders.items()}
        return dict(c,ranks=ranks,top={k:a[:6] for k,a in orders.items()},best_score=max(reranked[code+c['id']].values()))
    rows=[row(c,rank(docs,c,'card-'),{c['target']},'card-') for c in cases]
    # 2.9 真实示例对照。用同一业务目标的模板族作相关性标签，日期和机构可替换。
    def family(x):
        p=x['filters']
        if p['topic']=='performance':return 'ytd' if p['kind']=='YTD' else 'roll3'
        if p.get('limit'):return 'scale_top'
        if 'cut' in p:return 'scale_cut'
        return p['metric']
    labels={k:family(x) for k,x in zip(extra,examples)}
    exrows=[]
    for c in cases:
        if c['target'] not in labels.values():continue
        targets={k for k,y in labels.items() if y==c['target']}
        exrows.append(row(c,rank(extra,c,'sql-'),targets,'sql-'))
    summary=dict(profile=profile,metrics=measure(rows),sql_metrics=measure(exrows),timing=perf(logs))
    save(out/'cards.json',rows)
    save(out/'sql.json',exrows)
    save(out/'summary.json',summary)
    print(json.dumps(summary,ensure_ascii=False))
    return rows,exrows
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live',action='store_true')
    parser.add_argument('--smoke',action='store_true')
    parser.add_argument('--tag',default='run1')
    a=parser.parse_args()
    if a.smoke:
        if a.live:smoke()
        else:print(load(OUT/'smoke.json'))
    else:search(a.live,a.tag)

