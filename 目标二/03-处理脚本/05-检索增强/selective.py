"""Optional controlled switch. Frozen default stays off. Real retrieval + same deterministic SQL backend."""
from evaluate import *
from resolve import decision
from clients import Client
from unittest.mock import patch
def test(split,live):
    s=Service(False,'enhanced',rerank_families=[k for k,d in __import__('index').open_index()['corpus']['docs'].items() if d['type']=='metric'])
    cache={}
    from index import DATA
    if not live:
        cache=load(DATA/(split+'-cache.json'))
        if (DATA/(split+'-selective.json')).exists():cache.update(load(DATA/(split+'-selective.json')))
    # Only the retrieval client goes online. LLM disabled to isolate impact on plan and execution.
    real=Client
    out=[]
    with patch('resolve.Client',side_effect=lambda *a:real('live' if live else 'offline',cache)):
        for c in dataset(split):
            r=s.ask(c['question'],c['session'],True)
            tr=r['audit']['retrieval']
            out.append(dict(id=c['id'],errors=grade(c,r,r['audit']),labels=tr.get('labels'),calls=tr.get('calls',[]),reranked=bool(tr.get('scores')),retained=tr.get('retained'),cache=tr.get('hits_cache',0)))
    print(split,len(out),sum(not r['errors'] for r in out),sum(r['reranked'] for r in out),flush=True)
    if live:save(DATA/(split+'-selective.json'),cache)
    save(REPORT/(split+'-selective'+('-live' if live else '')+'.json'),out)
if __name__=='__main__':
    for k in ('dev','sealed'):test(k,'--live' in sys.argv)
