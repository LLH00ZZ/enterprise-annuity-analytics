"""One bounded, independent analysis request per immutable query snapshot."""
import hashlib, json, logging, re, threading, time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from pathlib import Path
from flask import jsonify, request, send_from_directory
from . import facts, gateway

HERE=Path(__file__).resolve().parent
LOG=HERE.parent/'results'/'analysis-audit.jsonl'
VERSION='3.2.1'
def settings():
    return json.loads((HERE/'config.json').read_text(encoding='utf8'))

def render(book,ids,reason=None):
    claims=[]
    for eid in ids:
        c=book.checks[eid]
        claims.append(dict(text=c['data']+'。'+c['correct']+'。',evidence=[eid]))
    proof={eid:book.proof[eid] for eid in ids}
    keys=set(k for item in proof.values() for k in item['source_keys'])
    return dict(analysis_status='fallback' if reason else 'ready',origin='local' if reason else 'model_verified',
                reason_code=reason,claims=claims,evidence=proof,limitations=book.notes or [gateway.LIMITS[book.p['topic']]],
                extra_sources={k:book.sources[k] for k in keys})

class Analysis:
    def __init__(self,service,config=None,infer=None):
        self.inner=service
        self.cfg=config or settings()
        self.call=infer or gateway.infer
        self.pool=ThreadPoolExecutor(self.cfg['workers'],thread_name_prefix='annuity-insight')
        self.slots=threading.BoundedSemaphore(self.cfg['workers'])
        self.lock=threading.RLock()
        self.entries=OrderedDict()
        self.latest={}
        self.budget=12*1024*1024
        self.enabled=bool(self.cfg['enabled'] and service.live)

    def __getattr__(self,key):
        return getattr(self.inner,key)

    def close(self):
        self.pool.shutdown(wait=True,cancel_futures=True)

    def forget(self,key):
        ent=self.entries.pop(key,None)
        if ent and self.latest.get(ent['sid'])==key:
            self.latest.pop(ent['sid'],None)

    def ask(self,text,sid='cli',debug=False):
        r=self.inner.ask(text,sid,debug)
        return self.publish(text,sid,r)

    def publish(self,text,sid,r):
        if not self.enabled:return r
        try:
            with self.lock:
                self.forget(self.latest.get(sid))
            why=facts.eligibility(text,r)
            if why:
                if why!='skip':
                    r['analysis']=dict(eligible=False,trigger='none',reason_code='scope',message=why)
                return r
            p=r['filters']
            auto=(p.get('explain') or p.get('period') or p.get('metrics') or p.get('limit')
                  or len(r['rows'])>1 or p['metric'] in ('overview','rank','cr5_pct','share_change_pp'))
            scope=facts.scope(p)
            if p['ids']:
                names={x.get('manager_id'):x.get('name') for x in r['rows']}
                scope+=' · '+'、'.join(names[m] for m in p['ids'][:3])
            label=dict(overview='全国概况',scale='管理规模',performance='投资业绩')[p['topic']]
            scope+=' · '+label
            body=json.dumps({k:r[k] for k in ('rows','filters','data_version','request_id')},
                            sort_keys=True,ensure_ascii=False,allow_nan=False).encode()
            if len(body)>self.budget:return r
            now=time.monotonic()
            ent=dict(sid=sid,body=body,hash=hashlib.sha256(body).hexdigest(),version=r['data_version'],
                     scope=scope,expires=now+self.cfg['ttl'],signature=self.inner.dbstate,attempt=0)
            with self.lock:
                for k in list(self.entries):
                    if self.entries[k]['expires']<=now:self.forget(k)
                while self.entries and (len(self.entries)>=self.cfg['limit'] or
                        sum(len(x['body']) for x in self.entries.values())+len(body)>self.budget):
                    self.forget(next(iter(self.entries)))
                self.entries[r['request_id']]=ent
                self.latest[sid]=r['request_id']
            r['analysis']=dict(eligible=True,trigger='auto' if auto and self.cfg['automatic'] else 'manual',
                               scope_label=scope,reason_code=None)
        except Exception as e:
            logging.warning('Analysis snapshot unavailable: %s',type(e).__name__)
        return r

    def current(self,rid,e):
        return (self.entries.get(rid) is e and self.latest.get(e['sid'])==rid and
                time.monotonic()<e['expires'] and self.inner.signature()==e['signature'] and
                e['version']==self.inner.meta['version'])

    def compute(self,rid,e,stats):
        t=time.monotonic()
        try:
            book=facts.Book(json.loads(e['body'])).build()
        except facts.Insufficient as err:
            return dict(analysis_status='skipped',message=str(err),reason_code='insufficient')
        except Exception as err:
            stats['failure']=type(err).__name__
            return dict(analysis_status='error',message='核对依据失败，已保留查询结果。',reason_code='verification')
        stats['facts']=len(book.checks)
        stats['verify_ms']=round(1000*(time.monotonic()-t))
        with self.lock:
            if not self.current(rid,e) or time.monotonic()>=e['deadline']:
                return dict(analysis_status='stale')
        try:
            result=self.call(book,self.cfg,stats)
            ids=gateway.validate(book,result)
            return render(book,ids)
        except Exception as err:
            stats['failure']=type(err).__name__
            reason='invalid' if isinstance(err,(ValueError,TypeError,KeyError,IndexError)) else 'network'
            return render(book,list(book.checks)[:2],reason)
        finally:
            stats['model_ms']=round(1000*(time.monotonic()-t))-stats['verify_ms']

    def insight(self,obj):
        rid=obj['request_id']
        with self.lock:
            e=self.entries.get(rid)
            if not e or e['sid']!=obj['session_id']:return dict(analysis_status='error'),404
            common=dict(request_id=rid,data_version=e['version'],scope_label=e['scope'])
            stale={**common,'analysis_status':'stale'}
            if not self.current(rid,e) or obj['data_version']!=e['version']:
                return stale,409
            if 'cached' in e:
                return {**common,**e['cached'],'cached':True},200
            future=e.get('future')
            if not future:
                if e['attempt']>=2 or (e['attempt'] and obj['trigger']!='manual') or not self.slots.acquire(False):
                    return {**common,'analysis_status':'fallback','reason_code':'busy'},429
                e['attempt']+=1
                e['deadline']=time.monotonic()+self.cfg['deadline']
                stats=dict(request_id=rid,version=e['version'],digest=e['hash'][:16],model=self.cfg['model'],
                           schema=gateway.VERSION,trigger=obj['trigger'],attempt=e['attempt'],calls=0)
                e['stats']=stats
                future=e['future']=self.pool.submit(self.compute,rid,e,stats)
                future.add_done_callback(lambda _: self.slots.release())
            deadline=e['deadline']
        try:
            answer=future.result(timeout=max(0,deadline-time.monotonic()))
            if time.monotonic()>=deadline:raise TimeoutError
        except TimeoutError:
            answer=dict(analysis_status='fallback',reason_code='timeout')
        except Exception:
            answer=dict(analysis_status='error',reason_code='internal')
        with self.lock:
            if not self.current(rid,e):return stale,409
            if e.get('future') is future:
                e.pop('future')
                if answer['analysis_status'] in ('ready','skipped'):e['cached']=answer
                event=dict(e['stats'],at=int(time.time()),status=answer['analysis_status'],reason=answer.get('reason_code'),
                           elapsed_ms=round(1000*(self.cfg['deadline']+time.monotonic()-deadline)))
                try:
                    with LOG.open('a',encoding='utf8') as f:f.write(json.dumps(event)+'\n')
                except OSError:pass
            return {**common,**answer},200

def register(app,service):
    @app.get('/analysis-ui/<name>')
    def insight_asset(name):
        if name not in ('insight.js','insight.css'):return '',404
        return send_from_directory(HERE,name)

    @app.post('/api/insight')
    def post_insight():
        obj=request.get_json(silent=True)
        if (not isinstance(obj,dict) or set(obj)!={'session_id','request_id','data_version','trigger'}
            or any(not isinstance(s,str) or not re.fullmatch('[a-zA-Z0-9_-]{1,80}',s) for s in obj.values())
            or obj['trigger'] not in ('manual','auto')):
            return jsonify(analysis_status='error'),400
        result,status=service.insight(obj)
        return jsonify(result),status
