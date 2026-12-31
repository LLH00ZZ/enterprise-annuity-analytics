"""Immutable pre-migration inputs and chronological replay. No secrets or live queries."""
import json,zipfile,sys
from . import HERE,adapter as ad
from .contracts import CFG
from .memory import digest
OUT=HERE.parents[1]/'acceptance'/'v213'
C=ad.cat
def save(name,obj):
    with (OUT/name).open('x',encoding='utf8') as fp:json.dump(obj,fp,ensure_ascii=False,indent=2)
def manifest():
    s=ad.configured(False)
    ix=s.settings['ix']
    return dict(version=s.meta['version'],model=CFG['model'],db=C.digest(C.DB),index=[ix['id'],ix['checksum']],
        dictionary={p.name:C.digest(p) for p in C.KNOW.glob('*.json')},src={p.relative_to(HERE).as_posix():C.digest(p) for p in sorted(HERE.rglob('*')) if p.is_file() and p.suffix in ('.js','.css','.html','.py','.json','.md')})
def replay(rows,case,rep):
    out=[]
    for r in rows:
        if r['id'].split('-')[0]!=case or r['rep']!=rep:continue
        t=r['trace']
        out.append(dict(id=r['id'],question=r['question'],proposed=t.get('proposal'),verified=t.get('verified',t.get('tasks')),
            executed=t.get('receipt',r['filters']),committed=t.get('commit','历史未记录'),anchor=t.get('anchor'),errors=r['errors']))
    assert out
    return out
def freeze():
    OUT.mkdir(exist_ok=True)
    d=manifest()
    with zipfile.ZipFile(OUT/'baseline.zip','x',zipfile.ZIP_DEFLATED) as z:
        for name in d['src']:z.write(HERE/name,'planning/'+name)
        z.write(HERE.parent/'retrieval'/'desktop.py','retrieval/desktop.py')
    d['files']={}
    for name in ['intent/questions','generalization/questions','generalization/unseen_questions','generalization/release','generalization/unseen']:
        p=OUT.parent/(name+'.json')
        d['files'][name]=C.digest(p)
        obj=json.loads(p.read_text('utf8'))
        assert obj['db']==d['db']
        if name.endswith('unseen'):
            u=replay(obj['rows'],'U08',1)
            assert u[2]['proposed']['action']=='replace_B' and u[2]['executed'][0]['ids']==['M12','M15']
            save('U08-before.json',u)
    save('baseline.json',d)
    print(d['version'],len(d['src']),len(d['files']))
if __name__=='__main__':
    if len(sys.argv)==1:freeze()
    else:print(json.dumps(replay(json.loads((OUT/sys.argv[1]).read_text('utf8'))['rows'],sys.argv[2],int(sys.argv[3])),ensure_ascii=False))
