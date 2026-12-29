"""目标二统一入口。爬取 → 清洗 → 建库 → 验收。仅各模块以子进程隔离运行。"""
from workspace import HERE,ROOT,QA,DATA,DBDIR,check,get,put,digest
import argparse,subprocess,sys,time,os
from datetime import datetime

MODULES={"crawl":"crawler","clean":"cleaning","build":"database"}

def run(mode,offline=False):
    stamp=datetime.now().astimezone().isoformat(timespec="seconds")
    steps=[]
    name={"test":"单模块","all":"全流程","verify":"验收"}.get(mode,mode)
    if offline:name+="-离线"
    prefix=QA/("2.8-"+name)
    log=prefix.with_suffix(".log") if "." not in prefix.name else QA/(prefix.name+".log")
    def execute(module,script,*args):
        path=HERE/MODULES[module]/(script+".py")
        print(f"[{module}] {path.name} {' '.join(args)}",flush=True)
        t=time.monotonic()
        cmd=[sys.executable,"-B","-X","utf8",str(path),*args]
        result=subprocess.run(cmd,cwd=ROOT,env=dict(os.environ,PYTHONUTF8="1"),stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT,encoding="utf8",errors="replace")
        with log.open("a",encoding="utf8") as handle:
            handle.write("\n"+str(path.relative_to(ROOT))+" "+" ".join(args)+"\n"+result.stdout)
        print("\n".join(result.stdout.splitlines()[-(3 if not result.returncode else 12):]),flush=True)
        steps.append(dict(module=module,script=script,args=args,exit=result.returncode,elapsed=round(time.monotonic()-t,2)))
        put(QA/(prefix.name+".json"),dict(start=stamp,steps=steps,complete=False))
        if result.returncode:raise SystemExit(result.returncode)
    log.write_text(stamp+"\n",encoding="utf8")
    if mode in ("all","crawl"):
        execute("crawl","catalog")
        if not offline:execute("crawl","crawler","--all")
        execute("crawl","crawler","--verify")
    if mode in ("all","clean"):
        execute("clean","scope_probe")
        execute("clean","normalize25")
    if mode in ("all","build"):
        execute("build","publish26")
        execute("build","db24","all")
    if mode=="test":
        for module,script in [("crawl","test_crawler"),("clean","test_clean"),("build","test_db24")]:
            execute(module,script)
    if mode in ("verify","all"):
        execute("build","audit28")
    put(QA/(prefix.name+".json"),dict(start=stamp,finish=datetime.now().astimezone().isoformat(timespec="seconds"),
        steps=steps,complete=True,offline=offline,
        cleaned=get(DATA/'manifest.json') if mode in ("all","clean","build") else None,
        database=digest((DBDIR/'annuity.sqlite').read_bytes()) if mode in ("all","build","verify") else None))

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode",nargs="?",default="all",choices=[*MODULES,"all","test","verify"])
    ap.add_argument("--offline",action="store_true",help="只核查归档，不请求网络")
    args=ap.parse_args()
    run(args.mode,args.offline)
