"""Capture once. Subsequent runs only verify."""
from retrieval_probe import HERE,ROOT,OLDER,KNOW,save,load,hashlib,datetime
F=HERE/'frozen'
F.mkdir(exist_ok=True)
DB=ROOT/'storage'/'annuity.sqlite'
def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024**2),b''):h.update(b)
    return h.hexdigest()
def upstream():
    files=[DB,HERE.parent/'workspace.py']
    for d in (HERE.parent/name for name in ('crawler','cleaning','database','query')):
        files.extend(p for p in d.rglob('*') if p.is_file())
    return {p.relative_to(ROOT).as_posix():digest(p) for p in files}
def expected():
    """Replay reviewed migrations over the immutable baseline. Never accept live files as a baseline."""
    snapshot=load(F/'upstream.json')
    old=snapshot['files']
    # Preserve the original evidence. Only the retired launcher and its README
    # have a new expected state after moving the desktop entry up one directory.
    migration=load(F/'launcher-migration.json')
    prefix='src/query/'
    assert set(migration)=={prefix+'start.cmd',prefix+'README.md'}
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
    layout=load(F/'layout-migration.json')
    for path,change in layout['files'].items():
        if old[path]!=change['before']:
            raise ValueError('layout baseline mismatch: '+path)
        old[path]=change['after']
    if snapshot['manifest']['version']!=layout['previous_version']:
        raise ValueError('layout version mismatch')
    snapshot['manifest']['version']=layout['version']
    changes=load(F/'names.json')
    assert snapshot['manifest']['version']==changes['previous']
    for path,c in changes['files'].items():
        assert old.pop(path)==c['before'] and c['path'] not in old
        old[c['path']]=c['after']
    snapshot['manifest']['version']=changes['version']
    return snapshot

def verify():
    old=expected()['files']
    now=upstream()
    assert (HERE.parent/'start.cmd').is_file() and (HERE/'desktop.py').is_file()
    diff=sorted(k for k in set(old)|set(now) if old.get(k)!=now.get(k))
    print('upstream',len(now),'changed',len(diff),diff[:6])
    assert not diff
if __name__=='__main__':verify()
