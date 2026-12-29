"""Public-data model acceptance. Explicit --live only; never save prompts or raw responses."""
import json, sys, time, threading, argparse
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'retrieval'))
import adapter29 as ad
from insight32 import facts,gateway
CFG=json.loads((HERE/'insight32/config.json').read_text(encoding='utf8'))
OUT=HERE/'results'/'accept32'
QUERIES = [q+'全国'+m for q,m in [
    ('2026Q3','基本情况'),('2025Q4','企业数'),('2025Q3','职工人数'),('2024Q4','积累基金'),
    ('2025Q2','投资资产净值'),('2026Q1','基本情况'),('2024Q2','基本情况'),('2026Q2','积累基金')]]+[
    '最近五年全国积累基金走势','最近四季全国职工人数走势',
    '2026Q3招商基金管理规模环比增量','2026Q3规模排名前五','2025Q3招商基金和华夏基金管理规模对比','2025Q4南方基金管理规模同比增量',
    '2025Q2招商基金市场份额','2025Q1易方达管理规模','2024Q4华夏基金规模环比增长率','2026Q2招商基金管理规模','2026Q3行业总规模','2025Q4规模前五',
    '2025Q3招商基金和华夏基金单一固收当年收益率对比','2025Q1华夏基金和招商基金单一固收当年收益率对比',
    '2025Q2南方基金单一固收当年收益率','2025Q4招商基金单一固收当年收益率','2026Q3华夏基金单一计划含权益类当年收益率',
    '2025Q1新华养老集合计划固收当年收益率','2026Q1招商基金单一固收当年收益率','2026Q2华夏基金单一固收当年收益率',
    '2026Q3招商基金单一固收近三年累计收益率','2025Q4华夏基金单一固收当年收益率']

def books():
    service=ad.configured(False)
    for i,t in enumerate(QUERIES):
        r=service.ask(t,'accept'+str(i))
        try:
            assert not facts.eligibility(t,r),r['status']
            b=facts.Book(r).build()
        except Exception:
            print(i,t,r['filters'],r['answer'])
            raise
        yield b

def main():
    a=argparse.ArgumentParser()
    a.add_argument('--live',action='store_true')
    a.add_argument('--count',type=int,default=3)
    args=a.parse_args()
    batch=list(books())
    print('verified',len(batch),flush=True)
    if not args.live:return
    OUT.mkdir(exist_ok=True,parents=True)
    lock=threading.Lock()
    stop=threading.Event()
    dest=OUT/'model.jsonl'
    done={x['number'] for x in map(json.loads,dest.read_text('utf8').splitlines())} if dest.exists() else set()
    def submit(n):
        if n in done or stop.is_set():return
        b=batch[n%30]
        st=dict(number=n,topic=b.p['topic'],model=CFG['model'],schema=gateway.VERSION)
        start=time.perf_counter()
        try:
            obj=gateway.infer(b,CFG,st)
            st['ids']=gateway.validate(b,obj)
            st['ok']=time.perf_counter()-start<CFG['deadline']
        except Exception as e:
            st.update(ok=False,error=type(e).__name__)
            if st.get('http') in (401,403,404,429) or (n<3 and not st.get('http')):stop.set()
        st['seconds']=round(time.perf_counter()-start,3)
        with lock:
            with dest.open('a',encoding='utf8') as f:f.write(json.dumps(st)+'\n')
            print(n,st,flush=True)
    with ThreadPoolExecutor(2) as pool:list(pool.map(submit,range(min(args.count,90))))
if __name__=='__main__':main()
