"""Rebuild the 3.2 acceptance summary from saved calls and the local business release."""
from test32_live import ad, HERE, OUT, QUERIES, books, json, gateway
import statistics, math, hashlib

def load(file):
    return json.loads((OUT/file).read_text(encoding='utf8'))
def rows(path):
    return [json.loads(line) for line in path.read_text(encoding='utf8').splitlines() if line.strip()]

def build():
    unit=load('unit.json')
    assert not unit['errors'] and not unit['failures']
    run=load('paired.json')['summary']
    assert run['pairs']==210
    edge=load('edge-live.json')
    assert not edge['errors'] and edge['results'][-1]['reset_during_analysis']
    assert not load('edge-offline.json')['errors']
    start=load('launcher.json')
    assert [x['status'] for x in start['checks']]==['ready','ready','skipped']
    models={x['number']:x for x in rows(OUT/'model.jsonl')}
    assert set(models)==set(range(90))
    audit=rows(HERE/'results/analysis-audit.jsonl')
    ask=rows(ad.REPORT/'requests.jsonl')
    web=[]
    for rec in edge['results'][:3]:
        events=[x for x in audit if x['request_id']==rec['request']]
        assert events[-1]['status']=='ready' and rec['proof'].startswith('/api/source/')
        queries=next(x for x in ask if x['id']==rec['request'])
        web.append(dict(**rec,insight_ms=events[-1]['elapsed_ms'],insight_tokens=sum(x.get('tokens',0) for x in events),
                        query_tokens=sum(x.get('tokens',0) for x in queries['events'])))
    observed=[]
    consistent=0
    for i,b in enumerate(books()):
        trials=[models[j] for j in (i,i+30,i+60)]
        assert all(x['topic']==b.p['topic'] for x in trials)
        ids=[x.get('ids',[]) for x in trials]
        consistent+=int(ids[0]==ids[1]==ids[2] and all(x['ok'] for x in trials))
        observed.append(dict(question=QUERIES[i],selected=ids,accepted=sum(bool(t['ok']) for t in trials),
                          facts={key:dict(data=v['data'],judgment=v['correct']) for key,v in b.checks.items()}))
    stats={}
    for tag in ['overview','scale','performance','all']:
        items=[x for x in models.values() if tag=='all' or x['topic']==tag]
        times=sorted(x['seconds'] for x in items)
        stats[tag]=dict(ok=sum(bool(x['ok']) for x in items),total=len(items),
                        p50=round(statistics.median(times),3),p95=times[math.ceil(.95*len(items))-1],
                        tokens=sum(x.get('tokens',0) for x in items))
    summary=dict(version=ad.snapshot()['version'],db_sha256=hashlib.sha256(ad.cat.DB.read_bytes()).hexdigest(),
        modules=unit,paired=run,model=stats,same_order=consistent,web=web,scenarios=observed)
    (OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8')
    print(stats,consistent,web)

if __name__=='__main__':build()
