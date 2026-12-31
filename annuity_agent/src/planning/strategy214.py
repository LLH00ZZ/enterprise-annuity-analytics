"""Opt-in query strategy v3. Preserve v2, including its historical evaluation surface."""
from .contracts import require,Invalid
from .contracts214 import open_seal
from .context import build
from .proposal214 import propose
from .resolve214 import bind,edits,select_group,subject_all,finish_binding,verify_focus
from . import focus219 as focus
from .evidence214 import span,basis,entities,requested_terms
from .schema213 import frozen
from metrics.catalog import CATALOG as MATRIX
from .compiler import compile_tasks
from .memory import digest
from .router import supplement
from intent import ask,refuse,absent,hit,Clarify,num
from requests.exceptions import RequestException

def compile_bound(s,tr,svc):
    frozen_plan=open_seal(tr['verified_v3'],'verified',svc.meta['version'])
    from .receipt214 import validate_request
    validate_request(s,frozen_plan,tr,svc.meta,MATRIX)
    targets=frozen_plan['targets']
    tr['plan_hash']=digest(frozen(targets,tr['fields']))
    return compile_tasks(targets,svc.meta,tr,frozen_plan['dependent'])

def references(s,mem,ctx,tr,svc):
    from .contracts214 import seal
    base=ctx['focus']
    restore_focus(mem,base,tr)
    groups=mem.read(base)
    if not groups and base in mem.plans:
        groups=[dict(filters=f) for f in mem.plans[base]['plans']]
        tr['rebuilding']=True
    if not groups:ask('找不到这次结果的来源，请先查询或重新打开相应数据。',[],{'blocked':['reference']})
    group=select_group(s,groups,{})
    claim=hit(s,r'第([一二三四五六七八九十]|\d+)条(?:解读|结论|观点)')
    if not claim and hit(s,'怎么算|怎么得|计算依据|如何计算|哪条结论|这句话'):
        insight=mem.insights.get(base,{})
        claims=insight.get('claims',[])
        if len(claims)>1:
            ask('请选要核对的结论。',[f"第{i+1}条解读的计算依据（{c['text'][:20]}…）" for i,c in enumerate(claims[:5])],{'blocked':['reference']})
        if claims:claim=(None,'1')
    if claim:
        insight=mem.insights.get(base,{})
        i=num(claim[1])-1
        if not 0<=i<len(insight.get('claims',[])):ask('这条解读当前没有可追溯证据。',[],{})
        c=insight['claims'][i];tr['claim']=c['text']
        proof=[insight['evidence'][e] for e in c['evidence']]
        tr['claim_sources']=[x for item in proof for k in item['source_keys'] for x in insight['extra_sources'][k]]
        tr['claim']+='。'+'。'.join(item['formula'] for item in proof)
        for item in proof:
            if item.get('comparison'):tr['claim']+=' 原值依次为 '+'、'.join(item['comparison']['operands'])
            if item.get('calculation'):
                calc=item['calculation']
                tr['claim']+=' '+ '、'.join(str(x.get('q',''))+' '+str(x.get('value','')) for x in [*calc.get('bases',[]),calc.get('current',{})])
    if not group and not claim and mem.plans.get(base,{}).get('return_scope') is not None:
        from .overview215 import AXES
        dims=basis(s)
        wanted,_=edits(s)
        if not wanted or 'return_pct' in wanted:
            targets=[g['filters'] for g in groups if g['filters']['metric']=='return_pct' and
                     all(not value or g['filters'].get(k)==value for k,value in zip(AXES,dims))]
            if not targets:ask('上次结果没有这一类组合，请先查询该口径。',[],{'blocked':['reference']})
            tr.update(anchor=base,route='source',reference=True,verified=targets,fields=[dict(metric='history') for _ in targets])
            tr['overview_spec']=dict(groups=len(targets))
            tr['verified_v3']=seal('verified',svc.meta['version'],base=base,targets=targets,origins=tr['fields'],dependent=False,changes=[])
            return compile_bound(s,tr,svc)
    if not group and len(groups)>1 and not claim:
        wanted,_=edits(s)
        ids=[i+1 for i,g in enumerate(groups) if g['filters']['metric'] in wanted]
        if len(ids)!=1:ask('要看哪项的来源？',[f'第{i+1}项的来源' for i in range(len(groups))],{'blocked':['reference']})
        group=ids[0]
    p=groups[(group or 1)-1]['filters']
    tr.update(anchor=base,route='source',reference=True,verified=[p],fields=[dict(metric='history')])
    tr['verified_v3']=seal('verified',svc.meta['version'],base=base,targets=[p],origins=tr['fields'],dependent=False,changes=[])
    return compile_bound(s,tr,svc)

def new_request(s):
    # “证据 / 原表”也可以是在说明解读或换算的目的。
    return bool(hit(s,'解释|如何理解|归因|怎么回事|为什么.*变|流失|净赎回|换成|改成|改用|换算|转成|重新查|重算'))

def precheck(s,mem,ctx,tr,svc):
    if hit(s,'没样本|无样本|缺失|空白|没披露') and hit(s,'补零|补0|算成0|算成零|当作零|当0|填0'):
        refuse('无样本或缺失值不能当作有效的 0.00% 参加排名。可按原始披露查看有效样本排名。')
    if hit(s,'新缴费|新增缴费|客户流失|净赎回|资金净流入') and hit(s,'带来|导致|造成|多少|占比|贡献|是不是|是否'):
        refuse('公开报告未披露可分解到投管人的缴费、赎回与资金流量，无法从管理规模变化推算新缴费贡献或客户流失。需要同口径缴费、待遇支付、资金划转及投资损益数据。可以核对同期行业增速与份额变化。')
    if hit(s,'^(?:取消|放弃|撤销)(?:本次|刚才的|这次)?(?:修改|变更|操作)?[。！!]*$'):
        tr.update(route='cancel',action='cancel')
        return '已放弃本次修改，保留上一份确认结果。'
    if hit(s,'全国|积累基金|原值|原数|原金额') and hit(s,'精确拆|拆成|拆到|原值.*拆分|原数.*分配|按比例分配'):
        refuse('全国积累基金没有按投管人披露明细，不能将全国原值精确拆分。可另查同季度各投管人的管理规模。')
    regions='分省|各省|按省|分城市|按城市|分地区|按地区|浙江省|江苏省|省级'
    scope=requested_terms(s,regions) if hit(s,'全国|全行业|全市场') else s
    if hit(scope,regions):
        refuse('现有企业年金报告只有全国汇总和投管人数据，无法按省市拆分。可以继续查看同期全国数据。')
    if hit(s,'(?:各|全部|有哪些)?投管人(?:名册|名单)|有哪些投管人') and not hit(s,'规模|收益|份额'):
        tr['route']='knowledge'
        return '、'.join(svc.meta['rosters'][svc.meta['quarters'][-1]].values())
    if hit(s,'怎么算|怎么得出|如何计算|来源|出处|出自|哪一页|依据|原始报告|原表|数据源|证据') and ctx['focus'] and not hit(s,r'\d{4}') and not new_request(s):
        return references(s,mem,ctx,tr,svc)

def restore_focus(mem,base,tr):
    tr.pop('focus_ids',None)
    pins=mem.plans.get(base,{}).get('focus_ids')
    if pins:tr['focus_ids']=list(pins)

def restore_targets(history,tr):
    targets=history['plans']
    if history.get('return_scope'):
        tr['overview_spec']=dict(groups=sum(p['metric']=='return_pct' for p in targets),scope=history['return_scope'],
                                 start=min(p['start'] for p in targets),end=max(p['end'] for p in targets),notes=[])
    return targets

def switch_focus(s,names,history,mem,svc,tr):
    # Retain the committed filters verbatim (including sort order and units).
    # Revalidate them and obtain a fresh result ID, without mutating the old turn.
    targets=restore_targets(history,tr)
    for p in targets:
        verify_focus(names,p['start'],p['end'],svc,tr)
    before=history.get('focus_ids',[])
    changes=[] if before==names else [dict(field='focus_ids',op='set',before=before,after=names,quote=s)]
    prior=getattr(mem,'plots',{}).get(history['request'],[])
    tr.update(route='query',prior_view=history.get('requested_view','auto'),
              prior_kinds={c['id']:c['kind'] for c in prior})
    origin=[{k:'history' for k in p} for p in targets]
    metrics=list(dict.fromkeys(p['metric'] for p in targets))
    finish_binding(svc,tr,targets,origin,changes,metrics,'all')
    return compile_bound(s,tr,svc)

def plan_v3(s,mem,svc,budget,tr,req):
    ctx=build(mem,s,req,tr)
    if hit(s,'^(?:只看表格|只要表格|仅看表格|不用分析|不要分析)[。！!]*$') and ctx['focus']:
        from .contracts214 import seal
        base=ctx['focus'];targets=restore_targets(mem.plans[base],tr)
        restore_focus(mem,base,tr)
        tr.update(anchor=base,route='visualize',action='table',fields=[dict(metric='history') for p in targets])
        tr['verified_v3']=seal('verified',svc.meta['version'],base=base,targets=targets,origins=tr['fields'],dependent=False,changes=[])
        return compile_bound(s,tr,svc)
    if not mem.pending and hit(s,'^(?:撤销|回退|撤回)(?:上一轮|上次|刚才的修改|刚才的操作)?[。！!]*$'):
        from .contracts214 import seal
        previous=[t for t in mem.plans if t!=mem.focus]
        if not previous:ask('没有可恢复的更早查询，请指定条件。',[],{})
        base=previous[-1]
        targets=restore_targets(mem.plans[base],tr)
        restore_focus(mem,base,tr)
        tr.update(anchor=base,route='query',action='undo',undo=True,fields=[dict(metric='history') for p in targets])
        tr['verified_v3']=seal('verified',svc.meta['version'],base=base,targets=targets,origins=tr['fields'],dependent=False,changes=[])
        return compile_bound(s,tr,svc)
    direct=precheck(s,mem,ctx,tr,svc)
    if direct is not None:return direct
    from .selection218 import conditions
    tr['conditions']=conditions(s)
    names,_=entities(s,svc)
    hist=ctx['history'].get(ctx['focus'],[])
    previous=hist[0] if hist else {}
    history=mem.plans.get(ctx['focus'],{})
    pins=history.get('focus_ids',[])
    time_hint=span(s,previous,svc.meta['quarters'][-1])
    from metrics.catalog import semantic
    hints=dict(本轮按原文提及=names,日期边界=time_hint,是否逐家=subject_all(s),原文明确收益条件=basis(s),指标词典候选=semantic(s))
    if previous:
        hints.update(上轮指标顺序=list(dict.fromkeys(p['metric'] for p in hist)))
        prior_scope=mem.plans.get(ctx['focus'],{}).get('return_scope')
        if prior_scope is not None:hints['上轮收益条件']=prior_scope
        state=focus.scene(history,mem)
        if state:hints['当前对照']=state
        if pins:hints['上轮重点机构']=pins
        if previous['metric']=='overview' and hints['是否逐家']:hints['换到机构概况']=['assets_yi','share_pct','portfolio_count']
    tr.update(anchor=ctx['focus'],scope_hints=hints)
    if tr.get('scope'):
        # A reference to a simple named selection can be the starting point
        # for expanding to the market. A ranked/filtered snapshot stays fixed.
        if tr['scope']['ids']!=hints.get('当前对照',{}).get('ids'):
            hints['限定名单']=tr['scope']['ids']
    feedback=None
    invalid=0
    for attempt in range(3):
        for field in ('focus_ids','population_decision','open_analysis','open_metrics','explain_previous','overview_spec'):
            tr.pop(field,None)
        try:
            o=propose(s,ctx,svc,budget,tr,hints,MATRIX,feedback)
            from .open214 import classify
            population=focus.decision(o,ctx,hints,tr,MATRIX)
            if population=='focus':
                return switch_focus(s,o['focus_ids'],history,mem,svc,tr)
            if not population:
                tr['open_metrics']=classify(s,names,hist,o,tr)
            if o['route']=='source' and not tr.get('explain_previous') and not new_request(s):return references(s,mem,ctx,tr,svc)
            if o['route']=='chat' and not names and not hist:
                tr['route']='chat';return '可以了解全国企业年金、投管人规模和投资业绩。'
            if o['route']=='boundary' and not (names or hist or edits(s)[0]):
                refuse('现有企业年金公开报告未提供该数据。可查询全国概况、管理规模与分类收益率。')
            if o['route'] in ('retrieve','knowledge'):
                o,definition=supplement(svc,s,o,budget,tr)
                if definition:
                    tr['route']='knowledge';return definition
            if o['route']=='cancel' and not hit(s,'取消|撤回|放弃'):raise Invalid('cancel')
            if o['route']=='clarify' and not (hist or names or subject_all(s) or ctx['pending'] or edits(s)[0] or tr.get('open_metrics')):
                ask('想了解全国概况、投管人规模，还是投资业绩？',['全国概况','管理规模','投资业绩'],{'blocked':['metric']})
            tr['route']='explain' if tr.get('explain_previous') else o['route'] if o['route'] in ('visualize','explain','reuse') else 'query'
            if population:
                from .resolve214 import bind_population
                bind_population(s,o,ctx,mem,svc,tr,MATRIX)
            else:
                bind(s,o,ctx,mem,svc,tr,MATRIX)
            if tr.get('subset_display'):tr['route']='visualize'
            elif tr['route'] in ('visualize','reuse','explain') and (not hist or tr['changes']):tr['route']='query'
            return compile_bound(s,tr,svc)
        except Clarify:raise
        except (Invalid,ValueError,TypeError,KeyError,IndexError,TimeoutError,RequestException) as err:
            reason=str(err) if isinstance(err,Invalid) else type(err).__name__
            tr.setdefault('validation_errors',[]).append(reason)
            network_error=isinstance(err,(TimeoutError,RequestException))
            if not network_error:invalid+=1
            if attempt==2 or invalid>=2 or len(budget.events)>=3 or budget.left()<1:
                if isinstance(err,(TimeoutError,RequestException)):raise Clarify('error','问数模型连接暂不可用，请重试或使用筛选取数。')
                ask('本轮条件无法唯一核实，请确认报告季和比较对象。',[],{'blocked':['scope']})
            # A network timeout provided no proposal to repair. Retry the
            # original request within the existing turn and call budgets.
            if not network_error:feedback=reason
