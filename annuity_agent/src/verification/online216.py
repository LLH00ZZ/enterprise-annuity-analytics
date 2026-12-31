"""Run real ask and insight requests, verify facts and retain portable answers only."""
import sys
from .panel import application,ad,key
from .baseline import OUT,DB,digest,save
from .replay import code
from .browser216 import QUESTIONS

CASES=[
    list(zip(QUESTIONS,[('20.81','2.46%'),('增加 2 个','2.22%'),('下降 0.087850 个百分点',)])),
    [('招商基金2025Q3的管理规模是多少？',('2.46%','8.16%','20.81','65.40')),
     ('易方达和它比呢？',('易方达基金','招商基金','4.33%','2.46%'))],
    [('2025Q3全国企业年金积累基金有多少亿元？',('2,434.64','6.33%','16.25%')),
     ('环比增长率是多少？',('6.33%','2,434.64'))],
    [('2025Q3全国企业年金积累基金环比增长了多少？',('2,434.64','6.33%'))],
    [('招商基金2025Q1至2025Q3的管理规模是多少亿元？',('36.16','区间增长 4.35%'))],
    [('招商基金2025Q3单一计划固定收益类组合的单季度收益率是多少？能不能用2025Q2和2025Q3当年累计收益率倒推？',())]
]


def run(name):
    dest=OUT.parent/'v216'/name
    dest.mkdir(parents=True,exist_ok=False)
    fingerprint=code()
    db=digest(DB)
    app,_=application(ad.configured(True),True,planner_strategy='v3')
    rows=[]
    try:
        for case,dialogue in enumerate(CASES,1):
            with app.test_client() as c:
                sid=key()
                for n,(q,need) in enumerate(dialogue):
                    r=c.post('/api/ask',json=dict(question=q,session_id=sid,expected_revision=n,client_request_id=key())).get_json()
                    ai={}
                    if r.get('analysis',{}).get('eligible'):
                        ai=c.post('/api/insight',json=dict(session_id=sid,request_id=r['request_id'],
                                data_version=r['data_version'],trigger='auto')).get_json()
                    facts={x['id']:x['text'] for x in r.get('fact_set',{}).get('choices',[])}
                    claims=[]
                    evidence=[]
                    for t in ai.get('claims',[]):
                        claims.append(t['text'])
                        for eid in t['evidence']:
                            assert facts[eid]==t['text']
                            entry=ai['evidence'][eid]
                            refs=[s for k in entry['source_keys'] for s in ai['extra_sources'][k]]
                            assert refs
                            evidence.append(dict(formula=entry['formula'],sources=sorted({x['report_id'] for x in refs}),
                                                 records=len(refs),results=entry.get('results',[])))
                    body=' '.join(claims)
                    if need:
                        ok=r['status']=='ok' and bool(evidence) and all(x in body for x in need)
                        if case==1 and n==0:
                            ok=ok and evidence[0]['sources']==['N-2025Q2','N-2025Q3']
                    else:
                        ok=r['status']=='unsupported' and '单季' in r['answer'] and not claims
                    rows.append(dict(case=case,turn=n+1,question=q,status=r['status'],answer=r['answer'],
                                     claims=claims,evidence=evidence,origin=ai.get('origin'),passed=ok))
                    print(case,n+1,ok,ai.get('origin'),body[:88],flush=True)
    finally:
        app.extensions['planning'].close()
    assert fingerprint==code() and db==digest(DB)
    save(dest/'results.json',rows)
    save(dest/'summary.json',dict(source=fingerprint,db=db,passed=sum(t['passed'] for t in rows),total=len(rows),
         verified=sum(t['origin']=='model_verified' for t in rows),fallback=sum(t['origin']=='local' for t in rows)))
    assert all(t['passed'] for t in rows)


if __name__=='__main__':
    run(sys.argv[1])
