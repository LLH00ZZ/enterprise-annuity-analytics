"""Live, gated chart, slide and planner evaluations. Keep answers outside prompts."""
from .baseline import OUT,DB,digest,save
from planning.role_client import ask
from planning.contracts import pack
from concurrent.futures import ThreadPoolExecutor,as_completed
import ast,json,sqlite3,statistics,random,sys,time,math,re
from pathlib import Path
from collections import Counter

MODELS=ast.literal_eval(next(n.value for n in ast.parse((Path(__file__).parents[1]/'analysis/probe.py').read_text('utf8')).body if isinstance(n,ast.Assign) and n.targets[0].id=='MODELS'))
RULES={
'chart':'''给企业年金结果选图。仅返回JSON {"type":"line","fields":["a"],"breaks":"none"}。type取card单点，line少量系列趋势，bar横向比较，small不同单位分面，heat超过6家多期，scatter相关性，table用户要表。fields只列用户要求的字段ID，按用户顺序，不增添。breaks填year（当年累计跨年）、missing（缺季）、basis（资产口径变更）或none。''',
'deck':'''从已核验材料为企业年金报告排页，按用户目标决定顺序。丢弃失效、失败、重复结论，保留不同主题，更新替代旧结论。仅返回JSON {"pages":[{"id":"a","layout":"trend"}]}。每个有效事实用一次，按用户要求或首次主题顺序。layout取trend趋势、compare横向对比、summary单值、table长表。无可用材料输出空列表。不要封面和来源页，不改数据。''',
'plan':'''解析企业年金提问。仅输出最终条件的JSON {"ids":["M06"],"time":"2025Q3","metrics":["scale"],"route":"query"}。metrics依次取scale规模/share份额/count组合数/ytd单一固收当年累计/equity单一含权当年累计/cr5集中度。route取query查数、clarify需澄清、reject不支持、explain已有事实解读。多家歧义应澄清。clarify或reject时ids、metrics用[]，time为空串。最新2026Q3。招商M06，华夏M02，易方达M04，南方M03，国寿M19，新华M22，人保M21。区间用冒号连接。'''
}
def screen_cases():
    return {
    'chart':[
    ('招商2025Q1到Q3管理规模走势。a=规模（亿）831.15、846.50、867.31，b=组合数85、90、92。',dict(type='line',fields=['a'],breaks='none')),
    ('2026Q3 招商规模多少？a=规模865.30亿元。',dict(type='card',fields=['a'],breaks='none')),
    ('对比2026Q2规模。a=规模（亿元）泰康7661.72、国寿5744.12。',dict(type='bar',fields=['a'],breaks='none')),
    ('招商单一固收2025Q4到2026Q1当年累计收益率走势，a=收益率1.91%、0.65%。',dict(type='line',fields=['a'],breaks='year'))],
    'deck':[
    ('a 招商规模七季趋势831.15亿起，865.30亿止。b 最新组合数88个。',dict(pages=[dict(id='a',layout='trend'),dict(id='b',layout='summary')])),
    ('a 旧规模趋势（失效）。b 两家收益对比1.58%、1.98%。',dict(pages=[dict(id='b',layout='compare')])),
    ('a 未查询成功。',dict(pages=[])),
    ('a 规模22家长表。b 再看一遍a，重复。',dict(pages=[dict(id='a',layout='table')]))],
    'plan':[
    ('招商2025Q3管理规模？',dict(ids=['M06'],time='2025Q3',metrics=['scale'],route='query')),
    ('先问招商2025Q3份额。追问易方达和它呢？',dict(ids=['M04','M06'],time='2025Q3',metrics=['share'],route='query')),
    ('先问华夏和招商2026Q1管理规模。追问它上季度呢？',dict(ids=[],time='',metrics=[],route='clarify')),
    ('先问新华与人保2025Q4组合数。改为国寿替代人保。',dict(ids=['M22','M19'],time='2025Q4',metrics=['count'],route='query'))]}
def invoke(job):
    e=[]
    row={k:v for k,v in job.items() if k not in ('question','prompt','answer')}
    try:
        obj=ask(job['model'],job['prompt'],job.get('timeout',12),e,job['role'])
        if not re.search(r'https?:|bearer|api.?key|@|[a-zA-Z0-9_-]{55}',pack(obj),re.I):
            row['result']=obj
    except Exception as err:row['error']=type(err).__name__
    row.update(e[-1])
    return row
def process(out,jobs,workers=5):
    ids={r['id'] for r in readrows(out)}
    todo=[j for j in jobs if j['id'] not in ids]
    with ThreadPoolExecutor(workers) as pool,out.open('a',encoding='utf8') as f:
        for i,fut in enumerate(as_completed(pool.submit(invoke,j) for j in todo)):
            row=fut.result()
            f.write(pack(row)+'\n');f.flush()
            if (i+1)%15==0:print(i+1,'/',len(todo),flush=True)
    return readrows(out)
def readrows(p):
    return [json.loads(line) for line in p.read_text('utf8').splitlines()] if p.exists() else []
def screen(dest):
    dest.mkdir(exist_ok=True,parents=True)
    cases=screen_cases()
    save(dest/'screen.json',dict(models=MODELS,rules=RULES,cases=cases,db=digest(DB)))
    jobs=[]
    for m in MODELS:
        for role,questions in cases.items():
            jobs.append(dict(model=m,role=role,id=m+'/'+role,timeout=14,prompt=RULES[role]+'\n这里有4个独立样例，按顺序放进一个JSON对象的answers数组，每个元素均为所要求的对象。'+pack([q[0] for q in questions])))
    rows=process(dest/'preflight.jsonl',jobs)
    picks={}
    for role in cases:
        stats=[]
        for r in rows:
            if role!=r['role']:continue
            v=r.get('result',{}).get('answers')
            score=sum(a==b[1] for a,b in zip(v,cases[role])) if type(v)==list and len(v)==4 else 0
            stats.append((score,r['ms'],r['model'],r.get('http','timeout')))
        ranked=sorted(stats,key=lambda t:(-t[0],t[1]))
        print(role,ranked)
        picks[role]=[t[2] for t in ranked if t[0]==4 and t[1]<=12000]
    save(dest/'eligible.json',picks)
if __name__=='__main__':screen(OUT/'probes'/sys.argv[1])
