"""Freeze realistic multi-turn challenges, before observing any agent responses."""
from .probe_cases import C,D,DIR as OLD,gold
import json,re,hashlib
DIR=OLD.parent/'generalization'
def expected(db,q,who,m):
    ids=['M'+i for i in who.split()]
    if m not in 'BCHL':return gold(db,m,ids,q)
    plan='COLLECTIVE' if m in 'BC' else 'SINGLE'
    cat='EQ' if m in 'HC' else 'FI'
    kind='ROLL3_CUM' if m=='L' else 'YTD'
    rows=[db.execute('SELECT record_id,return_pct FROM performance WHERE report_q=? AND manager_id=? AND plan_type=? AND portfolio_type=? AND return_kind=?',(q,i,plan,cat,kind)).fetchone() for i in ids]
    vals=[D(r[1]) for r in rows]
    return dict(metric='return_pct',ids=ids,quarter=q,values=list(map(str,vals)),records=[r[0] for r in rows],basis=[plan,cat,kind],delta=str(vals[0]-vals[1]) if len(vals)==2 else None,unit='个百分点')
def build(db):
    cases=[]
    def add(cat,raw):
        turns=[]
        for s in raw.strip().splitlines():
            text,q,ids,keys=s.split('|')
            if q=='-':ex=[]
            else:ex=[expected(db,q,ids,k) for k in keys]
            turns.append(dict(question=text,expect=ex))
        cases.append(dict(id=f'G{len(cases)+1:02}',cat=cat,split='dev' if len(cases)<18 else 'reserve',turns=turns))
    add('跨期追问','''
帮我核个数，2026年一季度末国泰基金的年金管理规模有多少？|2026Q1|15|A
上个季度呢，还是国泰|2025Q4|15|A
那期它占市场多少？|2025Q4|15|S
拿同一期的富国跟国泰比一下份额吧|2025Q4|07 15|S
这两家去年同期又各占多少？|2024Q4|07 15|S''')
    add('换人换指标','''
做同业表，麻烦给下2025Q2中信证券和中金公司的管理规模|2025Q2|11 10|A
中信证券先留着，中金公司那栏换成海富通，数字改填组合数|2025Q2|11 01|P
再往后挪一个季度，两家都要|2025Q3|11 01|P
只报左边那家就行|2025Q3|11|P
再补一下这家的市场份额，组合数不用了|2025Q3|11|S''')
    add('收益口径','''
2025Q4平安养老单一计划固收类当年累计收益率是多少呀|2025Q4|13|R
单一计划不变，含权类的呢？|2025Q4|13|H
同一季同一类，泰康资产跟它差几个点？|2025Q4|17 13|H
两家都切到集合计划，还是含权类当年累计收益率|2025Q4|17 13|C''')
    add('增删名单','''
先给我看看2026Q2太平养老、长江养老的市场份额|2026Q2|14 18|S
名单最后再加一家新华养老吧|2026Q2|14 18 22|S
中间那家不放了，另外两家照旧|2026Q2|14 22|S
新华放前面，想看新华减太平的差额|2026Q2|22 14|S''')
    add('话题切换','''
2024年四季度全国参加企业年金的企业有多少家？|2024Q4||E
当时覆盖了多少职工？|2024Q4||W
换个话题，2026Q2人保养老管理规模多少|2026Q2|21|A
回到第一轮，全国那项数据改看2025Q4|2025Q4||E''')
    add('多项任务','''
2025Q1建信养老金和国寿养老，管理规模和市场份额麻烦都报一下|2025Q1|20 19|AS
只要份额那一列，钱数先省了|2025Q1|20 19|S
两家都换到去年同期|2024Q1|20 19|S
用同一期的管理规模替掉份额|2024Q1|20 19|A''')
    add('澄清恢复','''
我看下2026Q1工银瑞信基金跟嘉实的管理规模|2026Q1|16 05|A
这俩给我转成百分比吧|||
我是想问它俩各自的市场份额|2026Q1|16 05|S
那易方达比它多几个点？|||
我说的是易方达和嘉实的市场份额，还是2026Q1|2026Q1|04 05|S'''.replace('|||','|-||'))
    add('口语时间','''
到2025年年底，银华基金管着多少企业年金？|2025Q4|09|A
2026年一季度末呢|2026Q1|09|A
还是银华，2026年上半年末的规模也查一个|2026Q2|09|A
改查最新披露那一期银华基金的管理规模|2026Q3|09|A''')
    add('收益口径','''
麻烦查下2026Q2华夏基金和南方基金单一固收的当年累计收益率|2026Q2|02 03|R
如果拉长到近三年累计收益率呢，单一固收不变|2026Q2|02 03|L
只留南方，口径保持|2026Q2|03|L
把时间调到2024Q4，还是近三年累计收益率|-||''')
    add('跨期追问','''
国寿养老2024Q3的组合数量是多少|2024Q3|19|P
下一个季度呢？|2024Q4|19|P
再往后一季，我核一下有没有跨年|2025Q1|19|P
算了，回到2024年第三季度，只看国寿养老的市场份额|2024Q3|19|S''')
    add('指代与表格','''
想对一下数，2025Q4华泰资产和招商基金分别管理多少年金资产？|2025Q4|12 06|A
表里第二行单独给我看看|2025Q4|06|A
这家跟博时基金比，谁的管理规模更大？|2025Q4|06 08|A
按博时减招商重新给个差额|2025Q4|08 06|A''')
    add('换人换指标','''
查下2025Q1富国和银华的市场份额|2025Q1|07 09|S
这两家先后次序对调一下|2025Q1|09 07|S
现在的第一家换成国泰，时间退回上一季，指标看管理规模|2024Q4|15 07|A
只留富国的数就好|2024Q4|07|A''')
    add('多项任务','''
2026Q1中金公司年金业务的管理规模多少？|2026Q1|10|A
把中信证券也带上，除了规模还要单一固收当年累计收益率|2026Q1|10 11|AR
第二项单独拿出来|2026Q1|10 11|R
同口径，把中金公司换成招商基金|2026Q1|06 11|R''')
    add('澄清恢复','''
2025Q2平安养老市场份额查一下|2025Q2|13|S
和招商银行比比呢|-||
写错了，是平安养老跟招商基金比份额，2025Q2|2025Q2|13 06|S
平安养老不动，另一边换成星海养老|-||
那就比平安养老和太平养老的市场份额，2025Q2|2025Q2|13 14|S''')
    add('话题切换','''
2026Q3全国企业年金积累基金是多少亿|2026Q3||N
同一个季度全国参加的企业数量给一下|2026Q3||E
人数呢？我指全国参加职工人数|2026Q3||W
这个人数在去年同期是多少|2025Q3||W''')
    add('增删名单','''
2025Q3博时、南方、工银瑞信三家的管理规模摆一起看看|2025Q3|08 03 16|A
把南方删了，保留原来第一家和第三家|2025Q3|08 16|A
给这两家各加一列市场份额，规模也保留|2025Q3|08 16|AS
还是看2025Q3，只查工银瑞信基金管理规模就够了|2025Q3|16|A''')
    add('指代与表格','''
海富通2025Q2管的年金占整个市场的百分之几啊|2025Q2|01|S
国泰跟上面那家比呢，差多少个百分点|2025Q2|15 01|S
这两家把前一家去掉|2025Q2|01|S
那只看它2024Q2的市场份额|2024Q2|01|S''')
    add('口语时间','''
帮我找下最新一期新华养老的年金管理规模|2026Q3|22|A
往前倒两个季度看看|2026Q1|22|A
那上一年同季呢？|2025Q1|22|A
后面我只看新华养老2026年第三季度的组合数|2026Q3|22|P''')
    add('换人换指标','''
给我对比下人保养老和长江养老，2026Q1管理规模|2026Q1|21 18|A
人保那列先别动，长江换成建信养老金，拿市场份额来比|2026Q1|21 20|S
这次看前一季的|2025Q4|21 20|S
把建信养老金排第一，人保养老排第二|2025Q4|20 21|S
只给最后一家就好了|2025Q4|21|S''')
    add('收益口径','''
2025年第三季度易方达基金集合计划含权类当年累计收益率查一下|2025Q3|04|C
集合计划，改查固定收益类，还是当年累计|2025Q3|04|B
再加上华夏基金一起比较|2025Q3|04 02|B
报告期提前一个季度，其他原样|2025Q2|04 02|B''')
    add('多项任务','''
国泰基金跟富国基金在2026Q2的管理规模和市场份额都列下|2026Q2|15 07|AS
两列都留着，第二家改用嘉实|2026Q2|15 05|AS
规模那列删掉吧，只比市场份额就行|2026Q2|15 05|S
同样两家，回看2025年二季度|2025Q2|15 05|S''')
    add('指代与表格','''
截至2025年四季度太平养老的年金管理规模有多少|2025Q4|14|A
它和国寿养老放一起，管理规模差多少|2025Q4|14 19|A
只取表格第一行的机构|2025Q4|14|A
这家在上一年末的管理规模也给个数|2024Q4|14|A''')
    add('澄清恢复','''
2024Q3华泰资产和中信证券的组合数分别多少？|2024Q3|12 11|P
它和中金公司哪个组合更多啊|-||
我是说中信证券跟中金公司，2024Q3比组合数|2024Q3|11 10|P
2027Q1这两家组合数披露了吗|-||
先用最新一期中信证券和中金公司的组合数吧|2026Q3|11 10|P''')
    add('话题切换','''
2025年二季度末，全国有多少职工参加企业年金？|2025Q2||W
我还想知道那一季全国积累基金有多少亿元|2025Q2||N
另外问下2026Q3泰康资产的市场份额|2026Q3|17|S
把第二轮那个全国指标换到2026Q3|2026Q3||N''')
    return cases
if __name__=='__main__':
    DIR.mkdir(exist_ok=True)
    with C.closing(C.ro()) as db:cases=build(db)
    old=set()
    def scan(x):
        if isinstance(x,list):
            for i in x:scan(i)
        elif isinstance(x,dict):
            for k,v in x.items():
                if k=='question' and isinstance(v,str):old.add(norm(v))
                else:scan(v)
    norm=lambda x:re.sub(r'[\W_]','',x.upper())
    for p in [OLD/'questions.json',OLD.parent/'suite.json',OLD.parent/'live-all.json']:
        scan(json.loads(p.read_text('utf8')))
    allq=[norm(t['question']) for c in cases for t in c['turns']]
    print(len(old),len(allq),len(set(allq)),old.intersection(allq))
    assert len(allq)==len(set(allq))<=200 and not old.intersection(allq)
    raw=json.dumps(dict(cases=cases,db=C.digest(C.DB),count=len(allq),repeats=3),ensure_ascii=False,indent=2).encode()
    with (DIR/'questions.json').open('xb') as f:f.write(raw)
    print(hashlib.sha256(raw).hexdigest())
