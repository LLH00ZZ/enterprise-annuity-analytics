"""Deterministic slot resolution with optional advisory retrieval."""
from normalize import *
from retrieve import ranked,rerank,constrain,bm
from index import open_index,DATA
from clients import Client
from retrieval_probe import load,sha
from build_corpus import family
MODES=('legacy','rules','bm25','dense','rrf','rank','constrained','shadow','enhanced')
def setup(service):
    if service.mode not in MODES:raise ValueError('mode')
    if service.mode=='rules':return
    try:
        ix=open_index()
        service.settings.update(ix=ix)
        if service.settings.get('replay'):
            path=DATA/(service.settings['replay']+'-cache.json')
            service.settings['cache']=load(path) if path.is_file() else {}
    except (OSError,ValueError,KeyError,AssertionError,RuntimeError):
        service.mode='legacy';service.settings['rollback']='index'
def clues(s):
    pats={'enterprise_count':'家(?:公司|单位|企业)|企业家数|企业数',
        'employee_wan':'员工|职工|多少人|多少名|上班族|几个人',
        'assets_wan':'盘子|打理|管.{0,6}钱|钱.{0,3}管|在管|管着|手里|规模|管理资产',
        'accumulated_yi':'攒|存下|存了|结余|积累',
        'operating_assets_yi':'运作|拿去投资|实际投资|投资资产净值',
        'share_pct':'占|几成|份额','portfolio_count':'组合|几只',
        'mean_wan':'平均|每个|每只','scale_top':'最多|最大|最少|最小|前[一二三四五六七八九十0-9]',
        'scale_cut':'超过|不低于|低于|高于|至少|大于|小于|不少于',
        'ytd':'当年|年初|本年','roll3':'近三年累计|滚动三年'}
    return {k:[m.span() for m in re.finditer(pat,s)] for k,pat in pats.items() if hit(s,pat)}
def options(f,ev):
    s=f['s']
    allow=set(ev)
    if '全国' in s:allow &= set(cat.NAT)
    if f['ids']:allow-=set(cat.NAT)
    if 'enterprise_count' in allow and 'employee_wan' in allow:
        if hit(s,'家(?:公司|单位)'):allow.discard('employee_wan')
    if 'scale_top' in allow or 'scale_cut' in allow:allow&={'scale_top','scale_cut'}
    if 'share_pct' in allow:allow={'share_pct'}
    if 'mean_wan' in allow and '组合' in s:allow={'mean_wan'}
    if 'portfolio_count' in allow:allow.discard('assets_wan')
    return allow
def weak(f,p):
    s=f['s']
    if f['relation'] or hit(s,'样本|纳入|收益|回报|业绩|固收|含权|单一|集合|当年|近三年|出处|证据|来源'):return False
    if p and (p.get('metrics') or p.get('trace') or p.get('combined')):return False
    return bool(hit(s,'盘子|手里|打理|管.{0,6}钱|钱.{0,4}管|在管|管着|攒|存下|存了|拿去投资|实际投资|几成|占.{0,10}(?:多少|百分|市场)|家单位|家公司|多少人|多少名|上班族|几个人|几个组合|只组合|平均每|每个组合'))
def canonical(k,f):
    s=f['s']
    label={'scale_top':'管理规模排名','scale_cut':'管理规模','employee_wan':'全国职工人数','enterprise_count':'全国企业数','mean_wan':'平均组合规模','portfolio_count':'组合数','operating_assets_yi':'全国投资资产净值','accumulated_yi':'全国积累基金','share_pct':'市场份额','assets_wan':'管理规模'}
    if k not in label:return None
    if k in ('scale_top','scale_cut') and not hit(s,'前|最大|最多|最小|最少|超过|大于|低于|不足|至少|不低于|高于|小于'):return None
    return s+label[k]
def ambiguous(f,keys):
    names=[cat.LABELS.get(metric(k),(k,))[0] for k in sorted(keys)]
    if len(names)<2:names=['管理规模','投资业绩'] if f['ids'] else ['建立企业数','参加职工数']
    ask('请确认想查的指标，'+ '还是'.join(names[:2])+'？',names[:2],dict(ids=f['ids'],start=f['start'] or f['end'],end=f['end']))
def decision(state,text,meta,aliases,last,pending,prior):
    tr=state['trace'];mode=state['mode']
    f=transform(text,meta,aliases,last,pending,prior)
    args=meta,aliases,last,pending,prior
    raw=f['s'];ev=clues(raw)
    tr.update(hits=ev,unit=f['unit'],relation=f['relation'],query_sha=sha(f['query']))
    p=error=None
    try:p=rules(f,*args)
    except Clarify as e:
        if e.status in ('unavailable','denied','reset'):raise
        error=e
    if mode=='rules' or not weak(f,p):
        if error:raise error
        tr.update(route='rule',labels=label_plan(p))
    else:
        ix=state['ix'];docs=ix['corpus']['docs']
        live=state['live'];client=Client('live' if live else 'offline',state.get('cache'))
        tr.update(route='search',calls=client.calls,version=ix['id'])
        q=f['query']
        rawrank=ranked(ix,q,Client('offline') if mode=='bm25' else client)
        tr.update(rawrank)
        allow=options(f,ev)
        pool,excluded=constrain(rawrank['rrf'],f,docs)
        if mode in ('bm25','dense','rrf','rank'):
            pool=rawrank[mode if mode!='rank' else 'rrf']
        else:
            for k in sorted(allow):
                if k in ('scale_top','scale_cut') and k not in excluded:pool=[k]+[x for x in pool if x!=k]
        n=10
        tr.update(excluded=excluded,cut={x:'pool_limit' for x in pool[n:]},retained=pool[:1],pool=pool[:n])
        pool=pool[:n]
        disagreement=rawrank['bm25'][:1]!=rawrank['dense'][:1]
        competing=[k for k in pool if k in allow]
        enabled=set(state.get('rerank_families',[]))
        if mode=='rank' or ((disagreement or len(competing)>1) and enabled.intersection(competing) and mode in ('enhanced','shadow')):
            pool,scores=rerank(ix,q,pool,client)
            tr.update(rerank=pool,scores=scores)
        tr['hits_cache']=client.hits
        if mode in ('bm25','dense','rrf','rank'):chosen=pool[:1]
        else:chosen=[k for k in pool if k in allow]
        if len(chosen)!=1 or not (s:=canonical(chosen[0],f)):ambiguous(f,allow)
        p=rules(f,*args,s=s)
        if label_plan(p)!=chosen:ambiguous(f,allow)
        tr.update(labels=chosen)
    if p.get('end')!=f['end'] and f['end'] and f['start']:refuse('请重新指定季度。')
    if mode not in ('legacy','rules'):
        docs=state['ix']['corpus']['docs']
        keys=[k for k,d in docs.items() if d['type']=='rule']
        scores=bm(state['ix'],keys,f['query'])
        tr['rules']=sorted({x for k in tr['labels'] if k in docs for x in docs[k]['mandatory']}|set(sorted(scores,key=scores.get,reverse=True)[:2]))
        choices=[k for k,d in docs.items() if d['type']=='template' and k==family(p)]
        # Exactly one template per compatible family today. Never spend a second rerank call.
        tr['sql_rerank']='off' if not state.get('sql_rerank') else 'no_competition'
        if state.get('sql_rerank') and len(choices)>1 and not tr.get('rerank'):
            client=Client('live' if state['live'] else 'offline',state.get('cache'))
            choices,_=rerank(state['ix'],f['query'],choices[:10],client)
            tr.setdefault('calls',[]).extend(client.calls)
            tr['sql_rerank']='tested'
        tr['template']=choices[0] if choices else None
        tr['provenance']={k:('time_relation' if k=='metric' and f['derived'] else 'retrieved' if k=='metric' and tr['route']=='search' else 'context' if f['old'].get(k)==v and k not in ('asc','chart','explain') and not (k=='ids' and f['ids'] or k in ('start','end') and f['start']) else 'explicit_or_derived') for k,v in p.items()}
        tr['plan_sha']=sha(p)
    return p
def decide(state,*args):
    if state['mode']!='shadow':return decision(state,*args)
    try:new=decision(state,*args)
    except Clarify as e:new=e.status
    except Exception:new='error'
    try:old=intent.parse(*args)
    except Clarify as e:
        state['trace']['changed']=new!=e.status;raise
    state['trace']['changed']=old!=new
    return old
