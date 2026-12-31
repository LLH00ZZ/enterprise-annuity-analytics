"""Only approved request construction. No disk cache for ordinary user turns."""
from retrieval_probe import API,MODELS,requests,sha,HERE,load,save,norm,finite,time
from types import FunctionType
from concurrent.futures import ThreadPoolExecutor,TimeoutError
import threading
POOL=ThreadPoolExecutor(4)
LIMIT=threading.BoundedSemaphore(4)
DIM=1024
def valid(v):return len(v)==DIM and all(map(finite,v)) and norm(v)>0
def unit(v):
    if not valid(v):raise ValueError('embedding_dimension')
    n=norm(v);return [x/n for x in v]
def network(task,items,q,seconds):
    def post(req):
        with requests.Session() as s:
            s.trust_env=False
            response=s.send(req,timeout=(min(3,seconds),seconds),allow_redirects=False,verify=True)
            return response.status_code,response.content
    send=FunctionType(API.send.__code__,dict(API.send.__globals__,post=post),'send',API.send.__defaults__)
    api=API()
    try:
        result=send(api,task,items,'210',q)
        if task=='embeddings':result=[unit(v) for v in result]
        return result,api.logs[-1]
    except Exception:
        log=api.logs[-1] if api.logs else {}
        return None,dict(log,ok=False,error=log.get('error','invalid'))
class Client:
    def __init__(self,policy='offline',cache=None,transport=network):
        self.policy=policy;self.cache=cache;self.transport=transport;self.calls=[];self.hits=0
        self.end=time.monotonic()+1.38
    def call(self,task,items,q=None):
        assert task in MODELS and items and len(items)<=10
        key=sha(['v1',MODELS[task],DIM,items,q])
        if self.cache is not None and self.policy!='cold' and key in self.cache:
            self.hits+=1;return self.cache[key]
        if self.policy=='offline':return None
        budget=20 if self.policy=='build' else self.end-time.monotonic()
        if budget<.12 or not LIMIT.acquire(False):
            self.calls.append(dict(task=task,ok=False,error='budget',ms=0));return None
        t=time.monotonic()
        future=POOL.submit(self.transport,task,items,q,budget)
        future.add_done_callback(lambda _:LIMIT.release())
        try:
            values,event=future.result(timeout=budget)
            if values is not None and (len(values)!=len(items) or not all(map(valid if task=='embeddings' else finite,values))):raise ValueError()
        except Exception as e:
            values,event=None,dict(task=task,ok=False,error=type(e).__name__)
        self.calls.append(dict(event,ms=round(1000*(time.monotonic()-t),1)))
        if values is not None and self.cache is not None:self.cache[key]=values
        return values
