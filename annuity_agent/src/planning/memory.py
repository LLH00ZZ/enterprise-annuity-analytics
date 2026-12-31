"""Optimistic per-turn transactions. Never hold a session lock around external calls."""
from collections import OrderedDict,deque
import time,threading,copy,uuid,hashlib
from .contracts import pack,require
from . import adapter as ad

def key():return uuid.uuid4().hex
def trim(d,n):
    while len(d)>n:d.popitem(last=False)
def digest(item):return hashlib.sha256(pack(item).encode()).hexdigest()
def fields(p):
    return {k:p[k] for k in ('topic','metric','ids','start','end','plan','category','kind','limit','relative','period','second_period') if k in p}

class Session:
    def __init__(self,version):
        self.version=version
        self.revision=0
        self.focus=self.pending=self.confirmed=self.last_attempt=None
        self.inflight={}
        self.turns=deque(maxlen=8)
        self.dialogue=OrderedDict()
        self.abstracts=OrderedDict()
        self.memory_options=('A',3)
        self.plans=OrderedDict()
        self.snapshots=OrderedDict()
        self.summary={}
        self.replies=OrderedDict()
        self.insights={}
        self.until=0
    def read(self,anchor):
        snap=self.snapshots.get(anchor)
        if snap and snap['until']>time.monotonic() and snap['hash']==digest(snap['groups']):
            return copy.deepcopy(snap['groups'])
    def history(self,anchor):
        # The index can find turns, but only verified plans feed a prompt.
        return {t:[fields(p) for p in self.plans[t]['plans']] for t in dict.fromkeys([anchor,self.focus,*list(self.plans)[-2:]]) if t in self.plans}
    def update(self,r,text,pending,config):
        now=time.monotonic()
        self.until=now+config['ttl']
        self.revision+=1
        turn=r['turn_id']
        self.turns.append(dict(id=turn,question=text[:180],status=r['status'],summary=r['answer'][:120]))
        if r.get('_unified'):
            from .state_transition import commit
            success=commit(self,r,pending)
        else:
            success=r['status'] in ('ok','no_data')
        if not r.get('_unified') and (pending or r['status'] in ('ok','no_data','reset')):self.pending=pending
        if r.get('groups') and not r.get('reference') and success and not r.get('partial'):
            groups=r['groups']
            self.focus=turn
            self.plans[turn]=dict(plans=[copy.deepcopy(g['filters']) for g in groups],provenance=r['understanding']['fields'],request=r['request_id'])
            if r.get('focus_ids'):
                self.plans[turn].update(focus_ids=list(r['focus_ids']),requested_view=r.get('requested_view','auto'))
            if r.get('return_overview'):self.plans[turn]['return_scope']=list(r['return_overview']['scope'])
            self.summary[turn]=[(g['id'],g['filters']['metric'],g['id']+':E1') for g in groups]
            self.snapshots[turn]=dict(until=now+config['snapshot_ttl'],groups=copy.deepcopy(groups),hash=digest(groups))
            trim(self.plans,100 if config.get('planner_strategy')=='v3' else 20);trim(self.snapshots,3)
            self.summary={t:v for t,v in self.summary.items() if t in self.plans}
            self.insights={t:v for t,v in self.insights.items() if t in self.plans}
        r.update(revision=self.revision,base_turn_id=self.focus)
class SessionStore:
    def __init__(self,cfg):
        self.cfg=cfg;self.sessions=OrderedDict()
        self.guard=threading.RLock()
    def begin(self,sid,version,req,reset=False):
        with self.guard:
            now=time.monotonic()
            previous_owner=getattr(self.sessions.get(sid),'owner',None)
            for k,v in list(self.sessions.items()):
                if v.until<=now:del self.sessions[k]
            s=self.sessions.get(sid)
            if s is None or s.version!=version:
                s=self.sessions[sid]=Session(version);s.until=now+self.cfg['ttl']
                if previous_owner:s.owner=previous_owner
            self.sessions.move_to_end(sid);trim(self.sessions,self.cfg['memory_limit'])
            token=req.get('client_request_id')
            if token in s.replies:
                h,r=s.replies[token]
                require(h==digest(req) and r['revision']==s.revision,'stale')
                return None,copy.deepcopy(r)
            if token in s.inflight:require(False,'stale')
            require(req.get('expected_revision',s.revision)==s.revision,'stale')
            if req.get('base_turn_id'):require(req['base_turn_id'] in s.plans,'stale')
            if reset:
                new=Session(version);new.revision=s.revision
                if hasattr(s,'owner'):new.owner=s.owner
                new.until=now+self.cfg['ttl'];s=self.sessions[sid]=new
            if token:
                if 'choice_id' in req:
                    c=s.pending or {}
                    require(req.get('clarification_id')==c.get('id') and req['choice_id'] in c.get('choices',{}),'stale')
                    if 'revision' in c:require(c['revision']==s.revision and c['expires']>now,'stale')
                require(len(s.inflight)<16,'stale')
                s.inflight[token]=s.revision
            return (s,s.revision),None
    def finish(self,sid,ticket,r,text,pending,req):
        with self.guard:
            s,rev=ticket
            previous=s.focus
            require(s is self.sessions.get(sid) and s.revision==rev and s.until>time.monotonic(),'stale')
            require(s.until>time.monotonic(),'stale')
            s.update(r,text,pending,self.cfg)
            if self.cfg.get('planner_strategy')=='v3':
                from .recall218 import record
                record(s,r,req.get('question',text),text,previous,s.focus==r['turn_id'],self.cfg)
            s.inflight.clear()
            token=req.get('client_request_id')
            if token:
                s.replies[token]=digest(req),copy.deepcopy(r)
                trim(s.replies,2)
    def remember(self,sid,rid,answer):
        with self.guard:
            s=self.sessions.get(sid)
            if not s or s.until<=time.monotonic() or answer.get('analysis_status') not in ('ready','fallback'):return
            for t,info in s.plans.items():
                if info['request']!=rid:continue
                entry=s.dialogue.get(t)
                if entry and answer.get('data_version')!=entry['version']:return
                s.insights[t]=copy.deepcopy(answer)
                if entry:s.dialogue[t]=dict(entry,insight=[c['text'] for c in answer.get('claims',[])])
                break
