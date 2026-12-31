"""Explicitly saved, owner-scoped snapshots. No business writes or executable serialization."""
import os,json,time,sqlite3,hashlib,copy
from contextlib import contextmanager
from pathlib import Path
from collections import OrderedDict
from flask import request,g,abort,jsonify
from .contracts import pack,require,Invalid
from .memory import Session,key,digest,trim
from .ownership218 import COOKIE
from materials import Journal,decode,encode
DB=Path(__file__).resolve().parents[2]/'storage/conversations.sqlite'
TTL=7*86400
SCHEMA="""
CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY,owner TEXT NOT NULL,revision INT,focus TEXT,title TEXT,version TEXT,updated INT,expires INT,as_of TEXT);
CREATE TABLE IF NOT EXISTS turns(sid TEXT REFERENCES sessions(id) ON DELETE CASCADE,turn TEXT,request TEXT,body TEXT,plan TEXT,PRIMARY KEY(sid,turn),UNIQUE(sid,request));
CREATE TABLE IF NOT EXISTS result_sets(sid TEXT REFERENCES sessions(id) ON DELETE CASCADE,ref TEXT,turn TEXT,body TEXT,PRIMARY KEY(sid,ref));
CREATE TABLE IF NOT EXISTS summaries(sid TEXT REFERENCES sessions(id) ON DELETE CASCADE,turn TEXT,body TEXT,PRIMARY KEY(sid,turn));
CREATE TABLE IF NOT EXISTS facts(sid TEXT REFERENCES sessions(id) ON DELETE CASCADE,turn TEXT,body TEXT,PRIMARY KEY(sid,turn));
CREATE TABLE IF NOT EXISTS materials(sid TEXT REFERENCES sessions(id) ON DELETE CASCADE,identity TEXT,body BLOB,checksum TEXT,PRIMARY KEY(sid,identity));
"""
def owner():
    token=request.cookies.get(COOKIE)
    return hashlib.sha256(token.encode()).hexdigest() if token else None
@contextmanager
def database(path):
    db=sqlite3.connect(path,timeout=2)
    try:
        db.execute('PRAGMA foreign_keys=ON')
        db.executescript(SCHEMA)
        with db:
            db.execute('delete from sessions where expires<=?',(int(time.time()),))
            yield db
    finally:db.close()

def save(db,s,as_of):
    now=int(time.time());sid=key()
    require(s.focus and s.dialogue,'empty')
    title=next(row['question'][:70] for row in s.dialogue.values() if row['state']=='confirmed')
    db.execute('insert into sessions values(?,?,?,?,?,?,?,?,?)',(sid,owner(),s.revision,s.focus,title,s.dialogue[s.focus]['version'],now,now+TTL,as_of))
    for t,x in s.dialogue.items():
        db.execute('insert into turns values(?,?,?,?,?)',(sid,t,x['request'],pack(x),pack(s.plans.get(t))))
        for item in x['sets']:db.execute('insert into result_sets values(?,?,?,?)',(sid,item['id'],t,pack(item)))
    for t,x in s.abstracts.items():db.execute('insert into summaries values(?,?,?)',(sid,t,pack(x)))
    if hasattr(s,'materials'):
        for ident,b in s.materials.entries.items():
            x=decode(b);t=x['turn']
            if t not in s.plans:continue
            db.execute('insert into materials values(?,?,?,?)',(sid,ident,b,digest(x)))
            db.execute('insert into facts values(?,?,?)',(sid,t,pack(x['facts'])))
    return sid

def restore(core,db,sid,revision,focus,version,as_of):
    current=core.meta['version']
    readonly=current!=version or core.signature()!=core.dbstate
    m=Session(core.dbstate);m.revision=revision;m.focus=focus;m.saved_id=sid
    m.owner=request.cookies.get(COOKIE)
    m.materials=Journal(version)
    active=key();history=[]
    for t,body,plan in db.execute('select turn,body,plan from turns where sid=? order by rowid',(sid,)):
        row=json.loads(body);m.dialogue[t]=row
        require(t==row['turn'] and version==row['version'],'version')
        if json.loads(plan) and row['state']=='confirmed':m.plans[t]=json.loads(plan)
        history.append(dict(question=row['question'],answer=row['answer'],status=row['status'],turn_id=t,revision=row['revision'],
            request_id=row['request'],session_id=active,data_version=version,understanding=dict(route=row['action']),
            selection=next((v.get('scope') for v in row['sets'] if v.get('scope')),None),
            planning_summary=dict(state_committed=t in m.plans),warnings=['已更正，不能继续引用。'] if row['state']=='superseded' else []))
    require(focus in m.plans,'expired')
    if readonly:return dict(read_only=True,version=version,as_of=as_of,history=history)
    for t,body in db.execute('select turn,body from summaries where sid=?',(sid,)):
        if t in m.plans:m.abstracts[t]=json.loads(body)
    for ident,blob,checksum in db.execute('select identity,body,checksum from materials where sid=? order by rowid',(sid,)):
        x=decode(blob)
        require(digest(x)==checksum and x['turn'] in m.plans,'expired')
        m.materials.entries[ident]=blob
        r=next(y for y in history if y['turn_id']==x['turn'])
        r.update(groups=x['groups'],charts=x['charts'],fact_set=x['facts'],starred=x.get('starred',[]))
        if x.get('focus_ids'):r['focus_ids']=list(x['focus_ids'])
        if x.get('return_overview'):
            items=x['return_overview']['items']
            valid=sum(y['status']=='VALID' for y in items)
            r['return_overview']=dict(items=items,start=min(y['report_q'] for y in items),end=max(y['report_q'] for y in items),valid=valid,missing=len(items)-valid)
        if x['analyses']:
            ai=x['analyses'].get(r['request_id'])
            if not ai:continue
            r.update(analysis=dict(eligible=True),ai=dict(ai,evidence=x['facts'].get('evidence',{}),extra_sources=x['facts'].get('extra_sources',{})))
            m.insights[x['turn']]=copy.deepcopy(r['ai'])
    m.until=time.monotonic()+core.cfg['ttl']
    m.confirmed=dict(turn=focus,request=m.plans[focus]['request'],version=version,hash=digest(m.plans[focus]['plans']))
    m.last_attempt=dict(turn=focus,status='ok',committed=True,action='restore')
    core.store.sessions[active]=m;trim(core.store.sessions,core.cfg['memory_limit'])
    return dict(session_id=active,revision=revision,focus=focus,version=version,as_of=as_of,history=history,materials=m.materials.summary())

def install(app,core):
    path=Path(core.cfg.get('conversation_path',DB))
    def wrapper(fn):
        def call(*args,**kwargs):
            if os.getenv('ANNUITY_SESSIONS','manual')=='off':return jsonify(message='本机已关闭保存功能。'),503
            try:
                if request.method=='GET' and (not owner() or not path.exists()):return jsonify(items=[])
                if not owner():abort(403)
                with core.store.guard,database(path) as db:return fn(db,*args,**kwargs)
            except Invalid:return jsonify(message='会话或材料已变化，请重新确认。'),409
            except (OSError,sqlite3.Error,ValueError,KeyError,TypeError,StopIteration):
                return jsonify(message='本次保存或恢复未完成，请继续临时查数。'),503
        call.__name__=fn.__name__
        return call
    @app.route('/api/sessions',methods=['GET','POST'])
    @wrapper
    def saves(db):
        if request.method=='GET':
            rows=db.execute('select id,title,revision,version,updated,expires,as_of from sessions where owner=? order by updated desc',(owner(),))
            return jsonify(items=[dict(zip(('id','title','revision','version','updated','expires','as_of'),x)) for x in rows])
        o=request.get_json()
        if set(o)!={'session_id','expected_revision'} or type(o['expected_revision'])!=int:abort(400)
        s=core.store.sessions.get(g.sid)
        require(s and s.owner==g.owner and s.until>time.monotonic() and s.version==core.signature() and s.revision==o['expected_revision'],'stale')
        sid=save(db,s,core.meta['quarters'][-1])
        s.saved_id=sid
        return jsonify(id=sid,expires=int(time.time())+TTL)
    @app.post('/api/sessions/<sid>/recalculate')
    @wrapper
    def recalculate(db,sid):
        # Only allow a reviewed, owner-scoped fixed cohort. Revalidate via the panel.
        from charts.direct import validate
        from metrics.catalog import CATALOG
        from . import adapter
        cat=adapter.cat
        row=db.execute('select focus,version from sessions where id=? and owner=?',(sid,owner())).fetchone()
        if not row:abort(404)
        t,version=row
        require(core.signature()==core.dbstate,'version')
        for blob,checksum in db.execute('select body,checksum from materials where sid=?',(sid,)):
            item=decode(blob)
            if item['turn']!=t:continue
            require(digest(item)==checksum,'expired')
            series=[];before=[];period=None;actors=None
            for group in item['groups']:
                f=group['filters'];metric=f['metric']
                require(metric in CATALOG and not any(f.get(k) for k in ('second_period','relative','negative','limit','selection')),'scope')
                dates=dict(start=f['start'],end=f['end'])
                ids=f['ids']
                require((actors is None or ids==actors) and (period is None or period==dates),'scope')
                actors=ids;period=dates
                desc=dict(metric=metric)
                if CATALOG[metric]['basis']:desc.update({k:f[k] for k in cat.DIM})
                series.append(desc)
                before.append([[r['report_q'],r.get('manager_id',''),r.get(metric),r.get('return_pct_status')] for r in group['rows']])
            spec=dict(series=series,manager_ids=actors,period=period,view='auto')
            try:validate(dict(spec,session_id=key(),client_request_id=key(),expected_revision=0),core)
            except (KeyError,TypeError,ValueError):return jsonify(message='旧口径已不兼容，请在取数面板重新选择。'),409
            return jsonify(previous=version,current=core.meta['version'],turn=t,spec=spec,before=before)
        return jsonify(message='原轮次没有完整材料，请手动确认条件。'),410
    @app.post('/api/sessions/<sid>/restore')
    @app.delete('/api/sessions/<sid>')
    @wrapper
    def saved(db,sid):
        row=db.execute('select revision,focus,version,as_of from sessions where id=? and owner=?',(sid,owner())).fetchone()
        if not row:abort(404)
        if request.method=='DELETE':
            db.execute('delete from sessions where id=?',(sid,))
            for k,m in list(core.store.sessions.items()):
                if getattr(m,'saved_id',None)==sid and getattr(m,'owner',None)==request.cookies.get(COOKIE):
                    del core.store.sessions[k]
            if hasattr(core,'decks'):core.decks.clean()
            return jsonify(deleted=True)
        return jsonify(restore(core,db,sid,*row))
