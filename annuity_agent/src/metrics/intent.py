"""Explicit operations on existing measures. No display label can invoke raw SQL."""
import re
from .catalog import CATALOG,EXTRA,INTERVAL,CHANGE,PERFORMANCE,INDUSTRY
from intent import ask,refuse,hit

def advanced(s,proposal,old):
    if hit(s,'样本|纳入业绩|参与计算收益') and not hit(s,'同时|以及|、|和收益|和业绩|与收益|与业绩'):
        if hit(s,'样本规模|样本资产|样本金额'):return ['sample_assets_wan']
        if hit(s,'组合数|数量|多少个|多少只|几个|多少组合'):return ['sample_count']
    if hit(s,'HHI|赫芬达尔|赫氏指数'):return ['hhi']
    if hit(s,r'CR(?:10|3)\b|CR(?:10|3)(?!\d)|前[三十].*(?:合计|加起来|总共|之和|合起来)'):
        return ['cr10_pct'] if hit(s,'CR10|前十') else ['cr3_pct']
    if hit(s,'年化') and hit(s,'三年|3年|近三|近3'):return ['annualized_pct']
    if hit(s,'(?:近|过去|最近)?[三3]年累计') and not hit(s,'年化|样本|排名|同业|中位数|组合数|份额|规模|超额|收益差') and (not old or 'return_pct' in old):
        return ['return_pct']
    if hit(s,'领先占比|跑赢(?:率|期数|中位数的比例)|跑赢.*几(?:期|季)|多少期.*跑赢|多少期.*超过同业|披露期领先'):return ['leading_pct']
    if hit(s,'规模拆解|拆解规模|行业效应.*份额效应|行业.*影响.*份额.*影响|拆解.*(?:规模|增量)|分解.*规模'):return ['industry_effect_wan','share_effect_wan']
    if hit(s,'行业效应|行业增长贡献|行业规模变化影响'):return ['industry_effect_wan']
    if hit(s,'份额效应|份额变化影响|份额变化贡献'):return ['share_effect_wan']
    if hit(s,'(?:名次|排名).*(?:进步|变化|变动|提升|上升|提高|前进|退步|下降)|(?:提升|前进)了几名'):return ['rank_gain']
    if hit(s,'组合(?:数量|个数|数)?.*(?:净增|增加|多了|增长|增幅|增速|增量|变化了多少|多几个|多(?:出|了)多少个)|新增.*组合|组合净变动') and not hit(s,'规模.*组合|投资组合收益'):
        return ['count_growth_pct'] if hit(s,'增长率|增速|增幅|百分') else ['count_delta']
    if hit(s,'区间|以来|这段|首末|起点|这几季|至今|年初|从.+到') and not hit(s,'同比|环比'):
        if hit(s,'份额.*(?:变化|增加|下降|变动|提升|变化了几)') and not hit(s,'为什么|拆解|解释|原因'):return ['period_share_pp']
        if hit(s,'规模.*(?:增量|增长|增幅|增加|涨了多少|增速|多了)') and not hit(s,'为什么|解释|原因|拆解|份额'):
            if hit(s,'增量|增加金额|多了多少|增加多少') and hit(s,'增幅|增长率|增速'):
                keys=['period_gain_wan','period_gain_pct']
                return keys if hit(s,'增量|增加金额|多了多少|增加多少').start()<hit(s,'增幅|增长率|增速').start() else keys[::-1]
            return ['period_gain_pct'] if hit(s,'增幅|增长率|增速|百分') else ['period_gain_wan']
    if hit(s,'只看|单独|只给|单列|仅看|只要|第几名|排名趋势') and hit(s,'排名|名次|第几名'):
        if hit(s,'收益|业绩') or any(k in old for k in ['return_pct','performance_rank']) and not hit(s,'规模'):return ['performance_rank']
        return ['scale_rank']
    if hit(s,'规模排名|规模位次') and not hit(s,'前|倒数|最高|最大|后[一二三四五0-9]|第一|排名第|对比|和|以及|同时|、'):return ['scale_rank']
    if hit(s,'样本(?:组合)?[数个]|样本资产|样本规模|中位数|同业比|超额'):
        metrics=proposal.get('metrics',[])
        if metrics and all(CATALOG[k]['basis'] for k in metrics):return metrics
    if any(k in EXTRA for k in proposal.get('metrics',[])) and not hit(s,'同比|环比|增量|增长率|排名|第一|前几|前[一二三四五六七八九十0-9]|组合数|组合个数|几个.*组合|多少个.*组合|规模|份额|回报|收益|业绩|最后|第一项|只留|只拿'):
        if old and hit(s,'对比|比较|和它|跟它|与它|换成|替换|改为|再加|删除|反过来|顺序|上季|去年|上年') and not hit(s,'名次|位次|排第|第几|变化|环比|同比|均值|每个|增幅|中位|增速|年化|集中|百分点|相对|同业'):
            return None
        return proposal['metrics']

def guard(s):
    if hit(s,r'连乘|链乘|复合(?:回报|收益)|把.*收益.*乘起来|(?:区间|以来).*累计(?:总)?回报|整段.*收益率|累计净值'):
        return '现有投管人报告提供当年累计与近三年累计收益。年内各期覆盖时间重叠，跨期样本和权重也可能变化，无法确认整段复合回报。可查看逐季披露的当年累计，或指定时点的近三年累计。'
    if hit(s,r'(?:第[一二三四1-4]季单季|单季度?|本季|当季)(?:度)?(?:的)?(?:收益率|投资回报)'):
        return '投管人报告未单列可验证的单季收益率。相邻当年累计值来自加权样本，不能直接相除还原。可查询截至该季的当年累计收益率。'
    if hit(s,'年化') and not hit(s,'近三|近3|三年|3年'):
        return '当前只支持由完整三年累计值推算年化，请指定近三年、计划和组合类型。'
    return None
