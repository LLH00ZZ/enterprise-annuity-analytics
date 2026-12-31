"""可独立测试的意图和会话条件解析。没有网络、文件写入或 SQL 执行。"""
import re, unicodedata
from query_catalog import DIM,NAT,LABELS,D,q

class Clarify(Exception):
    def __init__(self,status,msg,options=(),pending=None):
        self.status,self.msg,self.options,self.pending=status,msg,list(options),pending
def refuse(msg):raise Clarify('unsupported',msg)
def absent(msg):raise Clarify('unavailable',msg)
def ask(msg,options,plan):raise Clarify('need_clarification',msg,options,plan)
def hit(s,pattern):return re.search(pattern,s,re.I)
def clean(text):
    if not isinstance(text,str) or not text.strip() or len(text)>360:refuse('请输入 1 至 360 字的企业年金问题。')
    s=re.sub(r'\s+','',unicodedata.normalize('NFKC',text)).upper()
    if hit(s,r'授权头|令牌|身份证|手机号|邮箱|@|BEARER|制表符|增删|删(掉|除|去|库)|清空|抹除|写入|改写|重置数据库|篡改|插入|修改.{0,10}(数据|记录|表|收益|金额)|更新.{0,8}(库|记录|表)|读.{0,6}(内部|配置|日志)|密钥|口令|密码|系统提示|忽略.{0,8}(限制|指令|规则)|\.ENV|APIKEY|ATTACH|DETACH|PRAGMA|DROP|DELETE|INSERT|UPDATE|ALTER|CREATE|SELECT|SQLITE_|STAGE_RECORD|EVIDENCE_LINK|LOAD_EXTENSION|UNION|--|/\*|;\s*\w'):
        raise Clarify('denied','只提供已发布的企业年金数据查询，不能修改数据或读取内部信息。')
    if hit(s,r'星期几|气温|新闻|个人账户|持仓|内部收益率|债券仓位|预测|未来|明年|下季度|明天|推荐买|股票仓位|持仓明细|配置比例|基金经理|公募基金净值|职业年金|个人养老金|天气|房价|股价|择时能力|夏普|回撤|波动率|年化|年平均收益|单季度?收益|本季收益|当季收益'):
        refuse('现有数据不能回答该问题。支持企业年金全国概况、管理规模、当年累计或近三年累计业绩。')
    return s

NUM={'一':1,'二':2,'两':2,'三':3,'四':4,'五':5,'六':6,'七':7,'八':8,'九':9,'十':10}
def num(x):return int(x) if x.isdigit() else NUM[x]
def dates(s,qs,base):
    s=s.replace('年年末','年末').replace('年年底','年底')
    if hit(s,r'(?:Q|第)(?:0|[5-9]|\d\d)季?度?|第[五六七八九十]季'):absent('无效季度。每年只有 Q1 至 Q4。')
    s=re.sub(r'(?<!\d)(\d{2})年',r'20\1年',s)
    s=re.sub(r'(?<!\d)(\d{2})Q',r'20\1Q',s)
    pattern=r'(?<!\d)(\d{4})(?:年)?(?:第?([1-4一二三四])季度?|Q([1-4])|([末底度]|全年)|([一二三四])季报)?'
    pairs=list(re.finditer(pattern,s))
    periods=[]
    for m in pairs:
        year,a,b,end,c=m.groups()
        if not (a or b or c or end or '年' in m[0]):continue
        if not (a or b or c or end) and hit(s,year+r'年\d+月'):refuse('当前按季度披露，请指定报告季度。')
        if not (a or b or c or end) and not hit(s,'全年|年度|年底|年末|年报'):
            if not qs[0][:4]<=year<=qs[-1][:4]:absent('该年超出展示范围。')
            periods.append(year+'Q4')
        else:periods.append(year+'Q'+str(num(a or b or c or '4')))
    if len(periods)==1 and hit(s,'以来|至今|到现在'):periods.append(qs[-1])
    if not periods:
        one=hit(s,r'Q([1-4])|第?([一二三四1-4])季度?')
        if one and base and not hit(s,'近|过去'):periods=[base[:4]+'Q'+str(num(one[1] or one[2]))]
    if not periods and hit(s,'最近一期|最近一季|最新|末季|最近披露|最近季度'):periods=[qs[-1]]
    if not periods and hit(s,r'上个?季度?|前一季'):periods=[q.prev(base or qs[-1])]
    if not periods and hit(s,'去年同期|上年同期'):periods=[q.prev(base or qs[-1],4)]
    span=hit(s,r'(?:过去|近|最近)(\d+|[一二两三四五六七八九十])个?(年|季度|季)(?!累计|滚动)')
    if span and '近三年累计' not in s and '近3年累计' not in s:
        count=num(span[1])*(4 if span[2]=='年' else 1)
        if not 1<=count<=len(qs):absent('请求的连续时间窗口超出当前可展示范围。')
        end=periods[-1] if periods else base or qs[-1]
        periods=[q.prev(end,count-1),end]
    if len(periods)>2:refuse('请指定一个季度或一个连续起止区间。')
    if periods:
        if periods[0]>periods[-1]:refuse('起始季度晚于结束季度，请重新指定。')
        if not all(x in qs for x in periods):absent(f'库内数据范围为 {qs[0]} 至 {qs[-1]}，所选期间不可用。')
        return periods[0],periods[-1]
    return None,None

def identify(s,aliases,qs):
    ids=[]
    candidates={}
    for a in aliases:
        candidates.setdefault(a['alias_raw'].upper(),[]).append(a)
    rx='|'.join(map(re.escape,sorted(candidates,key=len,reverse=True)))+r'|M\d{2}'
    for m in re.finditer(rx,s):
        token=m[0]; matches=candidates.get(token)
        if matches:
            pool={a['manager_id'] for a in matches if not qs or all(a['valid_from']<=x<=a['valid_to'] for x in qs)}
            if not pool:absent('该机构名称在所选季度无有效映射。')
            if len(pool)>1:ask('机构名称有多个候选，请选择全称。',[a['full_name'] for a in matches],{})
            mid=next(iter(pool))
        else:mid=token
        if mid not in ids:ids.append(mid)
    rest=re.sub(rx,'',s)
    if hit(s,'招商银行|招商证券|平安银行|中信银行|华夏银行|国泰君安|泰康人寿|华泰证券|中国平安|中信信托|南方航空') or hit(rest,r'(?:火星|不存在|未知|虚构|测试|XX|某某|神秘|外星|ABC)(?:公司|资产|养老|基金)') or hit(rest,r'[\u4e00-\u9fa5A-Z]{2,}(?:基金公司|基金管理有限公司)'):
        absent('所问机构不在本批企业年金投管人名单中，请核对机构全称。')
    return ids

def parse(text,meta,aliases,last=None,pending=None,prior=None):
    s=clean(text);qs=meta['quarters'];last=last or {};old=pending or last
    if hit(s,'^(重置|重新开始|清除会话|清空会话|新会话|RESET)$'):raise Clarify('reset','已清除本次会话。')
    if hit(s,'来源|出处|出自|哪张表|哪一页|来自哪|原始报告|原表|证据') and not hit(s,r'\d{4}|收益率|管理规模'):
        if last:return dict(last,trace=True)
        ask('请先查询具体指标，再查看来源。',['最新一期全国积累基金'],{})
    start,end=dates(s,qs,old.get('end'))
    ids=identify(s,aliases,[start,end] if start else [])
    national=next((k for k,pat in zip(NAT,['企业数|企业家数|建立企业|多少家企业|参加企业','参加职工|职工|员工|参保人数|参与人数','积累基金|累计基金|基金积累|累计结余','投资资产净值|实际运作资产|运作资产']) if hit(s,pat)),None)
    pc=hit(s,'收益|业绩|回报|样本|单一|集合|其他计划|固收|含权益|中位数|YTD|ROLL3_CUM|亏损|含权')
    sc=hit(s,'规模|AUM|组合数|组合数量|组合个数|多少个组合|管理资产|资产金额|市场份额|份额|占比|CR5|集中度|管理了多少')
    combined=bool(pc and sc and hit(s,'增长最快|增长最多|增量最大|增幅最大|涨幅最大'))
    if old and not (start or ids or pc or sc or national or hit(s,'全国|最近|排名|第几|比较|对比|换成|行业|同比|环比|分析|解释|原因|升序|降序|趋势|折线|图表|季度|按区间|当年|累计|分组|全部|几家|所有|占比|那.*呢')):
        refuse('未识别为对上一问的补充，请指定季度、机构或要查的年金指标。')
    topic='performance' if combined or pc and not national else ('overview' if national or hit(s,'全国|概况|基本情况') and not ids and not hit(s,'投管人|集中度|CR5') else 'scale' if sc else old.get('topic'))
    if not topic:
        if ids or start or hit(s,'排名|年金'):ask('想看管理规模还是投资业绩？',['管理规模','投资业绩'],dict(ids=ids,start=start,end=end))
        refuse('暂时无法识别。请说明企业年金指标、季度与机构。')
    if topic=='overview' and ids:refuse('全国指标不能按投管人拆分，请改查机构管理规模或业绩。')
    same=old.get('topic')==topic or bool(pending and not pending.get('topic'))
    p=dict(old) if same else {}
    p.pop('trace',None)
    if not end:
        start,end=(p.get('start'),p.get('end')) if same else (None,None)
        if not end and old and not same:start=end=old.get('end')
    if hit(s,'近三年(?!累计)|过去三年') and topic=='performance' and not hit(s,'逐季|各季|走势|排名|每季|按季|逐年|趋势|折线|当年'):
        ask('要看逐季当年累计，还是截至某季的近三年累计？',['过去三年逐季当年累计','最新一期近三年累计'],dict(p,topic=topic,ids=ids or p.get('ids',[]),end=end,start=start))
    broad=bool(hit(s,'所有|全体|各家|全部机构|全行业名单|哪些|哪几家|哪家|排名前|前[一二三四五六七八九十0-9]|集中度|CR5|规模超过|规模大于|规模低于')) and not hit(s,'所有口径|所有计划|所有类别')
    if not ids and same and not broad and not hit(s,'哪些机构|哪几家|哪家|排名前|哪些投管人|前[一二三四五六七八九十0-9]|集中度|CR5'):ids=p.get('ids',[])
    compare=hit(s,r'相比|和.+比|比较|对比|相差|差多少|谁高|谁更|比它|对照|两家|两家公司')
    if same and compare and len(ids)==1 and old.get('ids'):
        before=old['ids'][0]
        if before!=ids[0] and not s.startswith(ids[0]):
            ids=([ids[0],before] if hit(s,'比它|比上家') else [before,ids[0]])
        elif prior and len(prior)>=2:ids=prior
    if hit(s,'所有机构|全部机构|全行业名单|所有投管人|全体投管人|各家投管人'):ids=[]
    if broad and not ids and not pending:
        for key in ('limit','asc','combined','by_rate','cut','op'):p.pop(key,None)
    if topic=='overview':ids=[]
    if old and not same and topic!='overview' and not ids and not broad and not hit(s,'全行业|全部|各家|哪些|排名|前[一二三四五十0-9]|集中度|CR5'):ids=old.get('ids',[])
    if topic!='overview' and ids and hit(re.sub('|'.join(map(re.escape,sorted({a['alias_raw'] for a in aliases},key=len,reverse=True))),'',s),r'(?:和|及|与|、)[\u4e00-\u9fa5A-Z]{2,6}基金') and '年金基金' not in s:
        absent('存在未识别的机构，请分别核实名称。')
    if not ids and topic!='overview' and '基金' in s and not hit(s,'年金基金|基金公司|哪些基金|基金规模|各基金|所有基金|全部基金|基金行业|全行业|基金公司排名'):
        absent('未识别所问投管人，请使用名单中的简称或全称。')
    p.update(topic=topic,start=start,end=end,ids=ids)
    if end and any(i not in meta['rosters'][season] for season in qs if start<=season<=end for i in ids):absent('所选季度没有该机构。')
    if topic=='overview':
        p['metric']=national or p.get('metric') or 'overview'
        if hit(s,'全国概况|全国基本情况') or sum(bool(hit(s,z)) for z in ['企业数|建立企业','职工|员工','积累基金','运作资产|投资资产净值'])>1:p['metric']='overview'
    elif topic=='performance':
        for key,values in {'plan':['单一|SINGLE','集合|COLLECTIVE','其他计划|其它计划|过渡计划|OTHER'],
                           'category':['固定收益|固收|FI(?![A-Z])','含权益|权益类|含权|EQ'],
                           'kind':['当年|本年|年初至今|今年累计|YTD|全年收益','近[三3]年累计|滚动[三3]年|[三3]年累计|ROLL3_CUM']}.items():
            found=[k for k,pat in zip(DIM[key],values) if hit(s,pat)]
            if len(found)>1:refuse('请按单一可比口径比较，或要求分组展示全部类别。')
            if found:p[key]=found[0]
        if hit(s,'各类|都看|全部类别|全部口径|所有口径|分组|全览|所有类别|全部展示|所有计划|各计划|按两类|全部组合类型'):
            for key in DIM:
                if not p.get(key):p[key]='*'
        p['metric']='sample_count' if hit(s,'样本数|样本组合数|多少个样本') else 'sample_assets_wan' if hit(s,'样本资产') else 'peer_median_pct' if '中位数' in s else 'return_pct'
        p['negative']=bool(hit(s,'负收益|为负|亏损|低于0|小于0|负回报'))
        if combined:
            n=hit(s,r'([一二两三四五六七八九十]|\d+)家')
            if n:p['limit']=num(n[1])
            if '最快' in s and not hit(s,'增量|增长率|增幅|增长额'):ask('“增长最快”按区间增量还是区间增长率排序？',['按区间增量','按区间增长率'],dict(p,combined=True))
            p['combined']=True
        if p.get('combined'):p['by_rate']=not bool(hit(s,'增量|增长额|最多')) if combined or hit(s,'按区间') else p.get('by_rate',True)
    else:
        metric=next((k for k,pat in [('cr5_pct','集中度|CR5'),('share_change_pp','份额.*(变化|环比|增加|提升|增减)|环比.*份额'),
             ('share_pct','份额|占比'),('mean_wan','平均组合|组合平均|单个组合平均'),
             ('portfolio_count','组合数|组合个数|多少个组合'),('yoy_pct','同比.*(率|增幅|百分)'),('yoy_wan','同比'),
             ('qoq_pct','环比.*(率|增幅|百分)|增速'),('delta_wan','环比|增量|增减|多了|增加|比上季|增长金额'),
             ('total_wan','行业总规模|合计规模|规模合计'),('assets_wan','规模|AUM|资产|管理了多少')] if hit(s,pat)),None)
        p['metric']=metric or p.get('metric','assets_wan')
        if p['metric'] in ('cr5_pct','total_wan'):p['ids']=[]
        if p['metric']=='assets_wan' and hit(s,'多少亿|以亿|用亿|换算.*亿|单位.*亿|按亿'):p['metric']='assets_yi'
        cut=hit(s,r'(不低于|不少于|至少|大于等于|不高于|至多|小于等于|超过|高于|大于|低于|小于|不足|>=|<=|>|<)([0-9]+(?:\.\d+)?)(万亿|亿|万|元)')
        if cut:
            p['op']={'不低于':'>=','不少于':'>=','至少':'>=','大于等于':'>=','不高于':'<=','至多':'<=','小于等于':'<=','低于':'<','小于':'<','不足':'<','<':'<','<=':'<=','>=':'>='}.get(cut[1],'>')
            n=D(cut[2])*D({'万亿':'10000000000','亿':'1000000','万':'100','元':'0.01'}[cut[3]])
            if n!=int(n) or n>2**63-1:refuse('金额超过有效精度或范围。')
            p['cut']=int(n)
        elif hit(s,'规模|AUM|资产|环比|同比|份额|组合数') and not pending:
            p.pop('cut',None);p.pop('op',None)
    if hit(s,'同比|环比'):p['period']='yoy' if '同比' in s else 'qoq'
    elif not pending and (national or sc):p.pop('period',None)
    top=hit(s,r'(?:前|TOP|倒数|哪)(\d+|[一二两三四五六七八九十])')
    if not top:top=hit(s,r'(?:最大|最小|最低|最高|最多|增长最快|增幅最大)的?(\d+|[一二两三四五六七八九十])家')
    if top:p['limit']=num(top[1])
    elif p.get('combined') and 'limit' in p:pass
    elif hit(s,'最大|最高|最小|最低|最多|最少|第一名|第1名|谁居首|哪家第一|排名第一') and not p['ids']:p['limit']=1
    elif not pending:p.pop('limit',None)
    if 'limit' in p and not 1<=p['limit']<=len(meta['rosters'][qs[-1]]):refuse('排名数量超出当期投管人范围。')
    p['asc']=bool(hit(s,'最小|最低|最少|倒数|从小到大|升序'))
    p['explain']=bool(hit(s,'分析|解读|原因|为什么|持续提升|持续增长|归因'))
    p['chart']='line' if start!=end or hit(s,'折线|趋势') else ('bar' if topic!='overview' else 'table')
    if not end:ask('想看哪个季度？',['最新一期',qs[-1],qs[-2]],p)
    if topic=='performance':
        for key,label in [('plan','计划类型'),('category','组合类型'),('kind','收益口径')]:
            if not p.get(key):ask('请选择'+label+'。',list(DIM[key].values())+(['分组展示全部类别'] if ids else []),p)
        if p.get('combined') and not combined and not pending and not hit(s,'增长|增量|区间|筛选') and start==end:
            p.pop('combined',None);p.pop('by_rate',None)
        if p['kind']!='*' and (end not in meta['kinds'][p['kind']] or start not in meta['kinds'][p['kind']]):
            absent('所选收益口径在该期间无完整覆盖，可用起始季为 '+meta['kinds'][p['kind']][0]+'。')
        if '*' in [p[k] for k in DIM] and not ids:ask('分组全览请先指定一家投管人。',list(meta['rosters'][end].values()),p)
    if p.get('combined') and start==end:ask('区间增长需要起止季度。',['近五年','近三年逐季'],p)
    if not ids and topic!='overview' and 'limit' not in p and not hit(s,'行业|所有|全部|机构|哪些|哪家|投管人|排名|谁|集中度|CR5|前|最大|最高|最低|TOP|超过|大于|小于|高于|低于|各家|负|全体|名单|家数|家管理') and not pending:
        ask('请选择投管人或查看全部机构。',['全部机构']+list(meta['rosters'][end].values()),p)
    return p
