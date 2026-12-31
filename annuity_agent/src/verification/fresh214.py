"""Release holdout. Freeze real rows and a unique transcript before any service requests."""
from .holdout import frozen
from .oracle214 import freeze
from .baseline import OUT
from .blind214 import run
from decimal import Decimal as D
import sys,random,json,re

def make(seed):
    _,qs,nat,scale,perf,names=frozen(seed)
    rng=random.Random(seed)
    cases=[]
    for v in range(3):
        def begin(tag):
            p=rng.choice(qs[-6:]);i=qs.index(p)
            pool=[m for m in sorted(names) if all(perf[d,m,t,h,k]['return_pct'] is not None for d in (p,qs[i-1]) for t in ('SINGLE','COLLECTIVE') for h in ('FI','EQ') for k in ('YTD','ROLL3_CUM'))]
            a,b,c=rng.sample(pool,3);cases.append(dict(category=tag,turns=[]))
            return a,names[a],b,names[b],c,names[c],p,qs[i-1],qs[i-4]
        def q(text,fields='',ids=(),date='',basis='',**options):
            cases[-1]['turns'].append(dict(question=text.split('|')[v],fields=fields.split(),ids=list(ids),period=date,basis=basis,**options))

        a,A,b,B,c,C,p,l,y=begin('全国概况与地区限制')
        q(f'我想了解{p}全国年金的概况，能概括一下吗？|我在整理{p}的全国企业年金基本情况，能说说吗？|行业简报要用，{p}全国企业年金整体概况如何？','overview',[],p,claim='overview')
        q('从中单列全国投资资产净值这一项。|挑出全国的运作资产，多少亿？|先只保留运作资产这一行。','operating_assets_yi',[],p)
        q('按各省拆这个运作资产。|其中浙江省的运作资产有多少？|能不能把运作资产分城市展示？',status='reject')
        q('不按地区，给全国上季度的运作资产。|全国口径就够了，退一季看运作资产。|不分省，上一季度全国运作资产是多少亿元？','operating_assets_yi',[],l)
        a,A,b,B,c,C,p,l,y=begin('代词及替换对比')
        q(f'想看看{p}时{C}占全市场的份额。|帮我算{C}在{p}市占率有多大？|企业年金行业，{p}的{C}市场份额高不高？','share_pct',[c],p)
        q(f'{B}跟它比市场占有率能差多少个百分点？|用{B}与它对照，市场份额差几个点？|请把{B}放前面和它比份额。','share_pct',[b,c],p)
        q(f'把{B}替换为{A}，后面那家保留。|第一家更正成{A}，比较对象照旧。|第一家不是{B}，是{A}，后者不动。','share_pct',[a,c],p)
        q('对比顺序反过来，份额差重新算一遍。|份额差值反向再算一次，百分点。|两家位置调换顺序，份额相差几个点？','share_pct',[c,a],p)
        a,A,b,B,c,C,p,l,y=begin('规模和净增幅度')
        q(f'先报{p} {B}的规模同比增量，万元口径。|{B}在{p}管理规模同比增加了多少万？|请核实{B} {p}的管理规模同比增长额，单位万元。','yoy_wan',[b],p)
        q('同比金额不看了，想要同比增长率。|同比增幅用百分数表达，金额先不用。|增长额不用了，就说同比增速吧。','yoy_pct',[b],p)
        q('再查环比增长率这一项。|增速改按环比，增长率多少？|调整一下，环比增幅请用百分比。','qoq_pct',[b],p)
        q('最后还是要环比金额，增速不列了。|环比增量改用万元，增长率不报了。|暂时不要增幅，给我环比增长额，万元。','delta_wan',[b],p)
        a,A,b,B,c,C,p,l,y=begin('开放分析与图表')
        k=['2024Q3','2025Q1','2025Q4'][v];window=k+':2026Q3'
        q(f'从{k}至今，能否分析下{A}年金业务做得怎么样？|麻烦评估{A}自{k}以来的企业年金经营情况。|截至2026Q3，{A}从{k}以来的年金业务表现怎么样？','assets_yi share_pct portfolio_count',[a],window,claim='market')
        q('份额变化该怎么解释？有证据说是客户流失吗？|请帮我分析刚才市场份额变化的原因。|刚才的份额变化能说明净赎回吗？为什么？',claim='market',fields='assets_yi share_pct portfolio_count',ids=[a],date=window,reuse=True)
        q('麻烦单独给份额的折线图，时间还是上述区间。|这个区间我只要市场份额的折线走势图。|份额单独看，把各季度市场占有率画成折线图。','share_pct',[a],window,chart='line')
        q('再单独列最后一季的管理规模，亿元。|最后一个季度管理规模单列出来，按亿元。|换一个数据，期末2026Q3管理规模用亿元列。','assets_yi',[a],'2026Q3',deck=True)
        a,A,b,B,c,C,p,l,y=begin('多机构缩减及报告期回看')
        q(f'查{p}三家管理规模，用亿元列，依次是{A}、{B}、{C}。|按{A}、{B}、{C}的顺序给出{p}管理规模，按亿元。|{p}的管理规模（亿元），想核对{A}、{B}、{C}。','assets_yi',[a,b,c],p)
        q('去掉最后一家，其他顺序别动。|把第三家先删掉，只留前两家。|最后一家不要了，前两家保留。','assets_yi',[a,b],p)
        q('这两家公司各自管理几个投资组合？|保留两家机构，改看各自的全部组合数量。|两家都留，只看投资组合数。','portfolio_count',[a,b],p)
        q('只看前者的去年同期全部组合数。|前一家上年同期组合数量有多少个？|只要第一家，回看上年同期的组合数。','portfolio_count',[a],y)
        a,A,b,B,c,C,p,l,y=begin('排行定位与跨表')
        n=4+v;ids=sorted(names,key=lambda m:-D(scale[p,m]['assets_wan']))[:n]
        q(f'把{p}按管理规模排在前四名的公司列出来，单位亿元。|取{p}规模排名前五家投管人，按亿元写金额。|查{p}年金管理规模前六名分别有多少亿元？','assets_yi',ids,p,top=n)
        q('榜单第三名的全部组合数查出来。|上表第三行对应的机构有几个投资组合？|第三名的组合数量是什么水平？','portfolio_count',[ids[2]],p)
        q('同一机构还有多少市场份额？|这家的市场占有率也查一查。|接着给出它的市占率。','share_pct',[ids[2]],p)
        q('第一轮的榜单里，位列第二名的管理规模是多少亿元？|看第一轮第二行那家公司，规模有多少亿元？|找出第一轮名单上的第二名，列出这家管理规模（亿元）。','assets_yi',[ids[1]],p)
        a,A,b,B,c,C,p,l,y=begin('业绩缺失与指代补齐')
        q('为什么2025Q1银华基金集合固收当年累计收益率没数，能查吗？|做同业对标，能给我银华基金25年一季度集合计划固收类当年累计收益率吗？|帮忙确认银华基金2025年一季度集合固定收益类当年累计收益率是否有样本值。','return_pct',['M09'],'2025Q1','CFY',status='missing')
        q(f'另外，{C}在{p}有多少个投资组合？|换个问题，{p} {C}的全部组合数要查一下。|重新查{p}的{C}投资组合数量。','portfolio_count',[c],p)
        q('它的投资收益率成绩是多少？|这家同季度的投资收益率怎么样？|这家公司同期收益率给一个数？',status='clarify')
        q('我要集合计划的固收类，当年累计。|限定集合计划固定收益类，年初以来。|查集合固收，今年以来收益率即可。','return_pct',[c],p,'CFY')
        a,A,b,B,c,C,p,l,y=begin('收益计划变更与时间偏移')
        q(f'能查{A}在{p}的集合计划含权益类当年累计收益率吗？|查业绩，{p} {A}集合计划含权组合的当年累计收益率。|我看{A}在{p}集合含权益类组合年初以来的收益率。','return_pct',[a],p,'CEY')
        q('计划从集合换到单一，其他条件保持。|这次换单一计划，同样含权。|改为单一计划的含权益类，期间沿用。','return_pct',[a],p,'SEY')
        q('给同类的上一季度末当年累计收益率。|按相同条件往前退一季再看。|同一类上一季披露的当年累计收益率呢？','return_pct',[a],l,'SEY')
        q('改成当时单一含权近三年累计收益率。|同一季同一类，换近三年累计。|就这一期，收益口径改为近三年累计收益率。','return_pct',[a],l,'SER')
        a,A,b,B,c,C,p,l,y=begin('跨年曲线及复合限制')
        k=['2024Q4','2025Q1','2025Q3'][v];window=k+':2026Q3'
        q(f'请按季度画{B}从{k}到2026Q3单一固收当年累计收益率折线图。|想看跨年折线走势，{B}从{k}以来每季单一计划固定收益类当年累计收益率。|取{k}至2026Q3，{B}单一固收年初以来收益率画成季度折线。','return_pct',[b],window,'SFY',chart='line')
        q('把每一季当年累计收益率直接连乘求跨期收益可以吧？|上面的当年累计数据能不能全部连乘一下？|从图里把所有收益率乘起来当成区间回报合适吗？',status='reject')
        q('只报2026Q3这一季的同类当年累计收益率。|去掉前几季，仅查2026Q3该类收益率。|回到最新季2026Q3，单看这项收益率。','return_pct',[b],'2026Q3','SFY')
        q('再把2026Q3这一口径的样本组合数单列。|这项业绩有多少个样本组合数？|同类用于计算的样本组合数量是多少个？','sample_count',[b],'2026Q3','SFY')
        a,A,b,B,c,C,p,l,y=begin('单位切换与均值')
        q(f'帮忙确认{p} {A}管理规模（亿元）。|年金规模给我个数，{p} {A}管了多少亿元？|{A}年金管理规模在{p}是几亿元？','assets_yi',[a],p)
        q('为核对原表，金额请换成万元。|改一下展示单位，用万元列出管理规模。|用万元重新报一遍在管金额。','assets_wan',[a],p)
        q('给我上年同期的管理规模，沿用万元。|那去年的同一季度规模有多少万元？|看去年同期，管理规模还是按万。','assets_wan',[a],y)
        q('该季度单个组合的平均规模（万元）呢？|这个报告期每个组合平均多少万元？|现在想问同一家单组合平均金额，万元。','mean_wan',[a],y)
    return cases,qs,nat,scale,perf,names

if __name__=='__main__':
    dest=OUT/sys.argv[1];seed=int(sys.argv[2]);data=make(seed)
    def norm(t):return re.sub(r'[^\w]','',t)
    old={norm(r['question']) for n in range(1,7) for c in json.loads((OUT/f'blind{n}/fixed.json').read_text('utf8'))['cases'] for r in c['turns']}
    now=[norm(r['question']) for c in data[0] for r in c['turns']]
    assert not old.intersection(now),old.intersection(now)
    assert len(now)==len(set(now))
    freeze(dest,seed,data);run(dest)
