"""New staged evaluation with different funds, date pairs and a three-way paraphrase test."""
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
        def start(name):
            p=rng.choice(qs[-6:]);i=qs.index(p)
            pool=[m for m in sorted(names) if all(perf[d,m,t,h,k]['return_pct']!=None for d in (p,qs[i-1]) for t in ('SINGLE','COLLECTIVE') for h in ('FI','EQ') for k in ('YTD','ROLL3_CUM'))]
            a,b,c=rng.sample(pool,3);cases.append(dict(category=name,turns=[]))
            return a,names[a],b,names[b],c,names[c],p,qs[i-1],qs[i-4]
        def q(text,fields='',ids=(),date='',basis='',**extras):
            cases[-1]['turns'].append(dict(question=text.split('|')[v],fields=fields.split(),ids=list(ids),period=date,basis=basis,**extras))
        a,A,b,B,c,C,p,l,y=start('行业经营')
        k=['2024Q2','2025Q3','2025Q4'][v];period=k+':2026Q3'
        q(f'想分析{A}从{k}以来的年金业务，发展得好不好？|帮忙梳理下{A}从{k}以来的经营表现。|年金业务这块，{k}到2026Q3，{A}做得怎么样？','assets_yi share_pct portfolio_count',[a],period,claim='market')
        q('刚才的市场份额为什么有变化？|有证据解释一下份额为什么变了吗？|请解释刚才的市场份额，是否能归因于净赎回？','assets_yi share_pct portfolio_count',[a],period,reuse=True,claim='market')
        q('想要同一区间的组合数量折线图|只画这几季的组合数，折线就好。|接着画全部组合数的折线图，时间不变。','portfolio_count',[a],period,chart='line')
        q('只报末尾那一季的组合数|拿最后那个季度看看组合数量|区间末季的组合数量单列给我。','portfolio_count',[a],'2026Q3',deck=True)
        a,A,b,B,c,C,p,l,y=start('指代与换序')
        q(f'{p}的市场份额我先想了解{A}。|做份额分析，{p}时{A}的市场份额有多少？|麻烦看下{p} {A}的市场占有率。','share_pct',[a],p)
        q(f'换成{B}跟它比市场份额，差几个点？|那{B}与它比较，份额差多少个百分点？|请把{B}和它并排对比，市场份额是多少？','share_pct',[b,a],p)
        q('把两家调个顺序再看差值|反向再比较这两家的市场份额|两机构位置对调，份额差多少？','share_pct',[a,b],p)
        q('仅看前者的组合数|请把第一家的组合数量单独拿出来。|只看第一家有多少个投资组合？','portfolio_count',[a],p)
        a,A,b,B,c,C,p,l,y=start('费率口径与计划'.replace('费率','收益'))
        q(f'帮我调出{p} {B}的单一计划固收当年累计收益率。|核对{B}在{p}单一计划固定收益类年初至今的收益率|{p}这期，{B}单一计划固收组合当年累计收益率有多少？','return_pct',[b],p,'SFY')
        q('在单一计划里，类别换成含权益类。|组合类别改看含权，其他原样。|单一计划保留，只看含权益类的收益率。','return_pct',[b],p,'SEY')
        q('然后只动计划类型，集合计划。|这组数据计划换成集合计划看看。|下一步，帮我改查集合计划，同类。','return_pct',[b],p,'CEY')
        q('回看第一轮的单一固收，改成近三年累计收益率|返回第一轮，给我该期近三年累计收益率。|重新看最初的单一计划固收，收益期间换近三年累计。','return_pct',[b],p,'SFR')
        q('把上面的窗口连乘算收益会怎样？|相邻两期的累计收益率能连乘吗？|帮我把这些累计收益率乘起来。',status='reject')
        a,A,b,B,c,C,p,l,y=start('统计范围转换')
        q(f'全国企业年金行业{p}末整体情况能概括一下吗？|{p}全国企业年金的基本情况怎么样？|我想了解{p}全国年金市场的总体概况。','overview',[],p,claim='overview')
        q('只给我这一期的积累基金。|全国积累基金单拎一项出来。|只想看全国积累基金的具体数字。','accumulated_yi',[],p)
        q('能按省拆一拆吗？|给个分省的明细行不行？|全国的数字里按省份拆开看。',status='reject')
        q('那回到全国，只列上季积累基金|就看全国上一个季度的积累基金好了|全国积累基金，上季度的吧。','accumulated_yi',[],l)
        q('同季各家投管人的管理规模也要，单位亿元。|各投管人分别看看管理规模，以亿元显示。|这个季度逐家列投管人管理规模，我用亿元。','assets_yi','*',l)
        a,A,b,B,c,C,p,l,y=start('榜单复核')
        n=[4,3,5][v];leaders=sorted(names,key=lambda m:-D(scale[p,m]['assets_wan']))[:n]
        q(f'{p}投管人规模前四家是谁，按亿元？|{p}管理规模前三家给我做个表，按亿元算|取{p}管理规模最高的五家，单位亿元。','assets_yi',leaders,p,top=n)
        q('这个榜单排名第二的份额有多少？|刚才表格的第二行，市场份额帮我看一下。|上面那张榜，第二名的市占率给一下。','share_pct',[leaders[1]],p)
        q('拿这家企业年金组合数量来看看。|就它，投资组合数量有多少？|这个投管人全部组合数呢？','portfolio_count',[leaders[1]],p)
        q('回第一轮，第一行的投管人份额是多少？|回到第一轮，排名第一的市场份额给我一下。|第一轮榜单的第一名，当时市场占有率如何？','share_pct',[leaders[0]],p)
        a,A,b,B,c,C,p,l,y=start('名单删减与纠错')
        q(f'{p}看看{C}、{A}、{B}管理规模，按万元。|请按{C}、{A}、{B}的顺序查{p}管理规模，单位万元。|管理规模对比，{p} {C}和{A}和{B}各管多少万元？','assets_wan',[c,a,b],p)
        q('请删掉第一家，剩下的继续比。|去掉第一家，还是查管理规模，万元。|只拿掉第一家，剩下的照旧。','assets_wan',[a,b],p)
        q('两家都留，指标只看组合数量。|保留名单，只要组合个数。|其他指标不用，改成比较两家的组合数。','portfolio_count',[a,b],p)
        q(f'第二家我说错了，改成{C}。|把第二家替换为{C}。|改一下，{B}换成{C}，其余不变。','portfolio_count',[a,c],p)
        a,A,b,B,c,C,p,l,y=start('同业样本和中位数')
        q(f'想看下{C} {p}单一计划固收类当年累计收益率比同业中位数高出几个点？|{p}这期{C}单一计划固定收益类当年累计收益率与同业中位数相差几个点？|请问{C}在{p}单一固收当年累计收益率高出同业中位数多少个百分点？','vs_median_pp',[c],p,'SFY')
        q('只查这类组合的样本组合数。|当时的样本组合数量多少个？|这家样本组合数是多少，单独列。','sample_count',[c],p,'SFY')
        q('再给我这家自身的当年累计收益率。|同样计划类别，收益率本身是多少？|现在只看收益率，还是这期。','return_pct',[c],p,'SFY')
        q('上季末当年累计收益率呢？|同样的问题，换上季末。|取上个季度的收益率，口径不动。','return_pct',[c],l,'SFY')
        a,A,b,B,c,C,p,l,y=start('澄清与冲突')
        q(f'{p} {C}年金投资收益率有多少，给查查。|想问{C}在{p}的收益率。|请查{p}末{C}的企业年金收益率。',status='clarify')
        q('补充一下，单一计划含权组合|是单一计划，含权益类的|限定单一计划的含权益类组合',status='clarify')
        q('累计期间就选当年累计。|选年初至今。|就看今年以来的当年累计值。','return_pct',[c],p,'SEY')
        q('按同样条件换成2029Q4。|2029年第四季度也来一个。|查一下2029年末同样的数据。',status='reject')
        q('回到第三轮，只改为固收。|第三轮单一计划收益率换成固收|返回第三轮，类别改看固定收益类。','return_pct',[c],p,'SFY')
        a,A,b,B,c,C,p,l,y=start('金额与多轮时点')
        q(f'{p} {B}打理的年金金额多少万元？|{B} {p}的在管金额，给我万元数|{p}的{B}管理规模请帮我按万元列一下','assets_wan',[b],p)
        q('我按亿元展示，换成亿元。|还是换个单位，按亿元。|用亿元帮忙折算一下。','assets_yi',[b],p)
        q('查一下去年同季的金额。|去年的同一季度也照这样列。|上一年同期的管理规模，单位不变。','assets_yi',[b],y)
        q('时间不动，改看组合数量。|当时这家的全部组合数也给我。|那一期有多少个组合，帮忙查个数。','portfolio_count',[b],y)
        a,A,b,B,c,C,p,l,y=start('缺口及新话题')
        q('银华基金，2025年一季度末集合计划固收类当年累计收益率，能查到吗？|看2025Q1集合固收当年累计收益率，先给我银华基金的。|帮我找下银华基金2025年第一季度集合计划固定收益类当年累计收益率。','return_pct',['M09'],'2025Q1','CFY',status='missing')
        q(f'另外问个数，{p} {A}市场份额是多少？|重新问，{A}在{p}的市场份额是多少？|换个话题吧，查{p}的{A}市占率。','share_pct',[a],p)
        q(f'补一家，{B}也加入比较。|把{B}也加上，排在后面。|加上{B}一起比市场份额。','share_pct',[a,b],p)
        q('只看后者，补管理规模多少亿元。|只看第二家管理规模，按亿元。|单独问后者的管理规模，单位亿元。','assets_yi',[b],p)
    return cases,qs,nat,scale,perf,names
if __name__=='__main__':
    dest=OUT/sys.argv[1];seed=int(sys.argv[2]);data=make(seed)
    old={r['question'] for d in ('blind1','blind2','blind3') for c in json.loads((OUT/d/'fixed.json').read_text('utf8'))['cases'] for r in c['turns']}
    now=[r['question'] for c in data[0] for r in c['turns']]
    assert not old.intersection(now),old.intersection(now)
    assert len(now)==len(set(now))
    freeze(dest,seed,data);run(dest)
