"""生产形态复测，给出由程序复核的证据，要求模型独立解读、引用并指出业务局限。"""
from cases import *
from probe import MODELS,call,now
from concurrent.futures import ThreadPoolExecutor
import argparse,re
from crosscheck import calculate

def confirmed():
    prior=build()
    raw=calculate()
    n=raw['national']
    yearly=n['2025Q3-2026Q3'];quarterly=n['2026Q2-2026Q3'];long=n['2021Q4-2026Q3']
    sc=raw['scale'];p,p2,missing=raw['performance']
    assert prior['B1']['expected'][:3]==[fmt(yearly[x]['growth_pct']) for x in ['enterprise_count','employee_wan','accumulated_yi']]
    assert prior['A']['expected']==[quarterly['accumulated_yi']['delta'],sc['zhaoshang']['delta_wan'],p['difference_pp']]
    assert [r['name'] for r in sc['top3']]+[fmt(sc['cr3_pct']),sc['max_delta']['name'],sc['min_delta']['name'],sc['zhaoshang']['rank'],sc['zhaoshang']['delta_wan']]==prior['B2']['expected']
    assert prior['B3']['expected'][:4]==[r['name'] for r in p2['top3']]+[p2['items'][0]['rank']]
    assert prior['B3']['expected'][5:]==[p2['valid_count'],'是','否',None]
    assert missing['items'][0]['return_pct']=='0.00' and missing['items'][1]['status']=='NO_SAMPLE'
    facts={}
    def add(key,topic,question,data,expected,rubric):
        facts[key]=dict(topic=topic,question=question,data=data,expected=expected,rubric=rubric)
    def pct(r):return {k:fmt(r[x]['growth_pct']) for k,x in zip(['企业数','职工人数','积累基金'],['enterprise_count','employee_wan','accumulated_yi'])}
    add('D1','全国基本情况',
      '领导问“行业覆盖和积累基金是否在本季同步扩张？这能说明投资亏损吗？” values依次填：本季企业数与职工数是否都环比增加（是/否）、积累基金环比方向（升/降）、基金同比方向（升/降）、能否确认投资亏损（能/不能）、直接证明本季环比情况的唯一证据编号。note写给业务读者，说明覆盖与基金的短期分化、同比对照及归因局限。',
      {'甲':{'2021Q4至2026Q3累计变化_%':pct(long)},'乙':{'2026Q3环比变化_%':pct(quarterly)},'丙':{'2026Q3同比变化_%':pct(yearly)}},
      ['是','降','升','不能','乙'],['企业和职工均增','基金环比下降','同比仍增','不能断言投资亏损'])
    z=sc['zhaoshang']
    add('D2','投管人规模',
      '业务同事说“规模最大的那家本季增量也最大，而招商排名没变说明市占率没变。”请复核。values依次填：规模第一的全名、增量第一的全名、招商名次变化（上升/不变/下降）、招商份额变化（升/平/降）、直接判断招商份额变化的唯一证据编号。note点明两家领先机构、招商名次与份额变化，并说明能否断言客户净赎回。',
      {'甲':{'2026Q3招商份额变动_百分点':z['share_change_pp']},'乙':{'2026Q3期末规模前三_万元':[[r['name'],r['assets_wan']] for r in sc['top3']]},
       '丙':{'2026Q3环比规模增量最大_万元':[sc['max_delta']['name'],sc['max_delta']['delta_wan']]},'丁':{'招商基金2026Q2及Q3名次':[z['previous_rank'],z['rank']]}},
      [sc['top3'][0]['name'],sc['max_delta']['name'],'不变' if z['rank']==z['previous_rank'] else '上升' if z['rank']<z['previous_rank'] else '下降','升' if D(z['share_change_pp'])>0 else '降','甲'],
      ['规模领先者','增量领先者','招商份额及名次','不能断言客户流出'])
    def obs(rr):return [[r['name'],r['return_pct'],r['status'],r['rank']] for r in rr]
    add('D3','投管人业绩',
      '只在同季度同口径下判断。values依次填：甲表中收益较高的机构全名、两者相差的正数（百分点）、乙表应参加排名的机构全名、甲丙能否合并排名（能/不能）、能否证明持续择时能力（能/不能）。note交代甲表的比较结果、乙表零收益与无样本的不同处理、跨组限制与择时证据边界。',
      {'列':['机构','当年累计收益率_%','状态','同组名次'],'甲':{'2025Q1单一计划固定收益类':obs(p['items'])},'乙':{'2025Q1集合计划固定收益类':obs(missing['items'])},'丙':{'2026Q3单一计划含权益类':obs(p2['top3'])}},
      [p['items'][0]['name'],p['difference_pp'],missing['items'][0]['name'],'不能','不能'],
      ['华夏高于招商','真实零与无样本','跨期或跨组不可比','不能证明择时能力'])
    return facts
def run(tag,live,workers):
    assert re.fullmatch('[a-zA-Z0-9_-]{1,30}',tag) and 1<=workers<=3
    dest=OUT/tag
    spec=read(dest/'spec.json')
    assert sha(DB.read_bytes())==spec['db']
    tasks=confirmed()
    if (dest/'evidence.json').exists():assert read(dest/'evidence.json')==tasks
    else:dump(dest/'evidence.json',tasks)
    if not live:return
    def test(model):
        folder=dest/model
        records=[read(p) for p in sorted(folder.glob('[ABC]*.json'))]
        if not records or any(x.get('http') in (401,403,404) for x in records):return
        if not any(x.get('http')==200 for x in records):return
        for key,c in tasks.items():
            path=folder/(key+'.json')
            if path.exists():continue
            item=call(model,key,prompt(c))
            dump(path,item)
            print(model,key,item.get('error','JSON'),item['seconds'],flush=True)
            if item.get('http') in (401,403,404):break
    with ThreadPoolExecutor(workers) as pool:list(pool.map(test,MODELS))
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--tag',default='run1');a.add_argument('--live',action='store_true')
    a.add_argument('--workers',type=int,default=2)
    run(**vars(a.parse_args()))
