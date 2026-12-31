"""Per-session evidence journal, independent of the short-lived query cache."""
from planning.contracts import pack,require
from planning.memory import digest,key,fields
from collections import OrderedDict
import zlib,time,json,copy,re

def encode(obj):return zlib.compress(pack(obj).encode(),1)
def decode(blob):return json.loads(zlib.decompress(blob))
def identity(groups):
    def clean(g):
        p={k:v for k,v in g['filters'].items() if k not in ('chart','explain')}
        # Different units must keep independent charts and provenance.
        return p
    return digest([clean(g) for g in groups])

def report_charts(r,previous=()):
    """Keep the presentation choice separate from the verified result rows."""
    charts=r.get('charts',[])
    if not r.get('return_overview'):return charts
    view=r.get('requested_view','auto')
    prior={c['id']:c for c in previous}
    result=[]
    for chart in charts:
        c=dict(chart)
        # The overview also prepares hidden chart candidates. Only an explicit
        # chart request or a successful /plots display should add chart pages.
        if view==c['kind'] and not r.get('table_only') and (
                view not in ('bar','line','heat','facets') or
                view=='bar' and 'horizontal' in c['kinds']):
            c['displayed']=True
        elif view=='auto' and c['id'] in prior:
            old=prior[c['id']]
            if displayed(old) and old['kind'] in c['kinds']:
                c.update(displayed=True,kind=old['kind'],peer_visible=old.get('peer_visible',True))
        result.append(c)
    return result

def displayed(c):
    # Before 2.22 only a rendered plot carried a peer visibility preference.
    return c.get('displayed','peer_visible' in c)

class Journal:
    limit=20
    byte_limit=8*1024*1024
    def __init__(self,version):
        self.uid=key();self.version=version;self.entries=OrderedDict();self.skipped=OrderedDict()
    def trim(self):
        while len(self.entries)>self.limit or sum(len(v) for v in self.entries.values())>self.byte_limit:
            _,v=self.entries.popitem(last=False)
            for t in decode(v)['turns']:self.skipped[t]='超过保留上限'
        while len(self.skipped)>40:self.skipped.popitem(last=False)
    def summary(self):
        turns=[t for v in self.entries.values() for t in decode(v)['turns']]
        return dict(count=len(turns),turns=sorted(set(turns),key=lambda t:int(t[1:])),items=len(self.entries),skipped=dict(self.skipped))
    def capture(self,r,text,tr,committed):
        require(self.version==r['data_version'],'version')
        tid,rid=r['turn_id'],r['request_id']
        gs=r.get('groups') or []
        explain=bool(tr.get('explain_previous'))
        overview=r.get('return_overview')
        if not gs or tr.get('reference') or r.get('partial') or r['status']!='ok' or any(
                not g['sources'] or not (g['status']=='ok' or overview and g['status']=='no_data' and g['filters']['metric']=='return_pct')
                for g in gs):
            if r['status']!='reset':self.skipped[tid]='仅查看来源' if tr.get('reference') else '无完整可引用结果'
            self.trim();return
        if overview:
            from presentation.overview215 import checked
            checked(gs,overview,r.get('charts',[]))
        ident=identity(gs)
        # Same market rows can support different questions. Keep each focus's facts and evidence.
        if r.get('focus_ids'):ident=digest([ident,r['focus_ids']])
        if committed and (r.get('superseded') or re.search('说错|弄错|口误|打错|写错|纠正|更正|我错了|不是.*是|搞错',text)):
            for k,b in list(self.entries.items()):
                old=decode(b)
                if (r.get('superseded') or tr.get('anchor')) in old['turns']:
                    for t in old['turns']:self.skipped[t]='已纠正'
                    del self.entries[k]
        if ident in self.entries:
            obj=decode(self.entries[ident])
            if rid in obj['requests']:return
            obj['requests'][rid]=tid
            if explain:
                obj['turns'].append(tid)
                obj['explanations'][tid]=r['answer']
            else:
                self.skipped[tid]='图表合并至第 '+obj['turn'][1:]+' 轮' if r.get('charts') else '复用原结果'
            if r.get('charts') and not explain:
                obj['charts']=report_charts(r,obj['charts'])
                obj['groups']=gs
                if r.get('fact_set'):obj['facts']=r['fact_set']
        elif committed:
            obj=dict(turns=[tid],turn=tid,requests={rid:tid},charts=report_charts(r),groups=gs,
                     facts=r.get('fact_set',{}),actors=sorted({row['name'] for g in gs for row in g['rows'] if row.get('name')}),
                     analyses={},explanations={},title='、'.join(g['title'] for g in gs),answer=r['answer'])
        else:
            self.skipped[tid]='仅展示或材料已过期';self.trim();return
        if r.get('focus_ids'):obj['focus_ids']=list(r['focus_ids'])
        if overview:
            obj['return_overview']={'items':overview['items']}
        if len(obj['requests'])>40:
            for k in sorted(obj['requests'],key=lambda k:int(obj['requests'][k][1:]))[:-40]:
                del obj['requests'][k];obj['analyses'].pop(k,None)
        self.entries[ident]=encode(obj)
        self.trim()
        if ident not in self.entries:r['warnings'].append('本轮材料超出容量，未加入导出。')
    def lookup(self,result,chart):
        for blob in self.entries.values():
            obj=decode(blob)
            for c in obj['charts']:
                if c['result']==result and c['id']==chart:return c
    def preference(self,spec):
        for k,v in reversed(self.entries.items()):
            obj=decode(v)
            for c in obj['charts']:
                if c['id']==spec['id'] and (c['result']==spec['result'] or spec['result'] in obj['requests']):
                    if spec['kind'] not in c['kinds']:return False
                    reveal=bool(obj.get('return_overview') and not displayed(c))
                    if not reveal and c['kind']==spec['kind'] and c.get('peer_visible',True)==spec['peer_visible']:
                        return False
                    c.update(kind=spec['kind'],peer_visible=spec['peer_visible'])
                    if reveal:c['displayed']=True
                    self.entries[k]=encode(obj)
                    return True
        return False
    def attach(self,rid,answer):
        if answer.get('analysis_status') not in ('ready','fallback') or answer.get('data_version')!=self.version:return False
        for k,v in reversed(self.entries.items()):
            obj=decode(v)
            if rid not in obj['requests']:continue
            facts={x['id']:x['text'] for x in obj['facts'].get('choices',[])}
            claims=answer.get('claims',[])
            if not claims or not all(c.get('evidence') and all(facts.get(e)==c['text'] for e in c['evidence']) for c in claims):return False
            obj['analyses'][rid]=dict(claims=claims,origin=answer['origin'])
            self.entries[k]=encode(obj);self.trim()
            return True
        return False
    def freeze(self,revision):
        require(self.entries,'empty')
        items=list(map(decode,self.entries.values()))
        require(all(int(t[1:])<=revision for item in items for t in item['turns']),'stale')
        return dict(schema='materials.v1',journal=self.uid,data_version=self.version,revision=revision,
                    items=items,summary=self.summary(),checksum=digest(items))
def snapshot(core,sid,revision):
    with core.store.guard:
        session=core.store.sessions.get(sid)
        require(session and session.until>time.monotonic() and session.version==core.signature(),'expired')
        require(session.revision==revision,'stale')
        require(hasattr(session,'materials'),'empty')
        return session.materials.freeze(revision)
