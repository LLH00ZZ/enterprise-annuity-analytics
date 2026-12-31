"""Compare first response only, alternating order. No analyst call and no new models."""
from .coordinator import ad,key,Coordinator,LOG,pack
from .webapp import application
import argparse,math,time,json,statistics
def run(live):
    old=ad.evaluation.create_app(ad.configured(live)).test_client()
    app,_=application(ad.configured(live),False)
    new=app.test_client()
    tests=['2025Q3招商基金管理规模','2025Q1华夏基金单一固收当年收益率','2026Q3全国基本情况','2024Q4南方基金市场份额',
           '2026Q2易方达基金管理规模','2025Q3全国积累基金','2026Q1泰康资产管理规模','2024Q4招商基金单一固收当年收益率',
           '2025Q2全国企业数','2026Q3国寿养老组合数','2025Q2南方基金管理规模','2026Q3华夏基金市场份额']
    rows=[]
    for i,q in enumerate(tests):
        results={};record={'question':q}
        for label in (['before','after'] if i%2==0 else ['after','before']):
            client=old if label=='before' else new
            start=time.perf_counter()
            r=client.post('/api/ask',json=dict(session_id=key(),question=q)).get_json()
            record[label]=round(1000*(time.perf_counter()-start),2)
            results[label]=r
        record['identical']=all(results['before'][k]==results['after'][k] for k in ('rows','status','filters')) and results['before']['status']=='ok'
        rows.append(record)
    p95={label:sorted(x[label] for x in rows)[math.ceil(.95*len(rows))-1] for label in ('before','after')}
    out=dict(live=live,p95=p95,ratio=round(p95['after']/p95['before'],4),rows=rows)
    print(p95,out['ratio'],sum(r['identical'] for r in rows),'pairs')
    (LOG.parent/('latency-live.json' if live else 'latency-offline.json')).write_text(pack(out),'utf8')
    assert all(x['identical'] for x in rows)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--live',action='store_true');run(a.parse_args().live)
