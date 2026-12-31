"""One signed, immutable parent snapshot. Models choose order and business relations only."""
import json,time,hashlib
from decimal import Decimal as D
from . import understanding,adapter as ad
from .contracts import pack,require
from .executor import delta,E
from .schema213 import MANAGER_OVERVIEW
from insight.service import Analysis,settings
from insight import facts

LIMITS={'no_causal_inference':'这些数据不能证明因果关系，也不能据此评定综合冠军。','single_period':'单季披露不足以判断长期投资能力。','distinct_periods':'报告期不同，仅并列展示，不能判断同期领先方。'}
def overview_fact(p,rows):
    k=p['metric']
    if k=='share_pct' and len(rows)>=5:
        leading=sorted(rows,key=lambda x:D(x['assets_wan']),reverse=True)[:5]
        total=sum(D(x['assets_wan']) for x in rows)
        require(total>0 and total==D(rows[0]['total_wan']),'market_total')
        share=sum(D(x['assets_wan']) for x in leading)*100/total
        return f"{p['end']} 管理规模前五家的市场份额合计为 {share:.2f}%。"
    high=max(D(x[k]) for x in rows)
    names='、'.join(x['name'] for x in rows if D(x[k])==high)
    value=f'{high:,.2f} 亿元' if k=='assets_yi' else f'{high:,} 个'
    label='管理规模最大' if k=='assets_yi' else '组合数量最多'
    return f"{p['end']} {names}的{label}，为 {value}。"

def material(groups):
    evidence={};sources={};cards={};relations={};texts={};actors=[];quarters=set();leaders=[]
    overview=(len(groups)==3 and {g['filters']['metric'] for g in groups}==set(MANAGER_OVERVIEW)
              and all(not g['filters']['ids'] and not g['filters'].get('limit') and g['filters']['start']==g['filters']['end']==groups[0]['filters']['end']
                      and g.get('valid')==len(g['rows'])>=5 for g in groups))
    for g in groups:
        p=g['filters'];rr=g['rows'];k=p['metric'];tid=g['id'];eid=tid+':E1'
        require(g['status']=='ok' and rr and not p.get('combined') and not any(p.get(i)=='*' for i in ad.cat.DIM),'scope')
        diff=E.verify(p,rr)
        d=delta(p,rr,diff)
        require(d==g['delta'],'delta')
        quarters.add((p['start'],p['end']))
        actors.append(tuple(p['ids']))
        unit=ad.srv.label(k)[1]
        title=g['title']
        if p['topic']=='performance':title=ad.base_service.performance_label(rr[0])+'收益率' if k=='return_pct' else title
        if d:
            a,b=d['operands']
            suffix='higher' if k=='return_pct' else 'larger'
            opts=['A_'+suffix,'B_'+suffix,'tie']
            choice=0 if D(a)>D(b) else 1 if D(a)<D(b) else 2
            leaders.append('AB='[choice])
            relations[eid]=opts[choice]
            names=[r['name'] for r in rr]
            line=title+'持平' if choice==2 else names[choice]+'的'+title+'比'+names[1-choice]+'高 '+format(abs(D(d['value'])),',f')+' '+d['unit']
            texts[eid]=p['end']+' '+line+'。'
            cards[eid]=dict(task_id=tid,metric=title,A=a,B=b,unit=unit,options=opts)
        else:
            fact=overview_fact(p,rr) if overview else g['answer']
            cards[eid]=dict(task_id=tid,metric=title,observations=fact[:350],options=['reported'])
            relations[eid]='reported';texts[eid]=fact
        keys=[]
        for src in g['sources']:
            key=f"{tid}:{src['record_id']}:{src['field_name']}"
            keys.append(key);sources[key]=[dict(src,name=title)]
        require(keys,'evidence')
        evidence[eid]=dict(formula=g['method'],source_keys=keys)
        if overview and k=='share_pct':evidence[eid]['formula']='管理规模前五家合计 ÷ 全部投管人管理规模合计 × 100%'
    different=len(quarters)>1
    limits=['no_causal_inference']+(['distinct_periods'] if different else ['single_period'] if all(a==b for a,b in quarters) else [])
    subject=None
    if different or len(leaders)!=len(groups) or len(set(actors))>1:relation='parallel_facts'
    elif set(leaders)=={'='}:relation='tie'
    elif '=' in leaders:relation='mixed'
    elif len(set(leaders))==1:relation='same_leader';subject=leaders[0]
    else:relation='different_leaders'
    return dict(comparable=relation!='parallel_facts',cards=cards,relations=relations,limits=limits,relation=relation,subject=subject,evidence=evidence,sources=sources,texts=texts)
def prompt(m):
    return ('你是企业年金分析师。只返回严格JSON，禁止自由文本。按业务重要性排列各组，每个编号恰一次。对每项比较数值，从options中选正确关系。'
        '跨组可比=true表示同一季度、A始终是同一机构，B始终是另一家。若所有选项前缀均为B_，必须same_leader且subject为B。同理均为A_填same_leader和A；含A_和B_为different_leaders，全平tie，部分持平mixed。仅当跨组可比=false时一律parallel_facts。除same_leader外subject为null。'
        '必须先输出claims再按各条relation首字母判断headline，最后limitations逐字复制。headline.evidence列出所有编号。'
        '示例结构 {"schema":"aggregate.v1","claims":[{"task_id":"x","id":"x:E1","relation":"A_larger"},{"task_id":"y","id":"y:E1","relation":"A_higher"}],"headline":{"relation":"same_leader","subject":"A","evidence":["x:E1","y:E1"]},"limitations":[]}。只分析以下实际数据。'
        +pack({'跨组可比':m['comparable'],'facts':m['cards'],'limitations':m['limits']}))
def validate(m,o):
    require(set(o)=={'schema','headline','claims','limitations'} and o['schema']=='aggregate.v1','schema')
    h=o['headline'];ids=set(m['cards'])
    require(type(h)==dict and set(h)=={'relation','subject','evidence'} and h['relation']==m['relation'] and h['subject']==m['subject'],'relation')
    require(type(h['evidence'])==list and len(h['evidence'])==len(ids) and set(h['evidence'])==ids,'citations')
    require(type(o['claims'])==list and len(o['claims'])==len(ids) and o['limitations']==m['limits'],'limits')
    order=[]
    for c in o['claims']:
        eid=c['id']
        require(eid in ids and eid not in order and c==dict(task_id=m['cards'][eid]['task_id'],id=eid,relation=m['relations'][eid]),'claim')
        order.append(eid)
    return order
def render(m,groups,order):
    name=groups[0]['rows'][int(m['subject']=='B')].get('name','')
    summary={'same_leader':name+'在所比较的指标上均领先。','different_leaders':'两家机构各有领先指标。','tie':'各项指标均持平。','mixed':'各项结果并不一致，部分持平。','parallel_facts':'以下按各自口径并列展示。'}
    claims=[dict(text=summary[m['relation']],evidence=order)]+[dict(text=m['texts'][k],evidence=[k]) for k in order]
    return dict(analysis_status='ready',origin='model_verified',protocol='aggregate.v1',claims=claims,evidence=m['evidence'],extra_sources=m['sources'],limitations=[LIMITS[k] for k in m['limits']])
class ParentAnalysis(Analysis):
    def __init__(self,coordinator):
        cfg=dict(settings(),model=coordinator.cfg['model'])
        if coordinator.cfg.get('planner_strategy')=='v3':cfg['workers']=6
        super().__init__(coordinator,cfg,infer=self.infer_single)
    @staticmethod
    def infer_single(book,cfg,stats):
        from insight import gateway
        events=[];stats['calls']=1
        try:
            prompt=gateway.prompt(book)+'。判定规则：份额变化为正即机构增速高于行业，负则低于行业，禁止比较两个增量金额的大小来推断增速。名次数字减小表示排名提升；名次相同同时检查份额是否变化。优先比较两家原值。选择最有把握的2项（只有1项时选1项）。'
            # A manual retry must not repeat a timed-out reasoning pass.
            if stats.get('attempt',1)>1:
                return understanding.call('insight_retry',prompt,events,max(1,cfg['deadline']-2))
            return understanding.call('insight',prompt,events,max(1,cfg['deadline']-2))
        finally:
            if events:stats.update(events[0])
    def publish_result(self,text,sid,r):
        groups=r.get('groups',[])
        with self.lock:
            if self.inner.cfg.get('planner_strategy')=='v3':
                if r['status']=='reset':
                    for old,obj in list(self.entries.items()):
                        if obj['sid']==sid:self.forget(old)
            else:self.forget(self.latest.get(sid))
            if not self.enabled or not groups or r.get('reference') or r.get('table_only'):return
            if r.get('fact_set'):
                if len(groups)>1 and not self.inner.cfg['aggregate']:return
                from narrative214 import publish
                return publish(self,sid,r,text)
            if len(groups)==1:
                self.publish(text,sid,r)
                return
            if r.get('partial') or any(g['status']!='ok' for g in groups) or not self.inner.cfg['aggregate']:
                r['warnings'].append('仅展示已核验部分，未生成跨组解读。');return
            data=pack(groups).encode()
            if len(data)>self.budget:return
            now=time.monotonic()
            for key,e in list(self.entries.items()):
                if e['expires']<=now:self.forget(key)
            while self.entries and (len(self.entries)>=self.cfg['limit'] or sum(len(x['body']) for x in self.entries.values())+len(data)>self.budget):self.forget(next(iter(self.entries)))
            scope=' · '.join(g['title'] for g in groups)
            rid=r['request_id']
            self.entries[rid]=dict(sid=sid,multi=True,body=data,hash=hashlib.sha256(data).hexdigest(),version=r['data_version'],scope=scope,
                expires=now+self.cfg['ttl'],signature=self.inner.dbstate,attempt=0)
            self.latest[sid]=rid
            r['analysis']=dict(eligible=True,trigger='auto' if self.cfg['automatic'] else 'manual',scope_label=scope,reason_code=None)
    def current(self,rid,e):
        if e.get('v3'):
            return (self.entries.get(rid) is e and time.monotonic()<e['expires'] and
                    self.inner.signature()==e['signature'] and e['version']==self.inner.meta['version'])
        return super().current(rid,e)
    def compute(self,rid,e,stats):
        if e.get('v3'):
            from narrative214 import compute
            return compute(e,stats)
        if not e.get('multi'):return super().compute(rid,e,stats)
        stats.update(schema='aggregate.v1')
        try:
            groups=json.loads(e['body']);m=material(groups)
            with self.lock:
                if not self.current(rid,e):return dict(analysis_status='stale')
            events=[];stats['calls']=1
            o=understanding.call('aggregate',prompt(m),events,max(.01,e['deadline']-time.monotonic()))
            stats.update(events[0])
            return render(m,groups,validate(m,o))
        except Exception as err:
            stats['failure']=type(err).__name__
            return dict(analysis_status='fallback',reason_code='invalid',limitations=['综合解读未通过核验，保留各组表格和来源。'])
    def insight(self,obj):
        result,code=super().insight(obj)
        if code==200:
            self.inner.store.remember(obj['session_id'],obj['request_id'],result)
            with self.inner.store.guard:
                session=self.inner.store.sessions.get(obj['session_id'])
                if session and session.until>time.monotonic() and hasattr(session,'materials'):
                    session.materials.attach(obj['request_id'],result)
        return result,code
