"""Operational defaults for open business questions, never a default performance category."""
from .evidence214 import hit,entities
from .schema213 import NAT,MANAGER_OVERVIEW
from .resolve214 import subject_all
from intent import ask

def classify(s,names,prior,o,tr):
    old=[p['metric'] for p in prior]
    old_ids=prior[0]['ids'] if prior else []
    specific=hit(s,'单一|集合|其他计划|含权|固收|年化|业绩|收益|份额|市场占有|积累基金|资产净值|运作资产|管理规模|组合数量|组合数|排名|资金量|多少|净增|增长率|平均')
    if hit(s,'值得关注|值得留意|哪几家.*突出|谁.*值得') and not specific:
        ask('想按哪个标准筛选值得关注的投管人？',['按最新管理规模看前五家','按最新市场份额提升最多的前五家','比较同类收益率'],{'blocked':['metric']})
    explain=bool(prior and (hit(s,'为什么|怎么回事|原因|解释|怎么理解|是因为|归因|解读|亏钱|净赎回|流失') or o['route']=='explain'))
    if explain and not names and not tr['scope_hints']['日期边界'] and not hit(s,'换成|改成|收益率是多少|比较一下.*收益'):
        if hit(s,'份额|净赎回|流失') and all(p['metric'] in NAT for p in prior):
            ask('上轮只有全国数据。要解释份额变化，请指明投管人和比较区间。',['招商基金','易方达基金'],{'blocked':['actor','period']})
        tr.update(open_analysis='explain',explain_previous=True)
        return old
    broad=bool(hit(s,'表现如何|怎么样|如何|做得|发展|优势|状况|现状|概况|观察|好不好|优劣|谁更强|谁更好|经营|分析一下|业务情况|梳理|势头|竞争力|全貌|概览|整体|情况') or o['route']=='overview')
    if broad and not specific and not hit(s,'相比|和它|与它|跟它|它和|那家|前者|后者|不变|改成|其余'):
        if (names or old_ids) and not hit(s,'全国|整个市场|全行业'):
            if prior and hit(s,'相比|比起来|对比|比较|跟它|和它|与它') and not hit(s,'经营|发展|综合'):return None
            if names and old and old[0] in ('accumulated_yi','operating_assets_yi') and hit(s,'各家|分别|逐家'):return None
            tr.update(open_analysis='business')
            return list(MANAGER_OVERVIEW)
        if subject_all(s):
            if old and old[0] in ('accumulated_yi','operating_assets_yi'):return None
            tr.update(open_analysis='managers')
            return list(MANAGER_OVERVIEW)
        if hit(s,'全国|市场|行业|企业年金|近期|最近|年金概况'):
            tr.update(open_analysis='national')
            return ['overview']
    if hit(s,'规模.*(?:收益|业绩)|(?:收益|业绩).*规模') and hit(s,'关系|相关|是否|一定|是不是|越大'):
        tr['cross_analysis']=True
    if hit(s,'为什么|怎么回事|解释|原因|怎么理解') and ('份额' in s or '规模' in s):
        tr.update(open_analysis='business')
        return ['assets_yi','share_pct']
    return None
