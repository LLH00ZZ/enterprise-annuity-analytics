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
            cases[-1]['turns'].append(dict(question=text.split('|')[v] if '|' in text else text,fields=fields.split(),ids=list(ids),period=date,basis=basis,**options))

        a,A,b,B,c,C,p,l,y=begin('行业概况与范围切换')
        metric=['积累基金','企业家数','运作资产'][v]
        field=['accumulated_yi','enterprise_count','operating_assets_yi'][v]
        q(f'{p}全国企业年金行业整体情况能否概括一下？|月报第一部分想写{p}全国企业年金概况，请帮忙。|请简析{p}的全国年金基本情况。','overview',[],p,claim='overview')
        q(f'单列一下全国{metric}，其他先放下。',field,[],p)
        q(f'把{metric}这一项按地区做个表可以吗？',status='reject')
        q(f'算了，不分地区了，查上年同期的全国{metric}。|先取消按地区的要求，去年同期全国{metric}呢？|还是只看全国的{metric}，回到上年同期。',field,[],y)
        a,A,b,B,c,C,p,l,y=begin('经营分析与资料导出')
        k=['2024Q2','2025Q3','2025Q1'][v];win=k+':2026Q3'
        metric=['组合数量','市场占有率','管理规模（亿元）'][v]
        field=['portfolio_count','share_pct','assets_yi'][v]
        q(f'{k}至2026Q3的年金业务复盘，{B}经营情况怎么样？|从{k}以来，{B}的企业年金业务表现如何，帮我分析一下。|截至2026Q3，能说说{B}从{k}以来的年金业务发展情况吗？','assets_yi share_pct portfolio_count',[b],win,claim='market')
        q('怎么解释市场份额的变化？这些信息能证明客户流失吗？|份额变动和规模增速有关吗？有证据解释一下原因吗？|还能解释一下上面市场份额变化的原因吗，能确定是申赎吗？','assets_yi share_pct portfolio_count',[b],win,claim='market',reuse=True)
        q(f'只取这个区间的{metric}画季度折线图。',field,[b],win,chart='line')
        q(f'{metric}这一项只取2026Q3这一个季度的数值。',field,[b],'2026Q3',deck=True)
        a,A,b,B,c,C,p,l,y=begin('榜单行定位和历史引用')
        n=v+4;idx=v+1;ids=sorted(names,key=lambda m:-D(scale[p,m]['assets_wan']))[:n]
        q(f'请按管理规模从高到低列出{p}前{n}名，资产用亿元表示。','assets_yi',ids,p,top=n)
        q(f'刚才第{idx}名的市场份额单查。','share_pct',[ids[idx-1]],p)
        q('继续给那家查全部组合数。|请帮忙报出它同期的全部投资组合数量。|它的全部组合数是多少，季末的。','portfolio_count',[ids[idx-1]],p)
        q(f'请回到第一轮的表，单列第{idx+1}行那家的市场份额。','share_pct',[ids[idx]],p)
        a,A,b,B,c,C,p,l,y=begin('名单删减和季度移动')
        keep=[[a,b],[b,c],[a,b]][v]
        q(f'{p}按{A}、{B}、{C}顺序给我列出三家全部投资组合数量。','portfolio_count',[a,b,c],p)
        q('刚才的机构只留前两家，最后一家去掉。|名单去掉第一家，保留后两家。|我想把最后一家拿掉，前两家保留。','portfolio_count',keep,p)
        q('两家名单不变，改查市场份额。|这两家的市占率各自是多少？|保留这两家名单，只查各自的市场占有率。','share_pct',keep,p)
        q('只列第一家前一季度的市场份额。|查一下前者上一季度的市占率。|只要第一家公司往前一个季度的份额。','share_pct',keep[:1],l)
        a,A,b,B,c,C,p,l,y=begin('取数单位与平均值')
        q(f'我在核对{p}的{A}，先用万元说一下年金管理规模。','assets_wan',[a],p)
        q('把原表金额换成亿元看一下。|换成亿元来表示这家管理规模吧。|管理规模请从万元改成亿元展示。','assets_yi',[a],p)
        q('前一季末的同一指标也用亿元说。|查前一个季度的管理规模，直接用亿元。|那上个季度的规模相当于多少亿元？','assets_yi',[a],l)
        q('同季度平均每个组合有多少万元资产？|这季的单组合平均规模呢，给万元数。|按这期数据算每个组合平均多少钱，单位万元。','mean_wan',[a],l)
        a,A,b,B,c,C,p,l,y=begin('比较方向与替换')
        q(f'{p}投管人{B}企业年金市场占有率能给个具体数字吗？','share_pct',[b],p)
        q(f'以{A}和它作对比，市场份额差多少个百分点？','share_pct',[a,b],p)
        q(f'我说错了，第一家是{C}，第二家保持。|将{A}换为{C}吧，比较的指标不动。|更正一下，第一家要换成{C}，另一家不变。','share_pct',[c,b],p)
        q('把比较方向反过来再报份额差。|两家顺序对调，差多少个百分点？|调换顺序，重新给出差值，用百分点。','share_pct',[b,c],p)
        a,A,b,B,c,C,p,l,y=begin('多口径业绩')
        q(f'能给出{A}在{p}单一计划含权益类组合年初以来收益率吗？','return_pct',[a],p,'SEY')
        q('本次只把组合改成固定收益类，其他不动。|把含权益换成固收，保留计划和时间。|该公司的单一计划固定收益类，收益期间照旧。','return_pct',[a],p,'SFY')
        q('改查上个季度的单一固收当年累计收益率。|给前一季度的该口径收益率。|同样的收益口径，往前挪一个季度。','return_pct',[a],l,'SFY')
        q('就看当时的同一类近三年累计收益率。|这季单一固收按近三年累计报。|口径换为近三年累计，计划和组合不动。','return_pct',[a],l,'SFR')
        a,A,b,B,c,C,p,l,y=begin('跨年图表与复合约束')
        k=['2024Q4','2025Q1','2025Q2'][v]
        q(f'帮我画一条{k}至2026Q3的季度折线，取{B}单一计划固收类当年累计收益率。','return_pct',[b],k+':2026Q3','SFY',chart='line')
        q('要不要将这几期当年累计收益率连乘计算总收益？|将这些当年累计收益率直接连乘来算区间回报是否合理？|能按季把这些收益率连乘做累计统计吗？',status='reject')
        q('只留最后一个季度的同口径收益率就行。|看末尾那个季度的单一固收当年累计收益率吧。|取区间末季的这一项收益率。','return_pct',[b],'2026Q3','SFY')
        q('现在这项数据是按多少个样本组合数算的？|接下来我想核对这期对应的样本组合数量。|同一季的样本组合数单独列一下。','sample_count',[b],'2026Q3','SFY')
        a,A,b,B,c,C,p,l,y=begin('澄清与无样本')
        q('查一下银华基金2025年一季度集合计划固收组合当年累计收益率。|2025Q1银华基金集合计划固定收益类年初至今收益率公布了吗？|银华基金25Q1集合计划固定收益类组合当年累计收益率是多少来着？','return_pct',['M09'],'2025Q1','CFY',status='missing')
        q(f'换个主题，{p} {C}的年金管理规模有多少亿元？','assets_yi',[c],p)
        q('那它的企业年金投资收益率能查到吗？|接着问它当时披露的投资收益率。|接下来只查这家当时的投资收益率。',status='clarify')
        q('补充，单一计划的固收组合，期间取当年累计。|按单一固收组，年初以来的收益率。|选单一计划、固定收益类、今年以来。','return_pct',[c],p,'SFY')
        a,A,b,B,c,C,p,l,y=begin('增量与增速')
        q(f'{p} {B}管理规模的同比增长率可以给我吗？','yoy_pct',[b],p)
        q('同比金额是多少万元，不要增长率。|同比增速暂时不报，给我同比增长额就好。|再算算规模同比增量，只给万元金额。','yoy_wan',[b],p)
        q('环比的规模增量请按万元算。|基期改上季，给环比增量，万元。|取环比增长额，同样万元口径。','delta_wan',[b],p)
        q('不需要金额了，看环比增速。|金额不列了，只查规模环比增长率。|再给环比增幅，用百分数，不给金额。','qoq_pct',[b],p)
    return cases,qs,nat,scale,perf,names

if __name__=='__main__':
    dest=OUT/sys.argv[1];seed=int(sys.argv[2]);data=make(seed)
    def norm(t):return re.sub(r'[^\w]','',t)
    old={norm(r['question']) for n in range(1,9) for c in json.loads((OUT/f'blind{n}/fixed.json').read_text('utf8'))['cases'] for r in c['turns']}
    now=[norm(r['question']) for c in data[0] for r in c['turns']]
    assert not old.intersection(now),old.intersection(now)
    assert len(now)==len(set(now))
    freeze(dest,seed,data);run(dest)
