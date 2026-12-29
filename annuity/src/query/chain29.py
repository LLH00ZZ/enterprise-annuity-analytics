"""原件哈希 → 清洗包 → 独立内存重建 → 正式库 → 7 视图 → 来源回查。
只复用已有函数。脚本不执行旧模块的命令行入口，不刷新生产目录。
"""
import sys
sys.dont_write_bytecode=True
from catalog29 import *
from build29 import ready
from service29 import Service
from app import create_app
import publish26
from collections import Counter
def upstream():
    p=Path('..')
    files=[f for d in (p/name for name in ('crawler','cleaning','database')) for f in d.rglob('*') if f.is_file() and '.deps' not in f.parts and '__pycache__' not in f.parts]
    files.append(p/'../storage/annuity.sqlite')
    return {str(f):digest(f) for f in files}
def snapshot(db):
    out={}
    for key in ('quarter','manager','manager_alias','roster','report','report_version','expected_slot','basis',
                'national_snapshot','manager_scale','manager_check','performance','national_aux','scale_total',
                'return_total','reconciliation','field_trace','coverage'):
        data=sorted(json.dumps(tuple(x),ensure_ascii=False,separators=(',',':')) for x in db.execute('SELECT * FROM '+key))
        out[key]=[len(data),hashlib.sha256('\n'.join(data).encode()).hexdigest()]
    return out
def run():
    before=upstream()
    baseline=OUT/'upstream-before.json'
    if not baseline.exists():dump(baseline,read(TMP/'before.json') if (TMP/'before.json').exists() else before)
    baseline_ok=read(baseline)==before
    assert baseline_ok,'上游版本变化，需要重新确认基线'
    meta=ready()
    with closing(ro()) as official,closing(q.db24.connect()) as sandbox:
        active=q.select(official,"SELECT v.report_id,v.path,v.sha256,v.format FROM report_version v JOIN batch b USING(version_id) WHERE b.status='ACTIVE'")
        assert len(active)==175
        for item in active:
            path=(ROOT/item['path']).resolve()
            assert path.is_relative_to((ROOT/'02-原始报告').resolve()) and digest(path)==item['sha256']
        pkg=publish26.fetch_package()
        q.db24.build(sandbox)
        imported=publish26.load(sandbox,pkg)
        again=publish26.load(sandbox,pkg)
        left=snapshot(official)
        assert imported['added']==175 and again['skipped']==175 and left==snapshot(sandbox)
        projection,_=collect(sandbox)
    with closing(ro(CACHE)) as query:
        for view,(base,_) in VIEWS.items():
            results=[dict(x) for x in query.execute('SELECT * FROM '+view)]
            cols=set(results[0])
            canonical=lambda row:json.dumps({k:row[k] for k in cols},ensure_ascii=False,sort_keys=True)
            assert sorted(map(canonical,results))==sorted(map(canonical,projection[base])),view
    app=create_app(Service(False))
    with app.test_client() as client:
        x=client.post('/api/ask',json={'question':'2025Q1招商与华夏单一计划固定收益类当年收益率比较'}).json
        assert x['comparisons'][0]['difference_pp']=='-0.25'
        assert [v['rank'] for v in x['rows']]==[18,9]
        t=client.post('/api/ask',json={'session_id':x['session_id'],'question':'来源'}).json
        assert t['sources']==x['sources']
        assert [v['raw_text'] for v in t['sources']]==['0.31','0.56']
        with closing(ro(CACHE)) as db:
            examples=q.select(db,'SELECT report_id,record_id,field_name FROM v_data_source GROUP BY report_id')
        expected={item['report_id']:item['sha256'] for item in active}
        assert len(examples)==len(expected)
        for r in examples:
            with client.get('/api/source/'+str(r['record_id'])+'/'+r['field_name']) as response:
                assert response.status_code==200 and hashlib.sha256(response.data).hexdigest()==expected[r['report_id']]
                if response.mimetype!='application/pdf':assert response.headers.get('Content-Disposition','').startswith('attachment')
    assert before==upstream()
    out=dict(db_sha=digest(DB),version=meta['version'],reports=len(active),formats=dict(Counter(x['format'] for x in active)),
             import_result=imported,repeated=again,logical_hashes=left,views_equal=len(VIEWS),upstream_unchanged=baseline_ok,
             files_compared=len(before),report_routes_verified=len(examples),answer=x['answer'])
    dump(OUT/'chain.json',out)
    print('原件与下载校验',out['reports'],out['formats'],'重建比对',len(left),'个对象，查询视图',out['views_equal'],'上游一致',baseline_ok)
if __name__=='__main__':run()
