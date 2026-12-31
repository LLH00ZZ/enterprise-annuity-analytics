"""Independent scoring and selection, including the no-model shape-only controls."""
from .role_probe import *
from .probe_cases import PROMPTS,cases
import itertools
def template(role,q):
    if role=='chart':
        cols=q['列']
        rows=q['数据']
        # auto chooses first value column, break at YTD discontinuity or change in reporting basis
        names=len({s[0] for s in rows})
        time='季' in cols and ('季度' in cols or '报告季' in cols)
        typ='card' if len(rows)==1 else ('heat' if len(rows)>names and names>6 else 'line') if time else 'bar'
        return dict(type=typ,fields=['a'],breaks='basis' if '口径' in cols else 'none')
    if role=='deck':
        pages=[]
        for row in q['历史']:
            if not row['status'] in ('有效','无AI解读但数据已核验'):continue
            value=row['data']
            layout=('summary' if not isinstance(value,list) else 'table' if len(value)>10 else 'trend' if '季' in row['topic'] else 'compare')
            pages.append(dict(id=row['id'],layout=layout))
        return dict(pages=pages)
    return {}
def validity(role,v,q):
    if type(v)!=dict:return False
    if role=='chart':
        return set(v)=={'type','fields','breaks'} and v['type'] in ('card','line','heat','bar','small','scatter','table') and v['breaks'] in ('none','year','basis','missing') and type(v['fields'])==list and 0<len(v['fields'])<=3 and all(type(t)==str and t in ('a','b','c') and t in q['列'] for t in v['fields'])
    if role=='deck':
        ids={r['id'] for r in q['历史'] if r['status'] in ('有效','无AI解读但数据已核验')}
        return set(v)=={'pages'} and type(v['pages'])==list and all(type(g)==dict and set(g)=={'id','layout'} and type(g['id'])==str and g['id'] in ids and g['layout'] in ('trend','compare','summary','table') for g in v['pages']) and len({g['id'] for g in v['pages']})==len(v['pages'])==len(ids)
    return set(v)=={'ids','time','route','metrics'} and type(v['ids'])==list and type(v['metrics'])==list and v['route'] in ('query','reject','clarify','explain')
def grade(role,v,q,target):
    ok=validity(role,v,q)
    val=ok and v==target
    pts=0
    if ok:
        if role=='chart':
            bound=v['fields']==target['fields'] and v['breaks']==target['breaks']
            pts=40*bound+25*(v['type']==target['type'])+20*val
        elif role=='deck':
            a=[t['id'] for t in v['pages']];b=[t['id'] for t in target['pages']]
            pts=40+20*(set(a)==set(b))+15*(a==b)+15*val
        else:
            pts=40*(v['ids']==target['ids'] and v['time']==target['time'] and v['metrics']==target['metrics'])+25*val+20*(v['route']==target['route'])
    return dict(valid=ok,exact=val,points=pts)
def audit(dest,stage):
    items=cases()
    rows=readrows(dest/(stage+'.jsonl'))
    if stage=='development':
        rows+=readrows(dest/'control.jsonl')
        eligible=json.loads((dest/'candidates.json').read_text('utf8'))
        if 'deepseek-v4-flash' not in eligible['plan']:eligible['plan'].append('deepseek-v4-flash')
    else:eligible=json.loads((dest/'lock.json').read_text('utf8'))['finalists']
    assert len(rows)==len(set(r['id'] for r in rows))==sum(len(items[k])*(2 if stage=='development' else 1)*len(v) for k,v in eligible.items()),len(rows)
    for role in ('chart','deck'):
        for idx,(question,_) in enumerate(items[role]):
            if (idx<len(items[role])*2//3)!=(stage=='development'):continue
            for rep in range(3):
                rows.append(dict(role=role,idx=idx,rep=rep,model='template',ms=0,result=template(role,question)))
    for r in rows:
        q,t=items[r['role']][r['idx']]
        r.update(grade(r['role'],r.get('result'),q,t))
    by={}
    for role,model in sorted({(r['role'],r['model']) for r in rows}):
        group=[r for r in rows if r['role']==role and r['model']==model]
        n=len(group)
        times=sorted(r['ms'] for r in group)
        consistent=sum(all(r['exact'] for r in group if r['idx']==k) for k in {r['idx'] for r in group})
        strict=sum(r['valid'] for r in group)
        s=5 if role=='deck' else 10
        p95=times[math.ceil(.95*n)-1]
        score=round(sum(r['points'] for r in group)/n+s*consistent*3/n+5*max(0,1-p95/9000),2)
        item=dict(name=model,trials=n,valid=strict,exact=sum(r['exact'] for r in group),stable=consistent,
            p50=int(statistics.median(times)),p95=p95,errors=sum('error' in r for r in group),tokens=sum(r.get('tokens') or 0 for r in group),score=score)
        by.setdefault(role,[]).append(item)
    for group in by.values():group.sort(key=lambda r:(-r['score'],-r['stable'],r['p95']))
    save(dest/(stage+'_scores.json'),by)
    save(dest/(stage+'_items.json'),rows)
    print(pack(by))
    return by
def lock(dest):
    results=audit(dest,'development')
    chosen={}
    for k,group in results.items():
        ordered=[x for x in group if x['name']!='template']
        chosen[k]=[x['name'] for x in ordered[:2]]
    doc=dict(dev_hash=digest(dest/'development.jsonl'),input_hash=digest(dest/'frozen.json'),finalists=chosen)
    if (dest/'lock.json').exists():assert json.loads((dest/'lock.json').read_text('utf8'))==doc
    else:save(dest/'lock.json',doc)
    print('Locked',chosen)
if __name__=='__main__':
    dest=OUT/'probes'/sys.argv[1]
    if sys.argv[2]=='lock':lock(dest)
    else:audit(dest,'holdout')
