from .business import *
from .panel import query
from .baseline import save
from materials import snapshot
EX={
'01':['全国2026Q3积累基金有多少？','那各投管人分别呢？','把全国原值按每家投管人精确拆分'],
'02':['招商25Q3份额多少？','易方达和它比呢？','反过来，差几个点？'],
'03':['招商25Q1以来规模、组合数、收益率','就单一固收，当年累计','只留后两张'],
'04':[SHOW[0],SHOW[2],'把这七个收益率乘起来','那近三年累计呢？'],
'05':['2025Q1集合固收当年累计收益率，新华养老与银华基金比较','2025Q4南方基金其他计划固收当年累计收益率呢？'],
'06':['2026Q3规模最大的三家','第二名对比自己的去年同期','第一轮名单不变，回看四季'],
'08':['人保养老25Q1以来管理规模','人保说错了，是国寿','只改成条形图'],
'10':['全国2026Q3积累基金是多少？','分省看呢？','那还是看全国上季度'],
'11':['2026Q2各家投管人规模和组合数有什么关系？选个图来说明','只看易方达和国寿'],
'12':['招商近两年发展得好不好？','它的规模是连续下跌吗？']}
def run(dest,count):
    dest.mkdir()
    coordinator.LOG=dest/'traces.jsonl'
    app,_=application(ad.configured(True),True,planner_strategy='v3')
    core=app.extensions['planning'];core.inner.capture=True
    def one(job):
        name,n=job;rows=[];sid=key()
        with app.test_client() as c:
            for i,s in enumerate(EX[name]):
                r=c.post('/api/ask',json=dict(session_id=sid,question=s,client_request_id=key(),expected_revision=i)).get_json()
                tr=core.audit.get(r['request_id'],{})
                a=None
                if r.get('analysis',{}).get('eligible'):
                    a=c.post('/api/insight',json=dict(session_id=sid,request_id=r['request_id'],data_version=r['data_version'],trigger='auto')).get_json().get('analysis_status')
                rows.append(dict(case=name,rep=n,turn=i,question=s,status=r['status'],answer=r['answer'],insight=a,
                    groups=[dict(plan=g['filters'],delta=g.get('delta'),rows=g['rows'],valid=g['valid']) for g in r.get('groups',[])],
                    chart=[dict(kind=t['kind'],field=t['field'],valid=t['valid']) for t in r.get('charts',[])],commit=r.get('planning_summary'),materials=r.get('materials'),events=tr.get('events'),request=r['request_id']))
        return rows
    with ThreadPoolExecutor(4) as pool:allrows=sum(pool.map(one,[(name,i) for i in range(count) for name in EX]),[])
    save(dest/'results.json',allrows)
    core.close()
    for r in allrows:
        if r['rep']:continue
        print(r['case'],r['turn'],r['status'],r['insight'],','.join(k['field'] for k in r['chart']),r['answer'][:45].replace('\n',' '))
if __name__=='__main__':run(OUT/sys.argv[1],int(sys.argv[2]))
