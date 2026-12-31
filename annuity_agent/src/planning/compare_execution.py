"""Paired cold session checks on real SQLite. Measure local question to result, excluding model time."""
import hashlib, json, time, math
from .coordinator import LOG, Coordinator, ad
from .aggregate import material

def quantile(xs,p):
    return sorted(xs)[math.ceil(len(xs)*p)-1]

def main():
    folder=LOG.parent
    scenarios=json.loads((folder/'dev.json').read_text('utf8'))+json.loads((folder/'reserved.json').read_text('utf8'))
    questions=[x['turns'][0]['question'] for x in scenarios if x['turns'][0].get('parallel')]
    assert questions
    backend=ad.configured(False)
    engines={name:Coordinator(backend,parallel=name=='parallel') for name in ('serial','parallel')}
    samples=[]
    for i,q in enumerate(questions*3):
        entry={'question':q}
        outputs=[]
        for mode in list(engines)[::1 if i%2 else -1]:
            start=time.perf_counter_ns()
            r=engines[mode].ask(q,'paired-'+str(i),debug=True)
            aggregate_start=time.perf_counter_ns()
            tr=r['trace']
            assert r['status']=='ok' and tr['main_queries']==2 and len(tr['batches'])==2
            assert all(x['status']=='ok' for x in tr['batches'])
            assert max(x['end'] for x in tr['batches'])<=aggregate_start
            cards=material(r['groups'])
            outputs.append((r['groups'],cards))
            entry[mode]=dict(first_ms=round((aggregate_start-start)/1e6,3),aggregate_input_start=aggregate_start,
                             main=tr['main_queries'],overlap=tr['sql_overlap'],batches=tr['batches'],id=r['request_id'])
            assert mode=='parallel' or not tr['sql_overlap']
        entry['same']=outputs[0]==outputs[1]
        assert entry['same']
        entry['group_hash']=hashlib.sha256(json.dumps(outputs[0][0],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        samples.append(entry)
    summary={}
    for k in engines:
        rows=[r[k] for r in samples]
        ts=[r['first_ms'] for r in rows]
        summary[k]=dict(pairs=len(rows),p50=quantile(ts,.5),p95=quantile(ts,.95),sql_calls=sum(r['main'] for r in rows),
                        failures=0,overlap=sum(r['overlap'] for r in rows),max_concurrent=1+int(any(r['overlap'] for r in rows)))
        engines[k].close()
    assert summary['parallel']['overlap']
    (folder/'paired.json').write_text(json.dumps(dict(summary=summary,rows=samples),ensure_ascii=False,indent=2),'utf8')
    print(summary)
if __name__=='__main__':main()
