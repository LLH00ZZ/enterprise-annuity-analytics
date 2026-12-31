"""离线检查 2.9 规则入口、结果稳定性、候选覆盖和精排成败。"""
from retrieval_probe import *
sys.path.insert(0,str(OLDER))
from intent import parse,Clarify
from engine import compile_sql,route
os.environ['TMP']=os.environ['TEMP']=str(TMP)

def baseline():
    meta=load(KNOW/'manifest.json')
    names=load(KNOW/'aliases.json')
    docs,cases=fixtures()
    examples=load(KNOW/'sql_examples.json')
    def family(p):
        if p['topic']=='performance':
            if p.get('kind')=='YTD':return 'ytd'
            if p.get('kind')=='ROLL3_CUM':return 'roll3'
        if 'cut' in p:return 'scale_cut'
        if p.get('limit'):return 'scale_top'
        return p['metric']
    test=[]
    for c in cases:
        obj=dict(c)
        try:
            p=parse(c['text'],meta,names)
            obj.update(status='ready',plan=p,route=route(p))
            if route(p) in ('sql','combined'):
                _,params,view,*_=compile_sql(p)
                # 与 model.prepare 同一原则。原函数不返回检索结果，单独保存候选。
                choices=[x for x in examples if x['view']==view and x['params']!=params]
                chosen=min(choices,key=lambda x:len(set(x['params'])^set(params)),default=None)
                if chosen:obj.update(sample=chosen['question'],family=family(chosen['filters']))
        except Clarify as e:obj.update(status=e.status,answer=e.msg)
        test.append(obj)
    return test

def audit(tag):
    folder=OUT/tag
    cards,examples=search(False,tag)
    calls=load(folder/'calls.json')
    check(all(x['ok'] and x['http']==200 for x in calls),'bad call')
    check(len(set(r['key'] for r in calls))==len(calls),'repeated request')
    check(all(x['dimension']==1024 for x in calls if x['task']=='embeddings'),'dim')
    for r in cards+examples:
        check(set(r['top']['rrf'])==set(r['top']['rerank']) and len(r['top']['rrf'])==6,'mix')
        check((0<r['ranks']['rrf']<=6)==bool(r['ranks']['rerank']),'invariant')
    result={'rule29':baseline()}
    result['rule_counts']={t:dict(Counter(r['status'] for r in result['rule29'] if r['kind']==t)) for t in ['规范','口语']}
    for k,rows in [('cards',cards),('sql',examples)]:
        pos=[r for r in rows if r['target']]
        result[k]={
          'fixed':[r['id'] for r in pos if r['ranks']['rerank']==1 and r['ranks']['rrf']!=1],
          'hurt':[r['id'] for r in pos if r['ranks']['rerank']!=1 and r['ranks']['rrf']==1],
          'out_of_pool':[r['id'] for r in pos if not r['ranks']['rerank']],
          'failed':[r['id'] for r in pos if r['ranks']['rerank']!=1],
          'union10':sum(1 for r in pos if 0<r['ranks']['embedding']<=10 or 0<r['ranks']['bm25']<=10)}
    neg=[x for x in cards if not x['target']]
    result['negative_scores']={x['id']:[x['top']['rerank'][0],x['best_score']] for x in neg}
    result['score_ranges']={label:[min(xs),max(xs)] for label,xs in {
        'hit':[r['best_score'] for r in cards if r['ranks']['rerank']==1],
        'miss':[r['best_score'] for r in cards if r['target'] and r['ranks']['rerank']!=1],
        'negative':[r['best_score'] for r in neg]}.items() if xs}
    # 只在 2.9 实际会使用 SQL 示例的请求上评估旧示例选择器。其余不充作检索失败。
    applicable=[r for r in result['rule29'] if 'family' in r and r['id'] in {x['id'] for x in examples}]
    result['actual_sql_examples']=[(r['id'],r['target'],r['family']) for r in applicable]
    result['applicable']={k:sum(r['id'] in {a['id'] for a in applicable} and r['ranks'][k]==1 for r in examples) for k in ['bm25','embedding','rrf','rerank']}
    result['applicable'].update(n=len(applicable),current=sum(r['target']==r['family'] for r in applicable))
    save(folder/'audit.json',result)
    print(json.dumps({k:v for k,v in result.items() if k!='rule29'},ensure_ascii=False))
    for r in cards:
        if r['target'] and (r['ranks']['rerank']!=1 or r['id'] in result['cards']['fixed'][:3]):
            print(r['id'],r['text'],r['target'],r['top']['rrf'][:2],r['top']['rerank'][:2],round(r['best_score'],5))
if __name__=='__main__':audit(sys.argv[1] if len(sys.argv)>1 else 'run1')
