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

        a,A,b,B,c,C,p,l,y=begin('名单变化后的差值方向')
        q(f'{A}在{p}的企业年金市场份额是多少，想看看精确值？','share_pct',[a],p)
        q(f'我还想让{B}和它比较一下市场份额。','share_pct',[b,a],p)
        q(f'刚才第一家公司应改成{C}，第二家不换，继续比较。','share_pct',[c,a],p)
        q('调换两家顺序后给出市场份额差，单位百分点。|把先后顺序对调一下，差几个点呢？|请反向计算刚才的份额差，保留百分点。','share_pct',[a,c],p)
        a,A,b,B,c,C,p,l,y=begin('多指标经营分析与导出')
        k=['2024Q4','2024Q3','2025Q2'][v];win=k+':2026Q3'
        field=['市场份额','组合数量','管理规模（亿元）'][v];col=['share_pct','portfolio_count','assets_yi'][v]
        q(f'我想了解{A}从{k}以来做企业年金的经营情况，整体表现如何？','assets_yi share_pct portfolio_count',[a],win,claim='market')
        q('这段时间市场份额为什么变了？能证明客户流失吗？|请解释该机构的份额变化，这就代表发生赎回了吗？|市场份额的变化应该怎么理解，能否据此判定客户流失？','assets_yi share_pct portfolio_count',[a],win,claim='market',reuse=True)
        q(f'原区间的{field}我需要单独放一张折线图。',col,[a],win,chart='line')
        q(f'再帮忙取{A}最后一季的全部投资组合数量。','portfolio_count',[a],'2026Q3',deck=True)
        a,A,b,B,c,C,p,l,y=begin('核对金额与穿越年份')
        q(f'帮我确认{B}在{p}末企业年金管理规模多少亿元，年报要用。','assets_yi',[b],p)
        q('要跟原表统一，请改用万元。|保持刚才的报告期，金额换成万元核对。|我想按万元查同一笔管理规模。','assets_wan',[b],p)
        q('查前一季度的规模，万元口径别变。|退一个季度看看，那时规模是多少万元？|上一季的管理规模用万元给我看一下。','assets_wan',[b],l)
        q(f'{B}在该季度平均每个组合对应的管理规模多少万元？','mean_wan',[b],l)
        a,A,b,B,c,C,p,l,y=begin('变更计划和收益期间')
        plan=['单一计划','集合计划','单一计划'][v]
        code= 'C' if v==1 else 'S'
        q(f'我在看{C} {p}的业绩，{plan}固定收益类的当年累计收益率做到了多少？','return_pct',[c],p,code+'FY')
        q('组合换成含权益类，其他请沿用。|同一期换成含权类，计划仍是集合。|只改类别，单一含权益类的年初以来收益率呢？','return_pct',[c],p,code+'EY')
        q(f'{C}该{plan}含权组合前一季度的当年累计收益率能看一下吗？','return_pct',[c],l,code+'EY')
        q('只改期间到近三年累计，季度不动。|改看这项集合含权近三年累计收益率。|同一报告季单一含权近三年累计回报率呢？','return_pct',[c],l,code+'ER')
        a,A,b,B,c,C,p,l,y=begin('全国口径与不可拆分信息')
        metric=['运作资产','积累基金','企业家数'][v];field=['operating_assets_yi','accumulated_yi','enterprise_count'][v]
        q(f'想知道{p}全国企业年金有什么新情况，给一份概况。|{p}全国企业年金发展概况麻烦讲讲。|请帮我概括{p}全国企业年金的基本情况吧。','overview',[],p,claim='overview')
        q(f'全国{metric}单独列一个数字给我就好。',field,[],p)
        q(f'我还要查各省{metric}，能取到不？',status='reject')
        q(f'退回全国口径，不按地区分了。前一季度{metric}呢？',field,[],l)
        a,A,b,B,c,C,p,l,y=begin('行业排名与指定行')
        n=5+v;pos=2+v;ids=sorted(names,key=lambda m:-D(scale[p,m]['assets_wan']))[:n]
        q(f'{p}资产管理规模排前{n}家的是哪些投管人？按亿元列。','assets_yi',ids,p,top=n)
        q(f'榜单上第{pos}名的投资组合数量查一下。','portfolio_count',[ids[pos-1]],p)
        q('这一家在同一季度的市占率多大？|刚才这家占了多少市场份额？|查刚才那个投管人当时的市场占有率。','share_pct',[ids[pos-1]],p)
        q(f'回到第一轮的表格，我想看第{pos+1}行那家投管人的市场占有率。','share_pct',[ids[pos]],p)
        a,A,b,B,c,C,p,l,y=begin('三机构对比后缩小名单')
        keep=[[b,c],[a,b],[b,c]][v]
        q(f'把{A}、{B}、{C}放一张表，比较{p}管理规模，用亿元。','assets_yi',[a,b,c],p)
        q('第一家先拿掉，只看后两家。|前两家保留，第三家先去掉吧。|把第一家删掉，只留后两家。','assets_yi',keep,p)
        q('剩下的两家都查投资组合数。|两家都留着，换一个指标看组合数量。|当前名单不要改，给这两家的全部组合数。','portfolio_count',keep,p)
        q('只取最后一家去年的同一季度的组合数量。|看后者上年同期的全部组合数就好。|只查第二家公司去年同期的投资组合数量。','portfolio_count',keep[1:],y)
        a,A,b,B,c,C,p,l,y=begin('增速和增量对照')
        q(f'{p}的环比增幅想确认一下，{A}的管理规模环比增长率是多少？','qoq_pct',[a],p)
        q('刚才说的是增速，我只要环比增量的万元金额。|环比增长率不要，用万元看环比增量。|再按金额报环比增长额，百分比不看。','delta_wan',[a],p)
        q(f'同一期{A}同比增量是多少万元？','yoy_wan',[a],p)
        q('同比增量先不看，只保留同比增长率。|请改成同比百分比增幅，增长额不列。|金额不需要了，给同比增速。','yoy_pct',[a],p)
        a,A,b,B,c,C,p,l,y=begin('跨年图表与错误算法')
        k=['2025Q1','2025Q3','2024Q4'][v];win=k+':2026Q3'
        q(f'{C}年金产品中单一计划固收类组合从{k}到2026Q3各季当年累计收益率，给折线图。','return_pct',[c],win,'SFY',chart='line')
        q('把刚才各季累计收益率连乘起来可以表示总收益吗？|用上面的当年累计收益率做连乘来算回报，行吗？|我想连乘各季的当年累计收益率，能算吗？',status='reject')
        q(f'只需要{C}在2026Q3的单一固收当年累计收益率数字。','return_pct',[c],'2026Q3','SFY')
        q('补一个同口径的样本组合数量。|我只看这笔对应的样本组合数。|这项的样本组合数请单查出来。','sample_count',[c],'2026Q3','SFY')
        a,A,b,B,c,C,p,l,y=begin('缺样本与条件补齐')
        q('年报数据核实，银华基金2025Q1集合计划固收组合的当年累计收益率是多少？|想找25Q1银华基金集合固定收益类组合当年累计收益率这个值。|请看一下2025年第一季度银华基金集合计划固定收益类的年初以来收益率。','return_pct',['M09'],'2025Q1','CFY',status='missing')
        q(f'先换个机构，帮我查{B}在{p}的全部组合数。','portfolio_count',[b],p)
        q('这家投资收益率是多少呀？|那么这家投管人同期的收益率如何？|换指标看看这家公司同期的投资收益率。',status='clarify')
        q('再补充下，集合计划、固定收益类、当年累计。|用单一计划的含权益类组合，期间看年初以来。|那就按单一计划固定收益类，当年累计。','return_pct',[b],p,['CFY','SEY','SFY'][v])
    return cases,qs,nat,scale,perf,names

if __name__=='__main__':
    dest=OUT/sys.argv[1];seed=int(sys.argv[2]);data=make(seed)
    def norm(t):return re.sub(r'[^\w]','',t)
    old={norm(r['question']) for n in range(1,10) for c in json.loads((OUT/f'blind{n}/fixed.json').read_text('utf8'))['cases'] for r in c['turns']}
    now=[norm(r['question']) for c in data[0] for r in c['turns']]
    assert not old.intersection(now),old.intersection(now)
    assert len(now)==len(set(now))
    freeze(dest,seed,data);run(dest)
