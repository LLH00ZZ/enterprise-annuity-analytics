"""Pre-register 10 business tasks, each exercised with 3 distinct four-turn conversations."""
from .holdout import frozen
from .oracle214 import freeze
from .baseline import OUT
from .blind214 import run
from decimal import Decimal as D
import sys,random,json
def make(seed):
    _,qs,nat,scale,perf,names=frozen(seed)
    rng=random.Random(seed);cases=[]
    for v in range(3):
        def start(tag):
            p=rng.choice(qs[-6:]);i=qs.index(p)
            pool=[m for m in sorted(names) if all(perf[d,m,t,h,k]['return_pct']!=None for d in (p,qs[i-1]) for t in ('SINGLE','COLLECTIVE') for h in ('FI','EQ') for k in ('YTD','ROLL3_CUM'))]
            a,b,c=rng.sample(pool,3);cases.append(dict(category=tag,turns=[]))
            return a,names[a],b,names[b],c,names[c],p,qs[i-1],qs[i-4]
        def q(text,fields='',ids=(),date='',basis='',**options):
            cases[-1]['turns'].append(dict(question=text.split('|')[v],fields=fields.split(),ids=list(ids),period=date,basis=basis,**options))
        a,A,b,B,c,C,p,l,y=start('经营情况与图表')
        k=['2024Q4','2025Q2','2025Q3'][v];window=k+':2026Q3'
        q(f'在{k}至2026Q3这段期间，{C}的年金业务做得怎么样？|{k}以来，{C}这家投管人的经营表现如何？|请梳理{k}以来{C}的企业年金业务情况。','assets_yi share_pct portfolio_count',[c],window,claim='market')
        q('能解释一下刚才的份额变化吗？|市场份额为什么会变，有数据佐证吗？|解释一下刚才的市场份额变化，能据此判断客户净赎回吗？','assets_yi share_pct portfolio_count',[c],window,claim='market',reuse=True)
        q('相同区间只查组合数，要求折线图|每个季度的全部组合数画折线，时间先不变。|把这段时间的组合数单独画一张折线图。','portfolio_count',[c],window,chart='line')
        q('给一下区间末季的全部组合数量。|最后一季的组合数是多少个？|末尾那个季度组合数量单查。','portfolio_count',[c],'2026Q3',deck=True)
        a,A,b,B,c,C,p,l,y=start('增长率和金额')
        q(f'用{p}的数据，算下{A}规模环比增长率。|{p}年金管理规模环比增幅，{A}是多少？|我先问{A}的管理规模环比增速，报告季{p}。','qoq_pct',[a],p)
        q('改成环比增量，我要看万元。|同一个季度规模环比增量是多少万元？|问一个金额，规模环比增加了多少万元？','delta_wan',[a],p)
        q('接着查同比增量，还是用万元。|那这一期的同比金额增量呢？|帮忙改成同比增量，用万元说。','yoy_wan',[a],p)
        q('我只想看同比增速，别给金额。|帮忙换回同比增长率就够了。|改成同比百分比增幅，金额不报了。','yoy_pct',[a],p)
        a,A,b,B,c,C,p,l,y=start('收益口径连续修改')
        q(f'能给一下{B}在{p}单一计划含权益类当年累计收益率吗？|{p} {B}单一计划含权组合当年累计收益率做得如何？|年金业绩核对，{B} {p}单一计划含权益类今年以来收益率。','return_pct',[b],p,'SEY')
        q('含权改为固定收益类组合，其他不变。|同计划的固收类收益率也想看一下。|只把含权益改成固收，口径照旧。','return_pct',[b],p,'SFY')
        q('还是固收，只把计划改为集合。|按现在的类别切换到集合计划。|请换集合计划固定收益类，期间不变。','return_pct',[b],p,'CFY')
        q('回到第一轮那个类别，单一计划近三年累计收益率呢？|返回第一轮，只把收益期间改成近三年累计。|接着看最初的单一计划含权，收益口径换成近三年累计。','return_pct',[b],p,'SER')
        a,A,b,B,c,C,p,l,y=start('缺失与澄清')
        q('问下2025年一季度末银华基金集合固收组合当年累计收益率。|能核对2025Q1银华基金集合计划固定收益类的当年累计收益率吗？|25Q1那期银华基金集合计划固收当年累计收益率有值吗？','return_pct',['M09'],'2025Q1','CFY',status='missing')
        q(f'换个话题，{p}的{A}市场份额给个数。|重新问个新的，{p} {A}的市占率是多少？|我想另外查{A}在{p}的市场份额。','share_pct',[a],p)
        q('请查询这家的投资收益率。|这家公司当时的业绩收益率帮忙查一下。|改看它的投资业绩，收益率呢？',status='clarify')
        q('单一计划，含权组合，期间为当年累计。|按单一计划含权益类，报当年累计收益率。|补充为单一计划，含权益类，年初至今。','return_pct',[a],p,'SEY')
        a,A,b,B,c,C,p,l,y=start('榜单名单回看')
        n=3+v;ids=sorted(names,key=lambda m:-D(scale[p,m]['assets_wan']))[:n]
        q(f'{p}管理规模最高的三家投管人，给我亿元数据。|列一下{p}年金管理规模排前四名的公司，用亿元。|按管理规模看{p}前五名有哪些？用亿元列。','assets_yi',ids,p,top=n)
        q('上面排名第一的机构的份额请给我。|刚才的榜首第一名市场占有率多高？|上面第一行那家的市场份额查一下。','share_pct',[ids[0]],p)
        q('它管理的全部组合数是多少个？|还是第一名那家，查它组合数量。|给这家公司查一下投资组合数量。','portfolio_count',[ids[0]],p)
        q('第一轮榜单上第二名，市场占有率又如何？|回第一轮看第二行，它的份额多少？|查第一轮的表格，第二行那家的市场份额。','share_pct',[ids[1]],p)
        a,A,b,B,c,C,p,l,y=start('先比两家再换一家')
        q(f'{p}去看{A}的年金投管市场份额，数值是多少？|核实一下{A}在{p}的市场占有率。|先找{A}的{p}市场份额数据。','share_pct',[a],p)
        q(f'换成{B}和它比较市场份额，差几个点？|让{B}与它比较，份额相差多少个百分点？|我想让{B}跟它比市场份额，谁高？','share_pct',[b,a],p)
        q('把刚才的顺序对调，差几个百分点？|两家的先后反过来，差值怎么变？|反向再报一遍份额差，单位用百分点。','share_pct',[a,b],p)
        q(f'把第二家改为{C}，时间不动。|将{B}换成{C}，保留前者。|更正一下，第二家替成{C}，还是比市场份额。','share_pct',[a,c],p)
        a,A,b,B,c,C,p,l,y=start('全国汇总及地区限制')
        q(f'{p}全国企业年金的基本面怎么样，给个概况。|先说说{p}的全国企业年金市场概况。|全国企业年金在{p}发展得怎么样？','overview',[],p,claim='overview')
        q('全国积累基金这项独立查一下。|只想看积累基金这一项。|全国积累基金这一项是多少亿元？','accumulated_yi',[],p)
        q('这些积累基金可以分省查吗？|我想把这组数按省拆成明细。|能拆出各省的情况吗？',status='reject')
        q('不分地区了，全国上年同期的积累基金呢？|按全国口径查去年的同一季度，积累基金。|就给上一年同期的全国积累基金吧。','accumulated_yi',[],y)
        a,A,b,B,c,C,p,l,y=start('金额换算与时间偏移')
        q(f'{p} {A}年金管理规模请按万元列明。|{A}的{p}在管金额，用万元方便核对。|给{A}查一个管理规模的数值，{p}末，单位万元。','assets_wan',[a],p)
        q('同一批数据改成亿元。|我需要金额换成亿元。|改成亿元单位报一下。','assets_yi',[a],p)
        q('同样单位的上季度数据。|往前一个季度，单位不变。|请问上个季度末有多少亿元？','assets_yi',[a],l)
        q('当期平均每个组合多少万元？|这期每个组合平均金额有多少万元？|单组合平均金额是多少万元？','mean_wan',[a],l)
        a,A,b,B,c,C,p,l,y=start('名单与指标独立修改')
        q(f'{p} {B}、{A}、{C}各自的全部组合数。|以{B}、{A}、{C}的顺序列出{p}投资组合数量。|按{B}、{A}、{C}来查，{p}各有多少个投资组合？','portfolio_count',[b,a,c],p)
        q('拿掉第一家，保留其他两家。|请删除第一家，其他照旧。|去掉第一家，其余指标照旧。','portfolio_count',[a,c],p)
        q('名单都留，单列两家管理规模，单位亿元。|只比这两家管理规模，按亿元。|两家公司都要，指标改为管理规模，亿元。','assets_yi',[a,c],p)
        q('只看后者，查它的市场份额。|第二家的份额拿出来看看。|只要最后一家当时的市场占有率。','share_pct',[c],p)
        a,A,b,B,c,C,p,l,y=start('收益图与无效复合')
        k=['2025Q1','2025Q2','2024Q4'][v]
        q(f'从{k}至今，{C}单一计划固收当年累计收益率的季度折线图。|看一段跨年业绩，从{k}到2026Q3，{C}单一固收当年累计收益率，按季画折线图。|画一下{k}至今{C}单一计划固定收益类当年累计收益率的折线走势。','return_pct',[c],k+':2026Q3','SFY',chart='line')
        q('直接把图里的收益率乘起来行吗？|我能用上面这些累计收益率连乘吗？|能把这几季的收益率连乘算总回报吗？',status='reject')
        q('仅列区间末季的当年累计收益率。|只查最后一季收益率，同一类。|我只需要末尾那季的收益率。','return_pct',[c],'2026Q3','SFY')
        q('这项业绩的样本组合数量也查一下。|同期这一类别样本组合数到底有多少个？|能说下计算用的样本组合数吗？','sample_count',[c],'2026Q3','SFY')
    return cases,qs,nat,scale,perf,names
if __name__=='__main__':
    dest=OUT/sys.argv[1];seed=int(sys.argv[2]);data=make(seed)
    old={r['question'] for n in range(1,6) for c in json.loads((OUT/f'blind{n}/fixed.json').read_text('utf8'))['cases'] for r in c['turns']}
    now=[r['question'] for c in data[0] for r in c['turns']]
    assert not old.intersection(now),old.intersection(now)
    assert len(now)==len(set(now))
    freeze(dest,seed,data);run(dest)
