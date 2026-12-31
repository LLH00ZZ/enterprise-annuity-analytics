"""Live multiround + verified asynchronous insights through both Flask handlers."""
from .baseline import OUT,save
from planning import coordinator,adapter as ad
from planning.memory import key
from planning.webapp import application
from concurrent.futures import ThreadPoolExecutor
import sys,time,json
SHOW=['25Q1以来招商基金的年金业务做得怎么样？','为什么规模涨了，份额反倒掉了？','那单一固收今年以来的收益呢？把这七个季度都画出来，和同业比一下。']
TESTS=[
 SHOW,
 ['最近企业年金市场怎么样？','是因为亏钱才掉份额吗？'],
 ['招商和易方达谁更有优势？','只看这两家2026Q3单一固收当年累计收益率，谁更高？'],
 ['25Q1以来招商基金的规模、组合数和收益率都看看','就单一固收，当年累计'],
 ['分省给我列一下','我想看看哪几家值得关注？'],
 ['先看2025年底的全国情况','那各家投管人分别呢？']]
def run(dest,repeat):
    dest.mkdir()
    coordinator.LOG=dest/'traces.jsonl'
    app,_=application(ad.configured(True),True,planner_strategy='v3')
    core=app.extensions['planning']
    def one(job):
        case,rep=job
        sid=key()
        records=[]
        with app.test_client() as c:
            for i,s in enumerate(TESTS[case]):
                at=time.monotonic()
                res=c.post('/api/ask',json=dict(session_id=sid,question=s,client_request_id=key(),expected_revision=i)).get_json()
                elapsed=round((time.monotonic()-at)*1000)
                result={}
                if res.get('analysis',{}).get('eligible'):
                    result=c.post('/api/insight',json=dict(session_id=sid,request_id=res['request_id'],data_version=res['data_version'],trigger='auto')).get_json()
                row=dict(case=case,rep=rep,turn=i,question=s,status=res['status'],answer=res['answer'],request=res['request_id'],ms=elapsed,
                    groups=[g['filters'] for g in res.get('groups',[])],plan=res.get('planning_summary'),coverage=res.get('coverage'),
                    preview=res.get('preview',{}).get('summary'),facts=res.get('fact_set',{}).get('choices',[]),
                    insight=result.get('analysis_status'),claims=result.get('claims',[]),proof_count=len(result.get('extra_sources',{})))
                for claim in row['claims']:
                    for eid in claim['evidence']:
                        assert any(f['id']==eid and f['text']==claim['text'] for f in row['facts'])
                        assert all(result['extra_sources'][k] for k in result['evidence'][eid]['source_keys'])
                records.append(row)
        return records
    with ThreadPoolExecutor(3) as pool:rows=sum(pool.map(one,[(i,r) for r in range(repeat) for i in range(len(TESTS))]),[])
    core.close()
    save(dest/'results.json',rows)
    for r in rows:print(r['case'],r['turn'],r['status'],r['insight'],[g['metric'] for g in r['groups']],r['answer'][:57])
if __name__=='__main__':run(OUT/sys.argv[1],int(sys.argv[2]))
