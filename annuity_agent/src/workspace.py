"""本地文件边界、编码、输入指纹。网络只在采集或显式 --llm 时使用。"""
from pathlib import Path
import csv, json, sys, os, hashlib, time
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
MID=ROOT/"04-中间数据"
RAW=ROOT/"02-原始报告"
TMP=MID/"tmp"
GRIDS=MID/"01-原始表格提取"
OCR=MID/"02-OCR识别"
CACHE=MID/"03-LLM缓存"
DATA=MID/"04-标准化数据"
LOG=MID/"05-异常与日志"
QA=ROOT/"06-验收"
DBDIR=ROOT/"storage"
LIST=ROOT/"sources"
for p in [TMP,GRIDS,OCR,CACHE,DATA,LOG,QA,DBDIR]:
    p.mkdir(parents=True,exist_ok=True)
os.environ["TEMP"]=os.environ["TMP"]=str(TMP)
sys.dont_write_bytecode=True
for d in ["crawler","cleaning","database","crawler/.deps","cleaning/.deps"]:
    sys.path.insert(0,str(HERE/d))

def check(ok,why):
    if not ok: raise ValueError(why)

def digest(b):
    return hashlib.sha256(b).hexdigest()

def stable(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":"))

def replace_file(tmp,path):
    """Windows 索引服务可能短暂占用 CSV。保留原件，限时重试原子替换。"""
    for delay in (0.03,0.06,0.12,0.24,0.48,0.96,1.92):
        try:
            return tmp.replace(path)
        except PermissionError as exc:
            if getattr(exc,"winerror",None) not in (5,32,33):
                raise
            time.sleep(delay)
    return tmp.replace(path)

def put(path,obj):
    tmp=path.with_name(path.name+".part")
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    replace_file(tmp,path)

def get(path):
    return json.loads(path.read_text(encoding="utf8"))

def readcsv(path):
    with path.open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))

def writecsv(path,rows,cols=None):
    tmp=path.with_name(path.name+".part")
    with tmp.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=cols or list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    replace_file(tmp,path)

def index():
    book=readcsv(LIST/"2.2-来源登记表.csv")
    inv=readcsv(MID/"2.3/inventory.csv")
    byid={r["任务ID"]:r for r in book}
    check(len(inv)==len(book)==len(byid)==175 and set(byid)=={r["任务ID"] for r in inv},"范围或版本变化，重新审核清单")
    for r in inv:
        k=r["任务ID"]
        meta=byid[k]
        path=(ROOT/meta["相对路径"]).resolve()
        check(path.is_relative_to(RAW.resolve()) and meta['相对路径']==r['路径'] and
              digest(path.read_bytes())==meta["SHA256"]==r["SHA256"],k+" 未核原件")
    return {r["任务ID"]:r for r in inv}
