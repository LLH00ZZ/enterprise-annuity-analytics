from bridge import *
from index import open_index
def ident():
    return dict(files={k:digest(HERE/k) for k in 'build_corpus.py clients.py index.py normalize.py retrieve.py resolve.py adapter.py bridge.py evaluate.py experiment.py benchmark.py'.split()},labels=load(F/'labels.json'),index=open_index()['id'],rerank_families=[],sql_rerank=False,pool=10)
if __name__=='__main__':
    p=F/'agent-release.json'
    x=ident()
    if not p.exists():save(p,x)
    assert x==load(p)
    print(sha(x))
