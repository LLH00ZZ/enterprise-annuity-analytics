"""Validate, bind and freeze every task before exposing a plan to the executor."""
from .reducer import *
from .schema213 import NAT,PERF,MATRIX,frozen,MANAGER_OVERVIEW
from .memory import digest
from intent import refuse
DIRECT={'assets_wan':'管理规模|(?<!样本)规模|管理资产|年金资产有多少|管理多少年金|管了多少|钱数',
'share_pct':'市场份额|份额|占比|占市场|占整个|各占多少|占全市场|市场占有率',
'portfolio_count':'组合数|几个投资组合|组合个数|几个组合',
'return_pct':'收益率|回报率|业绩','enterprise_count':'企业数|多少家企业|企业有多少家|多少家单位',
'employee_wan':'职工人数|参加职工|多少职工','accumulated_yi':'积累基金|累计基金',
'operating_assets_yi':'投资资产净值|运作资产'}
ALL_MANAGERS=(r'(?:各[个家位]?|每一?[个家]|所有|全体|全部|逐家|按|(?<!部)分)的?'
              r'(?:投管人|投资管理人|投管机构|投资管理机构|机构)|各家(?!庭)|投管人(?:逐家|明细|分别|各自)')
def asks_all(s):
    return bool(hit(s,ALL_MANAGERS) and not hit(s,'这几家|上述|这两家|这三家|不看各|不要各'))

def full_list(p):
    return (MATRIX[p['metric']]['grain']=='manager' and not p['ids']
            and not any(p.get(k) for k in ('limit','negative','cut')))

def evidence(s):
    keys=[k for k,rx in DIRECT.items() if hit(s,rx)]
    if hit(s,'环比|同比|增量|增长率|集中度|平均|中位数|行业总规模|合计规模|排名第|相对差|样本|份额变化'):return [],[]
    if 'employee_wan' in keys and 'enterprise_count' in keys:keys.remove('enterprise_count')
    if 'return_pct' in keys and hit(s,'固定收益类|固收类') and not hit(s,'收益率|业绩|回报率'):keys.remove('return_pct')
    denied=[]
    for chunk in re.split('[,，。!?]',s):
        local=[k for k in keys if hit(chunk,DIRECT[k])]
        if len(local)==1 and hit(chunk,'不看|不要|不用|无需|不放|省了|别列|不关心|排除|去掉') and not hit(chunk,'不要分析|不用解读'):denied+=local
        if len(local)>1:
            for k in local:
                if hit(chunk,'(?:替掉|替换掉|不看|不要|不用|别列|去掉)(?:刚才的)?(?:'+DIRECT[k]+')'):denied.append(k)
    return [k for k in keys if k not in denied],denied
def clues(s,ctx,svc):
    named,spans=mentions(s,svc)
    hist=ctx['history'].get(ctx['focus'],[])
    ids=hist[0]['ids'] if hist else []
    expected=actor_constraint(s,ids,named,spans)
    desired,denied=evidence(s)
    d=dict(点名=named,可引用名单=ids,时间线索=temporal(s),明确指标=desired,排除指标=denied)
    pending=ctx.get('pending') or {}
    # A metric choice resolves the pending request without losing its manager scope.
    resume_all=('metric' in pending.get('blocked',[]) and not pending.get('expired')
                and pending.get('base')==ctx['focus'] and not d['时间线索'] and bool(desired)
                and not set(desired)&NAT and any(asks_all(q) for q in pending.get('requests',[])))
    if not named and (asks_all(s) or resume_all):
        d['全部投管人']=True
    if (d.get('全部投管人') or named) and len(hist)==1 and hist[0]['metric'] in ('accumulated_yi','operating_assets_yi'):
        d['上轮全国资金指标']=hist[0]['metric']
    if (d.get('全部投管人') and not desired and not denied and len(hist)==1
            and hist[0]['metric']=='overview' and not hit(s,'拆分|分摊|拆开|原值|原口径')):
        d['投管人概况指标']=list(MANAGER_OVERVIEW)
    index=hit(s,r'第([一二两三四五六七八]|[1-8])(?:项|组|张表)')
    if index and num(index[1])<=len(hist) and not named:
        selected=hist[num(index[1])-1]
        d['按序选取的任务']=selected
        if not hit(s,'只留|第一家|第二家|去掉|拿掉|前者|后者'):expected=selected['ids']
    if hist and not expected and not named and not d.get('全部投管人') and not hit(s,'前者|后者|第|家去|只|去掉|移除|拿掉|排除|倒过来|反过来|交换|互换|中间|全国|左|右|名单|顺序|删|不放|不管|留|前面|后面|位置'):
        expected=ids
    if hist and any(p['topic']=='performance' for p in hist):
        prior=next(p for p in hist if p['topic']=='performance')
        d['已确认业绩三维按此继承']=[part or prior[k] for part,k in zip(basis_evidence(s),('plan','category','kind'))]
    if expected:d['按原文可验证的有序机构']=expected
    if hit(s,'计划|固收|含权|收益|业绩|当年累计|三年累计'):d['业绩维度']=basis_evidence(s)
    if hist and d['时间线索'] in ('yearend','latest'):
        d['该时间对应的报告期']=period(d['时间线索'],hist[0],svc.meta)[1]
    if len(ids)>1 and len(named)==1 and hit(s,r'它(?!们)') and not hit(s,'前者|后者|第一家|第二家'):
        names=svc.meta['rosters'][hist[0]['end']]
        ask('这里的“它”指哪家机构？',[names[i] for i in ids],{'blocked':['reference']})
    if not hist and hit(s,r'它(?!们)|那家|这家|刚才|前者|后者|上轮') and len(named)<2:ask('没有可引用的结果，请补充机构和报告期。',[],{'blocked':['reference']})
    if hit(s,'百分比|换成比例|转成比例') and not hit(s,'份额|增长|相对|为基准|占比|不要百分比') and hist and hist[0]['metric']=='assets_wan':
        ask('请确认百分比的分母。',['比较市场份额','相对差距','各自增长率'],{'blocked':['denominator']})
    return d
def binding(s,o,ctx,mem,svc,tr,hints):
    anchor=o['base'] or ctx['focus']
    if ctx['explicit']:require(anchor==ctx['focus'],'anchor')
    if anchor!=ctx['focus'] and not hit(s,'最初|开始|之前|前面|轮|上次|原先'):require(False,'wrong_history')
    tr['anchor']=anchor or None
    history=ctx['history'].get(anchor,[])
    new=o['op']=='new' and not o['base'] and not ctx['explicit']
    fresh=new and bool(hints['时间线索']) and bool(hints['点名'] or hit(s,'全国'))
    tr['fresh']=fresh
    if fresh:history=[]
    group=o.get('group')
    idx=hit(s,r'第([一二两三四五六七八]|[1-8])(?:项|组|张表)')
    if idx:
        if group:require(num(idx[1])==group,'wrong_group')
        group=num(idx[1])
    if group:
        if group>len(history):ask('该项尚未完成，请先重试或指定指标。',[],{'blocked':['group']})
        history=[history[group-1]]
    last=history[0] if history else {}
    old=last.get('ids',[])
    named,spans=mentions(s,svc)
    ids=o['ids']
    draft=ctx.get('pending') or {}
    if fresh:draft={}
    allowed=set(named+old)
    for prev in draft.get('requests',[]):allowed.update(identify(prev,svc.aliases,[]))
    cond=actor_constraint(s,old,named,spans)
    row=hit(s,r'第?([一二三四五六七八九十]|\d+)行')
    rank=hit(s,r'(?:排名|行业)第([一二三四五六七八九十]|\d+)(?!轮)')
    if (row or rank) and last:
        if len(history)>1:ask('请说明引用哪张表。',[],{})
        if row:
            snap=mem.read(anchor)
            if not snap:ask('表格已过期，请重新查询后指定行。',[],{})
            rows=snap[(group or 1)-1]['rows']
            n=num(row[1])
            candidates=[rows[n-1].get('manager_id')] if 0<n<=len(rows) else []
        else:
            c=ad.cat
            with c.closing(c.ro()) as db:
                rows=c.q.scale(db,last['end'])['items'] if last['topic']=='scale' else c.q.performance(db,last['end'],last['plan'],last['category'],last['kind'])['items'] if last['topic']=='performance' else []
            candidates=[r['manager_id'] for r in rows if r.get('rank')==num(rank[1])]
        if len(candidates)!=1 or not candidates[0]:ask('该位置没有唯一机构，请直接说明名称。',[],{})
        ids=cond=candidates;allowed.update(ids)
    elif o.get('row'):require(False,'row_evidence')
    require(set(ids)<=allowed,'UNBOUND_ACTOR')
    if group and not named and hints.get('按原文可验证的有序机构'):
        cond=hints['按原文可验证的有序机构']
    if cond:require(ids==cond,'WRONG_ORDER_OR_ROLE')
    if named and not cond and not draft:
        if len(named)==1 and len(old)==2 and hit(s,'单独|只看|只留|只保留') and not hit(s,'去掉|排除'):require(ids==named,'focus')
        require(set(named)-set(old)<=set(ids),'ACTOR_LOST')
    if o['op']=='replace' and old and not fresh and hit(s,'换成|替换|顶替|改为|换掉|换作|取代|位置给|改用') and not (len(old)==1 and cond==named and len(named)==2):
        require(len(ids)==len(old) and set(named)-set(old)<=set(ids),'REPLACEMENT')
        if len(set(named)-set(old))==1 and len(old)==2 and len(set(named)&set(old))==1 and hit(s,'换成|替换为|顶替') and not hit(s,'保留|照旧|不动|别动|留着|不变'):
            require(not set(named)&set(old)&set(ids),'REMOVED_ACTOR_PRESENT')
    if o['op']=='reorder' and old:require(set(ids)==set(old),'REORDER')
    if o['op']=='add' and not hit(s,'去掉|不管|排除|拿掉'):require(set(old)<=set(ids),'KEPT_ACTOR_LOST')
    if len(old)==1 and not named and hit(s,'两家|这俩'):ask('上一轮只有一家，另一家是哪家？',[],{'blocked':['actor']})
    if hit(s,'两家|这俩') and not hit(s,'只|拿掉|去掉|删|不放|排除|哪两家|前两家'):require(len(ids)==2,'pair')
    if not hints.get('全部投管人') and not named and not cond and old and not hit(s,'表|行|第|前者|后者|只|仅|去掉|删|移除|不放|倒|交换|换位|最后|全国|前面|后面|排除|剩下|另一|那家|单独|榜单|全行业|排名') and not draft:
        require(ids==old,'KEPT_ACTOR_LOST')
    return history,last,ids,draft

def verify(s,o,ctx,mem,svc,tr,hints):
    history,last,ids,draft=binding(s,o,ctx,mem,svc,tr,hints)
    oldmetrics=[p['metric'] for p in history]
    ks=o['metrics']
    explicit=hints['时间线索']
    token=o['time']
    dual=o.get('periods')
    if dual:
        require(len(ids)==2 and explicit==':'.join(dual) and dual[0]!=dual[1],'different_periods')
        tr['different_periods']=True
    elif explicit:
        if token!=explicit:
            require(bool(token) and period(explicit,last,svc.meta)==period(token,last,svc.meta),'PERIOD_UNRESOLVED')
        token=explicit
    elif not draft and token and not dual:
        if not hit(s,r'年|季|Q[1-4]|月|期末'):
            require(last and period(token,last,svc.meta)==(last['start'],last['end']),'UNBOUND_PERIOD')
    if not token and not last and not dual:ask('请指定报告季度。',svc.meta['quarters'][-3:],{'blocked':['period']})
    expected=hints['明确指标']
    skip=hints['排除指标']
    all_managers=hints.get('全部投管人')
    if all_managers:
        require(not ids,'全部投管人用空名单查询')
    if hints.get('投管人概况指标') and hit(s,'情况|概况|怎么样|如何|分别|呢') and not hit(s,'率|收益|增长|排名|集中度|前[一二三四五六七八九十0-9]|同比|环比|平均|增量|组合|多少|只看|仅看|市场|占|变化'):
        require(ks==hints['投管人概况指标'],'请按顺序返回投管人概况的全部三项指标')
    if all_managers or hints.get('上轮全国资金指标'):
        if (expected and set(expected)<=NAT) or (last.get('metric') in NAT and not expected and hit(s,'拆分|分摊|拆开|原值|原口径')):
            ask('该全国指标没有投管人明细。要改查投管人管理规模还是市场份额？',['管理规模','市场份额'],{'blocked':['metric']})
        require(not set(ks)&NAT,'投管人明细不能返回全国指标，请核对指标口径')
    require(not set(skip)&set(ks),'EXCLUDED_METRIC')
    require(ks,'MISSING_METRIC')
    for k in expected:
        if k=='assets_wan' and set(ks)&{'assets_yi','total_wan','mean_wan','cr5_pct'}:continue
        require(k in ks,'METRIC_DROPPED')
    if oldmetrics and hit(s,'之外|除了|顺便|再列|也要|一起列|还要|都留|也保留|各加一列') and not skip:
        require(set(oldmetrics)<=set(ks),'METRIC_DROPPED')
    if not expected and not draft and not tr.get('selected') and oldmetrics and not hints.get('上轮全国资金指标') and not hints.get('投管人概况指标') and not hit(s,'率|收益|回报|口径改|规模|份额|组合|比例|百分|占|职工|企业|人数|人|金额|元|增长|平均|同比|环比|净值|只要|固收|含权|集合|多少家|多大|市场'):
        require(ks==oldmetrics,'UNBOUND_METRIC')
    if expected and not hit(s,'之外|除了|同时|再列|再加|顺便|都|也要|一起|还要|保留|规模前|前.+家|各加一列') and not draft:
        require(set(ks)<=(set(expected)|({'assets_yi','total_wan','mean_wan'} if 'assets_wan' in expected else set())),'EXTRA_METRIC')
    inherited_all=history and all(full_list(p) for p in history) and not tr.get('fresh') and o['op'] in ('keep','all','resume')
    if not ids and not set(ks)<=NAT|{'total_wan','cr5_pct'} and not (all_managers or inherited_all or hit(s,'行业|全体|全部|所有|排名|前[一二三四五六七八九十两0-9]|哪些')):
        ask('请指定要查询的投管人。',[],{'blocked':['actor']})
    if draft and draft.get('expired') and not tr['fresh']:ask('修改已过期，请重新说明查询条件。',[],{})
    if draft and draft.get('blocked') and not tr['fresh']:
        prior=draft.get('requests',[])
        for text in prior:
            if 'basis' in draft['blocked'] or hit(text,'固收|含权|固定收益|单一计划|集合计划'):
                for v,w in zip(basis_evidence(text),basis_evidence(s)):
                    if v and not w:require(v in o.get('basis',[]),'PENDING_CONFLICT')
            if 'group' in draft['blocked'] and not expected:require(False,'PENDING_CONFLICT')
    if 'top' in o and not hit(s,'前|后|名|位|最高|最低|头部|末尾|最大|最小|最快'):require(False,'limit')
    if o.get('relative') and not hit(s,'基准|相对|为分母|为基数'):
        if hit(s,'百分点|几个点|相差多少|差多少|差距|差额|相比|比谁|比较|对照') and not hit(s,'相对|百分比|多百分之|高百分之'):
            tr['relative_not_requested']=True
            o=dict(o,relative=False)
        else:require(False,'relative_not_requested')
    if o.get('dependent'):require(o.get('top') and len(ks)>1 and hit(s,'前|排名'),'UNBOUND_DEPENDENCY')
    targets=[];origins=[]
    for pos,tok in enumerate(dual or [token]):
        start,end=period(tok,last,svc.meta)
        actors=[ids[pos]] if dual else ids
        identify(s,svc.aliases,[start,end])
        for k in ks:
            topic=MATRIX[k]['topic']
            if MATRIX[k]['grain']=='national':require(not actors,'incompatible_scope')
            src=next((p for p in history if p['metric']==k),last)
            p=dict(topic=topic,metric=k,ids=actors,start=start,end=end,asc=o.get('asc',False),
                   chart=o.get('view','line' if start!=end else 'table' if topic=='overview' else 'bar'),explain=o['route']=='reuse')
            evidence_map=dict(ids='input' if hints['点名'] or all_managers else 'history' if last else 'catalog',
                metric='retrieval' if tr.get('selected')==k else 'input' if k in expected or k not in oldmetrics else 'history',
                start='derived' if token else 'history',end='derived' if token else 'history')
            if o.get('top') and not actors:p['limit']=o['top']
            if o.get('relative'):
                require(len(actors)==2 and k in ('assets_wan','assets_yi'),'relative')
                p['relative']=True
            if topic=='performance':
                proof=basis_evidence(s)
                blocked=[]
                for i,key in enumerate(('plan','category','kind')):
                    v=o.get('basis',['','',''])[i]
                    bound=proof[i] or src.get(key)
                    if draft and not proof[i]:
                        for prev in reversed(draft.get('requests',[])):
                            part=basis_evidence(prev)[i]
                            if part:bound=part;break
                    if not bound:blocked.append(i);continue
                    if v:require(v==bound,'BASIS_CONFLICT')
                    p[key]=bound;evidence_map[key]='input' if proof[i] else 'history'
                if blocked:
                    labels=[('请选择计划类型。',['单一计划','集合计划','其他计划']),('请选择组合类型。',['固收类','含权类']),('请选择收益期间。',['当年累计','近三年累计'])][blocked[0]]
                    ask(*labels,{'blocked':['basis']})
                p['negative']=o.get('negative',False)
                if start not in svc.meta['kinds'][p['kind']] or end not in svc.meta['kinds'][p['kind']]:absent('该期间未披露所选收益口径。')
            targets.append(p);origins.append(evidence_map)
    require(0<len(targets)<=8,'task_limit')
    if hints.get('上轮全国资金指标') and not tr.get('fresh') and set(ks)&{'assets_yi','assets_wan'}:
        tr['national_origin']=hints['上轮全国资金指标']
    tr.update(verified=targets,fields=origins,plan_hash=digest(frozen(targets,origins)))
    return targets
