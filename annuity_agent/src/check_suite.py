"""Run each isolation suite in its own interpreter, retaining output and exit code."""
from pathlib import Path
import subprocess,sys,time,json,os
src=Path(__file__).resolve().parent
dest=src.parent/'acceptance'
suites=['run.py test','run.py verify','query/test_query.py','retrieval/verify.py','analysis/test_insight.py','analysis/test_regression.py','analysis/test_web.py']
if __name__=='__main__':
 tests=sys.argv[1:] or suites
 results=[]
 for test in tests:
    t=time.monotonic()
    cmd=test.split()
    if test=='query/test_query.py':
        cmd=['-c',"import sys,runpy;sys.path.insert(0,'query');import query_catalog as c;c.OUT=c.ROOT/'acceptance';runpy.run_path('query/test_query.py',run_name='__main__')"]
    p=subprocess.run([sys.executable,'-B','-X','utf8',*cmd],cwd=src,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=dict(os.environ,PYTHONUTF8='1'))
    logfile=dest/(test.replace('/','_').replace(' ','_')+'.log')
    logfile.write_bytes(p.stdout)
    results.append(dict(task=test,code=p.returncode,seconds=round(time.monotonic()-t,2),log=logfile.name))
    print(results[-1],flush=True)
    if p.returncode:print(p.stdout.decode('utf8','replace')[-550:])
 (dest/('suite.json' if not sys.argv[1:] else 'extra.json')).write_text(json.dumps(results,indent=2),'utf8')
 sys.exit(any(r['code'] for r in results))
