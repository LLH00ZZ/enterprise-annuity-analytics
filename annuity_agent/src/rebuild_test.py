"""End-to-end archived sources -> deterministic cleaning -> empty SQLite. No production writes."""
import shutil,subprocess,sys,os,tempfile,json
from pathlib import Path
from contextlib import closing
SRC=Path(__file__).resolve().parent
ROOT=SRC.parent;OUT=ROOT/'acceptance'
def main():
    with tempfile.TemporaryDirectory(dir=ROOT,prefix='.isolated-') as temp:
        work=Path(temp).resolve()
        assert work.parent==ROOT
        for name in ('02-原始报告','sources','04-中间数据','06-验收'):
            shutil.copytree(ROOT/name,work/name,ignore=shutil.ignore_patterns('tmp','04-标准化数据'))
        for name in ('cleaning','database','crawler'):
            shutil.copytree(SRC/name,work/'src'/name,ignore=shutil.ignore_patterns('.deps','.tmp','__pycache__'))
        for name in ('run.py','workspace.py'):shutil.copy2(SRC/name,work/'src'/name)
        ports=[str(SRC/name/'.deps') for name in ('cleaning','crawler')]
        env=dict(os.environ,PYTHONPATH=os.pathsep.join(ports),PYTHONUTF8='1',TEMP=temp,TMP=temp)
        p=subprocess.run([sys.executable,'-B','-X','utf8','src/run.py','all','--offline'],cwd=work,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        log=work/'06-验收/2.8-全流程-离线.log'
        (OUT/'pipeline.log').write_bytes(p.stdout+(log.read_bytes() if log.exists() else b''))
        print(p.stdout.decode('utf8','replace')[-750:],flush=True)
        p.check_returncode()
        sys.path.insert(0,str(SRC/'query'))
        import chain
        with closing(chain.ro(work/'storage/annuity.sqlite')) as rebuilt,closing(chain.ro()) as db:
            a,b=chain.snapshot(rebuilt),chain.snapshot(db)
        diff=[x for x in a if a[x]!=b[x]]
        (OUT/'pipeline.json').write_text(json.dumps(dict(equal=not diff,changed=diff,actual=a,reference=b),indent=2),'utf8')
        print(len(a),'objects, changed',diff)
        assert not diff
if __name__=='__main__':main()
