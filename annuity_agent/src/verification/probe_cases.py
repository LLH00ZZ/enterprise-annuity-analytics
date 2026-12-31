"""Paired tasks over immutable published values. The final third is held back."""
from .baseline import DB
from .role_probe import RULES,screen_cases
from planning.contracts import pack
import sqlite3

PROMPTS={**RULES}
PROMPTS['plan']+='''
仅处理对话的最后一问。前面各问是已确认上下文。单数代词“它”且上文多家不能唯一定位时必须clarify。单家可继承。替换机构插回原位置，保留未变项的原序。新机构与既有对象比较时按用户提问顺序，第一家在前。明确金额单位的管理规模仍是scale。为什么只做已有结果解释。'''
PROMPTS['chart']+='优先用户明说的图型，金额与数量同看且未指定表时分面。若用表格不分段。字段只能从列中选。'
PROMPTS['deck']+='用户要求的顺序优先。字段同时有多季值时默认趋势，超过10家表格优先。只返回仍有效的最新版本，每个主题均应覆盖。'
def cases():
    db=sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True)
    db.row_factory=sqlite3.Row
    seven=[list(x) for x in db.execute("""select report_q,assets_wan,portfolio_count,return_pct from manager_scale join performance using(report_q,manager_id)
        where manager_id='M06' and report_q>='2025Q1' and performance.plan_type='SINGLE' and performance.portfolio_type='FI' and performance.return_kind='YTD' order by report_q""")]
    ranked=[list(x) for x in db.execute("""select short_name,assets_wan,portfolio_count from manager_scale join manager using(manager_id)
        where report_q='2026Q2' order by cast(assets_wan as real) desc""")]
    mixed=[list(x) for x in db.execute("""select short_name,return_pct,return_pct_status from performance join manager using(manager_id)
        where report_q='2025Q1' and plan_type='COLLECTIVE' and portfolio_type='FI' and return_kind='YTD' order by manager_id""")]
    nation=[list(x) for x in db.execute('select report_q,operating_assets_yi from national_snapshot where report_q between "2022Q2" and "2023Q1" order by report_q')]
    pairs=[list(x) for x in db.execute("""select short_name, report_q, assets_wan from manager_scale join manager using(manager_id)
        where report_q between '2026Q2' and '2026Q3' order by manager_id,report_q""")]
    negative=[list(x) for x in db.execute("""select short_name,return_pct,return_pct_status from performance join manager using(manager_id)
        where report_q='2025Q4' and plan_type='SINGLE' and portfolio_type='FI' and return_kind='ROLL3_CUM' order by manager_id""")]
    db.close()
    chart=[]
    def c(q,cols,rows,t,k,b='none'):
        chart.append((dict(问题=q,列=cols,数据=rows),dict(type=t,fields=list(k),breaks=b)))
    series='报告季 a规模万元 b全部组合数 c单一固收当年累计收益率%'
    rcols='投管人 a管理规模万元 b组合数'
    for q,k in [('规模多少','a'),('组合数多少','b'),('当年累计收益率','c')]:c(q,series,seven[-1:],'card',k)
    c('只列组合数量的明细表',series,seven,'table','b')
    c('22家规模横向比较',rcols,ranked,'bar','a')
    c('前三家合在一起看组合数量',rcols,ranked[:3],'bar','b')
    c('看当年累计收益走势',series,seven,'line','c','year')
    c('规模和组合数量如何变化',series,seven,'small','ab')
    c('组合数趋势',series,seven[1:4],'line','b')
    c('投管人分季规模分布热力图','机构 季度 a管理规模',pairs,'heat','a')
    c('跨季度运作资产走势','季度 a运作资产亿元 2022Q4起口径有变化',nation,'line','a','basis')
    c('单一固收今年收益走势',series,seven[-3:],'line','c')
    c('各家规模和组合数量的相关性',rcols,ranked,'scatter','ab')
    c('几期组合数走势，中间缺了一季',series,seven[:1]+seven[2:],'line','b','missing')
    c('画各家收益率横向对比，保留真实零值','投管人 a集合固收当年累计收益率 状态',mixed,'bar','a')
    c('从头看到尾，规模',series,seven,'line','a')
    c('请只出一张表，收益率在左，规模在右',series,seven,'table','ca')
    c('两家管理规模放一起比比',rcols,ranked[-2:],'bar','a')
    c('组合数和规模放两个小图，组合数在前',series,seven,'small','ba')
    c('连续七季要看当年累计收益率变化',series,seven,'line','c','year')
    c('只看资产，不同季中间有缺季',series,seven[:2]+seven[3:],'line','a','missing')
    c('八家机构跨季规模怎么变的','机构 季度 a管理规模',pairs[:16],'heat','a')
    c('画一下负收益和正收益对比','投管人 a单一固收近三年累计收益率 状态',negative,'bar','a')
    c('投管人2026Q2组合数量',rcols,ranked[:1],'card','b')
    deck=[]
    facts={'a':('招商管理规模七季',[[s[0],s[1]] for s in seven]),'b':('组合数最新',seven[-1][2]),'c':('当年累计收益率七季',[[s[0],s[3]] for s in seven]),'d':('规模前三横向比较',ranked[:3]),'e':('22家规模及组合个数',ranked),'f':('最新当年累计收益率',seven[-1][3]),'g':('组合数七季',[[s[0],s[2]] for s in seven]),'h':('全国运作资产分季',nation)}
    layouts=dict(a='trend',b='summary',c='trend',d='compare',e='table',f='summary',g='trend',h='trend')
    def d(seq,q,order):
        rows=[dict(id=k[0],topic=facts[k[0]][0],data=facts[k[0]][1],status=k[1:] or '有效') for k in seq.split()]
        deck.append((dict(用户要求=q,历史=rows),dict(pages=[dict(id=k,layout=layouts[k]) for k in order])))
    d('a b c','按过程组织','abc')
    d('d a e','先把各家规模明细放出来','eda')
    d('a失效 d c','只收有效材料','dc')
    d('b b重复 c查询失败','避免重复','b')
    d('e c f','先说最新回报，再按顺序排其余','fec')
    d('c已撤销 a失败','生成已确认报告','')
    d('b被g替代 g a f','只要最新更正版本','gaf')
    d('a b c d e f g h','把全国数据放在开头，其余按原顺序','habcdefg')
    d('a无AI解读但数据已核验 b d','按发生顺序，全都保留有效数据','abd')
    d('a e d重复且撤回 f','最新收益放开头','fae')
    d('h c c重复 e','全国先讲，再讲其他','hce')
    d('d b已失效 g c f失败','先讲业绩，再讲剩余主题','cdg')
    plan=[]
    def p(q,ids='',time='',ks='',route='query'):
        plan.append((q,dict(ids=['M'+i for i in ids.split()],time=time,metrics=ks.split(),route=route)))
    p('先问招商2026年六月底管了多少，追问前一季度呢','06','2026Q1','scale')
    p('招商易方达2025Q4规模，随后说只留后一家，换成组合数','04','2025Q4','count')
    p('招商与华夏2025Q2组合数，追问它呢？',route='clarify')
    p('招商与人保2025Q4份额，口误把人保改成国寿，保留招商','06 19','2025Q4','share')
    p('招商2025Q4的规模和组合数。接着问最后一项单独看','06','2025Q4','count')
    p('招商25Q3单一固收当年累计收益。改成含权益试试','06','2025Q3','equity')
    p('招商2025Q3规模。它和易方达比较呢','06 04','2025Q3','scale')
    p('全国分省组合数量分布',route='reject')
    p('招商2025Q3至2026Q2规模。要区间末期的份额','06','2026Q2','share')
    p('2025年末市场前五名份额加起来','', '2025Q4','cr5')
    p('国寿2025年年末市场份额下降。想知道为什么份额掉了','19','2025Q4','share','explain')
    p('新华2025三季度规模、组合数量和份额。把组合数藏了','22','2025Q3','scale share')
    p('2025Q1华夏规模。补充一下，同时要看招商','02 06','2025Q1','scale')
    p('华夏最新季度的年金规模','02','2026Q3','scale')
    p('南方和国寿2026Q1的规模。把两位顺序互换','19 03','2026Q1','scale')
    p('招商和易方达2026Q2的单一固收当年累计收益。华夏替换易方达','06 02','2026Q2','ytd')
    p('先问新华和华夏2026Q2份额。再问它去年呢？',route='clarify')
    p('招商2025Q3的资金规模。时间往后走两季，换成易方达','04','2026Q1','scale')
    p('2025Q2华夏份额。南方跟它比','03 02','2025Q2','share')
    p('招商银行2025Q3年金规模',route='reject')
    p('华夏与易方达2025Q4组合数量。前者调整为南方，其余不变','03 04','2025Q4','count')
    p('25Q1以来招商基金规模、组合数','06','2025Q1:2026Q3','scale count')
    p('招商2025年上半年末单一计划含权当年累计收益','06','2025Q2','equity')
    p('2026Q3招商份额。帮我解释一下之前的市场占有率','06','2026Q3','share','explain')
    assert (len(plan),len(chart),len(deck))==(24,24,12)
    return dict(plan=plan,chart=chart,deck=deck)
