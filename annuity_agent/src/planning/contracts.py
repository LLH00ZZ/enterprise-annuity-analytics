"""The model can name operations, never supply SQL, amounts, or unbound identities."""
import json, re, time, threading, math
from . import HERE,adapter as ad

CFG=json.loads((HERE/'settings.json').read_text('utf8'))
assert CFG['model']==ad.cat.MODEL=='deepseek-v4-flash'
class Invalid(ValueError):pass
def require(ok,reason):
    if not ok:raise Invalid(reason)
def unique(pairs):
    require(len(dict(pairs))==len(pairs),'duplicate')
    return dict(pairs)
def decode(raw):
    require(isinstance(raw,str) and len(raw.encode())<=16384,'size')
    obj=json.loads(raw,object_pairs_hook=unique)
    def walk(x,n):
        require(n<=8,'depth')
        if isinstance(x,dict):
            for k,v in x.items():walk(k,n+1);walk(v,n+1)
        if isinstance(x,list):
            for v in x:walk(v,n+1)
        if isinstance(x,float):require(math.isfinite(x),'number')
        if isinstance(x,str):require(not re.search(r'[\x00-\x1f]',x),'control')
    walk(obj,0)
    require(type(obj)==dict,'object')
    return obj
def pack(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False)
class Budget:
    def __init__(self,cfg):
        self.start=time.monotonic()
        self.end=self.start+cfg['deadline']
        self.cfg=cfg
        self.lock=threading.Lock()
        self.rows=self.calls=0
        self.events=[]
    def left(self):
        t=self.end-time.monotonic()
        if t<=0:raise TimeoutError
        return t
    def charge(self,n):
        with self.lock:
            self.rows+=n
            require(self.rows<=self.cfg['row_limit'],'row_limit')
    def spend(self):
        with self.lock:
            if self.calls>=self.cfg['sql_calls']:raise ConnectionError
            self.calls+=1
def graph(tasks):
    pending={t['id']:set(t['depends_on']) for t in tasks}
    from .overview215 import limit
    require(len(pending)==len(tasks)<=limit([t.get('plan',{}) for t in tasks]),'task_limit')
    done=set();out=[]
    while pending:
        layer=[k for k,v in pending.items() if v<=done]
        require(layer and len(out)<4,'dependency')
        out.append(layer)
        for k in layer:done.add(k);del pending[k]
    return out
