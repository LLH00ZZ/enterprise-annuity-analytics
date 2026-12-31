"""Demonstration benchmark. Freeze the natural-language turns and their independent
SQLite / Decimal oracle before running a single request against the application."""
from decimal import Decimal as D
from itertools import product
from statistics import median
import hashlib, json, sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'acceptance/v215/benchmark'
DB = ROOT / 'storage/annuity.sqlite'
NATIONAL = ('enterprise_count','employee_wan','accumulated_yi','operating_assets_yi')
PLANS = {'SINGLE':'单一计划','COLLECTIVE':'集合计划','OTHER':'其他计划'}
CATEGORIES = {'FI':'固定收益类','EQ':'含权益类'}
KINDS = {'YTD':'当年累计','ROLL3_CUM':'近三年累计'}
MISSING = {'NO_SAMPLE':'无有效样本','DASH':'原表横线','NOT_DISCLOSED':'未披露'}
FIELDS = {
    'overview':('全国概况',''), 'enterprise_count':('参加企业数','家'),
    'employee_wan':('参加职工人数','万人'),'accumulated_yi':('积累基金','亿元'),
    'operating_assets_yi':('运作资产','亿元'),'assets_yi':('管理规模','亿元'),
    'assets_wan':('管理规模','万元'),'portfolio_count':('全部组合数','个'),
    'share_pct':('市场份额','%'),'mean_wan':('单组合平均规模','万元'),
    'yoy_pct':('规模同比增长率','%'),'qoq_pct':('规模环比增长率','%'),
    'yoy_wan':('规模同比增量','万元'),'delta_wan':('规模环比增量','万元'),
    'return_pct':('收益率','%'),'sample_count':('样本组合数','个'),
    'peer_median_pct':('同业中位数','%'),'vs_median_pp':('相对同业中位数','个百分点')}
def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()
def dump(file,data):
    file.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+'\n','utf8')
def load(file):
    return json.loads(file.read_text('utf8'))
def label(key):
    metric,*dims=key.split('/')
    return ' · '.join([*(d[v] for d,v in zip((PLANS,CATEGORIES,KINDS),dims)),FIELDS[metric][0]])
def group_key(p):
    return '/'.join([p['metric'],*(p[k] for k in ('plan','category','kind') if p.get(k))])
def nstr(x):
    return None if x is None else str(x)

class Ledger:
    """Read published rows, never call the planner, executor, or app-side calculator."""
    def __init__(self):
        db=sqlite3.connect(DB.as_uri()+'?mode=ro&immutable=1',uri=True)
        db.row_factory=sqlite3.Row
        try:
            self.names={r['manager_id']:r['short_name'] for r in db.execute('SELECT * FROM manager ORDER BY manager_id')}
            self.nat={r['report_q']:dict(r) for r in db.execute('SELECT * FROM national_snapshot')}
            self.scale={(r['report_q'],r['manager_id']):dict(r) for r in db.execute('SELECT * FROM manager_scale')}
            self.perf={(r['report_q'],r['manager_id'],r['plan_type'],r['portfolio_type'],r['return_kind']):dict(r)
                       for r in db.execute('SELECT * FROM performance')}
            self.source={(r['batch_id'],r['record_id'],r['field_name']):[r['page'],r['table_no']]
              for r in db.execute('SELECT l.batch_id,l.record_id,l.field_name,e.page,e.table_no FROM evidence_link l JOIN evidence e ON e.evidence_id=l.evidence_id')}
        finally:
            db.close()
        self.qs=sorted(self.nat)
        self.sizes={q:{m:D(self.scale[q,m]['assets_wan']) for m in self.names} for q in self.qs}
    def ranks(self,q):
        return sorted(self.names,key=lambda m:(-self.sizes[q][m],m))
    def expect(self,k,q,m,dim):
        extra={}
        if k=='overview' or k in NATIONAL:
            src=self.nat[q];values={a:src[a] for a in (NATIONAL if k=='overview' else [k])};field=next(iter(values))
        elif dim:
            src=self.perf[(q,m,*dim)];field='return_pct'
            others=[D(v['return_pct']) for x in self.names if x!=m
                    and (v:=self.perf.get((q,x,*dim))) and v['return_pct_status']=='VALID']
            val=src['return_pct'];peer=median(others) if others else None
            extra.update(status=src['return_pct_status'],sample_count=src['sample_count'],
                        start=src['period_start'],end=src['period_end'],valid_count=len(others)+int(val is not None))
            if val is not None:
                extra.update(rank=1+sum(t>D(val) for t in others),peer=nstr(peer))
            vals={'return_pct':val,'sample_count':src['sample_count'],'peer_median_pct':peer,
                  'vs_median_pp':D(val)-peer if val is not None and peer is not None else None}
            values={k:vals[k]}
        else:
            src=self.scale[q,m];field='portfolio_count' if k=='portfolio_count' else 'assets_wan'
            x=self.sizes[q][m];total=sum(self.sizes[q].values())
            extra['rank']=1+sum(v>x for v in self.sizes[q].values())
            if k in ('qoq_pct','delta_wan','yoy_wan','yoy_pct'):
                lag=4 if k.startswith('yoy') else 1
                base=self.sizes[self.qs[self.qs.index(q)-lag]][m]
                value=(x-base)*100/base if k.endswith('_pct') else x-base
            else:
                value={'assets_yi':x/10000,'assets_wan':x,'portfolio_count':src['portfolio_count'],
                       'share_pct':x*100/total,'mean_wan':x/D(src['portfolio_count'])}[k]
            values={k:value}
        loc=self.source.get((src['batch_id'],src['record_id'],field),[None,None])
        return dict(q=q,actor=m,name=self.names.get(m,'全国'),values={a:nstr(v) for a,v in values.items()},
                    record=src['record_id'],report=src['report_id'],field=field,page=loc[0],table=loc[1],**extra)
    def group(self,k,period,ids,scope=''):
        begin,*end=period.split(':')
        periods=self.qs[self.qs.index(begin):self.qs.index(end[-1] if end else begin)+1]
        actors=list(self.names) if ids=='*' else ids.split() if ids else [None]
        if not scope: dims=[()]
        else:
            selectors=scope.split('/')
            assert len(selectors)==3
            dims=[dim for dim in product(PLANS,CATEGORIES,KINDS) if all(a in ('*',b) for a,b in zip(selectors,dim)) and
                 any((q,m,*dim) in self.perf for q in periods for m in actors)]
            assert dims
        return [dict(key='/'.join([k,*dim]),unordered=ids=='*',
                     rows=[self.expect(k,q,m,dim) for q in periods for m in actors]) for dim in dims]

def cases(db):
    out=[]
    def case(name,topic,why):
        out.append(dict(id=f'Q{len(out)+1:02}',title=name,topic=topic,check=why,turns=[]))
    def q(text,fields='',ids='',period='',scope='',**flags):
        groups=[g for k in fields.split() for g in db.group(k,period,ids,scope if k in ('return_pct','sample_count','peer_median_pct','vs_median_pp') else '')]
        assert groups or flags.get('reject')
        assert len(set(g['key'] for g in groups))==len(groups)
        out[-1]['turns'].append(dict(question=text,groups=groups,**flags))
    ANY='*/*/*';SF='SINGLE/FI/YTD';CF='COLLECTIVE/FI/YTD'
    case('招商基金的收益率怎么样？','收益总览','从用户原问开始，先看所有计划，再收窄组合、计划和期间，最后换一家投管人。')
    q('2025Q1，招商基金的收益率怎么样？','return_pct','M06','2025Q1',ANY)
    q('只看固定收益类。','return_pct','M06','2025Q1','*/FI/*')
    q('再只看单一计划，当年累计。','return_pct','M06','2025Q1',SF)
    q('换成易方达呢？','return_pct','M04','2025Q1',SF)
    case('先选计划，再选收益期间','收益总览','先限定集合计划，再缩小到含权益类，并切换累计期间。')
    q('2025Q3，华夏基金集合计划的收益率如何？','return_pct','M02','2025Q3','COLLECTIVE/*/*')
    q('只看含权益类组合。','return_pct','M02','2025Q3','COLLECTIVE/EQ/*')
    q('给我近三年累计收益率。','return_pct','M02','2025Q3','COLLECTIVE/EQ/ROLL3_CUM')
    q('同一季改看当年累计收益率。','return_pct','M02','2025Q3','COLLECTIVE/EQ/YTD')
    case('当年累计跨计划比较','收益总览','保留固定收益类和当年累计，筛选计划后切换季度、核对样本量。')
    q('2026Q3，易方达基金固定收益类组合的当年累计收益率是多少？','return_pct','M04','2026Q3','*/FI/YTD')
    q('单独看单一计划。','return_pct','M04','2026Q3',SF)
    q('同口径，上一季度的收益率呢？','return_pct','M04','2026Q2',SF)
    q('这项业绩有多少个样本组合？','sample_count','M04','2026Q2',SF)
    case('规模、组合数、收益率一起看','收益总览','同时回答多个指标。查看各类业绩时保留同季度的规模和组合数。')
    q('招商基金2025Q1的管理规模、组合数量和收益率都给我看看。','assets_yi portfolio_count return_pct','M06','2025Q1',ANY)
    q('只保留管理规模，按亿元。','assets_yi','M06','2025Q1')
    q('换成万元，和原表核对。','assets_wan','M06','2025Q1')
    q('平均每个组合的规模是多少万元？','mean_wan','M06','2025Q1')
    case('全国概况与地区边界','全国概况','识别公开数据的范围，缺少分省数据时说明限制，并保留上一轮条件。')
    q('2026年第三季度，全国企业年金整体情况如何？','overview','','2026Q3',claim='overview')
    q('其中积累基金有多少亿元？','accumulated_yi','','2026Q3')
    q('分省看一下呢？',reject='省|地区')
    q('那还是看全国上季度的积累基金。','accumulated_yi','','2026Q2')
    case('从全国总量转到投管人','全国概况','全国积累基金与投管人管理规模的统计范围有差异，拒绝强行配平。')
    q('2026年第三季度，全国企业年金积累基金有多少亿元？','accumulated_yi','','2026Q3')
    q('那各投管人分别情况呢？','assets_yi','*','2026Q3',contains='口径')
    q('把全国原值按每家投管人精确拆分。',reject='拆分|未披露|没有')
    q('改查招商基金2026Q3的管理规模，用亿元。','assets_yi','M06','2026Q3')
    case('两家市场份额相差多少？','管理规模','理解“它”，用全市场规模作分母。交换顺序后，份额差的正负号也应切换。')
    q('招商基金2025Q3占全市场份额多少？','share_pct','M06','2025Q3')
    q('易方达和它相比呢？','share_pct','M04 M06','2025Q3',delta=True)
    q('反过来，差几个百分点？','share_pct','M06 M04','2025Q3',delta=True)
    q('只看后者去年同期的市场份额。','share_pct','M04','2024Q3')
    case('榜单上的第二名是谁？','管理规模','先确定前三名，再按原表定位机构。回看时固定名单，各季不重新排名。')
    top=db.ranks('2026Q3')[:3]
    q('2026Q3管理规模最大的三家，按亿元列出。','assets_yi',' '.join(top),'2026Q3')
    q('第二名当时的组合数量有多少个？','portfolio_count',top[1],'2026Q3')
    q('它的市占率呢？','share_pct',top[1],'2026Q3')
    q('第一轮名单不变，回看四季管理规模，按亿元。','assets_yi',' '.join(top),'2025Q4:2026Q3')
    case('增量和增速的区别','管理规模','区分同比和环比，先核对金额，再核对百分比，避免把万元当增速。')
    q('南方基金2025年末管理规模同比增长额是多少万元？','yoy_wan','M03','2025Q4')
    q('改成同比百分比增幅，金额不报了。','yoy_pct','M03','2025Q4')
    q('还是这期，环比增长率呢？','qoq_pct','M03','2025Q4')
    q('只要环比增量，单位万元。','delta_wan','M03','2025Q4')
    case('规模增长为何没带来份额提升？','经营分析','对照机构和市场增速，区分算术解释与客户净赎回等未披露的业务原因。')
    q('25Q1以来招商基金的年金业务做得怎么样？','assets_yi share_pct portfolio_count','M06','2025Q1:2026Q3',claim='market')
    q('为什么规模涨了，份额反倒掉了？能据此判断客户流失吗？','assets_yi share_pct portfolio_count','M06','2025Q1:2026Q3',claim='market',reuse=True)
    q('同一个区间，单独画市场份额的折线图。','share_pct','M06','2025Q1:2026Q3',chart='line')
    q('只看最后一个季度的份额。','share_pct','M06','2026Q3')
    case('七季度收益曲线与同业对标','经营分析','检查跨年断线、同业中位数和收益期间。区间重叠的当年累计收益不能直接连乘。')
    q('从2025Q1到2026Q3，招商基金单一计划固定收益类当年累计收益率，按季度画折线图。','return_pct','M06','2025Q1:2026Q3',SF,chart='line')
    q('把这七个累计收益率连乘起来算总回报，可以吗？',reject='重叠|累计|复合')
    q('那只看2026Q3单一固收当年累计收益率，跟同业比怎么样？','return_pct','M06','2026Q3',SF,peer=True)
    q('同一期同一类，换近三年累计收益率。','return_pct','M06','2026Q3','SINGLE/FI/ROLL3_CUM')
    case('零收益、无样本与未披露','投资业绩','把有效的 0.00% 与没有有效样本、没有披露的情况分开呈现。')
    q('2025Q1集合固收当年累计收益率，新华养老与银华基金比较。','return_pct','M22 M09','2025Q1',CF)
    q('只查银华基金这一项。','return_pct','M09','2025Q1',CF)
    q('2025Q4南方基金其他计划固收当年累计收益率呢？','return_pct','M03','2025Q4','OTHER/FI/YTD')
    q('换个问题，新华养老2025Q1集合固收当年累计收益率是多少？','return_pct','M22','2025Q1',CF)
    case('业绩比较中的机构替换','投资业绩','替换机构后保留比较顺序，再改变组合类别与计划类型。')
    q('对比招商基金和华夏基金2025Q3单一计划固收类当年累计收益率。','return_pct','M06 M02','2025Q3',SF)
    q('第二家换成易方达基金，其他不动。','return_pct','M06 M04','2025Q3',SF)
    q('这两家都留着，只把固定收益类换成含权益类。','return_pct','M06 M04','2025Q3','SINGLE/EQ/YTD')
    q('只看前者，换成集合计划，期间不变。','return_pct','M06','2025Q3','COLLECTIVE/EQ/YTD')
    case('两项指标如何一起画图？','经营分析','按机构对齐资产和组合数，先看全市场，再观察两家机构。')
    q('2026Q2各家投管人规模和组合数有什么关系？选个图来说明。','assets_yi portfolio_count','*','2026Q2',chart='scatter')
    q('只看易方达和国寿。','assets_yi portfolio_count','M04 M19','2026Q2')
    q('只保留这两家的管理规模，单位亿元。','assets_yi','M04 M19','2026Q2')
    q('两家同期的全部组合数量是多少？','portfolio_count','M04 M19','2026Q2')
    assert len(out)==14 and all(len(c['turns'])==4 for c in out)
    return out

def freeze():
    OUT.mkdir(parents=True,exist_ok=True)
    path=OUT/'frozen.json'
    if path.exists():raise FileExistsError('题目与答案已冻结，请保留原件。')
    db=Ledger()
    spec=dict(revision='2.15',db=digest(DB),quarters=db.qs,managers=db.names,cases=cases(db))
    dump(path,spec)
    (OUT/'frozen.sha256').write_text(digest(path)+'\n',encoding='ascii')
    print('frozen',len(spec['cases']),sum(len(c['turns']) for c in spec['cases']),digest(path)[:12])
if __name__=='__main__':freeze()
