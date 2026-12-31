"""Short-lived local jobs. The only persistent input is an immutable journal snapshot."""
from concurrent.futures import ThreadPoolExecutor
from flask import request,g,abort,jsonify,send_file
from io import BytesIO
from pathlib import Path
import time,os,threading,tempfile,importlib,secrets,weakref
from planning.memory import key
from planning.contracts import Invalid
from materials import snapshot
from .outline import make
from .selection218 import select_book,preview
ROOT=Path(__file__).resolve().parents[1]
COOKIE='annuity_session'
STATES={'failed','expired','cancelled','ready'}
class Jobs:
    def __init__(self,core):
        self.core=core;self.jobs={};self.guard=threading.RLock();self.pool=ThreadPoolExecutor(max_workers=2,thread_name_prefix='decks')
        self.available=True
        try:
            from .render import write,verify,font
            font(17)
        except Exception:self.available=False
        self.available=self.available and os.getenv('ANNUITY_DECKS','1')!='0'
        self.stop=threading.Event()
    def close(self):
        self.stop.set()
        with self.guard:
            for j in self.jobs.values():self.drop(j,'cancelled')
            self.jobs.clear()
        self.pool.shutdown(wait=False,cancel_futures=True)
    def drop(self,j,state):
        j.pop('data',None);j['status']=state
    def valid(self,j):
        s=self.core.store.sessions.get(j['sid'])
        return s and s.until>time.monotonic() and getattr(s,'materials',None) and s.materials.uid==j['uid'] and s.version==self.core.signature()
    def clean(self):
        with self.core.store.guard,self.guard:
            now=time.monotonic()
            for k,j in list(self.jobs.items()):
                if not self.valid(j) or now-j['created']>900:
                    self.drop(j,'expired');del self.jobs[k]
                elif j['status'] not in STATES and now-j['created']>120:
                    self.drop(j,'failed');j['message']='生成超时，请减少材料或稍后重试。'
    def run(self,j,book):
        def advance(stage):
            self.clean()
            with self.guard:
                if j['status'] in STATES or self.stop.is_set():raise InterruptedError
                j['status']=stage
        try:
            from .render import write,verify
            advance('preparing')
            for attempt in range(2):
                try:
                    plan=make(book,self.core.live and not attempt,j['events'])
                    advance('rendering')
                    with tempfile.TemporaryDirectory(dir=ROOT,prefix='.export-') as td:
                        path=Path(td)/'report.pptx'
                        checks=write(plan,path)
                        advance('checking')
                        pages=verify(path,checks,Path(td))
                        data=path.read_bytes()
                    break
                except InterruptedError:raise
                except Exception as e:
                    if attempt:raise
                    j['repair']=type(e).__name__
            advance('checking')
            with self.guard:
                if j['status'] not in STATES:
                    j.update(data=data,pages=pages,status='ready',elapsed_ms=round(1000*(time.monotonic()-j['created'])),
                              template=bool(attempt or not j['events'] or j['events'][-1].get('fallback')))
        except InterruptedError:return
        except Exception as err:
            with self.guard:
                if j['status'] not in STATES:
                    j.update(status='failed',failure=type(err).__name__,message='本次材料过多，请缩小范围。' if str(err)=='too_many' else '文件未通过页面检查，请稍后重试或缩小范围。')
        finally:
            try:
                import json
                from planning.coordinator import LOG
                event=dict(status=j['status'],version=book['data_version'],trace=dict(route='deck',at=int(time.time()),
                    elapsed_ms=round(1000*(time.monotonic()-j['created'])),failure=j.get('failure'),degraded=j.get('template'),
                    events=[{k:e[k] for k in ('stage','tokens','ms','input_tokens','output_tokens','http','fallback') if k in e} for e in j['events']]))
                with LOG.open('a',encoding='utf8') as f:f.write(json.dumps(event)+'\n')
            except (OSError,ValueError,KeyError,TypeError):pass
    def submit(self,sid,rev,token,owner,turns=None,content=None):
        self.clean()
        with self.core.store.guard,self.guard:
            book=select_book(snapshot(self.core,sid,rev),turns)
            if content is not None and content!=book['content_id']:raise Invalid('stale')
            for j in self.jobs.values():
                if j['sid']==sid and j['owner']==owner:
                    if j['token']==token:
                        if j['revision']!=rev or j['content']!=book['content_id']:raise Invalid('stale')
                        return j
                    if j['content']==book['content_id'] and j['status'] not in ('failed','cancelled','expired'):return j
            # Each job owns the immutable snapshot selected above.
            if sum(j['status'] not in STATES for j in self.jobs.values())>=6:raise Invalid('busy')
            while len(self.jobs)>=24:
                old=next(k for k,v in self.jobs.items() if v['status'] in STATES)
                self.drop(self.jobs.pop(old),'expired')
            j=dict(job_id=key(),sid=sid,owner=owner,created=time.monotonic(),status='queued',token=token,events=[],revision=rev,
                   uid=book['journal'],summary=book['summary'],content=book['content_id'])
            self.jobs[j['job_id']]=j
            if len(self.jobs)==1 and not hasattr(self,'timer'):
                self.timer=threading.Thread(target=sweep,args=(weakref.ref(self),self.stop),daemon=True);self.timer.start()
            self.pool.submit(self.run,j,book)
            return j
def sweep(ref,stop):
    while not stop.wait(30):
        task=ref()
        if not task:break
        task.clean()
        del task
def info(j):
    return {k:j[k] for k in ('job_id','status','summary','revision','message','pages','template','elapsed_ms') if k in j}

def install(app,core):
    from planning.webapp import valid_id
    jobs=core.decks=Jobs(core)
    # Ownership checks are registered independently at application startup.
    @app.post('/api/decks/preview')
    def preview_deck():
        if os.getenv('ANNUITY_DECK_SELECTION')=='0':abort(404)
        o=request.get_json(silent=True)
        if type(o)!=dict or not hasattr(g,'sid') or type(o.get('expected_revision'))!=int or set(o)-{'session_id','expected_revision','turns'}:abort(400)
        try:return jsonify(preview(snapshot(core,g.sid,o['expected_revision']),o.get('turns')))
        except Invalid:return jsonify(message='材料已更新或不可用，请重新选择。'),409
    @app.post('/api/decks')
    def submit():
        if os.getenv('ANNUITY_DECK_SELECTION')=='0' and set(request.get_json(silent=True) or {}).intersection(('turns','content_id')):abort(400)
        o=request.get_json(silent=True)
        if type(o)!=dict or set(o)-{'turns','content_id'}!={'session_id','client_request_id','expected_revision'} or not hasattr(g,'sid') or type(o['expected_revision'])!=int or not valid_id(o['client_request_id']):abort(400)
        if not jobs.available:return jsonify(message='导出模块未启用，请检查本地渲染器及中文字体。'),503
        try:
            j=jobs.submit(g.sid,o['expected_revision'],o['client_request_id'],g.owner,o.get('turns'),o.get('content_id'))
            return jsonify(info(j)),202
        except Invalid as e:
            return jsonify(message={'stale':'会话已更新，请重试。','busy':'生成队列已满，请稍后重试。','expired':'材料已过期，请重新取数。'}.get(str(e),'当前还没有可导出的完整数据。')),409
    @app.route('/api/decks/<job>',methods=['GET','DELETE'])
    @app.get('/api/decks/<job>/download')
    def view_deck(job):
        jobs.clean()
        with jobs.guard:
            j=jobs.jobs.get(job)
            if not j or j['owner']!=request.cookies.get(COOKIE) or j['sid']!=request.args.get('session_id'):abort(404)
            if request.method=='DELETE':
                jobs.drop(j,'cancelled')
                return jsonify(info(j))
            if request.path.endswith('/download'):
                if j['status']!='ready':abort(409)
                return send_file(BytesIO(j['data']),as_attachment=True,download_name='企业年金分析-'+str(j['revision'])+'.pptx',
                                mimetype='application/vnd.openxmlformats-officedocument.presentationml.presentation')
            return jsonify(info(j))
