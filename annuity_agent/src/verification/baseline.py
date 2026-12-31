"""Re-score the historical snapshot without writing back into the v213 directory."""
from pathlib import Path
from collections import Counter
from decimal import Decimal
import sqlite3,hashlib,json,sys,runpy,zipfile
ROOT=Path(__file__).resolve().parents[2]
OLD=ROOT/'acceptance/v213/diverse'
OUT=ROOT/'acceptance/v214'
DB=ROOT/'storage/annuity.sqlite'
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):
    p.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf8')
def source():
    src=ROOT/'src'
    return {p.relative_to(src).as_posix():digest(p) for base in ('planning','retrieval','query','analysis','database','charts','metrics','materials','presentation')
            for p in (src/base).rglob('*') if p.is_file() and p.suffix in ('.py','.css','.js','.json','.html') and len(p.relative_to(src).parts)<=3 and not any(x.startswith('.') or x in ('results','knowledge','reports','index') for x in p.relative_to(src).parts)}
def main():
    dest=OUT/'baseline'
    expected={'round1':{'通过':153,'卡住':60,'错答':30},'direct':{'通过':36}}
    manifest={'db':digest(DB),'files':{},'runs':{}}
    for p in ('cases.txt','direct.txt','score.py','replay.py','report.py','测试报告.md'):
        manifest['files'][p]=digest(OLD/p)
    failures=[]
    for run,grades in expected.items():
        for p in (OLD/run).glob('*'):
            if p.is_file():manifest['files'][p.relative_to(OLD).as_posix()]=digest(p)
        argv=sys.argv
        try:
            sys.argv=['score.py',run]
            scorer=runpy.run_path(str(OLD/'score.py'))
            rs=scorer['load']()
            scorer['db'].close()
        finally:sys.argv=argv
        assert Counter(r['grade'] for r in rs)==grades
        tr={r['request']:r['trace'] for r in map(json.loads,(OLD/run/'traces.jsonl').read_text('utf8').splitlines())}
        first={}
        for r in rs:
            if r['grade']=='通过':continue
            t=tr[r['request']]
            key=r['case'],r['rep']
            root=first.setdefault(key,r['id'])
            errs=t.get('validation_errors',[])
            stage=('服务超时' if 'ConnectTimeout' in errs else '提案验证' if errs else '规划前识别' if not t.get('proposal') else '条件与结果' if r['groups'] else '规划与澄清')
            failures.append(dict(id=r['id'],repeat=r['rep'],first=root,after_failure=root!=r['id'],step=stage,errors=errs,status=r['status'],reason=r['reason'],target=r['target'],actual=r['actual'],request=r['request']))
        manifest['runs'][run]=grades
    with sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True) as db:
        sql='''SELECT s.report_q,s.assets_wan,s.portfolio_count,p.return_pct,p.sample_count,p.record_id
              FROM manager_scale s LEFT JOIN performance p ON p.manager_id=s.manager_id AND p.report_q=s.report_q
              AND p.plan_type='SINGLE' AND p.portfolio_type='FI' AND p.return_kind='YTD'
              WHERE s.manager_id='M06' AND s.report_q>='2025Q1' ORDER BY s.report_q'''
        rows=db.execute(sql).fetchall()
        assert len(rows)==7 and Decimal(rows[-1][1])-Decimal(rows[0][1])==Decimal('341525.52')
        assert [r[3] for r in rows]==['0.31','1.15','1.58','1.91','0.65','1.89','1.72']
        manifest.update(quarterly=rows,query=sql)
    if (dest/'manifest.json').exists():
        orig=json.loads((dest/'manifest.json').read_text('utf8'))
        for k,v in manifest.items():assert json.loads(json.dumps(v))==orig[k],k
        print('Reverified v213 immutable inputs and SQL',expected)
        return
    from planning.bench213 import code_id
    assert code_id()==scorer['manifest']['code']
    manifest.update(original=code_id(),sources=source())
    dest.mkdir(exist_ok=False,parents=True)
    save(dest/'manifest.json',manifest)
    save(dest/'failures.json',failures)
    with zipfile.ZipFile(dest/'source.zip','w',zipfile.ZIP_DEFLATED) as z:
        for name in manifest['sources']:z.write(ROOT/'src'/name,name)
    (dest/'README.md').write_text('# 2.14.1 基线\n\n只读复核主测 243 轮，通过 153、卡住 60、错答 30。补全对照 36/36。代码与数据库均匹配原测试版本。\n\n[文件与七季 SQL 样本](manifest.json) · [90 个失败的首个可观测阶段和同会话首次失败](failures.json)。阶段按轨迹初筛，后续失败单独标记，不能据此推断因果。\n\n在 src 运行 python -m verification.baseline 可重新校验原测试输入及库版本。',encoding='utf8')
    print('Frozen',len(failures),'failures',len(manifest['sources']),'files')
if __name__=='__main__':main()
