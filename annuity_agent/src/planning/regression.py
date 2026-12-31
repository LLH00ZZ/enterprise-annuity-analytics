"""Read original labels as-is. Run on the new coordinator, including history and evidence."""
from .coordinator import *
from evaluate import dataset,grade
from . import HERE
from pathlib import Path
def run():
    s=Coordinator(ad.configured(False))
    report=[]
    for split in ['90','dev','sealed']:
        for c in dataset(split):
            q=c['question'];r=s.ask(q,split+'_'+c['session'],debug=True)
            a={'route':ad.engine.route(r['filters']) if r['rows'] else None,'events':r['trace']['events'],'executed':bool(r['trace']['batches'])}
            errors=grade(c,r,a)
            if errors:print(c['id'],q,errors[:4],r['answer'][:60])
            report.append(dict(split=split,id=c['id'],question=q,answer=r['answer'],errors=errors,filters=r['filters'],trace=r['trace'],status=r['status']))
    (LOG.parent/'regression.json').write_text(pack(report),'utf8')
    print(len(report),sum(not x['errors'] for x in report))
    return all(not x['errors'] for x in report)
if __name__=='__main__':raise SystemExit(not run())
