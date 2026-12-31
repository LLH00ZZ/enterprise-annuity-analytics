"""Offline reproducibility check without overwriting the first acceptance run."""
from evaluate import *
from release import ident
from freeze import verify
import subprocess
if __name__=='__main__':
    verify()
    assert ident()==load(F/'agent-release.json')
    for script in ('test_retrieval.py','benchmark.py'):
        subprocess.run([sys.executable,'-B','-X','utf8',str(HERE/script)],cwd=HERE,check=True)
    for split in ('90','dev','sealed'):
        rows=run(split,'enhanced',False,3,'check-'+split)
        original=load(REPORT/(split+'-enhanced-offline.json'))['rows']
        assert all(not x['errors'] for x in rows)
        assert [(x['id'],x['digest']) for x in rows]==[(x['id'],x['digest']) for x in original]
    verify()
    print('210/210 identical result digests')
