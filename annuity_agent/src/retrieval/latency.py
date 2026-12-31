"""串行单问题 + 6 候选精排测时，复用首轮候选并反序，检查索引对齐。"""
from retrieval_probe import *
def timing(tag='run1',live=False):
    folder=OUT/tag
    data=load(folder/'inputs.json')
    before=load(folder/'rerank.json')
    queries={x['id']:x['text'] for x in data['cases']}
    report=folder/'latency.json'
    sample=['A01','B02','A05','B09','A10','B16','A17','B18','A20','B23','X01','X04']
    result=load(report) if report.exists() else dict(rows=[])
    if live:
        api=API()
        for key in sample:
            if any(r['id']==key for r in result['rows']):continue
            raw=queries[key]
            ordered=before['card-'+key]
            ids=list(ordered)[::-1]
            v=api.send('embeddings',[raw],'single-'+key)[0]
            scores=api.send('rerank',[data['docs'][i] for i in ids],'reverse-'+key,raw)
            vals=dict(zip(ids,scores))
            result['rows'].append(dict(id=key,norm=round(norm(v),6),dimension=len(v),
                 top_same=order(ordered)[0]==order(vals)[0],max_abs_delta=max(abs(vals[i]-ordered[i]) for i in ids),
                 calls=api.logs[-2:]))
            save(report,result)
            print(key,flush=True)
    rows=result['rows']
    check([r['id'] for r in rows]==sample and all(r['dimension']==1024 for r in rows),'latency')
    values=sorted(sum(c['ms'] for c in x['calls']) for x in rows)
    result['summary']=dict(per_task=perf([c for r in rows for c in r['calls']]),top_same=sum(r['top_same'] for r in rows),
        max_abs_delta=max(r['max_abs_delta'] for r in rows),serial_ms_p50=round(statistics.median(values),1),
        serial_ms_p95=round(values[math.ceil(.95*len(values))-1],1))
    save(report,result)
    print(result['summary'])
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tag',default='run1');parser.add_argument('--live',action='store_true')
    a=parser.parse_args()
    check(re.fullmatch(r'[a-zA-Z0-9_-]{1,24}',a.tag),'tag')
    timing(a.tag,a.live)
