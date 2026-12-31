"""Local, backwards compatible HTTP entry. No browser-supplied data or freeform tools."""
import re,uuid,time,json,copy
from flask import request,abort,jsonify,send_from_directory
from . import adapter as ad,HERE
from .coordinator import Coordinator,LOG
from .contracts import CFG,pack,Budget
from .planner import plan,sanitize
from .memory import Session
from insight.service import register
from intent import Clarify
def valid_id(x):return isinstance(x,str) and re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',x)
def application(service,enabled=True,**options):
    s=Coordinator(service,enabled,**options)
    app=ad.evaluation.create_app(s)
    app.extensions['planning']=s
    if s.analysis and s.analysis.enabled:register(app,s.analysis)
    def ask():
        o=request.get_json(silent=True)
        if type(o)!=dict or set(o)-{'question','session_id','choice','expected_revision','base_turn_id','client_request_id','choice_id','clarification_id'}:abort(400)
        if 'expected_revision' in o and (type(o['expected_revision'])!=int or o['expected_revision']<0):abort(400)
        if 'base_turn_id' in o and o['base_turn_id'] is None:o.pop('base_turn_id')
        if any(not valid_id(o[k]) for k in o if k not in ('expected_revision','question','choice')):abort(400)
        sid=o.pop('session_id',uuid.uuid4().hex)
        if sum(k in o for k in ('question','choice','choice_id'))!=1:abort(400)
        if ('choice_id' in o)!=('clarification_id' in o):abort(400)
        text=o.pop('question',None) or o.pop('choice',None) or ('' if 'choice_id' in o else None)
        if not isinstance(text,str) or not text.strip() and 'choice_id' not in o:abort(400)
        r=s.ask(text,sid,**o)
        r['session_id']=sid
        return jsonify(r),409 if r['status']=='stale' else 200
    @app.get('/api/managers')
    def managers():
        from .roster import directory
        return jsonify(managers=directory(),version=s.meta['version'])
    modern=s.cfg.get('planner_strategy')=='v3'
    if modern:
        from .ownership218 import install as protect
        protect(app,s)
        from .saved218 import install as saved
        saved(app,s)
        from .research218 import install as research
        research(app,s)
        from charts.direct import install
        install(app,s)
        from presentation.jobs import install as install_decks
        install_decks(app,s)
    base=HERE/('web214' if modern else 'web')
    def home():return send_from_directory(base,'index.html')
    def assets(name):
        if name not in ('app.js','styles.css') and not (modern and name in ('returns-viz.js','visual-controls.js','workspace218.js','workspace218.css')):abort(404)
        return send_from_directory(base,name)
    app.view_functions.update(ask=ask,home=home,assets=assets)
    return app,'planning-'+str(bool(s.analysis and s.analysis.enabled))+'-'+str(s.cfg['parallel'])+'-'+str(s.cfg['aggregate'])
class Shadow:
    """Read-only planning alongside production. No execution, material capture or history writes."""
    def __init__(self,inner,v3=False):
        self.inner=inner;self.v3=v3 and inner.live;self.alt=ad.configured(self.v3)
    def __getattr__(self,k):return getattr(self.inner,k)
    def candidate(self,text,last):
        try:
            memory=Session(None)
            if last:
                memory.focus='t1';memory.plans['t1']=dict(plans=[last])
            if self.v3:
                from .strategy214 import plan_v3
                tr=dict(route='query',attempted=False,owner='program',fields=[],batches=[],main_queries=0)
                t=plan_v3(sanitize(text,semantic=True),memory,self.alt,Budget(CFG),tr,{})
            else:t=plan(sanitize(text),memory,self.alt,Budget(CFG),{}, {})
            return [x['plan'] for x in t] if type(t)==list else []
        except Exception:return []
    def ask(self,text,sid='cli',debug=False):
        last=copy.deepcopy(self.inner.sessions.get(sid,{}).get('last'))
        from concurrent.futures import ThreadPoolExecutor
        # Copy prior state before dispatch, so the baseline cannot alter the candidate's input.
        if self.v3:
            with ThreadPoolExecutor(max_workers=1) as pool:
                future=pool.submit(self.candidate,text,last)
                r=self.inner.ask(text,sid,debug)
                plans=future.result()
        else:
            plans=self.candidate(text,last)
            r=self.inner.ask(text,sid,debug)
        try:
            with LOG.with_name('shadow.jsonl').open('a',encoding='utf8') as f:
                f.write(pack(dict(id=r['request_id'],old=r['filters'],proposed=plans))+'\n')
        except OSError:pass
        return r
