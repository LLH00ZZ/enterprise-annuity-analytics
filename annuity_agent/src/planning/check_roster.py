"""Verify every published spelling, both period boundaries, pair order and misleading near names."""
from decimal import Decimal
import json,sqlite3
from .roster import prompt,directory
from .coordinator import LOG,ad
from .webapp import application

def main():
    out=LOG.parent
    engine=ad.configured(False)
    app,_=application(engine)
    app.extensions['planning'].inner.capture=True
    api=app.test_client()
    rows=directory()
    conn=sqlite3.connect((out.parent/'storage/annuity.sqlite').as_uri()+'?mode=ro',uri=True)
    names=api.get('/api/managers').get_json()
    data=[]
    def check(q,expected,season):
        reply=api.post('/api/ask',json=dict(session_id='names-'+str(len(data)),question=q)).get_json()
        ids=(reply.get('filters') or {}).get('ids',[])
        got=reply.get('rows') or []
        if expected:
            good=reply['status']=='ok' and ids==expected and len(got)==len(expected)
            expected_assets={k:conn.execute('select assets_wan from manager_scale where manager_id=? and report_q=?',(k,season)).fetchone()[0] for k in expected}
            good=good and {v['manager_id']:Decimal(v['assets_wan']) for v in got}=={k:Decimal(v) for k,v in expected_assets.items()}
        else:
            good=reply['status'] in ('unavailable','need_clarification','unsupported') and not got
        data.append(dict(question=q,main=app.extensions['planning'].audit[reply['request_id']]['main_queries'],expected=expected,returned=ids,answer=reply['answer'],status=reply['status'],passed=good))
    for i,x in enumerate(rows):
        assert x['full'] in json.dumps(names,ensure_ascii=False) and x['full'] in prompt() and x['id'] in prompt()
        for a in x['aliases']:
            assert a['name'] in prompt()
            for q in sorted({max('2021Q4',a['start']),a['end']}):
                check(q+a['name']+'管理规模',[x['id']],q)
        other=rows[(i+11)%len(rows)]
        check(x['full']+'和'+other['name']+'2025Q3管理规模比较',[x['id'],other['id']],'2025Q3')
    rejected=['2024Q4富国基金有限公司管理规模','2025Q3招商银行和华夏基金管理规模','2025Q3华夏银行管理规模','2025Q3平安集团管理规模','2025Q3中金证券管理规模','2025Q3中信银行管理规模','2025Q3招商和中金证券管理规模','2025Q3泰康人寿管理规模','2025Q3华泰证券管理规模','2025Q3国泰君安管理规模','2025Q3平安基金管理规模','2025Q3招商信托管理规模','2025Q3长江证券和易方达基金管理规模']
    for q in rejected:check(q,[],None)
    result=dict(names=len(rows),aliases=sum(len(x['aliases']) for x in rows),rejected=len(rejected),total=len(data),passed=sum(d['passed'] for d in data),rows=data)
    (out/'name-check.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8')
    print(result['passed'],result['total'],[d['question'] for d in data if not d['passed']][:10])
    conn.close()
    app.extensions['planning'].close()
    assert result['passed']==result['total']
if __name__=='__main__':main()
