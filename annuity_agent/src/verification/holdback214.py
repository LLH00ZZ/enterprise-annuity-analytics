"""Frozen multi-turn release test. Unique utterances and independent SQL expectations."""
from .fresh214 import frozen, OUT, D, freeze, run, random, json, sys, re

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

        a,A,b,B,c,C,p,l,y=begin('跨年经营复盘与导出')
        k=['2024Q4','2025Q2','2025Q1'][v]
        win=k+':2026Q3'
        q(f'截至2026Q3，从{k}以来{C}企业年金经营得怎么样？|能不能分析一下{C}在{k}到2026Q3的年金业务表现如何？|麻烦梳理一下{k}以来{C}的年金业务，整体发展怎么样？','assets_yi share_pct portfolio_count',[c],win,claim='market')
        q('怎样解释市场份额的变动，能证明流失客户吗？|你说的份额变化，有没有经营原因的证据？能解释一下吗？|刚才份额变化的原因是什么，能推出客户净赎回吗？','assets_yi share_pct portfolio_count',[c],win,claim='market',reuse=True)
        q('用一张季度折线图单独看这段时间的管理规模，单位亿元。|按原来的季度范围，管理规模单独画折线，按亿元。|只看管理规模折线图，沿用这个区间，金额用亿元。','assets_yi',[c],win,chart='line')
        q('最后一季的市场占有率单查一下。|只要末尾那一季的市场份额。|取2026Q3这一期的市占率就行。','share_pct',[c],'2026Q3',deck=True)
        a,A,b,B,c,C,p,l,y=begin('叙述性全国统计')
        q(f'给我的季度简报写个{p}全国企业年金概况。|请帮忙梳理{p}全国企业年金的基本情况。|能否总结{p}全国年金市场的整体情况？','overview',[],p,claim='overview')
        q('有几个企业参加？我只要全国企业数。|请给全国企业数这一列，单位家。|参加年金的企业家数，单独拎出来。','enterprise_count',[],p)
        q('那企业数能按省列个清单吗？|能查到各省的参加企业数量吗？|这一列我还想看省级数据。',status='reject')
        q('不分省了，去年同期全国企业数是多少？|取消按地区查询，给上年同期全国企业家数。|改查全国企业数，退回去年的同一季度。','enterprise_count',[],y)
        a,A,b,B,c,C,p,l,y=begin('三家公司名单修改')
        q(f'要做同行对照，查{p}的{A}、{B}、{C}市场份额。|请按{A}、{B}、{C}的顺序列出{p}市占率。|{p}想看{A}、{B}和{C}三家的市场份额数据。','share_pct',[a,b,c],p)
        keep=[[a,b],[b,c],[a,b]][v]
        q('只留前两家做比较，第三家先不看。|第一家不看了，后两家保留。|把第三家删掉，保留前两家。','share_pct',keep,p)
        q('两家公司都查全部组合数。|保留这两家，改问组合数量。|现在名单不动，各自的全部组合数有多少？','portfolio_count',keep,p)
        q('只保留后者，给上一季的组合数。|只看第二家上一季度的组合数量。|第二家公司往前退一季有几个投资组合？','portfolio_count',keep[1:],l)
        a,A,b,B,c,C,p,l,y=begin('增长基期和金额切换')
        q(f'{p}我关心{C}管理规模环比增量有多少万元。|帮我找一下{p} {C}管理规模环比增量，万元。|查{C}规模在{p}环比增加了多少万元。','delta_wan',[c],p)
        q('我需要的是环比增长率，金额先不看。|改为环比增长率，增量先别报。|给环比百分比增幅即可，金额不要。','qoq_pct',[c],p)
        q('同比口径的增长率给下数。|切换同比增速，同季度。|改问同比增幅，继续用百分比。','yoy_pct',[c],p)
        q('还是按同比，增速不用，只给增长额。|最后给同比金额吧，百分比不报。|我要看同比增量具体多少万元，增长率不要。','yoy_wan',[c],p)
        a,A,b,B,c,C,p,l,y=begin('同类业绩交叉切换')
        q(f'以{p}那期为准，{B}单一计划固定收益类的年初以来收益率是多少？|请核实{p} {B}单一固收年初至今的收益率。|用{B} {p}的数据，单一固收类当年累计收益率有多高？','return_pct',[b],p,'SFY')
        q('计划不变，类别切换成含权益类。|换含权组合，仍看单一计划同一季。|先把固定收益类换成含权益类。','return_pct',[b],p,'SEY')
        q('还是含权，这回要集合计划。|单一换集合计划，含权益类不动。|口径同上，只改计划为集合计划。','return_pct',[b],p,'CEY')
        q('回到第一轮的口径，单一固收的近三年累计收益率如何？|沿用第一轮机构和分类，查近三年累计收益率。|看第一轮单一固收，期间只改为近三年累计。','return_pct',[b],p,'SFR')
        a,A,b,B,c,C,p,l,y=begin('金额展示与原表核对')
        q(f'{A} {p}管理规模帮我折成亿元。|用亿元表示，{A}的{p}在管金额有多少？|看{p}期末年金管理规模，{A}多少亿元？','assets_yi',[a],p)
        q('我要对原表，把金额换成万元。|为核对原表，改用万元显示管理规模。|改用万元列出这笔金额，方便抄表。','assets_wan',[a],p)
        q('再回到上个季度查同样的金额，万元。|同样要万元，查前一季度的管理规模。|再核对上季度期末的管理规模，万元。','assets_wan',[a],l)
        q('现在每个组合平均规模有多少万？|该期平均每个组合对应多少钱，用万元。|当时单组合平均管理规模是多少万元？','mean_wan',[a],l)
        a,A,b,B,c,C,p,l,y=begin('榜单表格引用')
        n=3+v;ids=sorted(names,key=lambda m:-D(scale[p,m]['assets_wan']))[:n]
        q(f'查年金管理规模前3家，时间{p}，金额按亿元。|请做{p}的管理规模前4名榜单（亿元）。|管理规模排在前5位的投管人请列出，{p}，单位亿元。','assets_yi',ids,p,top=n)
        q('刚才榜单第一行，组合数量有多少？|这个榜单上排名第一的机构有多少个投资组合？|先单查第一名投管人的全部组合数。','portfolio_count',[ids[0]],p)
        q('改问这家的市场占有率，当前季度不变。|那同一家的市场份额占比呢？|它占全市场的比重是多少？','share_pct',[ids[0]],p)
        q('回第一轮看第三名的组合数量吧。|第一轮榜单第三行的全部组合数也列一下。|我想查第一轮表格中第三名的投资组合数量。','portfolio_count',[ids[2]],p)
        a,A,b,B,c,C,p,l,y=begin('机构对比和方向')
        q(f'{B} {p}年金市场占有率到底多少？|请取{p}末{B}的市场份额。|给我{B}在{p}的市占率数据。','share_pct',[b],p)
        q(f'{C}和它比，市场份额能差几个百分点呀？|让{C}跟它比，列出市场占有率差几个百分点。|以{C}与它对比，份额差距有几个点？','share_pct',[c,b],p)
        q('对调两家先后，再给市场份额差值。|顺序反过来，差多少个百分点呢？|反向算市场份额差，两家差几个点？','share_pct',[b,c],p)
        q('只看前者去年的同一季度市场份额。|第一家公司上年同期市场占有率呢？|只要第一家去年同期的市占率。','share_pct',[b],y)
        a,A,b,B,c,C,p,l,y=begin('缺样本及澄清后补全')
        q('25年一季度银华基金集合计划固收类的当年累计收益率可以列出来吗？|能告诉我2025Q1银华基金集合计划固收当年累计收益率那项具体是什么吗？|核对银华基金2025Q1集合固收年初以来收益率的数值。','return_pct',['M09'],'2025Q1','CFY',status='missing')
        q(f'先换一个问题，{A} {p}的市场份额是多少呀？|另起一个话题，先取{A}的{p}市场占有率。|重新查一下{p}末{A}市场份额的实际数值。','share_pct',[a],p)
        q('接着看这位投管人的投资收益率。|这家企业年金的收益率我也想看看。|再帮查它同季度的投资收益率。',status='clarify')
        q('我看单一计划、固定收益类，口径年初以来。|条件补全，单一计划固收类组合当年累计。|请用单一固收，给年初至今的收益率。','return_pct',[a],p,'SFY')
        a,A,b,B,c,C,p,l,y=begin('跨年累计与错误前提')
        k=['2024Q3','2025Q2','2025Q4'][v]
        q(f'给我一张折线图，{A} {k}以来各季度单一固定收益类当年累计收益率。|{A}自{k}以来单一计划固收组合年初以来收益率，用折线画出来。|从{k}到2026Q3，{A}单一固收当年累计收益率做成季度折线图。','return_pct',[a],k+':2026Q3','SFY',chart='line')
        q('我打算把这些累计值连乘算区间收益率，这样行不行？|把每季度的累计收益率连乘是不是就对了？|直接连乘上面的收益率可以得到这段时间的回报吗？',status='reject')
        q('先只看末尾那季，也就是2026Q3的同口径收益率。|只留2026Q3这一季的当年累计收益率。|取最后一个季度的收益率，保持单一固收不动。','return_pct',[a],'2026Q3','SFY')
        q('请再报同季度该类的样本组合数。|再看看这条收益所用的样本组合数量。|同类别的样本组合数能单独查出来吗？','sample_count',[a],'2026Q3','SFY')
    return cases,qs,nat,scale,perf,names

if __name__=='__main__':
    dest=OUT/sys.argv[1];seed=int(sys.argv[2]);data=make(seed)
    def norm(t):return re.sub(r'[^\w]','',t)
    old={norm(r['question']) for n in range(1,8) for c in json.loads((OUT/f'blind{n}/fixed.json').read_text('utf8'))['cases'] for r in c['turns']}
    now=[norm(r['question']) for c in data[0] for r in c['turns']]
    assert not old.intersection(now),old.intersection(now)
    assert len(now)==len(set(now))
    freeze(dest,seed,data);run(dest)
