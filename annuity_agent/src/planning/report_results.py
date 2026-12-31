"""Self-contained report. The test answers and insight sentences are never regenerated."""
from pathlib import Path
import json,math,statistics,html,collections,hashlib
from .coordinator import LOG
OUT=LOG.parent
def read(file):return json.loads((OUT/file).read_text('utf8'))
def metric(arr,p):
    return sorted(arr)[max(0,math.ceil(len(arr)*p)-1)] if arr else None
def summarize(rows):
    turns=[t for r in rows for t in r['turns']]
    eligible=[t for t in turns if t.get('analysis')]
    ready=[t for t in eligible if t['analysis']['analysis_status']=='ready']
    judged=[t for t in turns if t.get('expected',{}).get('metrics')]
    tools=[t for t in turns if t.get('expected',{}).get('tool')]
    parallel=[t for t in turns if t.get('expected',{}).get('parallel')]
    def correct(items,errors):return sum(not set(t['errors']).intersection(errors) for t in items)
    return dict(total=len(rows),passed=sum(x['ok'] for x in rows),turns=len(turns),turns_pass=sum(not t['errors'] for t in turns),
        data_errors=sum(any(not e.startswith('analysis:') for e in t['errors']) for t in turns),
        ai=len(eligible),ready=len(ready),first=sum(t.get('stats',{}).get('attempt')==1 for t in ready),
        retried=sum(t.get('stats',{}).get('attempt')==2 for t in eligible),expected_queries=len(judged),
        correct_roles=correct(judged,{'actors','date','tasks'}),tool=len(tools),hits=sum(t['trace'].get('selected') in t['expected']['metrics'] for t in tools),
        extra=sum(t['trace'].get('attempted',False) and not t.get('expected',{}).get('tool') for t in turns),
        model_tools=sum((t['trace'].get('proposal') or {}).get('route') in ('retrieve','knowledge') for t in tools),
        clarifications=sum(t.get('expected',{}).get('status')=='need_clarification' for t in turns),
        correct_clarifications=sum(t.get('expected',{}).get('status')=='need_clarification' and t['status']=='need_clarification' for t in turns),
        unexpected_clarifications=sum(t.get('expected',{}).get('status')=='ok' and t['status']=='need_clarification' for t in turns),
        parallel=len(parallel),overlap=sum(bool(t['trace'].get('sql_overlap')) for t in parallel),
        median_ms=metric([t.get('first_ms',0) for t in turns],.5),p95_ms=metric([t.get('first_ms',0) for t in turns],.95),
        total_p95_ms=metric([t.get('total_ms',0) for t in turns],.95),
        token_usage=sum(sum((e.get('tokens') or 0) for e in [*t['trace']['events'],*[e for b in t['trace']['batches'] for e in b['events']],t.get('stats',{}),t.get('stats',{}).get('first_attempt',{})]) for t in turns))
def main():
    demo=read('live-demo.json');all_tests=read('live-final.json') if (OUT/'live-final.json').exists() else read('live-all.json')
    assert all_tests.get('sources') and demo['db']==all_tests['db'] and demo['live'] and all_tests['live']
    rows=all_tests['scenarios']
    sets={'演示问答':demo['scenarios'],'联网开发':[r for r in rows if r['id'].startswith('dev')],'联网保留':[r for r in rows if r['id'].startswith('reserved')],'离线场景':read('offline-all.json')['scenarios']}
    regression=read('regression.json')
    sets['历史回归']=[dict(id=t['id'],category=t['split'],turns=[dict(t,analysis=None,groups=[],warnings=[],oracle=[])],ok=not t['errors']) for t in regression]
    stats={k:summarize(v) for k,v in list(sets.items())[:4]}
    stats['联网全量']=summarize(rows)
    sets['联网全量']=rows
    stats['历史回归']=dict(passed=sum(not t['errors'] for t in regression),total=len(regression))
    for label,name in [('口语复测','live-repeat.json'),('口语修正前','live-repeat-before.json'),('消歧修正前','live-demo-before-clarification.json'),('补充校验前全量','live-pre-guard.json')]:
        if (OUT/name).exists():
            sets[label]=read(name)['scenarios']
            stats[label]=summarize(sets[label])
    if (OUT/'live-recheck.json').exists():
        sets['重试专项']=read('live-recheck.json')['scenarios']
        stats['重试专项']=summarize(sets['重试专项'])
    for label,file in [('首轮开发','live-dev.json'),('调整前全量','live-initial.json'),('重试调整前','live-all.json')]:
        tests=read(file)['scenarios']
        stats[label]=summarize(tests)
        sets[label]=[x for x in tests if not x['ok']]
    for label,path in [('名册核验','name-check.json'),('名称修正前','name-check-before.json')]:
        if not (OUT/path).exists():continue
        check=read(path)
        stats[label]=dict(passed=check['passed'],total=check['total'])
        sets[label]=[]
        for i,r in enumerate(check['rows'],1):
            turn=dict(question=r['question'],answer=r['answer'],status=r['status'],warnings=[],groups=[],analysis=None,oracle=[dict(expected=r['expected'],returned=r['returned'])],trace=dict(owner='program',main_queries=r.get('main')),errors=[] if r['passed'] else ['机构映射不符合预期'])
            sets[label].append(dict(id=f'M-{i:03d}',category='、'.join(r['expected']) or '名单外或别名未生效',turns=[turn],ok=r['passed']))
    (OUT/'summary.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2),'utf8')
    def simplify(t):
        tr=t['trace'];a=t.get('analysis') or {};st=t.get('stats',{})
        # Only public fields used by the result viewer, no API headers, identifiers or local locations.
        return dict(q=t['question'],a=t['answer'],status=t['status'],issues=t['errors'],claims=a.get('claims',[]),limits=a.get('limitations',[]),ai=a.get('analysis_status'),attempt=st.get('attempt'),warnings=t.get('warnings',[]),oracle=t.get('oracle',[]),first=t.get('first_ms'),elapsed=t.get('total_ms'),
                    sources=[{k:x[k] for k in ('record_id','report_id','field_name','page','table_no','row_no','col_no','raw_text','unit_raw')} for g in t.get('groups',[]) for x in g['sources']],
                    initial=(st.get('first_attempt') or {}).get('failure'),trace={k:v for k,v in tr.items() if k not in ('claim_sources','claim')},stats={k:v for k,v in st.items() if k in ('model','schema','attempt','ms','model_ms','verify_ms','tokens','failure','calls')})
    data={k:[dict(id=r['id'],label=r['category'],ok=r['ok'],turns=[simplify(t) for t in r['turns']]) for r in group] for k,group in sets.items()}
    s=Path(__file__).with_name('results.html').read_text('utf8')
    payload=json.dumps(dict(sets=data,stats=stats),ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    (OUT/'index.html').write_text(s.replace('/*DATA*/null',payload),'utf8')
    print(json.dumps(stats['联网全量'],ensure_ascii=False))
if __name__=='__main__':main()
