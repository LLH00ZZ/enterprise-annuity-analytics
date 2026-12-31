from verification.baseline import OUT,save,DB,digest
from planning import adapter as ad,coordinator
from planning.webapp import application
from planning.memory import key
from metrics.catalog import CATALOG
from metrics.projection import build
from concurrent.futures import ThreadPoolExecutor
import sys,unittest
from decimal import Decimal as D

CASES=[
 ('2025Q1以来，招商基金管理规模增长率和增量？',{'period_gain_pct':'4.109065','period_gain_wan':'341525.52'}),
 ('2026Q2行业集中度CR3是多少',{'cr3_pct':'39.132305'}),
 ('招商自25Q1以来的组合数量净增了多少个',{'count_delta':'3'}),
 ('2026Q3招商单一固收近三年年化收益率',{'annualized_pct':'2.576386'}),
 ('2025Q1以来招商的市场份额变化了几个百分点？',{'period_share_pp':'-0.330759'}),
 ('从2025Q1到2026Q3招商拆解规模增量，想看行业效应和份额效应。',{'industry_effect_wan':'1821674.7893','share_effect_wan':'-1480149.2693'}),
 ('2026Q2全行业HHI',{'hhi':'846.055937'}),
 ('2025Q1以来招商基金单一固收当年累计收益率的披露期领先占比？',{'leading_pct':'14.285714'}),
 ('2026Q2企业年金行业集中度CR10',{'cr10_pct':'79.150836'}),
 ('2025Q1以来招商规模排名提升多少名',{'rank_gain':'-1'}),
 ('2025Q1至2026Q3招商单一固收累计收益率连乘一下',{})]
def run(name):
    dest=OUT/name;dest.mkdir()
    coordinator.LOG=dest/'traces.jsonl'
    app,_=application(ad.configured(True),False,planner_strategy='v3')
    core=app.extensions['planning']
    def one(c):
        s,want=c
        r=core.ask(s,key(),debug=True)
        values={g['filters']['metric']:g['rows'][-1][g['filters']['metric']] for g in r.get('groups',[]) if g['rows']}
        ok=bool(r['status']=='ok' and list(want)==list(values) and all(D(v)==D(values[k]) for k,v in want.items())) if want else r['status']=='unsupported' and not r['trace']['main_queries']
        return dict(question=s,expected=want,status=r['status'],values=values,answer=r['answer'],passed=ok)
    with ThreadPoolExecutor(4) as pool:results=list(pool.map(one,CASES))
    core.close();save(dest/'live.json',results)
    meta=core.meta
    save(dest/'catalog.json',CATALOG)
    with (dest/'unit.log').open('w',encoding='utf8') as stream:
        ok=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromName('verification.test_metrics214.Metrics')).wasSuccessful()
    n=sum(r['passed'] for r in results)
    md=['# 2.14.5 指标验收','',f'真库与模型 {n}/{len(CASES)} 项通过。模块测试{"通过" if ok else "未通过"}。','',
        f"库版本 {digest(DB)[:12]}，独立指标投影 {build(meta['version']).name}，共 {len(CATALOG)} 项。","",
        '[实测问答](live.json) · [字典与计算口径](catalog.json) · [模块测试](unit.log) · [逐条轨迹](traces.jsonl)','',
        '| 指标 | 标识 | 单位 | 计算 |','|---|---|---|---|']
    for k,v in sorted(CATALOG.items()):md.append(f"| {v['label']} | {k} | {v['unit']} | {v['formula']} |")
    (dest/'README.md').write_text('\n'.join(md),'utf8')
    print(md[2])
    for r in results:
        if not r['passed']:print(r['question'],r['values'],r['answer'][:70])
    assert n==len(CASES) and ok
if __name__=='__main__':run(sys.argv[1])
