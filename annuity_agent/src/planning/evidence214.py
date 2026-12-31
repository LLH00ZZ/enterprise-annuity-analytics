"""Bind only observable constraints. The model resolves the relationship between spans."""
import re
from .reducer import name_spans
from .contracts import require
from . import adapter as ad
from intent import hit,ask,absent,identify,num,refuse

def uniq(v):return list(dict.fromkeys(v))

def requested_terms(text, terms):
    """Remove a negated mention only. Keep any other occurrences for validation."""
    neg=r'(?:取消|放弃|不要|不用|不需要|不想|别再|不再|不必|无需|别|不)(?:再)?(?:提供|显示|保留|展示|查询|给|报|看|列|查|要|算)?'
    term=r'(?:'+terms+r')'
    suffix=r'(?:这一项|这项|这列|这一列)?(?:先|也|就|暂时)?'
    # Never strip a bare trailing 不 in a question like “金额是多少，有没有同比”.
    tail=r'(?:不要|不用|不需要|不必|不报|不看|不列|不显示|不查|不展示|别给|别列|别报|算了|取消|去掉|删掉|忽略)'
    return re.sub(neg+term+'|'+term+suffix+tail,' ',text)
NUM=r'(?:\d{1,2}|[一二两三四五六七八九十])'
DAY=r'(?<!\d)((?:20)?\d{2})年?的?(?:Q([1-4])|第?([一二三四1-4])季(?:度)?|([一二三四五六七八九十\d]{1,2})月(?:底|末|份)?|(上半年末?|年中|中)|(年?末|年底|底|全年|下半年末))'
def month(v):
    if v=='十一':return 11
    if v=='十二':return 12
    if not v.isdigit() and len(v)>1:absent('请输入有效季度或月份。')
    return num(v)
def dates(s):
    # Make an explicitly named year's first N quarters independent of the
    # latest release. Preserve the written order of compact ranges.
    s=re.sub(r'(?<!\d)((?:20)?\d{2})年的?前([一二三四1-4])个?季(?:度)?',
             lambda m:m[1]+'Q1至Q'+str(num(m[2])),s)
    s=re.sub(r'(?<!\d)((?:20)?\d{2})年的?第?([一二三四1-4])(?:到|至|~|[-—])第?([一二三四1-4])季度?',
             lambda m:m[1]+'Q'+str(num(m[2]))+'至Q'+str(num(m[3])),s)
    out=[]
    for m in re.finditer(DAY,s):
        if m[4]:
            value=month(m[4])
            if value not in (3,6,9,12) or hit(s[m.end():],r'^\d+日'):
                ask('目前只披露季末数据。请选择对应季度末，或补充需要的报告季。',[],{'blocked':['period']})
            season=value//3
        else:season=num(m[2] or m[3] or ('2' if m[5] else '4'))
        out.append('20'+m[1][-2:]+'Q'+str(season))
    if len(out)==1:
        tail=hit(s,r'(?:到|至|~|[-—])(?:第?([一二三四1-4])季|Q([1-4]))')
        if tail:out.append(out[0][:5]+str(num(tail[1] or tail[2])))
        else:
            seq=hit(s,r'Q[1-4](?:[、,和及]Q[1-4])+')
            if seq:
                seasons=list(map(int,re.findall(r'Q([1-4])',seq[0])))
                if seasons!=list(range(seasons[0],seasons[-1]+1)):
                    ask('请指定连续的起止季度，或分开查询不连续的报告季。',[],{'blocked':['period']})
                out.append(out[0][:5]+str(seasons[-1]))
    return out
def shift(q,n):return ad.cat.q.prev(q,-n)

def span(s,base,latest):
    """Return explicit report bounds. No substitution for an unavailable quarter."""
    ds=dates(s)
    window=hit(s,'(?:往前看|向前看|往前回看|回溯|再看前|向前回溯)('+NUM+')个?季')
    if window:
        end=(ds[-1] if ds else base.get('end')) or latest
        if hit(s,'不含当季|不含本季|不算当季'):end=shift(end,-1)
        return shift(end,1-num(window[1])),end
    if len(ds)==1 and hit(s,'上个?季|上一季') and hit(s,'规模|份额') and hit(s,'相比|比较|对比'):
        return shift(ds[0],-1),ds[0]
    if len(ds)>2:ask('请指定一对起止季度。',[],{'blocked':['period']})
    if len(ds)==2:
        matches=list(re.finditer(DAY,s))
        if len(matches)!=2:return tuple(ds)
        first,second=matches
        # 拆分“截至终点，从起点以来”和普通正序区间，不能直接排序纠正写反的日期。
        if hit(s[:first.start()],'截至|截止|到$') and hit(s[first.end():second.start()],'从|自') and hit(s[second.end():],'起|以来|至今|开始'):
            return ds[1],ds[0]
        return tuple(ds)
    if ds:
        tail=s[re.search(DAY,s).end():]
        if hit(tail,'^(?:度|末|起|开始|季末|底|季度末)*(?:以来|至今|到现在|到最新|至最新|到目前|往后每)'):return ds[0],latest
        if hit(s,'过去|近|回看'):
            n=hit(s,'(?:近|过去|回看)('+NUM+')个?季')
            if n:return shift(ds[0],1-num(n[1])),ds[0]
        return ds[0],ds[0]
    end=base.get('end')
    n=hit(s,'(?:最近|近|过去|连续|回看|前)('+NUM+')个?季(?:度)?(?:以来|走势|情况|趋势|变化|管理|规模|市场|份额|收益|组合|数据|的|$|[，,。?？])')
    # 前一季 is relative to the selected report, unlike 最近一季.
    if n and not hit(s,'往前|向前|提前|退|前移|前[一1]个?季'):
        last=(end if '回看' in s else None) or latest
        return shift(last,1-num(n[1])),last
    year=hit(s,r'(?<!\d)((?:20)?\d{2})年(?:初以来|以来|至今|初到现在|初至今)')
    if year:
        start='20'+year[1][-2:]+'Q1'
        return (shift(start,-1) if hit(s,'年初.*(?:增长|增幅|多了|变化|增加)') else start),latest
    n=hit(s,'(?:最近|近|过去|这)('+NUM+')年')
    if n and not hit(s,'累计|收益|业绩|年化'):return shift(latest,1-num(n[1])*4),latest
    if hit(s,'最新|最近一期|最近披露|目前|截至现在'):return latest,latest
    if not end:return None
    if hit(s,r'(?:去年|上年|上一年)(?:的)?(?:同一?个?季|相同季|同一?报告季|[这那]一?个?季|[这那]期)') and not hit(s,'同比|相较'):
        q=shift(end,-4)
        return q,q
    if hit(s,'(?:最初|最早|开头|首个|第一个)(?:的|那|这)?一?个?季|区间首'):return base['start'],base['start']
    if hit(s,'(?:最后|末尾|最末)(?:那|这|的)?一?个?季|区间末|期末那季'):return end,end
    if hit(s,'同一季|同一个季|相同季|同一报告|时间不变|时间不动|区间不动|还是那个季|当时|那个季度|这个季度|这一季|这期|仍按上次时间') and not hit(s,'往后|往前|退[一二三四1-4]季|去年同期|上年同期'):return base['start'],end

    if hit(s,'上年末|上年底|(?:上一年|去年)(?:年末|年底|末|底)'):
        t=str(int(end[:4])-1)+'Q4';return t,t
    if hit(s,'环比|同比|相较|较上|相比上|比上|对比上'):return None
    advance=hit(s,'(往前|向前|退|提前|前移|往后|向后|后移|推迟|延后|前推|后推|倒退)(?:倒|回|推|拨|挪|移|动|调|了)?('+NUM+')个?(年|季)')
    delta=None
    if advance:
        delta=(-1 if advance[1] in ('往前','向前','退','提前','前移','前推','倒退') else 1)*num(advance[2])*(4 if advance[3]=='年' else 1)
    elif hit(s,'去年同期|上年同期|上一年同期|去年同季|上年同季|早一年|去年那会'):delta=-4
    elif hit(s,'上(?:一?个|一)?季|前[一1]个?季|早一个?季'):delta=-1
    elif hit(s,'下一?个?季|后一季|晚一季'):delta=1
    if delta is not None:
        t=shift(end,delta)
        if hit(s,'整个|区间|整体|平移'):return shift(base['start'],delta),t
        return t,t
    return None

def period(s,old,svc,proposal,defaults=False):
    qs=svc.meta['quarters']
    limit=span(s,old,qs[-1])
    token=proposal['time']
    if limit:a,b=limit
    elif old and hit(s,'近[三3]年(?:累计|收益)|三年年化|年初至今|年初以来|年初到现在|当年累计|今年以来') and not hit(s,'季度末|年末|上季|往前|往后'):a,b=old['start'],old['end']
    elif old and not hit(s,r'Q[1-4]|年(?:末|初|底)|\d+年|季度末|最近|近[一二三四两\d]|这[一两二三四\d]年|第?[一二三四1-4]季度|下半年|上半年'):
        a,b=old['start'],old['end']
    elif token and hit(s,r'期|季|年|月份|Q[1-4]|最近|目前|现在|最新'):
        if token=='latest':a=b=qs[-1]
        elif token in ('first','last') and old:a=b=old['start' if token=='first' else 'end']
        elif token[0] in ('+','-') and old:a=b=shift(old['end'],int(token))
        elif re.fullmatch(r'20\d\dQ[1-4](:20\d\dQ[1-4])?',token):a,b=token.split(':')[0],token.split(':')[-1]
        else:ask('请补充报告季，如 2025Q3。',qs[-3:],{'blocked':['period']})
    elif old:a,b=old['start'],old['end']
    elif defaults:a=b=qs[-1]
    else:ask('想看哪个报告季？',qs[-3:],{'blocked':['period']})
    if a not in qs or b not in qs:absent(f'目标期 {a} 至 {b} 未在本库披露。当前可查 {qs[0]} 至 {qs[-1]}。')
    if a>b:ask('起始季晚于结束季，请确认先后顺序。',[],{'blocked':['period']})
    return a,b

def entities(s,svc):
    spans=name_spans(s,svc)
    mask=s
    for a,b,_ in reversed(spans):mask=mask[:a]+'§'+mask[b:]
    masked=mask.replace('积累基金','积累额').replace('累计基金','累计额').replace('年金基金','年金')
    if hit(masked,r'§(?:银行|信托|保险公司|人寿|财险|基金公司|控股|期货|理财)|(?:和|与|换成|跟|改成|换为|、|改为|加入)[^§，,。?]{1,6}(?:资管|银行|养老|基金公司|有限公司)'):
        absent('所问机构不在当期企业年金投管人名册。请核对机构全称。')
    return identify(s,svc.aliases,[]),spans

def order_reference(s,old):
    if not old:return None
    pos=hit(s,r'第('+NUM+r')(?:家|位|个机构)')
    if pos:return num(pos[1])-1
    if hit(s,'中间那|中间的|中间一|中间这') and len(old)%2==1:return len(old)//2
    if hit(s,'最前面|最前那|前者|第一家|前一家|头一家|左边|前面那'):return 0
    if hit(s,'后者|最后那|最后一位|最后一家|后一家|右边|后面那|末位'):return len(old)-1
    return None

def actors(s,old,names,spans,proposal,all_scope=False):
    """Reapply an edit on the prior ordered list. Do not treat source and replacement as peers."""
    target=proposal['ids']
    if all_scope and not names:return [],'all'
    if len(names)>=2:
        for a,b,who in spans:
            if hit(s[b:],r'^\s*(?:放(?:在)?(?:最前|第一)|排(?:到|在)?(?:第一|最前)|在前|为首|先列)'):
                return [who]+[m for m in names if m!=who],'reorder'
    if len(names)>=2 and hit(s,'写错|说错|口误|更正|搞错') and hit(s,'和|与|跟|、') and not hit(s,'去掉|改成|换成|替成'):
        return names,'new'
    if not old:
        if names:return names,'new'
        require(not target,'UNBOUND_ACTOR')
        return [],'new'
    new=[m for m in names if m not in old]
    named_old=[m for m in names if m in old]
    pos=order_reference(s,old)
    if pos is not None and pos>=len(old):ask('所指位置超出上一轮名单，请直接说机构名称。',[],{'blocked':['actor']})
    if len(names)==1 and hit(s,'单独看|只看|只查|只要|仅看|就看') and not hit(s,'和它|与它|跟它|它比|它和|它跟|它与'):return names,'only'
    if hit(s,r'(?:^|和|跟|与|拿|让|把|比|那|跟着|，|,|对比|用)(?:它|他|这家|该公司|这家公司|这位|那家)(?!们|[一二三\d]家)') and len(old)>1 and pos is None:
        ask('“它”可能指上一轮的多家机构，请点明其中一家。',[],{'blocked':['reference']})
    reversal=hit(s,'反过来|反向|倒过来|顺序反|对调|互换|交换|调个|倒个|换个顺序|(?:调换|颠倒|反转|倒转|调转)(?:两家|双方|比较|对比|一下|先后|的)*(?:顺序|方向|位置)')
    if reversal and not new and not hit(s,'不(?:要|用|必)?(?:调换|对调|交换|反转|反过来)|顺序(?:不变|照旧|别动)'):
        return old[::-1],'reorder'
    if not names and pos is not None:
        if hit(s,'去掉|删|拿掉|移除|不看|排除|不要|不管'):return old[:pos]+old[pos+1:],'remove'
        return [old[pos]],'only'
    if not names:
        if set(target)==set(old) and proposal['op']=='keep':return old,'keep'
        if target and target!=old:
            require(set(target)<=set(old) and proposal['op'] in ('only','remove','reorder') and
                bool(hit(s,'只|后|前|第|最后|最初|保留|留下|其中|剩下|倒|换|另一|去掉|单独|反|中间|左|右')),'unbound_subset')
            return target,proposal['op']
        return old,'keep'
    # A named participant joined to an explicit pronoun still denotes two actors,
    # even when the sentence starts with an instruction to change the comparison.
    joint=hit(s,'(?:和|跟|与|对比|相比)(?:它|他|这家|那家|该机构|这家公司)|(?:它|他|这家|那家|该机构|这家公司)(?:与|和|跟)')
    if joint and len(old)==1 and len(new)==1 and not named_old:
        return (old+new if joint.start()<spans[0][0] else new+old),'compare'
    move=hit(s,'换|替|改为|改成|改用|改看|顶|调成|口误|写错|说错|不是|应为|应该是|位置给|换作|纠正|更正')
    if len(new)==1 and move:
        removed=[]
        for a,b,mid in spans:
            if mid not in old:continue
            if hit(s[:a],'(?:别把|不要把|保留|别删|别动|留下|不动|留着)$') or hit(s[b:],'^(?:要保留|留下|保留|别动|不动|别删|要留着)'):continue
            if hit(s[:a],r'(?:不是|把|换掉|替掉|替换掉|去掉|不要|删去|取消|顶替|取代|替代)$') or hit(s[b:],r'^(?:基金|养老)?(?:这家)?(?:换|改|替|说错|写错|不要|去掉|选错)'):removed.append(mid)
        if len(removed)==1:pos=old.index(removed[0])
        if pos is None and len(named_old)==1 and len(old)>1:
            if hit(s,'保留|不要删|别.{0,8}删|不动|留下|别动|照旧|别变|不变') and len(old)==2:pos=1-old.index(named_old[0])
            elif hit(s,'(?:替|换|改|取代)') and not hit(s,'改问|我说|改查'):pos=old.index(named_old[0])
        if pos is not None:
            out=old[:];out[pos]=new[0]
            return out,'replace'
        if len(old)==1 and len(names)==1:return names,'replace'
    if len(old)==1 and len(new)==1 and not named_old and hit(s,r'它|前面那|上[一轮次]+那|该机构|刚才那|那家|这家|这位'):
        ref=hit(s,'它|前面那|上一轮那|该机构|刚才那|那家|这家|这位')
        return (old+new if ref and ref.start()<spans[0][0] else new+old),'compare'
    if len(names)>1 and (not move or not new or len(new)>1):return names,'new'
    if new and hit(s,'加上|再加|加入|补上|再补|也看|再添|一起比|也放|带上|拉进|也要|也来|也列|也算|并入|把.+加进'):return uniq(old+names),'add'
    if not new and hit(s,'去掉|移除|排除|不看了|拿掉|不要了') and not hit(s,'规模|组合|收益|份额|数值|金额|万元'):return [i for i in old if i not in names],'remove'
    if hit(s,'只给|仅看|单独|就看|只要|只留|只挑|先别比|就要|只看') and not hit(s,'都|两家'):return names,'only'
    if len(names)==1 and hit(s,'放(?:在)?(?:最前|第一)|排(?:到|在)?(?:第一|最前)|在前|为首'):
        return names+[m for m in old if m not in names],'reorder'
    if proposal['op'] in ('add','compare','replace') and target and new and len(target)>1:
        require(set(target)<=set(names+old) and set(new)<=set(target),'UNBOUND_ACTOR')
        if proposal['op']=='add':require(set(old)<=set(target),'missing_actors')
        return target,proposal['op']
    return names,'new'

def basis(s,prior=()):
    dims=(
        (('SINGLE','单一'),('COLLECTIVE','集合'),('OTHER','其他计划')),
        (('FI','固收|固定收益'),('EQ','含权|含权益')),
        (('YTD','当年|年内|今年以来|今年累计|YTD|年初至今|年初以来|年初到现在'),('ROLL3_CUM','(?:近|过去|滚动)?[3三]年(?:累计|累积)|近[3三]年收益|ROLL3_CUM')))
    out=list(prior or ['','',''])
    for i,group in enumerate(dims):
        seen=sorted((m.start(),k) for k,p in group for m in re.finditer(p,s))
        if not seen:continue
        if len({k for _,k in seen})>1:
            if not hit(s,'换|替|改成|改为|改看|改含|改固|改单一|改集合|不是|不要|纠正|改用|而是|调整'):
                ask('这里包含两种业绩口径，请先选择一种，或分两次比较。',[],{'blocked':['basis']})
        out[i]=seen[-1][1]
    return out
