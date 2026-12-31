from planning.schema213 import MATRIX
from planning import adapter as ad
from planning.contracts import require
from decimal import Decimal as D
from datetime import date,timedelta
from pathlib import Path
import re

EXTRA={
 'group_share_pct':('组内规模占比','%','机构规模 ÷ 本轮指定名单的当季规模合计 × 100%，不代表市场份额','占这组的比例 组内占比 名单内份额'),
 'scale_rank':('规模排名','名','1 + 当期规模严格高于本机构的家数','规模第几 规模位次'),
 'rank_gain':('规模名次提升','名','基期名次 − 本期名次，正值表示上升','排名进步 排名变化 名次变化'),
 'count_delta':('组合净变动','个','全部组合数 − 基期组合数','组合净增 新增组合 组合数量增加'),
 'count_growth_pct':('组合数增速','%','(全部组合数 / 基期组合数 − 1) × 100%，基期须为正','组合增长率 组合增幅'),
 'period_gain_wan':('区间规模增量','万元','本期规模 − 区间首季末规模','区间增量 资产增加'),
 'period_gain_pct':('区间规模增长率','%','(本期规模 / 区间首季末规模 − 1) × 100%','区间增幅 区间增速'),
 'period_share_pp':('区间份额变化','个百分点','100 × (本期小数份额 − 区间首季小数份额)','份额变动 占有率变化'),
 'industry_effect_wan':('行业规模变化影响','万元','行业规模变动 × 基期机构份额','行业效应 行业增长贡献'),
 'share_effect_wan':('市场份额变化影响','万元','本期行业规模 × 机构份额变动（小数）','份额效应 份额变化贡献'),
 'cr3_pct':('行业集中度 CR3','%','规模前三家合计 / 全体投管人管理规模 × 100%','前三家合计 前三家之和'),
 'cr10_pct':('行业集中度 CR10','%','规模前十家合计 / 全体投管人管理规模 × 100%','前十家合计 前十家之和'),
 'hhi':('赫芬达尔指数 HHI','点','10,000 × 当期完整市场各家小数份额平方和','赫芬达尔 赫氏指数'),
 'performance_rank':('同类收益排名','名','1 + 同期同类收益严格高于本机构的有效机构数','业绩排名 收益名次'),
 'leading_pct':('披露期领先占比','%','区间内截至当期超过剔除自身的同业中位数的次数 / 有效可比披露次数 × 100%','跑赢期数 领先占比'),
 'annualized_pct':('推算近三年年化收益率','%','((1 + 三年累计收益率 / 100)^(1/3) − 1) × 100%','几何年化 三年年化')
}
INDUSTRY={'cr3_pct','cr5_pct','cr10_pct','hhi','total_wan'}
PERFORMANCE={'performance_rank','leading_pct','annualized_pct'}
MARKET={'share_pct','share_change_pp','rank_gain','scale_rank','industry_effect_wan','share_effect_wan','period_share_pp'}|INDUSTRY
INTERVAL={'period_gain_wan','period_gain_pct','period_share_pp','leading_pct'}
CHANGE={'rank_gain','count_delta','count_growth_pct','industry_effect_wan','share_effect_wan'}
CATALOG={k:dict(v) for k,v in MATRIX.items()}
for k,(name,unit,formula,aliases) in EXTRA.items():
    perf=k in PERFORMANCE
    CATALOG[k]=dict(label=name,unit=unit,formula=formula,aliases=aliases.split(),grain='national' if k in INDUSTRY else 'manager',
                    topic='performance' if perf else 'scale',basis=perf)
for k,v in CATALOG.items():
    if not v.get('formula'):v['formula']='原表披露'
    if k=='overview':v['label']='全国概况'
    v['version']='218.1'
    from comparison218 import RANKS
    v.update(direction='lower' if k in RANKS else 'higher',raw_precision='decimal',
             comparable=['report_q','plan_type','portfolio_type','return_kind','period_start','period_end'] if v['basis'] else ['report_q'],
             population='有效同类机构，计算同业中位数时剔除自身' if v['basis'] else '当季在册机构' if v['topic']=='scale' else '全国')
    v.setdefault('aliases',[])
    v.update(default_view='line' if k in INTERVAL else 'auto',precision=0 if v['unit'] in ('名','个') else 6 if v['unit'] in ('%','个百分点','亿元') else 2,
             conditions='同季同计划同组合及真实收益期间，有效值参与' if v['basis'] else '当期名册完整' if k in MARKET else '同一口径，保留披露状态',
             source='performance' if v['basis'] else 'national_snapshot' if v['topic']=='overview' else 'manager_scale',
             missing='横线、未披露、无样本、缺基期均不补零')
def label(k):
    return (CATALOG[k]['label'],CATALOG[k]['unit']) if k in CATALOG else ad.srv.label(k)
def wire(p):
    """Map only registered virtual fields to the frozen, read-only physical views."""
    k=p['metric'];require(k in CATALOG,'unknown_metric')
    if k not in EXTRA:return p
    result=dict(p,metric='return_pct' if k in PERFORMANCE else 'assets_wan')
    if p.get('limit'):result.pop('limit',None)
    return result
def semantic(s):
    selected=[]
    for k,definition in CATALOG.items():
        if any(word in s for word in [definition['label'],*definition['aliases']]):selected.append(k)
    return selected

class NotLinkable(ValueError):pass
def compound(parts):
    """Percent input, percent output. A chain requires series ID and method continuity."""
    if not parts:raise NotLinkable('缺少子期间收益')
    end=None;identity=None;factor=D(1)
    for p in parts:
        ident=(p.get('series'),p.get('method'),p.get('currency'))
        if not all(ident) or not p.get('certified') or p.get('kind')!='SUBPERIOD' or p.get('status')!='VALID' or p.get('value') is None:
            raise NotLinkable('缺少可验证的同一连续净值序列')
        start=date.fromisoformat(p['start'])
        if end and (start!=end+timedelta(days=1) or ident!=identity):raise NotLinkable('期间缺失、重叠或计算方法变化')
        end=date.fromisoformat(p['end']);identity=ident
        r=D(str(p['value']))
        if end<start or not r.is_finite() or r < -100:raise NotLinkable('无效子期收益')
        factor*=1+r/100
    return (factor-1)*100
def infer_single(previous,current,*,verified_same_nav=False):
    if not verified_same_nav or previous is None or current is None or D(str(previous))<=-100:raise NotLinkable('无法由加权累计披露还原单季')
    return ((100+D(str(current)))/(100+D(str(previous)))-1)*100
def annualized(row):
    if row.get('return_kind')!='ROLL3_CUM' or row['return_pct_status']!='VALID':return None
    a=date.fromisoformat(row['period_start'])
    b=date.fromisoformat(row['period_end'])+timedelta(days=1)
    if (a.year+3,a.month,a.day)!=(b.year,b.month,b.day):return None
    factor=1+D(row['return_pct'])/100
    return ((factor**(D(1)/3))-1)*100 if factor>=0 else None
