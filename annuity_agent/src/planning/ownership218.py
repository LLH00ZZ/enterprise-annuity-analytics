"""Cookie isolation shared by all v3 entry points, including when decks are disabled."""
from flask import request,g,abort
from .memory import Session,trim
import secrets,time,re
COOKIE='annuity_session'
def install(app,core):
    from .webapp import valid_id
    @app.before_request
    def own():
        if request.path not in ('/api/ask','/api/series','/api/plots','/api/insight','/api/decks','/api/decks/preview','/api/sessions','/api/detail','/api/star'):return
        if request.method!='POST':return
        o=request.get_json(silent=True)
        if type(o)!=dict:abort(400)
        new=request.path in ('/api/ask','/api/series')
        if 'session_id' not in o and request.path=='/api/ask':o['session_id']=secrets.token_hex(16)
        if not valid_id(o.get('session_id')):abort(400)
        sid=g.sid=o['session_id']
        token=request.cookies.get(COOKIE)
        if token and not re.fullmatch('[a-zA-Z0-9_-]{40,64}',token):abort(403)
        with core.store.guard:
            s=core.store.sessions.get(sid)
            if s and getattr(s,'owner',None)!=token:abort(403)
            if not s and not new:abort(410 if request.path=='/api/plots' else 403)
            if not token:
                if not new:abort(403)
                token=g.issue=secrets.token_urlsafe(32)
            g.owner=token
            if not s:
                s=Session(core.signature());s.owner=token;s.until=time.monotonic()+core.cfg['ttl']
                core.store.sessions[sid]=s
                trim(core.store.sessions,core.cfg['memory_limit'])
    @app.after_request
    def assign(resp):
        if request.path.startswith('/api/'):resp.headers['Cache-Control']='no-store'
        if hasattr(g,'issue'):resp.set_cookie(COOKIE,g.issue,httponly=True,samesite='Strict',path='/api',max_age=604800)
        if request.path=='/api/ask' and resp.status_code==200 and (request.get_json(silent=True) or {}).get('question') in ('清空会话','清除会话','重置','RESET','重新开始','新会话'):
            if hasattr(core,'decks'):core.decks.clean()
        return resp
