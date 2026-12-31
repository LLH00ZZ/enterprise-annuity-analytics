"""Paired repeat statistics. Answers never judged by another LLM."""
from .field_run import DIR,SHA,json,C,hashlib,digest
from collections import Counter,defaultdict
from statistics import median
from math import ceil

def read(name):
    return json.loads((DIR/(name+'.json')).read_text('utf8'))
def outcome(r):
    return json.dumps([r['status'],sorted(r['result'],key=lambda g:g[0])],sort_keys=True,ensure_ascii=False)
def collect(rows,by):
    d=defaultdict(list)
    for x in rows:d[by(x)].append(x)
    return d
def stats(rows):
    qs=collect(rows,lambda r:r['id'])
    ok=lambda r:not r['errors']
    dialogs=collect(rows,lambda r:r['id'].split('-')[0])
    seq=collect(rows,lambda r:(r['id'].split('-')[0],r['rep']))
    first=Counter()
    for group in seq.values():
        fail=next((r for r in group if r['errors']),None)
        if fail:first[fail['id'][-1]]+=1
    agree=sum(len(set(map(outcome,v)))==1 for v in qs.values())
    stable=sum(all(map(ok,v)) for v in qs.values())
    fail=sum(not any(map(ok,v)) for v in qs.values())
    times=sorted(r['ms'] for r in rows)
    return dict(n=len(rows),passed=sum(map(ok,rows)),reps=[sum(ok(r) for r in rows if r['rep']==i) for i in (1,2,3)],
        per=len(qs),all_pass=stable,all_fail=fail,mixed=len(qs)-stable-fail,agree=agree,
        dialog_n=len(seq),dialog_ok=sum(all(map(ok,v)) for v in seq.values()),
        groups=len(dialogs),groups_ok=sum(all(map(ok,v)) for v in dialogs.values()),
        bad_ok=sum(not ok(r) and r['status']=='ok' for r in rows),
        blocked=sum(not ok(r) and r['status']!='ok' for r in rows),
        stop=sum(not r['expected'] for r in rows),stop_ok=sum(not r['expected'] and ok(r) for r in rows),
        first=dict(first),later=len(rows)-sum(map(ok,rows))-sum(first.values()),p50=median(times),p95=times[ceil(.95*len(times))-1],
        model_calls=sum(len(r['trace']['events']) for r in rows),
        model_errors=sum(bool(e.get('error')) for r in rows for e in r['trace']['events']))
def results(labels,cold=False):
    stem='unseen_questions' if cold else 'questions'
    q=read(stem)
    sig='dcf60f53f1e1c373a8ea860989a7e39f5242dd90dc81dc5b537a69b1c8cdcbb0' if cold else SHA
    assert hashlib.sha256((DIR/(stem+'.json')).read_bytes()).hexdigest()==sig
    assert q['db']==C.digest(C.DB)
    allrows=[]
    for label in labels:
        data=read(label)
        assert data['db']==q['db'] and data['sha']==sig and data['live']
        rows=data['rows']
        assert len(rows)==q['count']*3
        assert [(r['id'],r['rep'],r['question'],r['expected']) for r in rows]==[(c['id']+'-'+str(i+1),j,t['question'],t['expect']) for j in (1,2,3) for c in q['cases'] for i,t in enumerate(c['turns'])]
        allrows.append(rows)
    assert data['src']==digest()
    parts={'全部':lambda r:True,'开发':lambda r:r['split']=='dev','预留':lambda r:r['split']=='reserve','首问':lambda r:r['id'].endswith('-1'),'追问':lambda r:not r['id'].endswith('-1')}
    if cold:
        del parts['开发'],parts['预留']
    for c in q['cases']:parts[c['cat']]=lambda r,k=c['cat']:r['cat']==k
    scores={k:[stats(list(filter(f,rows))) for rows in allrows] for k,f in parts.items()}
    return q,scores,allrows
def main(cold=False):
    labels=['unseen'] if cold else ['baseline','candidate','release']
    q,scores,allrows=results(labels,cold)
    def save(path,obj):
        (DIR/path).write_text(json.dumps(obj,ensure_ascii=False,indent=2),'utf8')
    save('unseen_scores.json' if cold else 'scores.json',scores)
    for k in ['全部']:print(k,scores[k])
    for k in scores:print(k,[(s['passed'],s['n'],s['all_pass'],s['per'],s['agree']) for s in scores[k]])
    data=[collect(rows,lambda r:r['id']) for rows in allrows]
    for c in q['cases']:
        for i,t in enumerate(c['turns']):
            t['id']=c['id']+'-'+str(i+1)
            t['rounds']=[[dict(answer=r['answer'],status=r['status'],errors=r['errors'],ms=r['ms'],
                facts={k:r['trace'].get(k) for k in ('anchor','owner','action','route','rewrite','edit','edit_retry','main_queries','events') if k in r['trace']},filters=r['filters']) for r in d[t['id']]] for d in data]
            t['agree']=[len({outcome(r) for r in d[t['id']]})==1 for d in data]
    tpl=__import__('pathlib').Path(__file__).with_name('field_view.html').read_text('utf8')
    (DIR/('unseen.html' if cold else 'index.html')).write_text(tpl.replace('%%DATA%%',json.dumps(dict(scores=scores,cases=q['cases'],cold=cold),ensure_ascii=False).replace('<','\\u003c')),'utf8')
if __name__=='__main__':
    main()
    main(True)
