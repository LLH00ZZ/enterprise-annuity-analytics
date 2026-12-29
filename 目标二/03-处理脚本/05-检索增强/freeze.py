"""Capture once. Subsequent runs only verify."""
from probe210 import HERE,ROOT,OLDER,KNOW,save,load,hashlib,datetime
F=HERE/'frozen'
F.mkdir(exist_ok=True)
DB=ROOT/'05-数据库与查询'/'annuity.sqlite'
def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024**2),b''):h.update(b)
    return h.hexdigest()
def upstream():
    files=[DB,HERE.parent/'workspace.py']
    for d in sorted(HERE.parent.glob('0[1-4]-*')):
        files.extend(p for p in d.rglob('*') if p.is_file())
    return {p.relative_to(ROOT).as_posix():digest(p) for p in files}
def verify():
    file=F/'upstream.json'
    now=upstream()
    if not file.exists():
        for src,name in [('test_cases','90'),('live','live29'),('offline','offline29')]:
            obj=load(OLDER/'reports'/f'{src}.json')
            if name=='90':assert len(obj)==90
            save(F/f'{name}.json',obj)
        save(file,dict(at=datetime.now().astimezone().isoformat(),manifest=load(KNOW/'manifest.json'),files=now))
    old=load(file)['files']
    # Preserve the original evidence. Only the retired launcher and its README
    # have a new expected state after moving the desktop entry up one directory.
    migration=load(F/'launcher-migration.json')
    prefix='03-处理脚本/04-自然语言查询/'
    assert set(migration)=={prefix+'启动问数.cmd',prefix+'README.md'}
    for k,change in migration.items():
        assert old[k]==change['before']
        if change['after'] is None:
            del old[k]
        else:
            old[k]=change['after']
    # Only the browser connector changed for 3.2. Keep the original evidence immutable.
    connector=prefix+'web/app.js'
    ui=load(F/'insight32-migration.json')
    assert set(ui)=={connector} and old[connector]==ui[connector]['before']
    old[connector]=ui[connector]['after']
    assert (HERE.parent/'启动问数.cmd').is_file() and (HERE/'desktop.py').is_file()
    print('launcher migration:',len(migration),'documented changes')
    diff=sorted(k for k in set(old)|set(now) if old.get(k)!=now.get(k))
    print('upstream',len(now),'changed',len(diff),diff[:6])
    assert not diff
if __name__=='__main__':verify()
