from build_corpus import build
from clients import Client,DIM,MODELS,valid
from retrieval_probe import HERE,load,save,sha,tokens,Counter
import os
DATA=HERE/'indexes'
DATA.mkdir(exist_ok=True)
def version(c):return sha([c,MODELS,DIM,'norm-v1'])
def check(x,c):
    if x['id']!=version(c) or x['corpus']!=c or set(x['vectors'])!=set(c['docs']) or not all(map(valid,x['vectors'].values())) or x['checksum']!=sha([x['vectors'],x['terms']]):raise ValueError('stale_index')
    return x
def open_index():
    c=build()
    name=load(DATA/'current.json')['id']
    if name!=version(c):raise ValueError('release_mismatch')
    return check(load(DATA/(name+'.json')),c)
def refresh(c,cache,client):
    keys={k:sha([MODELS['embeddings'],DIM,'norm-v1',d['hash']]) for k,d in c['docs'].items()}
    todo={keys[k]:d['text'] for k,d in c['docs'].items() if not valid(cache.get(keys[k],[]))}
    for i in range(0,len(todo),8):
        batch=list(todo)[i:i+8]
        values=client.call('embeddings',[todo[k] for k in batch])
        if not values:raise RuntimeError('index incomplete, keeping previous version')
        cache.update(zip(batch,values))
    vectors={k:cache[v] for k,v in keys.items()}
    terms={k:dict(Counter(tokens(d['text']))) for k,d in c['docs'].items()}
    return check(dict(id=version(c),corpus=c,vectors=vectors,terms=terms,checksum=sha([vectors,terms])),c)
if __name__=='__main__':
    path=DATA/'vectors.json'
    cache=load(path) if path.exists() else {}
    client=Client('build')
    index=refresh(build(),cache,client)
    name=index['id']
    save(path,cache);save(DATA/(name+'.json'),index)
    check(load(DATA/(name+'.json')),index['corpus'])
    save(DATA/'current.json',dict(id=name))
    save(DATA/('build-'+str(len(client.calls))+'.json'),client.calls)
    print(name,len(index['vectors']),len(client.calls))
