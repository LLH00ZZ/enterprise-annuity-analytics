"""Slot extraction and hard constraints. All offsets refer to normalized text."""
from bridge import cat,intent
import re
from intent29 import ask,absent,refuse,Clarify,hit
def serial(q):return int(q[:4])*4+int(q[-1])-1
def transform(text,meta,aliases,last=None,pending=None,prior=None):
    s=intent.clean(text)
    if hit(s,r'SK-[A-Z0-9_-]{8,}|(?:SECRET|TOKEN|ACCESS_KEY|API_KEY)\s*[=:]|1[3-9]\d{9}|[A-Z]:\\'):raise Clarify('denied','请先移除敏感内容。')
    old=pending or last or {}
    qs=meta['quarters']
    s=re.sub('头一季|首季','一季',s)
    s=re.sub('(?:近|过去|最近|往回数)?(?:整整)?36个月(?:的)?(?:累计)?|往前推[三3]年合计','近三年累计',s)
    s=re.sub('(?:从|打)年初(?:算到季末|算起|到现在|到季末)|年内','当年累计',s)
    s=s.replace('参加企业年金','参加年金')
    s=re.sub('比一年前|较去年同期|比去年同期','同比',s)
    s=re.sub('(?:相对|较|比)上(?:一|个)?季(?:度)?','环比',s)
    dates=list(re.finditer(r'(?<!\d)(?:20)?\d\d(?:年?(?:第?[一二三四1-4]季度?|Q[1-4])|年[底末])',s))
    diff=None
    if len(dates)==2 and hit(s,'比|较|相对') and not hit(s,'走势|趋势|逐季|到|至|以来'):
        a,b=[intent.dates(x[0],qs,None)[1] for x in dates]
        distance=serial(a)-serial(b)
        if distance not in (1,4):ask('两期不符合环比或同比，是否改看逐季数据？',['逐季展示','重新指定季度'],{})
        diff='环比' if distance==1 else '同比'
        s=s[:dates[1].start()]+diff+s[dates[1].end():]
    start,end=intent.dates(s,qs,old.get('end'))
    ref=end or old.get('end')
    if hit(s,'去年年?[末底]'):
        if not ref:ask('请指定比较的报告季度。',list(qs[-2:]),{})
        base=str(int(ref[:4])-1)+'Q4'
        if base not in qs:absent('所选基期超出可用范围。')
        distance=serial(ref)-serial(base)
        if distance not in (1,4):ask('与上年末相距多季，是否改看逐季数据？',['逐季展示','重新指定季度'],{})
        diff='环比' if distance==1 else '同比'
        s=re.sub('(?:相对|比|较)?去年年?[末底]',diff,s)
    ids=intent.identify(s,aliases,[ref] if ref else [])
    if ref and any(i not in meta['rosters'][ref] for i in ids):absent('该季度无此机构。')
    if not ids and hit(s,r'[\u4e00-\u9fa5]{2,5}基金') and not hit(s,'年金基金|积累基金|累计基金|基金规模|全国|各基金|全部基金|哪些基金|所有基金|基金公司'):absent('请核实投管人全称。')
    if not old and hit(s,'上次那个|刚才那个'):ask('请先明确查询指标。',['管理规模','投资业绩'],{})
    if hit(s,'全行业|全部机构|各家') and not ids and not hit(s,'集中度|行业总规模|CR5'):s+='全部机构'
    rate=bool(hit(s,'增长率|增速|比率|百分|增幅|涨幅|按比例'))
    amount=bool(hit(s,'金额|多少元|万元|多少钱|增长额|增量'))
    relation='同比' if '同比' in s else '环比' if '环比' in s else ''
    if not relation and old.get('metric') in ('delta_wan','yoy_wan','yoy_pct','qoq_pct') and (rate or amount) and not end and not hit(s,'回报|收益|份额|单一|集合'):
        relation='同比' if old['metric'].startswith('yoy') else '环比'
    explicit_multi=multi(s)
    if relation and not hit(s,'全国|职工|企业数|积累基金|资产净值|运作资产|份额|收益|回报'):
        if amount and rate and hit(s,'还是|或者|没选'):
            ask('您想看增减金额还是增长率？',['按金额','按百分比'],dict(topic='scale',metric='delta_wan' if relation=='环比' else 'yoy_wan',ids=ids or old.get('ids',[]),start=start or ref,end=ref))
        s+='管理规模'+relation+('增长率' if rate else '增量')
    if hit(s,'份额') and (relation or hit(s,'百分点|几个点')):s+='份额变化'
    if hit(s,'收益|回报|单一|集合') and hit(s,'纳入|合格|符合条件|入样|样本'):
        if hit(s,'组合数|组合有多少|样本数|样本组合|几个组合'):s+='样本数'
        if hit(s,'资产'):s+='样本资产'
    if hit(s,'组合数量'):s=s.replace('组合数量','组合数')
    if old and ids and not hit(s,'比较|对比|与|和|相差|比它|比上家|两家') and len(ids)==1 and ids!=old.get('ids') and not end:
        s='换成'+s
    masked=s
    for a in sorted({a['alias_raw'].upper() for a in aliases},key=len,reverse=True):masked=masked.replace(a,'[机构]')
    masked=re.sub(r'M\d\d','[机构]',masked)
    masked=re.sub(r'(?<!\d)(?:20)?\d\d(?:年?(?:第?[一二三四1-4]季度?|Q[1-4])|年[底末])','[季度]',masked)
    masked=re.sub(r'\d+(?:\.\d+)?(?=万|亿|元)','[金额]',masked)
    if old and not end:masked+=' '+cat.LABELS.get(old.get('metric'),('',''))[0]
    return dict(explicit_multi=explicit_multi,s=s,query=masked,ids=ids,end=ref,start=start,relation=relation,unit='pp' if hit(s,'百分点|几个点') else 'pct' if rate else 'money' if amount else None,old=old,derived=diff)
def multi(s):
    if not hit(s,'和|与|及|、|以及|同时|都要'):return []
    if hit(s,'环比|同比') and hit(s,'增量|金额|增长额') and hit(s,'增长率|增幅|百分比') and not hit(s,'全国'):
        return ['yoy_wan','yoy_pct'] if '同比' in s else ['delta_wan','qoq_pct']
    for patterns in [
        [('enterprise_count','企业数|企业家数|建立企业'),('employee_wan','职工|员工'),('accumulated_yi','积累基金'),('operating_assets_yi','投资资产净值|运作资产')],
        [('assets_wan','管理规模|管理资产'),('share_pct','市场份额'),('portfolio_count','组合数')],
        [('sample_count','样本数|样本组合数'),('sample_assets_wan','样本资产')]]:
        found=sorted((m.start(),k) for k,pat in patterns if (m:=hit(s,pat)))
        if len(found)>1:return [k for pos,k in found]
    if hit(s,'收益率(?:和|与|及|、)样本(?:组合)?数'):return ['roll3' if hit(s,'三年累计') else 'ytd','sample_count']
    return []
def label_plan(p):
    if p.get('metrics'):return p['metrics']
    m=p.get('metric')
    if m=='overview':return cat.NAT
    if m=='assets_yi':return ['assets_wan']
    if m=='assets_wan':return ['scale_top' if p.get('limit') else 'scale_cut' if 'cut' in p else m]
    if m=='return_pct':return ['difference_pp' if len(p['ids'])==2 else 'roll3' if p.get('kind')=='ROLL3_CUM' else 'ytd']
    return [m] if m else []
def metric(k):return {'ytd':'return_pct','roll3':'return_pct','difference_pp':'return_pct','scale_top':'assets_wan','scale_cut':'assets_wan'}.get(k,k)
def rules(f,meta,aliases,last,pending,prior,s=None):
    s=s or f['s']
    p=intent.parse(s,meta,aliases,last,pending,prior)
    p.pop('metrics',None)
    labels=f['explicit_multi']
    if labels and not p.get('combined'):
        if p.get('limit') or 'cut' in p:ask('请先指定用于排序或筛选的指标。',['管理规模','组合数'],p)
        p.update(metric=metric(labels[0]),metrics=labels)
    return p
