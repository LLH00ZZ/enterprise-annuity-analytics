"""catalog"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import workspace
"""合并正式任务与复核表，导出可执行的采集清单，可选三种载体的在线核对。"""
from workspace import LIST,ROOT,QA,writecsv,put,check,digest
import argparse, re, queue
import crawler as c

def generate():
    tasks=c.tasks()
    check(len(tasks)==175,"请先检查季度和清单版本")
    rows=[dict(task=k,quarter=t['q'],publisher=t['full'],format=t['fmt'],
               mode="固定链接" if t['url'] else "公告动态附件",url=t["url"],entry=t["entry"]) for k,t in tasks.items()]
    check(len(set(r["quarter"] for r in rows))==21 and sum(r["task"].startswith("N-") for r in rows)==21,"季度错误")
    writecsv(LIST/"2.5-爬取任务清单.csv",rows)
    print("采集任务",len(rows))
    return tasks

def live(tasks):
    book={r["任务ID"]:r for r in c.read(c.BOOK)}
    report=[]
    for k in ("M01-2025Q1","M06-2025Q1","M17-2025Q1"):
        t=tasks[k]
        result=dict(report=k,format=t["fmt"],url=t["url"],at=c.now())
        try:
            results=queue.Queue()
            c.get_group([t],results)
            task,contents,error,_=results.get_nowait()
            result["transport"]="Edge" if task.get("browser") else "HTTPS"
            if error:raise ValueError(error)
            result.update(validation=c.validate(t,contents),sha256=digest(contents),size=len(contents))
            ref=(ROOT/book[k]["相对路径"]).read_bytes()
            def text(b):return re.sub(r"\s+","",c.text_of(b,t["fmt"]))
            result.update(identical_bytes=ref==contents,identical_text=text(ref)==text(contents))
        except Exception as e:result.update(error=c.error(e))
        report.append(result)
        print(k,result.get('validation',result.get("error")),result.get("identical_text"))
    put(QA/"2.8-联网抽核.json",report)
    check(all(r.get("identical_text") for r in report),"官网抽核存在差异，请检查记录，未更改归档")

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--live",action="store_true")
    args=ap.parse_args()
    tasks=generate()
    if args.live:live(tasks)
