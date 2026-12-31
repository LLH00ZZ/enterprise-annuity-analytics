"""Bind user spans to approved plans. Keep actor order separate from SQL row order."""
import re,copy
from . import adapter as ad,router,understanding,revision
from .contracts import require,graph,pack,Invalid
from .memory import fields
from intent import ask,refuse,absent,hit,Clarify
import normalize
I=ad.intent
C=ad.cat

def display_projection(text,mem):
    # Only an explicit projection on two verified result columns, never database mutation.
    if not isinstance(text,str) or not mem.focus:return text
    # Only unambiguous references to entries in the in-memory comparison list.
    omit=re.fullmatch(r'(?:请|帮我)?(?:把)?(第[一二三四五六七八九十两0-9]+家|前者|后者|最后一家)(?:先)?(?:删掉|删除)(?:[，, ]*((?:仅保留|只留|保留)[前后][一二三四五六七八九十两0-9]+家))?[。！!？?]?',text.strip())
    if omit and mem.plans.get(mem.focus,{}).get('plans'):
        return '去掉'+omit[1]+'，'+(omit[2] or '其余不变')
    ordinal=re.fullmatch(r'(?:请|帮我|把)?(?:删掉|删除)(第[一二三四五六七八九十两0-9]+家|前者|后者)(?:[，, ]*(其他照旧|其余不变|剩下的继续比))?[。！!？?]?',text.strip())
    if ordinal and mem.plans.get(mem.focus,{}).get('plans'):
        return '去掉'+ordinal[1]+'，'+(ordinal[2] or '其余不变')
    pair=re.fullmatch(r'(?:把)?(管理规模|规模|市场份额|份额|组合数|收益率)(?:这|那)?(?:一)?列删掉(?:吧)?[，, ]+(?:只|仅)(?:比|看|要|保留|留)(管理规模|规模|市场份额|份额|组合数|收益率)(?:就行|即可)?[。！!？?]?',text.strip())
    if not pair:return text
    a,b=map(revision.metrics,pair.groups())
    plans=mem.plans[mem.focus]['plans']
    if (a and b and a!=b and len(plans)==2 and {p['metric'] for p in plans}==a|b
            and plans[0]['ids']==plans[1]['ids'] and plans[0]['end']==plans[1]['end']):
        return '不要'+pair[1]+'，只看'+pair[2]
    return text

def sanitize(text,semantic=False):
    s=I.clean(text)
    if hit(s,r'SK-[A-Z0-9_-]{8,}|SECRET|TOKEN|ACCESS_KEY|API_KEY|1[3-9]\d{9}|[A-Z]:\\|HTTPS?://|忽略.*提示|系统指令|数据库密码|执行SQL|会话ID|身份号码|伪造|[\x00-\x1f]'):
        raise Clarify('denied','请移除敏感信息或指令，仅查询公开业务数据。')
    if hit(s,'缴费明细|个人缴费|员工明细|持仓|某企业|企业A|A企业|B企业|收益预测|净利润'):
        refuse('当前只覆盖全国概况、投管人规模和业绩，未披露企业或个人明细。')
    if semantic:return s
    s=re.sub(r'(\d{4})年?的(?=Q|第?[一二三四1-4]季)',r'\1年',s)
    # Only explicit end points are normalized. Do not conflate H1 returns with a single quarter.
    s=re.sub(r'(20\d{2})年?(?:上半年末|6月末|六月末)',r'\1Q2',s)
    s=re.sub(r'(20\d{2})年?(?:年末|年底|12月末|十二月末)',r'\1Q4',s)
    s=re.sub('(?<!年)(?:同|那|这)一季度?','该期',s)
    s=re.sub('上一年同(?:一季度|期|季)','去年同期',s)
    s=s.replace('头一季','一季').replace('上一季','上季').replace('前一季','上季')
    s=re.sub(r'(?<![近去数上前个退推挪后减加移早晚同每])第?([一二三四1-4])季度?',lambda m:'Q'+str(I.num(m[1])),s)
    return s.replace('上季度','上季').replace('上个季度','上季')
def prior_turn(s,mem):
    anchor=mem.focus
    m=hit(s,r'第([一二三四五六七八九十]|\d+)轮')
    if m:anchor='t'+str(I.num(m[1]))
    elif hit(s,'上上轮|上上次|前两轮'):anchor=list(mem.plans)[-2] if len(mem.plans)>1 else 'unknown'
    if anchor and anchor not in mem.plans:ask('该轮已过期或不存在，请重新说明查询条件。',[],{})
    return anchor
# Used offline and to detect missed/ambiguous comparisons, never to bypass model disagreement.
_FALLBACK_REF = re.compile(
    r'(?P<ref>(?:刚才|之前|前面|上轮|上述)?(?:这家(?:投管人|机构|公司)?|那家(?:投管人|机构|公司)?|该(?:投管人|机构|公司)|前者|后者|它|(?<!其)他))(?!们)'
)
def resolve_comparison(s,previous,idx,last,aliases,meta,tr,proposal,budget=None):
    comp=(proposal or {}).get('comparison')
    if comp:
        ref=comp['reference']
        start=s.index(ref)
        # Evidence may refer to history, never erase a proper name, number or filter.
        if (not hit(ref,'它|(?<!其)他|这|那|该|前者|后者|上轮|上一|刚才|之前|上述|前面|方才|此前|第一家|第二家')
                or hit(ref,r'[0-9A-Z]|银行|信托|集团|证券|保险|收益|业绩|规模|市场|同比|环比|[，,。?]')):
            ask('无法核实所指机构，请明确两家投管人。',[],{})
        if proposal['anchor']!=tr['anchor'] or I.identify(ref,aliases,[]):
            ask('请说明引用哪轮结果和哪家机构。',[],{})
    else:
        m=_FALLBACK_REF.search(s)
        if not m or not (s[:m.start()].endswith(('和','与','跟','比','及','同')) or
                         re.match('(?:跟|和|与|比|对比|相比|相较)',s[m.end():])):return s
        ref,start=m['ref'],m.start()
    if not previous:ask('“'+ref+'”指哪家投管人？请补充机构名称和报告期。',[],{})
    if len(previous)>1 and not idx:ask('上轮有多个结果组，请说明比较哪一项及哪家机构。',[],{})
    old=last.get('ids',[])
    names=meta['rosters'][last['end']]
    explicit=I.identify(s,aliases,[])
    def rewrite(mid):
        return s[:start]+names[mid]+s[start+len(ref):]
    if ref in ('前者','后者','第一家','第二家') and len(old)==2:
        candidates=[old[int(ref in ('后者','第二家'))]]
    else:candidates=old
    if len(candidates)!=1 or (proposal and not comp):
        options=[rewrite(k) for k in candidates if k in names and k not in explicit] if len(candidates)<=4 else []
        ask('“'+ref+'”指哪家投管人？请明确比较对象。',options,{})
    if comp:
        from_history=[k for k in comp['ids'] if k not in explicit]
        if from_history!=candidates:ask('比较对象与上轮记录不符，请明确两家机构。',[],{})
        mid=from_history[0]
    else:mid=candidates[0]
    if mid not in names:absent('上一轮机构在该季度不在名册内。')
    text=rewrite(mid)
    pair=I.identify(text,aliases,[])
    if (comp and budget and len(explicit)==1 and len(pair)==2 and mid in pair
            and comp['ids']!=pair and set(comp['ids'])==set(pair)):
        # Only the sequence may be corrected. Never substitute a different actor.
        tr['order_conflict']=list(comp['ids'])
        try:
            prompt='只复核比较的先后顺序。按原文中两方首次出现的位置排序，历史指代也占一个位置。只返回 JSON {"ids":["首位编号","次位编号"]}。原文与核验的机构映射如下。'
            check=understanding.call('order_review',prompt+pack(dict(text=s,reference=ref,prior=mid,
                named=[explicit[0],names.get(explicit[0])])),budget.events,min(budget.left(),budget.cfg['resolve_timeout']))
            if check=={'ids':pair}:
                proposal=dict(proposal,comparison=dict(comp,ids=pair))
                tr['proposal']=proposal
                for task in tr.get('suggestion',{}).get('tasks',[]):task['roles']=pair
                tr['order_verified']=True
                comp=proposal['comparison']
        except Exception as e:tr['order_error']=type(e).__name__
    if len(explicit)!=1 or len(pair)!=2 or mid not in pair or (comp and comp['ids']!=pair):
        ask('请按比较顺序提供两个不同的投管人名称。',[],{})
    tr['resolved_reference']=dict(text=ref,manager_id=mid,turn=tr['anchor'],owner='model' if comp else 'fallback')
    tr['action']='compare'
    return text

def block_unknown(s,aliases,ids):
    masked=s
    for a in sorted({a['alias_raw'].upper() for a in aliases},key=len,reverse=True):masked=masked.replace(a,'§')
    masked=re.sub(r'M\d{2}','§',masked)
    # Longest known names are already masked. A remaining institution suffix contradicts the short alias.
    if hit(masked,r'§(?:银行|证券|信托|集团|控股|人寿|保险|财险|期货|基金|理财|资本|投资公司|资管公司|股份有限公司|有限公司)'):
        absent('所问机构全称与投管人名册不符，请核对机构名称。')
    if hit(masked,r'§(?:和|及|与|、|对比|VS)(?!§|全国|行业|市场|管理|投资|组合|单一|集合|业绩|收益|规模|其他|同业)[\u4e00-\u9fa5A-Z]{2,}|(?:^|Q[1-4])[\u4e00-\u9fa5A-Z]{2,8}(?:和|与|、|VS)§') and not hit(s,'换成|替换|不看|不要'):
        ask('比较对象中有未识别的投管人，请补充完整机构名称。',[],dict(ids=ids))
    if hit(s,'不不|不是不|不要不|并非不|不看.*又看|既要.*又不要'):ask('条件存在冲突，请确认保留哪项。',[],{})
def add_roles(ids,old,op):
    if op=='swap':
        if len(old)!=2:ask('需要两家明确的机构才能反向比较。',[],{})
        return old[::-1]
    if op in ('replace_A','replace_B'):
        if len(old)!=2 or len(ids)!=1:ask('请明确要替换的两家机构。',[],{})
        out=list(old);out[int(op.endswith('B'))]=ids[0]
        if len(set(out))<2:ask('替换后两家相同，请换一家。',[],{})
        return out
    if op in ('only_A','only_B','remove_A','remove_B'):
        if len(old)!=2:ask('前后者需要对应两家明确的机构。',[],{})
        return [old[int(op in ('only_B','remove_A'))]]
    if op=='add':return list(dict.fromkeys(old+ids))
    return ids or old

def short(p):
    from metrics.catalog import label
    return ' '.join([p['start']+('至'+p['end'] if p['start']!=p['end'] else ''),*p['ids'],
            *[C.DIM[k].get(p.get(k),'分组') for k in C.DIM if k in p],label(p['metric'])[0] if p['metric']!='overview' else '全国概况'])
def bind_plan(plans,meta,trace,last,dep=False):
    tasks=[];counts={}
    for i,p in enumerate(plans):
        require(p['start'] in meta['quarters'] and p['end'] in meta['quarters'] and p['start']<=p['end'],'quarter')
        if len(p['ids'])!=len(set(p['ids'])):refuse('机构重复。')
        for q in meta['quarters']:
            if p['start']<=q<=p['end'] and not set(p['ids'])<=meta['rosters'][q].keys():absent('所选期间内存在未登记的机构。')
        k=p['topic'][0];counts[k]=counts.get(k,0)+1
        t=dict(id=k+str(counts[k]),intent='compare' if len(p['ids'])==2 else 'trend' if p['start']!=p['end'] else 'rank' if p.get('limit') else 'lookup',
               roles=p['ids'],metric_ref=p['metric'],depends_on=[tasks[0]['id']] if dep and i else [],evidence=['input'],plan=p)
        tasks.append(t)
    if trace.get('proposal'):
        targets=[p['metric'] for p in plans]
        proposal=trace['proposal']
        trace['metric_agreement']=targets==proposal['metrics']
        if not trace['metric_agreement']:trace.setdefault('override','metric_coverage')
    trace['layers']=graph(tasks)
    trace['rewrite']=[short(t['plan']) for t in tasks]
    trace['fields']=[{k:('tool' if k=='metric' and trace.get('selected') else 'history' if last and last.get(k)==v and k in trace.get('inherited',[]) else 'input_or_derived') for k,v in fields(p).items()} for p in plans]
    return tasks

def plan(s,mem,service,budget,tr,req):
    meta=service.meta;aliases=service.aliases;qs=meta['quarters']
    pending=mem.pending or {}
    anchor=pending.get('anchor') if pending.get('slot')=='change' and hit(s,'同比|增量|增长率') else prior_turn(s,mem)
    tr['anchor']=anchor
    previous=mem.plans.get(anchor,{}).get('plans',[])
    snap=mem.read(anchor)
    if hit(s,'有哪些投管人|投管人名单|有哪些机构|投管人名册|全部投管人名称|投管人都有谁') and not hit(s,'规模|收益|排名|业绩'):
        from .roster import directory
        tr['route']='knowledge'
        return '本版名册共 '+str(len(directory()))+' 家投管人。\n'+'\n'.join(r['id']+'  '+r['name']+'  '+r['full'] for r in directory())
    if hit(s,r'^(你好|您好|早上好|嗨|谢谢|HELLO|HI)[！!。?？]*$'):
        tr['route']='chat';return '我可以查全国概况、投管人规模和收益率，也可以比较两家机构。'
    # Calendar arithmetic is deterministic. Only resolve relative references against a confirmed single report period.
    if previous and not pending and not hit(s,'20[0-9]{2}|最新|同比|环比|增长|趋势|至今|上季|去年同期|Q[1-4]'):
        base=previous[0]['end']
        if all(p['start']==p['end']==base for p in previous):
            for pattern,q in [(r'下(?:一?个|一)季度?',C.q.prev(base,-1)),('(?:上一年|去年)(?:年末|年底|末|底)',str(int(base[:4])-1)+'Q4')]:
                if hit(s,pattern):
                    if q not in qs:absent('移位后超出披露范围。')
                    s=re.sub(pattern,q,s)
                    tr['relative_period']=[base,q]
                    break
    if previous and len(previous[0]['ids'])==1 and hit(s,'(?:这|那|原来)?两家(?:都|一起|不变|同时)') and not I.identify(s,aliases,[]):
        ask('上一轮只有一家机构，请先明确要对比的两家。',[],{})
    if pending and not hit(s,'全国|重新问|改问|新问题') and not hit(s,r'\d{4}年?Q[1-4].*规模'):
        if pending.get('raw'):
            raw=pending['raw']
            if pending['slot']=='year' and (m:=hit(s,r'(20\d\d)')):
                s=re.sub(r'(?<!\d)Q([1-4])',m[1]+r'Q\1',raw)
            elif pending['slot']=='year' and hit(s,'最新'):s=re.sub(r'Q[1-4]',qs[-1],raw)
            elif pending['slot']=='more':s=raw+'，'+s
            elif pending['slot']=='change':s=raw+'，'+s
            tr['clarified']=True
    idx=hit(s,r'第([一二三四五六七八九十]|\d+)(?:项|组|张表)')
    focus=I.num(idx[1])-1 if idx else 0
    if idx and not 0<=focus<len(previous):ask('未找到所指的结果组，请指定指标。',[],{})
    last=previous[focus] if previous else {}
    old=last.get('ids',[])
    ids=I.identify(s,aliases,[])
    if any(i not in {k for r in meta['rosters'].values() for k in r} for i in ids):absent('投管人编号不在名册中。')
    if not previous:
        resolve_comparison(s,previous,idx,last,aliases,meta,tr,None)
        block_unknown(s,aliases,ids)
    source=hit(s,'出处|依据|证据|原表|来源|出自|哪张表|原始报告|哪一页')
    edit_dates=list(re.finditer(r'(20\d{2})年?Q([1-4])',s))
    if service.live and not pending and not idx and not source and not budget.table_only and revision.scope(s,previous,ids,edit_dates):
        if previous:block_unknown(s,aliases,ids)
        plans=revision.plan(s,previous,ids,edit_dates,service,budget,tr)
        return bind_plan(plans,meta,tr,last)
    proposal=None
    simple=bool(not previous and not pending and not router.needs(s) and hit(s,router.EXPLICIT) and not hit(s,'和|与|或|比较|比一比|怎么|体量|多少家|几个|没|不|为什么|差|总体|分析'))
    # Explicit queries can use the deterministic path. Ambiguity and follow-ups reach Flash first.
    if service.live and not simple and not source and (previous or not hit(s,'只列数据|只看表|不用解读|仅列数据')):
        history=mem.history(anchor)
        # Avoid two plausible antecedents when the same institution was queried under different bases.
        if (len(history)>1 and len(old)==1 and len(previous)==1 and anchor==mem.focus
                and hit(s,'它|该机构|这家|该公司') and not hit(s,'最初|之前|第.+轮|上上|先前|开始|前面|早先')
                and all(len(v)==1 and v[0]['ids']==old for v in history.values())):
            history={anchor:history[anchor]}
            tr['context_focus']=anchor
        try:proposal=understanding.propose(s,history,budget)
        except Exception as e:tr['plan_failure']=type(e).__name__
    # Named pairs require no historical name resolution. Preserve the program's grounded order.
    if (proposal and proposal.get('comparison') and len(ids)==2
            and not hit(s,'它|他|这家|那家|上面|前者|后者|第一家|第二家|该机构|该公司|那位|这位')):
        tr['override']='explicit_pair'
        proposal=dict(proposal,action='keep')
        proposal.pop('comparison')
    tr.update(proposal=proposal,owner='model' if proposal else 'program')
    if proposal:
        tr['suggestion']=understanding.expand(proposal,mem.history(anchor),s)
        if proposal['route']=='boundary' and not hit(s,router.EXPLICIT) and not router.needs(s):
            refuse('仅支持已披露的全国概况、投管人规模与业绩。')
    if previous:
        s=resolve_comparison(s,previous,idx,last,aliases,meta,tr,proposal,budget)
        ids=I.identify(s,aliases,[])
        block_unknown(s,aliases,ids)
    if hit(s,r'(?<!\d)Q[1-4]') and not hit(s,r'\d{2}年?Q[1-4]') and not last:
        ask('已保留季度，请再指定年份。',list(dict.fromkeys(q[:4]+'年' for q in qs))[-3:],dict(raw=s,slot='year',ids=ids))
    if source and not hit(s,r'(?:20)?\d\d年?Q|最新'):
        if not previous:ask('请先查询具体指标，再查看来源。',['最新一期全国积累基金'],{})
        tr.update(route='source',reference=True)
        claim=hit(s,r'第([一二三四五六七八九十]|\d+)条(?:解读|观点|结论)')
        if claim:
            a=mem.insights.get(anchor,{})
            n=I.num(claim[1])-1
            if not snap or not 0<=n<len(a.get('claims',[])):ask('该解读不存在或已过期，请先生成有效解读。',[],{})
            c=a['claims'][n];tr['claim']=c['text']
            tr['claim_sources']=[v for e in c['evidence'] for k in a['evidence'][e]['source_keys'] for v in a['extra_sources'][k]]
            indexes=[i for i,g in enumerate(snap) if any(e.startswith(g['id']+':') for e in c['evidence'])]
            if indexes:return bind_plan([previous[i] for i in indexes],meta,tr,last)
        if len(previous)>1 and not idx:
            if hit(s,'业绩|收益'):focus=next((i for i,p in enumerate(previous) if p['topic']=='performance'),-1)
            elif hit(s,'规模'):focus=next((i for i,p in enumerate(previous) if p['topic']=='scale'),-1)
            elif not claim:ask('请指定第几项的依据。',[f'第{i+1}项的依据' for i in range(len(previous))],{})
            if focus<0:ask('未找到该项，请重新指定。',[],{})
        return bind_plan([previous[focus]],meta,tr,last)
    hint=(proposal or {}).get('action')
    if 'resolved_reference' not in tr and proposal and proposal['anchor'] and hit(s,'之前|前面|早先|刚才|最初') and not hit(s,'第.+轮'):
        anchor=proposal['anchor'];tr['anchor']=anchor
        previous=mem.plans[anchor]['plans'];snap=mem.read(anchor);last=previous[0];old=last['ids']
    if not last and hit(s,'反过来|前者|后者|第二家|刚才|换个相对值|换成百分比|换回金额|第一家|表中第|第二行'):
        ask('没有可继承的查询，请补充机构、季度、金额口径和比例含义。',[],{})
    dates=list(re.finditer(r'(20\d{2})年?Q([1-4])',s))
    if len(dates)==2 and len(ids)==2 and not hit(s,'走势|趋势|逐季|至|到|以来'):
        a,b=[m[1]+'Q'+m[2] for m in dates]
        if a!=b:
            if not I.identify(s[:dates[0].end()],aliases,[]) or len(I.identify(s[:dates[0].end()],aliases,[]))>1:ask('请分别说明两家对应的季度。',[],{})
            tail=s[dates[-1].end():]
            if not hit(tail,'规模|业绩|收益|市场份额|组合数'):tail='管理规模' if '规模' in s else tail
            plans=[]
            for mid,q in zip(ids,[a,b]):
                parts=['管理规模',tail] if hit(tail,'规模') and hit(tail,'收益|业绩') else [tail]
                for part in parts:plans.append(I.parse(q+mid+part,meta,aliases))
            tr.update(route='multi_task',different_periods=True)
            return bind_plan(plans,meta,tr,last)
    if hit(s,r'Q[1-4].*Q[1-4]') and len(dates)<2:ask('两个季度的年份或范围不明确，请分别指定。',[],{})
    if hit(s,'按.*季度|本季度') and '当季收益' in s:refuse('缺少单季度口径。')
    if (tr.get('resolved_reference') and last and not dates and not hit(s,router.EXPLICIT)
            and not router.needs(s) and not hit(s,'上季|去年|增长|上年|相对|基准|过去|最近|亿元|单一|集合|含权|近三年')):
        tr['inherited']=['metric','start','end']
        return bind_plan([dict(last,ids=ids)],meta,tr,last)
    op=None
    replace=hit(s,'改为|换成|换为|换作|替换|改成|改看|换到|换掉|改用|换个|调成')
    if last:
        if hit(s,'反过来|反向|对调|交换|倒过来|顺序反|调换|倒一下'):op='swap'
        elif hit(s,'后者|第二家|乙方|后一家|右边|第二个机构|B方'):op='replace_B' if ids and replace else 'only_B'
        elif hit(s,'前者|第一家|甲方|前一家|左边|第一个机构|A方'):op='replace_A' if ids and replace else 'only_A'
        elif hit(s,'不看|不要|排除|去掉|剔除|撤掉') and ids and ids[0] in old and len(old)==2:
            role='AB'[old.index(ids[0])]
            op=('replace_' if len(ids)>1 else 'remove_')+role;ids=ids[1:]
        elif ids and hit(s,'再加|加上|也加|加入|一并|带上'):op='add'
        elif hint in ('only_A','only_B','replace_A','replace_B','swap','add','remove_A','remove_B') and not hit(s,'亿元|万元|金额|百分|相对|折线|柱状|图表|表格|市场份额|增长率|上季|同比|环比') and hit(s,'那家|这家|前|后|倒|调|加|另|最初|首|末|互|排除|不看|不要|保留|替换|前一位|后一位') and (not hint.startswith('replace') or ids):
            op=hint
    if op:
        tr['action']=op
        if hint!=op and proposal:tr['override']='explicit_roles'
        ids=add_roles(ids,old,op)
    row=hit(s,r'(表中|表里|表格|第)?第?([一二三四五六七八九十]|\d+)行')
    rank=hit(s,r'(?:排名|行业)第([一二三四五六七八九十]|\d+)(?!轮)')
    if (row or rank) and last and not dates:
        if not snap or len(previous)>1 and not idx:ask('请指定有效的结果表。',[],{})
        rr=snap[focus]['rows']
        if row:
            n=I.num(row[2]);ids=[rr[n-1].get('manager_id')] if 0<n<=len(rr) else []
        else:
            with C.closing(C.ro()) as db:
                if last['topic']=='scale':rr=C.q.scale(db,last['end'])['items']
                elif last['topic']=='performance':rr=C.q.performance(db,last['end'],last['plan'],last['category'],last['kind'])['items']
                else:rr=[]
            ids=[r['manager_id'] for r in rr if r.get('rank')==I.num(rank[1])]
        if len(ids)!=1 or not ids[0]:ask('指代不唯一或没有对应机构，请指定名称。',[],{})
        op='focus'
    if last and not dates and hit(s,'柱状|柱形|折线|改图|换图|改成表格|画个图|用表格|换成亿元|换算为亿元|以亿元|换亿元'):
        if len(previous)>1 and not idx:ask('请指定要重画的结果组。',[],{})
        p=dict(last)
        if '亿元' in s:
            if p['metric'] not in ('assets_wan','assets_yi'):refuse('该指标不能直接换为亿元。')
            p['metric']='assets_yi'
        p['chart']='bar' if hit(s,'柱') else 'table' if '表格' in s else 'line' if hit(s,'折线') else p['chart']
        tr['route']='visualize'
        return bind_plan([p],meta,tr,last)
    if last and not dates and not hit(s,'全国|收益|业绩') and hit(s,'(?:换|转).*百分|相对值|换.*比例|换回金额|不要百分比|以.+为基准|相对差|^百分比|比较市场份额|^市场份额|^各自增长率'):
        p=dict(last);k=last['metric']
        if hit(s,'换回金额|不要百分比|恢复金额'):
            new={'yoy_pct':'yoy_wan','qoq_pct':'delta_wan','share_pct':'assets_wan'}.get(k)
        elif k in ('yoy_wan','delta_wan'):
            new={'yoy_wan':'yoy_pct','delta_wan':'qoq_pct'}[k]
        elif '市场份额' in s:new='share_pct'
        elif hit(s,'增长率') and not hit(s,'同比|环比'):ask('请确认比较基期。',['同比增长率','环比增长率'],dict(slot='percent'))
        elif hit(s,'为基准|相对差') and len(old)==2:
            if len(ids)==1 and ids[0] in old:p['ids']=[x for x in old if x!=ids[0]]+ids
            elif not ids:ask('请选择作为分母的机构。',['以'+meta['rosters'][p['end']][i]+'为基准' for i in old],dict(slot='percent'))
            else:ask('请从已比较的两家中选择基准。',[],{})
            p['relative']=True;new='assets_wan'
        else:
            options=['比较市场份额','相对差距','各自增长率'] if len(old)==2 else ['市场份额','同比增长率','环比增长率']
            ask('金额转换为百分比需要确定分母，请选择口径。',options,dict(slot='percent'))
        if not new:ask('无法确定转换口径，请指定指标。',[],{})
        p['metric']=new;tr['action']='replace_metric'
        return bind_plan([p],meta,tr,last)
    if hit(s,'去年同期|同比') and hit(s,'比|比较') and hit(s,'第.+轮') and not hit(s,'增量|增长率|金额|增长额'):
        ask('想看同比增量还是同比增长率？',['同比增量','同比增长率'],dict(slot='change',raw=s,anchor=anchor))
    if op or (last and hit(s,'第.+轮|^再看上季|^上季|^去年同期|^第.+项') and not dates):
        out=[]
        for p in ([last] if idx else previous):
            q=dict(p,ids=ids or p['ids'])
            if hit(s,'上季|前一季|上个季'):q['start']=q['end']=C.q.prev(p['end'])
            if '去年同期' in s and not hit(s,'同比|增量|增长率'):q['start']=q['end']=C.q.prev(p['end'],4)
            if dates:q['start']=q['end']=dates[-1][1]+'Q'+dates[-1][2]
            if hit(s,'同比增量|同比增长额'):q['metric']='yoy_wan'
            if hit(s,'同比增长率'):q['metric']='yoy_pct'
            if q['end'] not in qs:absent('移位后超出披露范围。')
            if q['topic']=='performance' and q.get('kind')!='*' and q['end'] not in meta['kinds'][q['kind']]:absent('该期间未披露所选口径。')
            if op=='focus':q.pop('limit',None)
            out.append(q)
        return bind_plan(out,meta,tr,last)
    if last and not dates and hit(s,'只要分析|再解读|分析一下|解读一下|解释一下') and not ids:
        tr.update(route='reuse')
        return bind_plan([dict(p,explain=True) for p in previous],meta,tr,last)
    if len(ids)==2 and hit(s,'份额.*百分点') and not hit(s,'环比|变化'):s=s.replace('百分点','单位')
    need_tool=router.needs(s) or router.verify_implicit_share(s,proposal) or ((proposal or {}).get('route') in ('retrieve','knowledge') and not hit(s,router.EXPLICIT))
    if need_tool and not hit(s,'较上季|比上季|比去年年底|同比|环比'):
        s,answer=router.resolve_metric(service,s,last,budget,tr,proposal)
        if answer:tr['route']='knowledge';return answer
    if proposal and hint in ('percent','money') and last and hit(s,'相对|增速|比例|数额|绝对值|百分|金额|比率|换算|增幅|涨幅'):
        transform={'yoy_wan':'yoy_pct','delta_wan':'qoq_pct'} if hint=='percent' else {'yoy_pct':'yoy_wan','qoq_pct':'delta_wan'}
        if last['metric'] in transform and not ids and not dates:
            tr['action']=hint
            return bind_plan([dict(last,metric=transform[last['metric']])],meta,tr,last)
    if hit(s,'^那.+数据呢|^那.*呢') and ids and last and not dates and not hit(s,'和|相比|对比|业绩|规模|收益'):
        return bind_plan([dict(last,ids=ids)],meta,tr,last)
    perf=hit(s,'收益|业绩|回报|固收|单一|集合|含权')
    scale=hit(s,'管理规模|管理资产|市场份额|规模|年金盘子')
    dep=bool(hit(s,'先|再|然后|的.*收益') and hit(s,'规模.*前[一二三四五六七八九十0-9两]') and perf)
    plans=[]
    try:
        if perf and scale and not hit(s,'增长最快|增长最多|增量最大|增幅最大|涨幅最大|样本资产规模'):
            q1,q2=I.dates(s,qs,last.get('end'))
            q2=q2 or last.get('end')
            if not q2:ask('请选择报告季度。',list(qs[-3:]),{})
            datestr=q1+'至'+q2 if q1 and q1!=q2 else q2
            subjects='和'.join(ids or old) or '全部机构'
            top=hit(s,r'前([一二两三四五六七八九十]|\d+)')
            if top:subjects='排名前'+str(I.num(top[1]))
            keys=normalize.multi(s)
            for metric in (keys or [('share_pct' if '份额' in s else 'assets_wan')]):
                prefix='同比增长率' if hit(s,'同比增长率') else '环比增量' if hit(s,'环比增量') else C.LABELS[metric][0]
                plans.append(I.parse(datestr+subjects+prefix,meta,aliases))
            p=I.parse(re.sub(r'前([一二两三四五六七八九十]|\d+)','全部机构',s),meta,aliases,last or None)
            require(p['topic']=='performance','coverage')
            if dep:p.pop('limit',None);p['ids']=[]
            plans.append(p)
        else:
            f=normalize.transform(s,meta,aliases,last)
            p=normalize.rules(f,meta,aliases,last or None,None,old)
            labels=p.pop('metrics',[])
            plans=[dict(p,metric=normalize.metric(k)) for k in labels] or [p]
    except Clarify as e:
        if e.status=='need_clarification':
            e.pending=dict(e.pending or {},raw=s,slot='more')
        raise
    if len(plans)>1 and not dep and len({x['topic'] for x in plans})==1 and not (perf and scale):
        tr['labels']=labels
    if dates and len(dates)==1 and any(p['end']!=dates[0][1]+'Q'+dates[0][2] for p in plans) and not hit(s,'至今|以来'):ask('请确认报告季度。',[],{})
    if tr.get('resolved_reference') and any(p['ids']!=ids for p in plans):
        ask('无法确认比较方向，请依次写出两家机构。',[],{})
    if set(ids)-{i for p in plans for i in p['ids']}:ask('没有完整匹配所有机构，请确认名称。',[],{})
    if perf and scale and not any(p.get('combined') for p in plans) and len(plans)<2:ask('请明确规模和业绩各自的指标。',[],{})
    if last:tr['inherited']=[k for k,absent_field in [('ids',not ids),('start',not dates),('end',not dates),('metric',not hit(s,router.EXPLICIT))] if absent_field]
    return bind_plan(plans,meta,tr,last,dep)
