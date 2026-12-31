"""Extract checkable spans. Facts constrain a proposal, they never execute a query."""
import re
from . import adapter as ad
from .contracts import require,Invalid
from .schema213 import BASIS
from intent import ask,absent,hit,num,identify

BASIS_MATCH=[('单一','集合','其他计划'),('固收|固定收益','含权|含权益'),('当年|年内|今年以来|YTD','近三年累计|过去三年累计|ROLL3_CUM')]
def basis_evidence(s):
    found=[]
    for names,terms in zip(BASIS,BASIS_MATCH):
        group=[k for k,rx in zip(names,terms) if hit(s,rx)]
        if len(group)>1:ask('请将不同的计划、组合或统计期间分开指定。',[],{})
        found.append(group[0] if group else '')
    return found
def temporal(s):
    dates=[]
    p=r'(?<!\d)((?:20)?\d{2})年?的?(?:Q([1-4])|第?([一二三四1-4])季度?|(?:上半年末|六月末|6月末)|(年?末|年底|底|全年|12月末))'
    for m in re.finditer(p,s):
        dates.append('20'+m[1][-2:]+'Q'+str(num(m[2] or m[3] or ('4' if m[4] else '2'))))
    if dates:return ':'.join(dates)
    if hit(s,'最新|最近一期|最近披露'):return 'latest'
    if hit(s,'上年末|上年底|(?:上一年|去年)(?:年末|年底|末|底)'):return 'yearend'
    if hit(s,'环比|同比|增量|增幅|增长率|变化率'):return ''
    if hit(s,'(?:上年|上一年|去年)同(?:期|季|一季)'):return '-4'
    m=hit(s,r'(往前|向前|退|提前|前移|往后|向后|后移|推迟|延后)(?:倒|回|推|挪|移|动|调)?([0-9]+|[一二两三四五六七八九十])个?季')
    if m:return ('-' if m[1] in ('往前','向前','退','提前','前移') else '+')+str(num(m[2]))
    if hit(s,'上(?:一?个|一)?季|前一季'):return '-1'
    if hit(s,'下(?:一?个|一)季|后一季'):return '+1'
    return ''
def period(token,last,meta):
    qs=meta['quarters']
    if token=='latest':a=b=qs[-1]
    elif token=='yearend' or token[:1] in ('+','-'):
        if not last or last['start']!=last['end']:ask('请指定要从哪个报告季度开始移动。',[],{})
        old=last['end']
        a=b=str(int(old[:4])-1)+'Q4' if token=='yearend' else ad.cat.q.prev(old,-int(token))
    elif token:a,b=token.split(':')[0],token.split(':')[-1]
    elif last:a,b=last['start'],last['end']
    else:ask('请补充报告季度。',list(qs[-3:]),{'blocked':['period']})
    if a not in qs or b not in qs:absent('所选期间超出当前披露范围 '+qs[0]+' 至 '+qs[-1]+'。')
    require(a<=b,'period_order')
    return a,b

def name_spans(s,service):
    mapping={a['alias_raw'].upper():a['manager_id'] for a in service.aliases}
    return [(m.start(),m.end(),mapping.get(m[0],m[0])) for m in re.finditer('|'.join(map(re.escape,sorted(mapping,key=len,reverse=True)))+r'|M\d\d',s)]
def mentions(s,svc):
    ids=identify(s,svc.aliases,[])
    spans=name_spans(s,svc)
    masked=s
    for a,b,_ in spans[::-1]:masked=masked[:a]+'§'+masked[b:]
    if hit(masked,r'§(?:银行|证券|信托|集团|控股|人寿|保险|财险|期货|基金|理财|资本|资产|有限公司)|(?:和|与|换成|跟|改成|换为|、|改为|加入)[^§，,。?]{1,7}(?:资管|证券|银行|基金|养老|人寿|股份有限公司)'):
        absent('所问机构与当期投管人名册不符，请核对正式名称。')
    return ids,spans
def actor_constraint(s,old,named,spans):
    """Replay unambiguous edits against the old order; leave uncertain ones to the planner."""
    diff=[x for x in named if x not in old]
    kept=[x for x in named if x in old]
    swap=hit(s,'反过来|顺序反|对调|倒过来|交换|互换|反向|倒一下')
    if not old:return named or None
    if swap and len(old)==2 and not diff:return old[::-1]
    if not diff and kept:
        removed=[k for a,b,k in spans if hit(s[b:],r'^(?:先)?(?:不要了|不看了|去掉|删了|拿掉|不管了)')]
        if removed:return [k for k in old if k not in removed]
    if len(old)==2 and hit(s,'前面那个|前一家|第一家|前者') and hit(s,'不管|去掉|不看|不要了|移除') and not hit(s,'另一家不管'):
        return [old[1]]+diff
    if not named and len(old)==2 and hit(s,'只留|只看|就看|只给|仅看|单独'):
        if hit(s,'最前面|第一家|前面那个|左边|前者'):return old[:1]
        if hit(s,'后面那个|最后一家|第二家|右边|后者'):return old[-1:]
    if len(diff)==1 and hit(s,'替|换|改成|改为|位置给|位置留给|改用|那栏改|顶替'):
        if len(old)==1 and not hit(s,'比|带上|加'):return diff
        for i,rx in enumerate(('第一家|前者|首家|左边|第一个','第二家|后者|右边|第二个')):
            if i<len(old) and hit(s,rx+r'.{0,6}(?:换|替|改成|改用|改为)'):
                return old[:i]+diff+old[i+1:]
        for a,b,x in spans:
            if x not in old:continue
            if hit(s[b:],r'^.{0,5}(?:换成|换为|换掉|改用|改为|改成|位置留给|位置给|那栏换|替成)') or hit(s[:a],r'(?:顶替|替换|取代|换掉)$'):
                return [diff[0] if k==x else k for k in old]
        if len(old)==2 and len(kept)==1 and hit(s,'保留|不动|留着|照旧|留|不变'):
            return [k if k in kept else diff[0] for k in old]
    if len(diff)==1 and hit(s,'带上|再加|加入|加上|放进|追加|也加|再补') and not hit(s,'拿掉|不管|移除|去掉|不要'):
        return old+diff
    if not diff and len(old)>1:
        if len(kept)==1 and hit(s,'只留|只看|只给|只保留|只要|仅看|单独看') and not hit(s,'不要|去掉|不看|拿掉|排除|删了'):return kept
        if len(kept)==1 and hit(s,'去掉|拿掉|不要了|删了|剔除|不放了') and not hit(s,'收益|规模|份额|组合数'):return [k for k in old if k!=kept[0]]
        if len(old)==3 and hit(s,'中间') and hit(s,'不放|移除|去掉|不看'):return old[::2]
        for a,b,k in spans:
            if hit(s[b:],r'^(?:放在?|排在?|移到)(?:最?前面|第一)'):return [k]+[x for x in old if x!=k]
        if not named and hit(s,'只|仅|单独') and not hit(s,'第.+项|第.+行'):
            if hit(s,'后面|最后|第二家|后者|右边|后一家'):return old[-1:]
            if hit(s,'前面|第一家|前者|左边|前一家|最前面'):return old[:1]
    m=hit(s,r'它(?!们)|该机构|这家(?!家)|那家|刚才查询的那一家公司|刚查过的这位|前者|后者|问的那一家')
    if m and len(diff)==1 and len(named)==1 and hit(s,'比|差|对照|跟|相比|相较|放一起') and not hit(s,'替|换|改成'):
        if len(old)==1:other=old[0]
        elif len(old)==2 and m[0] in ('前者','后者'):other=old[int(m[0]=='后者')]
        else:return None
        return [other,*diff] if m.start()<spans[0][0] else [*diff,other]
    if len(named)>=2 and not hit(s,'换|改|不动|留|移除|删除|不看|拿掉|不管|不要|去掉|顶替|位置|补上|替|放到|放在|排在'):return named
    return None
