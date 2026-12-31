"""Report paired and public suites separately; never replace a failure with a retry."""
from .audit213 import OUT,C
from .bench213 import code_id,load
from .field_report import stats,outcome
from collections import Counter,defaultdict
import json
from pathlib import Path
def summary(rows):
    s=stats(rows)
    s['reps']=[sum(not r['errors'] for r in rows if r['rep']==i) for i in sorted(set(r['rep'] for r in rows))]
    s['events']=dict(Counter(e['stage'] for r in rows for e in r['trace']['events']))
    s['network_errors']=sum(e.get('http')!=200 for r in rows for e in r['trace']['events'])
    s['retry']=sum('validation_errors' in r['trace'] for r in rows)
    s['tools']=sum(r['trace'].get('attempted',False) for r in rows)
    return s
def report():
    html=Path(__file__).with_name('v213_view.html').read_text('utf8')
    scores={};groups={}
    for key,name,prefix,version in [('主集','accept','G','unified'),('原独立','accept','U','unified'),('早期题','archive','C','unified'),('核心五遍','priority','','unified'),('新题旧版','paired','B','legacy'),('新题新版','paired','B','unified')]:
        data=json.loads((OUT/(name+'.json')).read_text('utf8'))
        assert data['code']==code_id() and data['db']==C.digest(C.DB)
        rows=[r for r in data['rows'] if r['strategy']==version and r['id'].startswith(prefix)]
        expected={c['id']+'-'+str(i+1):t for k in data['suites'].split(',') for c in load(k) if c['id'].startswith(prefix) for i,t in enumerate(c['turns'])}
        assert Counter(r['id'] for r in rows)==Counter({k:data['repeats'] for k in expected})
        scores[key]={k:summary(v) for k,v in [('all',rows),('first',[r for r in rows if r['id'].endswith('-1')]),('follow',[r for r in rows if not r['id'].endswith('-1')])]}
        print(key,{k:v for k,v in scores[key]['all'].items() if k not in ('events','first')})
        small=defaultdict(list)
        for r in rows:
            assert expected[r['id']]['question']==r['question'] and expected[r['id']]['expect']==r['expected']
            t=r['trace']
            little={k:t.get(k) for k in ('anchor','proposal','validation_errors','verified','rewrite','receipt','commit','main_queries','reused','attempted','sql_overlap','events') if k in t}
            small[r['id'].split('-')[0]].append({**{k:r[k] for k in ('rep','question','id','cat','expected','answer','status','errors','ms','filters')},'trace':little})
        groups[key]=small
    (OUT/'scores.json').write_text(json.dumps(scores,ensure_ascii=False,indent=2),'utf8')
    content=json.dumps(dict(scores=scores,groups=groups),ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    (OUT/'index.html').write_text(html.replace('%%DATA%%',content),'utf8')
if __name__=='__main__':report()
