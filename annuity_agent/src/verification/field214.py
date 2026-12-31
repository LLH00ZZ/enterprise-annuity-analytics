"""Out-of-sample verification: seeded quarter windows, 30 dialogues, no prompt reuse."""
from .holdout import frozen
from .oracle214 import freeze
from .baseline import OUT
from .blind214 import run
from decimal import Decimal as D
import sys,random,json
def make(seed):
    _,qs,nat,scale,perf,names=frozen(seed)
    rng=random.Random(seed);cases=[]
    for v in range(2):
        def start(tag):
            p=rng.choice(qs[-6:]);i=qs.index(p)
            pool=[m for m in sorted(names) if all(perf[d,m,t,h,k]['return_pct']!=None for d in (p,qs[i-1]) for t in ('SINGLE','COLLECTIVE') for h in ('FI','EQ') for k in ('YTD','ROLL3_CUM'))]
            a,b,c=rng.sample(pool,3)
            cases.append(dict(category=tag,turns=[]))
            return a,names[a],b,names[b],c,names[c],p,qs[i-1],qs[i-4]
        def q(text,fields='',ids=(),date='',basis='',**options):
            cases[-1]['turns'].append(dict(question=text.split('|')[v],fields=fields.split(),ids=list(ids),period=date,basis=basis,**options))
        a,A,b,B,c,C,p,l,y=start('展业与经营解读')
        k=['2024Q3','2025Q1'][v];span=k+':2026Q3'
        q(f'帮我看看{k}以来{B}在企业年金业务上表现如何。|从{k}到2026Q3，{B}的年金业务做得好不好？','assets_yi share_pct portfolio_count',[b],span,claim='market')
        q('有证据解释为什么市场份额变动吗？|对这段份额的变化做个解释，能判断客户流失吗？','assets_yi share_pct portfolio_count',[b],span,claim='market',reuse=True)
        q('这段时间只看管理规模这一个指标，亿元。|保留这些季度，管理规模单列，折成亿元。','assets_yi',[b],span)
        q('区间末季是多少亿元，单独报。|最后那个季度的管理规模具体有多少亿元？','assets_yi',[b],'2026Q3',deck=True)
        a,A,b,B,c,C,p,l,y=start('补齐期间')
        q(f'帮我核一下{A}在{p}的收益率数据。|{p}投管人{A}的业绩收益率有多少？',status='clarify')
        q('说的是单一计划，固定收益类组合。|单一计划里固收这块。',status='clarify')
        q('期间我选年初至今。|收益期间补充为当年累计。','return_pct',[a],p,'SFY')
        q('把这个收益率切换成近三年累计，时点照旧。|同季末还是单一固收，算到当时的近三年累计收益率。','return_pct',[a],p,'SFR')
        a,A,b,B,c,C,p,l,y=start('同比与环比')
        q(f'{p} {B}管理规模环比增速是多少？|{B}在{p}管理规模的环比增长率帮我查一下。','qoq_pct',[b],p)
        q('我是问金额，规模环比增量用万元列。|改看实际环比增量，单位万元。','delta_wan',[b],p)
        q('基准换成同比，算增量，万元。|同比增加的金额是多少万元？','yoy_wan',[b],p)
        q('给同比增长率，别给金额了。|还是按同比，算百分比增幅。','yoy_pct',[b],p)
        a,A,b,B,c,C,p,l,y=start('机构顺序')
        q(f'我这边需要{A}在{p}的市场份额。|先查{p}，{A}占全市场多少份额？','share_pct',[a],p)
        q(f'换成{C}与它做个份额对比呢？|让{C}跟它对比一下市场份额。','share_pct',[c,a],p)
        q('能把顺序反过来报一下百分点差吗？|再调换个顺序，比较份额相差几个点。','share_pct',[a,c],p)
        q('单看第二家的管理规模，金额万元。|只查最后一家在管金额，按万元报。','assets_wan',[c],p)
        a,A,b,B,c,C,p,l,y=start('历史排名')
        n=3+v;ids=sorted(names,key=lambda m:-D(scale[p,m]['assets_wan']))[:n]
        q(f'请按{p}管理规模列出前三家，金额单位亿元。|在{p}的年金投管人中，管理规模前四名分别是谁，亿元？','assets_yi',ids,p,top=n)
        q('上面榜单排名第一的那家，市场占有率多少？|第一轮榜单里第一名的市场份额看一下。','share_pct',[ids[0]],p)
        q('这家的组合个数也请列一下。|同一家，全部组合数是多少个？','portfolio_count',[ids[0]],p)
        q('回到第一轮表格第三行，那个投管人市场份额呢？|找第一轮表里第三名，当期它的市场份额是多少？','share_pct',[ids[2]],p)
        a,A,b,B,c,C,p,l,y=start('横向比较转单家')
        q(f'给我{p} {A}、{C}、{B}三家投管人的组合数量。|我想比{p} {A}、{C}和{B}的全部组合数。','portfolio_count',[a,c,b],p)
        q('删掉第二家，其他照旧。|去掉中间那家，剩下的继续比较组合数量。','portfolio_count',[a,b],p)
        q('剩下两家只查管理规模，用亿元列。|两家只看管理规模，金额改用亿元。','assets_yi',[a,b],p)
        q('那前者的市占率呢？|这回单看第一家的市场份额。','share_pct',[a],p)
        a,A,b,B,c,C,p,l,y=start('总量与全国')
        q(f'简单概括一下{p}全国企业年金整体状况。|给一个{p}的全国年金市场概况吧。','overview',[],p,claim='overview')
        q('请只列本期企业数。|单查全国建立企业数。','enterprise_count',[],p)
        q('职工人数也请单独报一下。|同期参加职工人数是多少万人？','employee_wan',[],p)
        q('去年的同一季度，职工数帮我看一眼。|查上年同季职工人数，仍然是全国。','employee_wan',[],y)
        a,A,b,B,c,C,p,l,y=start('经营口语与单位')
        q(f'{C}在{p}打理的年金有多少万元，能帮忙看下吗？|{p}的{C}投管业务，年金管理规模用万元记。','assets_wan',[c],p)
        q('换成亿元，更好读。|管理规模改为亿元显示。','assets_yi',[c],p)
        q('上一季同一指标，保持刚才的单位。|退一个季度，同一单位就行。','assets_yi',[c],l)
        q(f'把投管人改成{A}，其余照旧。|这一次换{A}，仍然按亿元看。','assets_yi',[a],l)
        a,A,b,B,c,C,p,l,y=start('多轮收益纠错')
        q(f'{p}的{B}和{C}单一固收当年累计收益率是多少，分别列。|拉一下{p} {B}与{C}在单一计划固定收益类的当年累计收益率。','return_pct',[b,c],p,'SFY')
        q(f'口误，第二家请换为{A}。|第二家写错了，替换成{A}。','return_pct',[b,a],p,'SFY')
        q('只看前者的含权组合，别的条件不动。|只要第一家，含权益类组合怎么样？','return_pct',[b],p,'SEY')
        q('同一个季度，改成集合计划含权益类的收益率。|切到集合计划，含权和当年累计都保留。','return_pct',[b],p,'CEY')
        a,A,b,B,c,C,p,l,y=start('跨年走势')
        k=['2025Q2','2024Q4'][v];period=k+':2026Q3'
        q(f'{A}从{k}到2026Q3，单一固收当年累计收益率给我按季画折线。|从{k}至今，{A}单一计划固收当年累计收益率做一张折线图吧。','return_pct',[a],period,'SFY',chart='line')
        q('如果拿这些收益率直接连乘，能报总收益吗？|可以拿这条线上的收益率连乘求累计吗？',status='reject')
        q('只查最后一季的当年累计收益率。|保留该区间末季的收益率，其他不动。','return_pct',[a],'2026Q3','SFY')
        q('这个口径里的样本组合数量呢？|这项收益率对应的样本组合数能看到吗？','sample_count',[a],'2026Q3','SFY',deck=True)
        a,A,b,B,c,C,p,l,y=start('同业差异')
        q(f'{p} {B}单一固收当年累计收益率与同业中位数相差多少个百分点？|我想知道{B}在{p}单一计划固定收益类当年累计收益率高出同业中位数几个点。','vs_median_pp',[b],p,'SFY')
        q('把同业中位数这个数值本身列出来。|单独给个同业中位数。','peer_median_pct',[b],p,'SFY')
        q('回第一轮那家，只列它实际收益率。|再给一下这家的当年累计收益率。','return_pct',[b],p,'SFY')
        q('这一项查上季末的值。|前一个季度末的同口径收益率，麻烦也查一下。','return_pct',[b],l,'SFY')
        a,A,b,B,c,C,p,l,y=start('集中度追踪')
        q(f'先看看{p}投管人规模集中度CR3。|做个行业分析，{p}的CR3有多少？','cr3_pct',[],p)
        q('同一个季度换CR10。|那当时的行业CR10有多高？','cr10_pct',[],p)
        q('往前一个季度，改看CR5。|上季度末算一下CR5。','cr5_pct',[],l)
        q('同一季的赫芬达尔指数什么水平？|这个季度用HHI看一下。','hhi',[],l)
        a,A,b,B,c,C,p,l,y=start('图形和时间')
        k=['2025Q1','2025Q2'][v];date=k+':2026Q3'
        q(f'给{C}画个折线图，{k}以来每季度的市场份额。|用季度折线展示{C}从{k}至今的份额。','share_pct',[c],date,chart='line')
        q('刚才那张换成条形图。|请把这个图改画为条形图。','share_pct',[c],date,chart='bar',reuse=True)
        q('只查开头那季的市场份额。|切到区间首季，单独看份额。','share_pct',[c],k)
        q('同期的管理规模换成万元列一下。|按首季那期，管理规模有多少万元？','assets_wan',[c],k)
        a,A,b,B,c,C,p,l,y=start('公开范围边界')
        q(f'{p}末全国企业年金积累基金是多少亿元，给个数。|先看{p}全国积累基金有多少。','accumulated_yi',[],p)
        q('有没有各省的明细可拆？|能做张分省统计表吗？',status='reject')
        q('那回到原问题，按全国上季末积累基金算。|那只问全国的积累基金，上季度末。','accumulated_yi',[],l)
        q('看看那季各家投管人的管理规模，用亿元。|投管人逐家列这一期的管理规模，金额用亿元。','assets_yi','*',l)
        a,A,b,B,c,C,p,l,y=start('无样本转新话题')
        q('银华基金2025Q1集合固收类组合当年累计收益率能拉到吗？|请列2025年1季度银华基金集合计划固定收益类当年累计收益率。','return_pct',['M09'],'2025Q1','CFY',status='missing')
        q(f'改问别的，{p} {A}管理规模多少万元？|重新问一个，{p} {A}的管理规模，按万元报给我。','assets_wan',[a],p)
        q('只查平均每个组合多少钱，按万元。|同一季平均每个组合有多少万元？','mean_wan',[a],p)
        q('改看全部组合数一共有几个。|这家公司投资组合数量是多少个？','portfolio_count',[a],p)
    return cases,qs,nat,scale,perf,names
if __name__=='__main__':
    dest=OUT/sys.argv[1];seed=int(sys.argv[2]);data=make(seed)
    old={r['question'] for d in ('blind1','blind2','blind3','blind4') for c in json.loads((OUT/d/'fixed.json').read_text('utf8'))['cases'] for r in c['turns']}
    now=[r['question'] for c in data[0] for r in c['turns']]
    assert not old.intersection(now),old.intersection(now)
    assert len(now)==len(set(now))
    freeze(dest,seed,data);run(dest)
