"""Resolve data scopes from proposed edits and trace every semantic change."""
import re
from .schema213 import MATRIX,PERF,NAT,MANAGER_OVERVIEW
from .evidence214 import NUM,basis,dates,uniq,actors,entities,period,requested_terms
from .validator import asks_all
from .contracts import require,Invalid
from .contracts214 import seal
from . import overview215 as grid
from intent import ask,refuse,hit,num,absent,identify

def select_group(s,groups,proposal):
    m=hit(s,'第('+NUM+')(?:个)?(?:指标|项目|项|组|张表|张图|列)')
    idx=num(m[1]) if m else len(groups) if hit(s,'最后(?:一项|一个(?:指标|数|条件)|一列|一组|一张图)') else None
    if idx is None and proposal.get('group') and hit(s,'项|组|张表|列|张图|指标里'):
        idx=proposal['group']
    if idx is not None and not 1<=idx<=len(groups):ask('该轮没有对应的结果组，请确认要查看哪项。',[],{'blocked':['reference']})
    return idx
def row_reference(s,mem,anchor,groups,index,proposal):
    pos=hit(s,'第('+NUM+')行')
    rank=hit(s,'第('+NUM+')(?:名|位)(?!换|替)') or hit(s,'(?:排名|排在|名次为|位列)第('+NUM+')(?![轮家行项组])')
    if not pos and not rank:return []
    if not groups or not (rank and groups[0].get('limit') or hit(s,'榜|名单|表|行|上次|之前|前面|上一|刚才|第.+轮|上面|那家|原先')):return []
    data=mem.read(anchor)
    if not data and anchor in mem.dialogue:
        archived=mem.dialogue[anchor]['sets']
        if len(archived)==1 or index:
            selection=archived[(index or 1)-1]
            if selection['start']==selection['end'] and pos and 1<=num(pos[1])<=len(selection['ids']):
                return [selection['ids'][num(pos[1])-1]]
    if not data:ask('所指表格已过期，请先重查该榜单。',[],{'blocked':['reference']})
    if len(data)>1 and not index:ask('请指明要引用第几张表。',[],{'blocked':['reference']})
    table=data[(index or 1)-1]['rows']
    at=num((pos or rank)[1])
    chosen=table[at-1:at] if pos else [r for r in table if r.get('rank')==at]
    if len(chosen)!=1 or not chosen[0].get('manager_id'):
        ask('该位置没有唯一的投管人，可能存在并列或跨季记录。请指定名称或报告季。',[],{'blocked':['reference']})
    return [chosen[0]['manager_id']]

def edits(s):
    # Parse noun phrases by their role, including negation and original values of a replacement.
    terms={
      'assets_wan':r'(?<!样本)(?:管理规模|规模)|资产金额|管着多少钱|在管金额|管理了多少年金|管着多少年金',
      'share_pct':r'市场份额|份额|市场占有率|市占率|占比|占全市场|占了多大一块|每百元',
      'portfolio_count':r'(?:投资|管理|全部)?组合(?:数量|数|个数)|几个(?:企业)?(?:年金|投资)?组合|多少个(?:企业)?(?:年金|投资)?组合',
      'return_pct':r'收益率|回报率|业绩',
      'enterprise_count':r'企业数|企业家数|几家企业|多少家企业|多少企业|企业还有几家',
      'employee_wan':r'职工数|职工人数|员工人数|参加职工|多少职工|多少人参加',
      'operating_assets_yi':r'运作资产|投资资产净值',
      'accumulated_yi':r'积累基金|累计基金|(?:攒|积攒|积累)(?:下|了|下了)?多少(?:资金|钱|亿元)'}
    tokens=[]
    for key,rx in terms.items():
        for m in re.finditer(rx,s):
            if m[0]=='规模' and hit(s[:m.start()],'(?:积累基金|累计基金|运作资产|投资资产净值)的?$'):continue
            tokens.append((m.start(),m.end(),key))
    tokens.sort()
    keep=[];remove=[]
    for j,(a,b,k) in enumerate(tokens):
        left=s[(tokens[j-1][1] if j else 0):a]
        right=s[b:(tokens[j+1][0] if j+1<len(tokens) else len(s))]
        negative=hit(left,r'(?:不要|去掉|不用|不看|移除|排除|别给|别列|不放|别带|删去|忽略|省略|不再看|不需要|不显示|不要看|不含)(?:再|看|刚才的|原来的|那项)?$')
        negative=negative or hit(right,r'^(?:这(?:一)?(?:项|列))?(?:先|就|暂时|也)?(?:不用|算了|不要|不看|藏|删|取消|拿掉|去掉|不放|隐藏|排除|别带)')
        negative=negative or j+1<len(tokens) and hit(right,r'^(?:直接|这(?:一)?项|先)?(?:改成|换成|替换为|改为|改看|换看|换作|变成)')
        negative=negative or hit(right,r'^(?:数据|那项|这一列)?(?:先|暂且|暂时)?(?:放下|搁置|不考虑|不管)')
        (remove if negative else keep).append(k)
    return uniq(keep),uniq(remove)

def subject_all(s):
    return asks_all(s) or bool(hit(s,'逐家|一家一家|各家(?:都|情况|的|排|管理|对比|投管人|分别)|每家(?:的|情况|都)|所有公司|全部机构|全市场各|全行业各|全行业排名'))
def amount(s,ks):
    if hit(s,'亿元|折成亿|按亿|以亿|换成亿'):return ['assets_yi' if k=='assets_wan' else k for k in ks]
    if hit(s,'万元|按万|以万|换成万'):return ['assets_wan' if k=='assets_yi' else k for k in ks]
    return ks
def national_periods(s):
    """An explicit benchmark qualifies a national series, not a manager metric."""
    text=requested_terms(s,'同环比|同比|环比')
    qoq=hit(text,'环比|比上(?:一|一个)?季|较上(?:一|一个)?季')
    yoy=hit(text,'同比|同环比|(?:比|较)(?:去年|上年)同期')
    return [k for k,match in [('qoq',qoq),('yoy',yoy)] if match]

def metric_set(s,o,prior,selected,global_scope,subjects,tr):
    old=uniq(p['metric'] for p in prior)
    suggested=o['metrics']
    if len(subjects)==2 and len(old)==1 and old[0] in ('share_pct','return_pct') and hit(s,'百分点|几个点|差值|顺序反|反向|反过来|调换顺序') and not hit(s,'同比|环比|基期|变化|变动|增量|中位数|排名|份额和|组合数|管理规模|同业'):
        if not hit(s,'收益|业绩|份额|市场占有率|市占率'):return old
    if old==['return_pct'] and hit(s,'同类|同一类|同口径|同条件|同样条件') and not hit(s,'规模|组合数|样本|排名|行业|同业|中位数|份额|超额|相差|年化|基准'):
        return old
    subset=hit(s,r'(?:只留|只要|仅保留|只看|保留)(前|后)('+NUM+')(?:张|个指标|组|项)')
    if subset:
        n=num(subset[2])
        if not 1<=n<=len(old):ask('该轮没有这么多项，请核对指标数量。',[],{'blocked':['reference']})
        tr['subset_display']=True
        return old[:n] if subset[1]=='前' else old[-n:]
    if selected:
        return [prior[selected-1]['metric']]
    keep,remove=edits(s)
    if national_periods(s) and not global_scope:
        # A bare “环比呢” after a national answer inherits the national field.
        # qoq_pct and yoy_pct in the metric catalogue are manager assets only.
        if keep and set(keep)<=NAT:return keep
        if not subjects and not keep and not remove and not hit(s,'投管人|机构|组合|收益|份额|市占|管理规模|排名'):
            if hit(s,'全国') and hit(s,'概况|基本情况|整体|全貌'):return ['overview']
            if old and set(old)<=NAT:return old
    if hit(s,'样本(?:组合)?数|几个样本|多少个?样本') and not hit(s,'以及|和|同时|、|还有|规模|金额|收益率'):return ['sample_count']
    if tr.get('open_metrics'):return tr['open_metrics']
    if old==['return_pct'] and hit(s,'含权|固收|单一计划|集合计划|其他计划|固定收益类') and not hit(s,'样本|规模|金额|组合数|份额|排名|收益差|超额|同业|中位|年化|领先|占比|名次|总量|全国|上限|负收益'):
        return old
    if hit(s,'同业中位|中位数') and hit(s,'高出|超过|落后|差多少|相差|几个点|多少个百分点|超额') and not hit(s,'同时|分别|以及|、'):return ['vs_median_pp']
    from metrics.intent import advanced
    extra=advanced(s,o,old)
    if extra:return extra
    def normalized(k):return 'assets_wan' if k=='assets_yi' else k
    if hit(s,'百分比|换成百分|换成比例') and not hit(s,'全市场|市场份额|增幅|增速|同比|环比|相对|差距|市占|占比'):
        if any(k in old for k in ('assets_wan','assets_yi','delta_wan','yoy_wan')):
            ask('百分比需要明确分母。您想看市场份额、环比增幅，还是两家相对差？',['市场份额','环比增长率','以第二家为基准的相对差距'],{'blocked':['denominator']})
    broad=global_scope or bool(subjects)
    if broad and (set(old)&NAT or set(keep)&NAT) and hit(s,'原值|强制|合计必须|拆分|分摊|原口径|拆开'):
        refuse('全国积累基金没有逐家拆分数据，不能与投管人规模强行配平。可以改查各家管理规模。')
    if hit(s,'集中度|CR5|前(?:五|5)家.*(?:合计|加起来|之和|合起来|一共|总和)') and not hit(s,'CR3|CR10|HHI'):return ['cr5_pct']
    if hit(s,'单组合|平均每|每(?:一|个|只)组合|平均组合|单个组合|每个年金组合') and not hit(s,'组合数量'):return ['mean_wan']
    if hit(s,'样本(?:组合)?数|几个样本|多少个?样本') and not hit(s,'以及|和|同时|、|还有|规模|金额'):return ['sample_count']
    if hit(s,'样本|同业中位|超额|中位数|同业比|同行比') and suggested:return suggested
    if hit(s,'同比|环比') and not (set(keep)&NAT or set(old)&NAT and not subjects):
        if hit(s,'份额|市占') and hit(s,'变化|几个点|增减|百分点|差'):return ['share_change_pp']
        if not hit(s,'收益|组合数|以及|同时|并且|还有|还要|和(?:上年|上季|去)|份额') and not (len(suggested)>1 and hit(s,'和|、|都看|都给|与')):
            affirmative=requested_terms(s,'增长金额|增长额|增减额|差额|金额|增量|增长率|变化率|增幅|增速|百分比')
            money=hit(affirmative,'多了|少了|增量|增加了|多少万|金额|多少亿|增减额|差额|增长额')
            ratio=hit(affirmative,'增速|增长率|增幅|百分|变化率')
            if money or ratio or old and old[0] in ('qoq_pct','yoy_pct','yoy_wan','delta_wan'):
                yr=bool(hit(s,'同比'))
                return [('yoy_wan' if yr else 'delta_wan') if money or not ratio and old and old[0] in ('yoy_wan','delta_wan') else ('yoy_pct' if yr else 'qoq_pct')]
    if broad and old and old[0] in NAT and not keep:
        if old[0]=='overview':return list(MANAGER_OVERVIEW)
        if old[0] in ('accumulated_yi','operating_assets_yi'):
            tr['national_origin']=old[0];return ['assets_yi']
    if not broad and hit(s,'全国|全国范围') and hit(s,'概况|基本情况|整体|全貌') and not keep:return ['overview']
    if hit(s,'职工|员工') and hit(s,'企业各|和企业|企业分别|企业和|企业与|企业、'):
        return ['employee_wan','enterprise_count'] if s.index('职工' if '职工' in s else '员工')<max(s.rfind('企业'),0) else ['enterprise_count','employee_wan']
    if hit(s,'企业还有几家|企业家数') and not subjects:return ['enterprise_count']
    if hit(s,'资金|金额') and hit(s,'算了|不看|不要') and keep:return keep
    if remove:
        remaining=[k for k in old if normalized(k) not in remove]
        if keep and hit(s,'只|仅|换|改|就|单独|留下'):remaining=keep
        return uniq(remaining+keep)
    if keep and not hit(s,'增长|增量|增幅|同比|环比|提升|变化率|人均|集中度|平均|名次|行业总|合计|贡献|走势拆解|比重|对标|相较|拆解|原因|为什么|总额排名|下降|上升|回升|多少家投管人|超额|相对差|每家管理了多少个|变动|净增'):
        if (hit(s,'追加|再列|再加一|另外加|顺便|还要|也要|也列|再补|之外|也保留|都留|再看一个|加上.*(?:组合|份额|收益)') and old
                and not (set(old)<=NAT and not set(keep)<=NAT and broad)
                and not (hit(s,'第.+(?:行|名|位)') and not hit(s,'追加|保留.*指标|再加一|一起|同时'))
                and not hit(s,'只看|只要|仅看|仅查|只查|单独|两家都留|机构都留|名单都留')):
            return uniq(old+[k for k in keep if k not in [normalized(x) for x in old]])
        if 'assets_wan' in keep and (hit(s,'亿元|多少亿') or 'assets_yi' in old or not old and not hit(s,'万元')):
            keep=['assets_yi' if k=='assets_wan' else k for k in keep]
        if ('return_pct' in keep or 'share_pct' in keep) and 'assets_wan' in keep and hit(s,'按.*规模.*榜|顺序按.*规模|按规模排') and not o.get('dependent'):
            keep.remove('assets_wan')
        if keep:return keep
    if old and hit(s,'其[它他](?:都)?(?:不变|别变|照旧)|仍按原口径|原样|原条件|顺序不变|照刚才|再跑一遍|只动一个条件|按同样口径|同一类|不改指标|指标不变') and not keep:return old
    if old and not keep and hit(s,'换成亿|换成万|折成亿|以亿|以万|按亿|换成亿元'):return old
    if old and not keep and not hit(s,'钱|管着|体量|百元|市场|比例|百分|多少个|多大|蛋糕|职工|企业数|人数|组合|收益|业绩|增长|增速|增量|份额|金额|积累|累计基金|集中度|平均|中位数|净值|额度|覆盖|多少家|占|变动|变化|净增|环比|同比|年金情况|年金业务|盘子|超额|排名|名次|均值|运作资产'):
        return old
    return suggested or keep or old

def retained_list(s,old):
    if not old or hit(s,'排名|按.*排|榜单|全市场|全体|最大|最高|最小|名次|全行业'):return None
    m=hit(s,'(前|后)('+NUM+')(?:个机构|家)')
    if m and m[2]=='一' and not hit(s,'只留|保留|留下|只取|去掉|删|不要|拿掉|不看'):return old[:1] if m[1]=='前' else old[-1:]
    if not m or not hit(s,'保留|留下|只留|只看|只要|去掉|删|不要|拿掉|不看|仅看|只取'):return None
    n=num(m[2])
    if n<1 or n>len(old):ask('所选范围超出刚才的机构名单。请指定机构或明确要重新排名。',[],{'blocked':['actor']})
    is_first=m[1]=='前'
    neg=hit(s[:m.start()],'(?:去掉|删掉|删除|不要|拿掉|不看)$') or hit(s[m.end():],'^(?:不要|不看|去掉|拿掉)')
    if neg:return old[n:] if is_first else old[:-n]
    return old[:n] if is_first else old[-n:]

def top_spec(s,o):
    m=hit(s,'(?:(?<![往向提最])前|头|倒数|(?<![最往向])后|最大(?:的)?|最小(?:的)?|最多(?:的)?|最少(?:的)?|最高(?:的)?|最低(?:的)?|TOP)('+NUM+')(?![个]?[季年轮项组列张]|\\d)')
    if m:return num(m[1])
    if hit(s,'(?:哪家|谁|哪一家).*(?:第一|最大|最小|最高|最低)|(?:最高|最大|最低|最小).*(?:是谁|哪家|哪一家)'):return 1
    if o.get('top') and hit(s,'榜首|领跑|头部|名列前|排名靠前|排在前|领先的|最大|最小|倒数|最低|最高|最强|哪[几家]'):return o['top']

def missing_basis(vals):
    for i,(msg,options) in enumerate([('哪种计划？',['单一计划','集合计划','其他计划']),('哪类组合？',['固定收益类','含权益类']),('收益期间选哪一种？',['当年累计','近三年累计'])]):
        if not vals[i]:ask('要比较收益率，还需要明确'+msg,options,{'blocked':['basis']})

def bind(s,o,ctx,mem,svc,tr,catalog=MATRIX):
    tr.pop('focus_ids',None)
    anchor=ctx['focus']
    if not ctx['explicit'] and o.get('base') and not tr.get('scope') and hit(s,'之前那|早先那|以前那'):anchor=o['base']
    tr['anchor']=anchor
    plans=ctx['history'].get(anchor,[])
    index=select_group(s,plans,o)
    last=(plans[(index or 1)-1] if plans else {})
    pending=ctx.get('pending',{})
    draft=pending.get('draft',{})
    names,spans=entities(s,svc)
    fresh=bool(names and dates(s) and edits(s)[0] and not hit(s,'改|换|还是|一起|再加|之前|上次|照旧|其余|其他别变|两家|它'))
    use_pending=bool(draft and not fresh and not ctx['explicit'] and not pending.get('expired') and not hit(s,'重新问|换个话题|另外问|改问全国|先不管|算了'))
    if use_pending:
        if draft.get('time'):
            token=draft['time'].split(':')
            if token[0] in svc.meta['quarters']:last=dict(last,start=token[0],end=token[-1])
        if draft.get('metrics'):plans=[dict(last,metric=k,ids=draft.get('ids',[])) for k in draft['metrics']]
    if fresh and use_pending is False:tr['fresh']=True
    old=last.get('ids',[])
    pending_focus=draft.get('focus_ids',[]) if use_pending else []
    if use_pending and draft.get('ids'):old=draft['ids']
    if ctx['explicit'] and hit(s,'两家|这几家|当前名单|现在这|这两家公司|都看') and mem.focus and mem.focus!=anchor:
        old=mem.plans[mem.focus]['plans'][0]['ids']
    fixed=tr.get('scope')
    if fixed:old=fixed['ids']
    subset=retained_list(s,old) if not names else None
    top=top_spec(s,o) if subset is None else None
    if hit(s,'最少|最多|最小|最大|最低|最高') and not top and hit(s,'哪家|谁|哪一家'):top=1
    global_rank=not names and hit(s,'全市场|全行业|整个市场|全部投管人|所有投管人') and hit(s,'最少|最多|最小|最大|最低|最高|倒数|前[一二三四五六七八九十0-9]')
    if global_rank and not top:top=1
    dynamic=bool(top and hit(s,'每季|按季|各季|逐季|每个季度'))
    if dynamic:tr['dynamic']=True
    all_scope=subject_all(s) or bool(top and not names) or bool(hit(s,'全行业|整个行业|全市场的前|排名前|全体'))
    ref=row_reference(s,mem,anchor,plans,index,o)
    pins=pending_focus if not (names or top or tr.get('conditions')) else []
    if pins:
        ids,op,all_scope=[],'all',True
    elif old and not names and hit(s,'改为|换成|改成|换为') and hit(s,'全行业市场份额|全市场份额') and not hit(s,'全部|各家|所有'):
        ids,op=old,'keep';all_scope=False
    elif old and names and hit(s,'加上|再加|补上|追加') and hit(s,'去掉|移除|排除'):
        drop=[who for a,b,who in spans if hit(s[:a],'(?:去掉|移除|排除)$')]
        if not drop or not set(drop)<=set(old):ask('请指定要从当前名单移除的机构。',[],{'blocked':['actor']})
        ids,op=uniq(i for i in old+names if i not in drop),'replace'
    elif global_rank or dynamic or tr.get('conditions') and not names and not fixed:ids,op=[], 'all';all_scope=True
    elif fixed and not names and hit(s,'反过来|反向|对调|倒过来|反转|交换|互换|顺序反|调换|去掉|留下|删掉|移除'):
        ids,op=actors(s,old,names,spans,o,False);all_scope=False
    elif fixed and not names and len(old)>1 and hit(s,'它(?!们)|这家(?!里)'):
        ask('上轮有多家机构，请指定“它”指哪一家。',[],{'blocked':['reference']})
    elif fixed and not names:ids,op=old,'reference';all_scope=False
    elif names and old and hit(s,'加上|再加|也放进|也放到|也加|补上|一起放|一并加|追加|加进|再放入'):ids,op=uniq(old+names),'add'
    elif tr.get('explain_previous'):ids,op=old,'keep'
    elif ref:ids,op=ref,'reference'
    elif subset is not None:ids,op=subset,'remove'
    elif not old and not names and not all_scope and last.get('metric') in NAT and tr.get('scope_hints',{}).get('日期边界'):
        # A date-only edit cannot introduce an institution from the model prompt.
        ids,op=[],'keep'
    elif index and not names and not all_scope and not hit(s,'第.+家|后者|前者|最后一家|反过来|对调'):
        ids,op=old,'keep'
    else:ids,op=actors(s,old,names,spans,o,all_scope)
    if op=='remove' and not ids:ask('移除后没有查询对象，请指定要保留的投管人。',[],{'blocked':['actor']})
    if not names and hit(s,'这两家|那两家|这两位|哪两家以外') and len(ids)>2:
        ask('上轮名单超过两家，请点明要保留的两家投管人。',[],{'blocked':['actor']})
    stored=mem.plans.get(anchor,{}).get('return_scope')
    oldbasis=grid.inheritance(plans,index,stored)
    if use_pending and draft.get('basis'):oldbasis=draft['basis']
    explicit=basis(s)
    new_return=bool(fresh and hit(s,'收益率|回报率|投资业绩') and not hit(s,'同类|同口径|同一|上次|保持|照旧'))
    dims=grid.resolve_scope(s,oldbasis,explicit,new_return)
    ks=amount(s,metric_set(s,o,plans,index,all_scope,ids,tr))
    if hit(s,'组内占比|组内份额|占.*(?:家|组|名单).*(?:合计|总和|总规模|之和).*(?:比例|占比|多少)|占这组的比例'):
        if not ids:ask('请明确组内占比的机构名单。',[],{'blocked':['actor']})
        ks=['group_share_pct']
    if not top and ids and hit(s,'规模排名|规模名次|规模位次') and not hit(s,'变化|提升|进步|增长|变动|增幅|和规模|及规模|以及|份额|组合|收益|规模和'):ks=['scale_rank']
    if dynamic and plans and not edits(s)[0]:ks=[last['metric']]
    if hit(s,'组合数|组合数量') and hit(s,'散点') and hit(s,'规模'):ks=['assets_wan' if '万元' in s else 'assets_yi','portfolio_count']
    if 'group_share_pct' not in ks and fixed and hit(s,'规模') and not hit(s,'组合|份额|排名|名次|增幅|增长|变化|收益'):ks=['assets_wan' if '万元' in s else 'assets_yi']
    if hit(s,'往前看|向前看|再看前') and not edits(s)[0] and plans:ks=uniq(p['metric'] for p in plans)
    if not index and not hit(s,'样本|年化|中位数|相差|超额|收益差|负收益|领先|组合数|组合数量|规模|份额|对标|跑赢|净增|平均|几名|排名变化'):
        if hit(s,'收益率|投资业绩|回报率') or (stored is not None and (any(explicit) or hit(s,'所有口径|全部口径|全部计划|所有计划|全部组合|其他计划|收益期间|恢复全部|重看全部'))):
            ks=['return_pct']
    if stored is not None and not index and not any(explicit) and hit(s,'换成|换为|替换|换到|改成|改为') and names and not edits(s)[0] and not hit(s,'收益|样本|业绩|名次|中位|年化'):
        ks=uniq(p['metric'] for p in plans)
    if 'return_pct' in ks and any(k in ks for k in ('assets_yi','assets_wan','portfolio_count')) and not all(dims) and any(explicit) and hit(s,'只看|仅看|只留|仅保留|只查') and not hit(s,'规模|组合数|组合数量|份额'):
        ks=['return_pct']
    if set(ks)<=NAT and not names:ids=[]
    if hit(s,'全国|全行业|行业|市场') and ks and all(catalog[k]['grain']=='national' for k in ks):ids=[]
    from metrics.catalog import INDUSTRY
    if ks and set(ks)<=INDUSTRY:ids=[];top=None
    if tr.get('open_analysis')=='business' and len(ids)==1 and not tr.get('explain_previous') and set(ks)==set(MANAGER_OVERVIEW) and hit(s,'做得|经营|发展|综合|最近.*怎么样'):
        ks=ks+['return_pct'];dims=['','',''];tr['profile']=True
    if 'annualized_pct' in ks:dims[2]='ROLL3_CUM'
    if not ks and any(dims):ks=['return_pct']
    if set(ks)=={'performance_rank'} and not all(dims) and hit(s,'收益|业绩|回报'):ks=['return_pct']
    if not ks and (ids or all_scope) and hit(s,'情况|怎么样|概况|如何'):ks=list(MANAGER_OVERVIEW)
    tr['draft']=dict(ids=ids,time='',metrics=ks,basis=dims)
    if pins:tr['draft']['focus_ids']=pins
    if not ks:ask('想看管理规模、市场份额、组合数量，还是分类收益率？',['管理规模','市场份额','组合数量','收益率'],{'blocked':['metric']})
    if not set(ks)<=NAT and not ids and not (all_scope or all(catalog[k]['grain']=='national' for k in ks) or (plans and not last.get('ids') and last.get('metric') not in NAT) or hit(s,'排名|哪些|各家|全部|所有|行业内')):
        ask('想看哪家投管人？也可以选择全部。',['全部投管人','招商基金','易方达基金'],{'blocked':['actor']})
    dual=o.get('periods')
    if ref and hit(s,'去年同期|上年同期') and hit(s,'对比|相比|和自己|跟自己|比较'):
        from .evidence214 import shift
        past=shift(last['end'],-4)
        if past not in svc.meta['quarters']:absent('缺少上年同期披露，无法比较。')
        ks=[last['metric']];top=None
        windows=[(last['end'],last['end']),(past,past)]
        tr.update(different_periods=True,same_actor=True)
    elif dual and len(ids)==2 and dates(s)==dual and dual[0]!=dual[1] and not hit(s,'到|至|区间'):
        windows=[(dual[0],dual[0]),(dual[1],dual[1])];tr['different_periods']=True
    else:
        windows=[period(s,last,svc,o,bool(tr.get('open_analysis')))]
    a,b=windows[0]
    tr['draft']['time']=a if a==b else a+':'+b
    identify(s,svc.aliases,[a,b])
    return materialize(s,o,mem,svc,tr,catalog,plans,last,old,oldbasis,names,ids,op,all_scope,
                       pins,ks,dims,windows,top,fixed,index)


def bind_population(s,o,ctx,mem,svc,tr,catalog):
    """Compile the model's chosen population without reclassifying the user text."""
    history=mem.plans.get(ctx['focus'],{})
    plans=history.get('plans',[])
    last=plans[0] if plans else {}
    state=tr['scope_hints'].get('当前对照',{})
    names=tr['scope_hints']['本轮按原文提及']
    selected=tr['population_decision']
    ids,pins=selected['ids'],selected['focus_ids']
    ks=o['metrics'] or state.get('metrics',[])
    require(ks and all(catalog[k]['grain']=='manager' for k in ks),'manager_metric_required')
    # A published ranking is already a column of each return.
    if 'return_pct' in ks:ks=[k for k in ks if k!='performance_rank']
    oldbasis=grid.inheritance(plans,None,history.get('return_scope'))
    dims=['','','']
    if any(catalog[k]['basis'] for k in ks):
        offered=o.get('basis',oldbasis)
        for i,val in enumerate(tr['scope_hints']['原文明确收益条件']):
            # A model cannot invent a plan, category or return window.
            # Unspecified axes stay expanded or inherit their verified value.
            if val:dims[i]=val
            elif oldbasis[i] and offered[i]:dims[i]=oldbasis[i]
    tr['draft']=dict(ids=ids,metrics=ks,time='',basis=dims)
    if pins:tr['draft']['focus_ids']=pins
    if state:last=dict(last,start=state['start'],end=state['end'])
    a,b=period(s,last,svc,o,o['route']=='overview')
    tr['draft']['time']=a if a==b else a+':'+b
    identify(s,svc.aliases,[a,b])
    if ids and not all(set(ids)<=set(svc.meta['rosters'][q]) for q in svc.meta['quarters'] if a<=q<=b):
        absent('所选投管人不在该报告季的名册中。')
    if selected['scope']=='market' and state.get('population')=='market':
        o=dict(o,asc=o.get('asc',state['asc']))
        if o.get('view','auto')=='auto':
            tr['prior_view']=history.get('requested_view','auto')
            prior=getattr(mem,'plots',{}).get(history['request'],[])
            tr['prior_kinds']={c['id']:c['kind'] for c in prior}
    if o.get('view','auto')!='auto':tr['model_view']=o['view']
    return materialize(s,o,mem,svc,tr,catalog,plans,last,last.get('ids',[]),oldbasis,names,
                       ids,('new' if o['op']=='all' else o['op']) if ids else 'all',not ids,pins,ks,dims,[(a,b)],None,None)


def materialize(s,o,mem,svc,tr,catalog,plans,last,old,oldbasis,names,ids,op,all_scope,
                pins,ks,dims,windows,top,fixed,index=None):
    """Shared period, publication, grouping and budget checks for both plan types."""
    from metrics.catalog import PERFORMANCE,CHANGE,INTERVAL
    anchor=tr['anchor']
    previous_focus=mem.plans.get(anchor,{}).get('focus_ids',[])
    a,b=windows[0]
    if pins and any(catalog[k]['grain']=='manager' for k in ks):
        verify_focus(pins,a,b,svc,tr)
    if 'return_pct' in ks and not all(dims):
        ks=[k for k in ks if k!='performance_rank']
    if (set(ks)&(PERF|PERFORMANCE))-{'return_pct'}:
        if not all(dims):
            preview=[k for k in ks if not catalog[k]['basis']]
            if preview:tr['preview']={'metrics':preview,'ids':ids,'start':a,'end':b}
        missing_basis(dims)
    if set(ks)&INTERVAL and a==b:
        ask('区间指标至少需要两个披露季。请补充起始季和结束季。',[],{'blocked':['period']})
    if top and not 1<=top<=len(svc.meta['rosters'][b]):ask('榜单数量超过当季机构总数。',[],{'blocked':['scope']})
    from .selection218 import prepare
    ids,ks,top=prepare(s,a,b,ids,ks,top,svc,tr)
    dependent=bool(top and not ids and len(ks)>1 and (o.get('dependent') or hit(s,'这.*家|再看|再查|名单|按.*排|对应|先找|这些')))
    if top and a!=b and dependent:ask('请指定用于筛选名单的报告季，再按固定名单回看。',[],{'blocked':['period']})
    if not top and not ids and not hit(s,'全市场') and last.get('limit') and not all_scope and not hit(s,'全体|全行业|所有'):
        if hit(s,'固定|名单不变|这几家|这些|这[一二两三四五六七八九十0-9]+家|不重排|原榜'):
            snap=mem.read(anchor)
            if not snap:ask('榜单快照已过期，请先重新查询该榜单。',[],{'blocked':['reference']})
            ids=uniq([x['manager_id'] for x in snap[(index or 1)-1]['rows'] if x['report_q']==last['end']])
            require(ids,'missing_roster')
            op='reference'
        else:top=last['limit']
    if hit(s,'只看表|只要表|仅.*表格|一张表|只列数据|不要图'):o=dict(o,view='table')
    if top:
        low=bool(hit(s,'最后|最少|最低|最小|倒数|升序|从低到高|从小到大|垫底|末尾') and not hit(s,'最后.*季'))
        o=dict(o,asc=low)
    # An explicit display direction always outranks the model's optional guess.
    direction=re.findall(r'升序|降序|[低小少][到至往向][高大多]|[高大多][到至往向][低小少]',s)
    ascending=(direction[-1][0] in '升低小少' if direction else
               bool(o.get('asc') or hit(s,'倒数|最低|最小')))
    targets=[];origin=[]
    comparisons=national_periods(s) if set(ks)&NAT else []
    old_comparisons=[last[f] for f in ('period','second_period') if last.get(f)] if last.get('topic')=='overview' else []
    if (old_comparisons and set(ks)<=NAT and not comparisons and not edits(s)[0]
            and tr.get('scope_hints',{}).get('日期边界') and not hit(s,'环比|同比|原值|金额|本季值|不比较')):
        comparisons=old_comparisons
    for j,(start,end) in enumerate(windows):
        for k in ks:
            defn=catalog[k];topic=defn['topic']
            use_ids=[ids[j]] if len(windows)>1 and not tr.get('same_actor') else ids
            if defn['grain']=='national':require(not names or all_scope,'national_scope');use_ids=[]
            p=dict(topic=topic,metric=k,ids=use_ids,start=start,end=end,asc=ascending,chart=o.get('view','line' if start!=end else 'bar'),explain=o['route'] in ('explain','reuse'))
            if topic=='overview':
                if comparisons:p['period']=comparisons[0]
                if len(comparisons)>1:p['second_period']=comparisons[1]
            if k in CHANGE:p['baseline']='year' if hit(s,'同比|去年同期') else 'start' if start!=end and not hit(s,'环比|上季|逐季') else 'previous'
            if top and not ids:
                p['limit']=top
                if hit(s,'算上并列|包括并列|含并列|并列也|同分也|前[一二三四五六七八九十0-9]+名'):p['include_ties']=True
            if o.get('relative') and hit(s,'相对|基准|分母|为基数') and len(ids)==2:p['relative']=True
            if topic=='performance':
                p.update(zip(('plan','category','kind'),dims))
                p['negative']=bool(o.get('negative') and hit(s,'负|亏|小于零|低于零'))
                if all(dims) and any(q not in svc.meta['kinds'][p['kind']] for q in (start,end)):absent(f'{start} 至 {end} 未披露所选收益期间，不能改用其他期间。')
            targets.append(p)
            origin.append({key:('history' if last.get(key)==v else 'retrieval' if key=='metric' and tr.get('selected') else 'input') for key,v in p.items() if key in ('metric','ids','start','end','plan','category','kind','period','second_period')})
    tr.pop('overview_spec',None)
    targets,origin=grid.expand(targets,origin,dims,svc.meta,tr)
    changes=[]
    if previous_focus!=tr.get('focus_ids',[]):
        changes.append(dict(field='focus_ids',op='set',before=previous_focus,after=tr.get('focus_ids',[]),quote=s))
    if comparisons!=old_comparisons:
        changes.append(dict(field='comparison',op='set',before=old_comparisons,after=comparisons,quote=s))
    for field,prior_value,value,action in [('actors',old,ids,op),('period',[last.get('start'),last.get('end')],[a,b],'select'),('metrics',uniq(p['metric'] for p in plans),ks,o.get('metric_op','set')),('basis',oldbasis,dims,'replace')]:
        if prior_value!=value:changes.append(dict(field=field,op=action,before=prior_value,after=value,quote=s))
    return finish_binding(svc,tr,targets,origin,changes,ks,op,dependent,fixed)


def verify_focus(pins,a,b,svc,tr):
    if not all(set(pins)<=set(svc.meta['rosters'][q]) for q in svc.meta['quarters'] if a<=q<=b):
        absent('重点关注的投管人不在所选季度名册中，请核对名称及报告季。')
    if pins:tr['focus_ids']=list(pins)


def finish_binding(svc,tr,targets,origin,changes,ks,op,dependent=False,fixed=None):
    anchor=tr['anchor']
    require(0<len(targets)<=grid.limit(targets),'task_limit')
    verified=seal('verified',svc.meta['version'],base=anchor,targets=targets,origins=origin,dependent=dependent,changes=changes)
    tr['contract']=dict(action=tr['route'],base_turn_id=anchor,result_set_id=(fixed or {}).get('result_set_id'),
        changes=[{k:v for k,v in ch.items() if k!='quote'} for ch in changes],required_outputs=ks,
        tasks=[dict(metric=f['metric'],depends_on=[0] if dependent and i else []) for i,f in enumerate(targets)])
    if tr.get('focus_ids'):tr['contract']['focus_ids']=tr['focus_ids']
    tr.update(action=op,fields=origin,verified=targets,verified_v3=verified,changes=changes,dependent=dependent)
    return targets
