"""Final release holdout: paired language styles and independent order of tasks."""
from .holdout import frozen
from .oracle214 import freeze
from .baseline import OUT
from .blind214 import run
from decimal import Decimal as D
import sys,random,json

def independent(seed):
    _,qs,nat,scale,perf,names=frozen(seed)
    rng=random.Random(seed);cases=[]
    for v in (0,1):
        def start(category):
            p=rng.choice(qs[-6:]);i=qs.index(p)
            pool=[m for m in sorted(names) if all(perf[d,m,t,h,k]['return_pct']!=None for d in (p,qs[i-1]) for t in ('SINGLE','COLLECTIVE') for h in ('FI','EQ') for k in ('YTD','ROLL3_CUM'))]
            a,b,c=rng.sample(pool,3)
            cases.append(dict(category=category,turns=[]))
            return a,names[a],b,names[b],c,names[c],p,qs[i-1],qs[i-4]
        def q(variants,fields='',ids=(),time='',basis='',**options):
            text=variants.split('|')[v]
            cases[-1]['turns'].append(dict(question=text,fields=fields.split(),ids=list(ids),period=time,basis=basis,**options))
        a,A,b,B,c,C,p,l,y=start('名单和指标')
        q(f'{p}做同业比较的底表，按{A}、{B}、{C}列出市场份额。|在{p}，{A}跟{B}还有{C}各占多少市场份额？','share_pct',[a,b,c],p)
        q('先去掉第二家，剩下的继续比。|拿掉中间那家，时间和指标都不动。','share_pct',[a,c],p)
        q('这两家只比组合数量，别的不用。|保留两家，只要组合数这项。','portfolio_count',[a,c],p)
        q('上年同季再比一次。|同样两家切到去年同期的数据。','portfolio_count',[a,c],y)
        a,A,b,B,c,C,p,l,y=start('不同计量单位')
        q(f'{p} {B}管理规模有多大，我用万元记账|想核算一下{B}在{p}的年金管理规模，万元就行','assets_wan',[b],p)
        q('金额帮我折成亿元，谢谢|重列一遍，以亿元显示','assets_yi',[b],p)
        q('上季末也这样列一下|对照一下上一个季度的数','assets_yi',[b],l)
        q(f'改看{C}，时间和指标保持原样|把这家换成{C}，沿用同一报告季','assets_yi',[c],l)
        a,A,b,B,c,C,p,l,y=start('全国资金与覆盖')
        q(f'给一份{p}全国年金概览，开会要用。|{p}全国企业年金的整体情况如何？','overview',[],p,claim='overview')
        q('先单看参加职工人数|只想看参加职工数这列。','employee_wan',[],p)
        q('切到建立企业数|同一季度的企业数单列一下','enterprise_count',[],p)
        q('把这个数回溯到上年同期|上一年同期企业数又是几家？','enterprise_count',[],y)
        q('那个季度的积累基金呢？|全国积累基金的金额是多少，仍按该期。','accumulated_yi',[],y)
        a,A,b,B,c,C,p,l,y=start('业绩和样本')
        q(f'看一眼{p}的{C}单一计划固定收益类当年累计收益率。|单一计划固收当年累计收益率，{p} {C}做到了多少？','return_pct',[c],p,'SFY')
        q('计划不变，只把固收改成含权益类。|收益率再给我一份含权的，单一计划。','return_pct',[c],p,'SEY')
        q('这期的样本组合数请单列|算这项业绩纳入多少个样本组合？','sample_count',[c],p,'SEY')
        q('回到第一轮，只改成集合计划固收。|按最初那条的口径，单一改为集合计划。','return_pct',[c],p,'CFY')
        a,A,b,B,c,C,p,l,y=start('图表与回看')
        k='2024Q4' if v else '2025Q3';period=k+':2026Q3'
        q(f'从{k}到2026Q3的{B}组合数量，每季一笔做折线图|给我一张{k}至今{B}全部组合数的季度折线图','portfolio_count',[b],period,chart='line')
        q('把上图换成条形图。|条形图展示刚才那组数。','portfolio_count',[b],period,chart='bar',reuse=True)
        q('这段期间改画市场份额趋势，折线图|用相同的时间范围，只列份额走势，画折线。','share_pct',[b],period,chart='line')
        q('单看第一个季度的份额。|开头那季的市占率单列一下。','share_pct',[b],k,deck=True)
        a,A,b,B,c,C,p,l,y=start('盈亏口径')
        q(f'{A}在{p}单一含权当年累计收益率比同业中位数高出几个点？|{p} {A}单一计划含权益类当年累计收益率相差同业中位数多少个百分点？','vs_median_pp',[a],p,'SEY')
        q('同口径只列收益率本身。|只看它自身的收益率。','return_pct',[a],p,'SEY')
        q('用该季末的近三年累计收益率再查一遍。|改成近三年累计收益率，报告季不变。','return_pct',[a],p,'SER')
        q('这些收益率连乘可以当复合收益吗？|上面两个窗口的收益率能连乘当总回报么？',status='reject')
        a,A,b,B,c,C,p,l,y=start('排序与金额')
        n=3+v;leaders=sorted(names,key=lambda m:-D(scale[p,m]['assets_wan']))[:n]
        q(f'以亿元展示{p}管理规模排在最前面的前三家。|{p}看管理规模最大的四家投管人，按亿元列示。','assets_yi',leaders,p,top=n)
        q('查前面榜单第二名的组合数|刚才表格第二行那家管理多少个组合？','portfolio_count',[leaders[1]],p)
        q('这家的市场份额单看一下吧。|它的份额拿出来瞧瞧。','share_pct',[leaders[1]],p)
        q('看回第一轮名单，第一行当时的份额。|返回第一轮，排名第一的机构市场份额多少？','share_pct',[leaders[0]],p)
        a,A,b,B,c,C,p,l,y=start('经营解释')
        k='2024Q4' if v else '2025Q2';period=k+':2026Q3'
        q(f'{k}以来，{C}做企业年金发展得怎么样？|{C}从{k}以来年金业务的表现如何？','assets_yi share_pct portfolio_count',[c],period,claim='market')
        q('份额变化的原因能说说吗？|能把这个份额变化归因到净赎回吗？','assets_yi share_pct portfolio_count',[c],period,claim='market',reuse=True)
        q('这一段管理规模给个折线图，单位亿元。|按同一区间画管理规模折线图，金额用亿元。','assets_yi',[c],period,chart='line')
        q('那末尾那个季度的管理规模单列，亿元。|只看区间末季管理规模，还是亿元。','assets_yi',[c],'2026Q3',deck=True)
        a,A,b,B,c,C,p,l,y=start('行业集中度')
        q(f'算一下{p}投管人的CR10。|{p}投管人规模集中度如何，先按CR10算。','cr10_pct',[],p)
        q('同一期的CR3再看看。|用CR3代替前一项。','cr3_pct',[],p)
        q('改查HHI这个指标。|还是这一季，换赫芬达尔指数。','hhi',[],p)
        q('上年同期的CR5是多少？|往前推一年，用CR5看看。','cr5_pct',[],y)
        a,A,b,B,c,C,p,l,y=start('多轮补充')
        q(f'现在要看{p} {A}投资业绩中的收益率。|想知道{A}在{p}的投资收益率，能查吗？',status='clarify')
        q('我要单一计划的固定收益类|就看单一计划固收类。',status='clarify')
        q('年初至今的那个累计数。|我说的是当年累计收益率。','return_pct',[a],p,'SFY')
        q('上一个季度末呢？|上季末同口径的也查一下。','return_pct',[a],l,'SFY')
        a,A,b,B,c,C,p,l,y=start('跨轮更正')
        q(f'{p}先比较{B}和{C}的管理规模，万元。|{B}跟{C}，在{p}管理规模各是多少万元？','assets_wan',[b,c],p)
        q(f'前者写错了，第一家换成{A}。|更正一下，{B}换成{A}，其余别动。','assets_wan',[a,c],p)
        q('保留这两家，单独比较市场份额。|切换成市场占有率比较，不要金额。','share_pct',[a,c],p)
        q('把两家顺序倒过来，份额差几个点？|位置互换，重新看份额的差值。','share_pct',[c,a],p)
        a,A,b,B,c,C,p,l,y=start('披露与中断')
        q(f'{p}的全国积累基金，先给一行数据。|{p}末全国企业年金积累基金规模中的积累基金有多少钱？'.replace('积累基金规模中的',''),'accumulated_yi',[],p)
        q('这个可以分省看看不？|能不能按省汇总给我？',status='reject')
        q('退回全国，上年同期的积累基金。|全国就可以，我想查去年的同一季度。','accumulated_yi',[],y)
        q('同期各投管人管理规模列成表，单位亿元。|这个季度的投管人逐家看管理规模，按亿元。','assets_yi','*',y)
        a,A,b,B,c,C,p,l,y=start('缺失和补查')
        q('2025Q1集合计划固收当年累计收益率，银华基金那一格有值吗？|银华基金25Q1集合计划固定收益类当年累计收益率能看到吗？','return_pct',['M09'],'2025Q1','CFY',status='missing')
        q(f'另开个问题，{p} {B}管理规模用亿元报。|重新查{B}在{p}管理规模有多少亿元。','assets_yi',[b],p)
        q('平均每个组合折合多少万元？|单个组合平均规模，换万元算。','mean_wan',[b],p)
        q('那组合数量直接报个数。|我再要这家全部组合数。','portfolio_count',[b],p)
        a,A,b,B,c,C,p,l,y=start('归属和指代')
        q(f'{C}在{p}的市场份额给我个百分数。|{p}这期，{C}的市占率有多高？','share_pct',[c],p)
        q(f'{A}跟它比起来差多少？|换成{A}和它对比份额，两者差多少？','share_pct',[a,c],p)
        q('只要后者的数值。|只留最后一家，指标不改。','share_pct',[c],p)
        q('去年同期它有几个组合？|上年同季的投资组合数量呢？','portfolio_count',[c],y)
        a,A,b,B,c,C,p,l,y=start('换季和拆分')
        q(f'关心{p} {C}的规模同比增速。|帮算{p} {C}管理规模同比增长率。','yoy_pct',[c],p)
        q('再算一下它的环比增幅。|环比增长率也看一眼。','qoq_pct',[c],p)
        q('环比增量换成金额，按万元。|该季环比增加了多少万元？','delta_wan',[c],p)
        q('同比金额增量又是多少？|重新按同比增量看，还是万元。','yoy_wan',[c],p)
    return cases,qs,nat,scale,perf,names
if __name__=='__main__':
    dest=OUT/sys.argv[1];seed=int(sys.argv[2]);data=independent(seed)
    old={r['question'] for d in ('blind1','blind2') for c in json.loads((OUT/d/'fixed.json').read_text('utf8'))['cases'] for r in c['turns']}
    assert not old.intersection(r['question'] for c in data[0] for r in c['turns'])
    freeze(dest,seed,data);run(dest)
