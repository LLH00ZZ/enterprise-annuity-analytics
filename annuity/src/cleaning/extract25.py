"""2.5 原件到原格。按内容、坐标选表，每个特殊处理都要有原件条件。"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import workspace
from workspace import ROOT,GRIDS,CACHE,check,index,put,get
from clean24 import norm
import crawler as c
import scope_probe as probe
from schema24 import PLANS,KINDS,SIX
import re,logging,sys
import pdfplumber

logging.getLogger("pdfminer").setLevel(logging.ERROR)

def pdf_table(page,tab):
    grid=tab.extract()
    boxes=[[list(map(lambda n:round(n,2),b)) if b else None for b in row.cells] for row in tab.rows]
    return grid,boxes

def silver(page):
    # 银华年末版左右外框不完整，表线法漏首尾列。按标题、单位与同一基线上的四项数字恢复。
    lines=page.extract_text().splitlines()
    pos=next(i for i,t in enumerate(lines) if '期末组合数' in t and '本年累计投资收益' in t)
    hdr,units,vals=[t.split() for t in lines[pos:pos+3]]
    check(len(hdr)==len(units)==len(vals)==4,"银华表一列数变化")
    words=page.extract_words()
    centers=next(w['top'] for w in words if w['text']==vals[1])
    row=sorted([w for w in words if abs(w['top']-centers)<3],key=lambda w:w['x0'])
    check([w['text'] for w in row]==vals,'表一定位失败')
    return [[h+u for h,u in zip(hdr,units)],vals],[[None]*4,[[w[z] for z in ('x0','top','x1','bottom')] for w in row]]

def text_doc(k,meta):
    path=ROOT/meta["路径"]
    b=path.read_bytes()
    tables=[]
    notes=""
    if meta["格式"]=="PDF":
        with pdfplumber.open(path) as doc:
            pages=sorted(set(int(n) for field in ['概况','规模','业绩'] for n in meta[field].split('|') if n))
            for n in pages:
                p=doc.pages[n-1]
                s=p.extract_text()
                if k.startswith("N-") and "注：" in s:
                    notes+=f"p{n} "+s[s.rfind("注："):][:630]+"\n"
                for i,tab in enumerate(p.find_tables(),1):
                    grid,boxes=pdf_table(p,tab)
                    if k=="M09-2025Q4" and i==1 and len(grid[0])==2:grid,boxes=silver(p)
                    tables.append(dict(p=n,t=i,rows=grid,boxes=boxes))
    else:
        for i,grid in enumerate(probe.grids(path),1):
            if any("期末组合数" in norm("".join(x or "" for x in r)) or "样本组合数" in norm("".join(x or "" for x in r)) for r in grid[:2]):
                tables.append(dict(p=None,t=i,rows=grid,boxes=[]))
    if k.startswith("M"):
        s=norm(c.text_of(b,meta['格式']))
        notes=s[s.index("样本为"+k[4:8]+"年1月1日以前"):][:280]
        test=notes.replace("规模加2权","规模加权")
        check(all(x in test for x in ("被动投资","规模加权","平均资产规模","单位净值增长率")),k+" 样本规则变化")
    else:
        signal="时间加权" if k[2:]>="2025Q1" else "规模加权"
        check(signal in norm(notes).replace("·",""),k+" 权重脚注需复核")
    result=dict(tables=tables,note=notes)
    if k.startswith('M07-'):result["title_match"]=s.startswith("富国基金管理有限公司企业年金基金投资管理情况")
    return result

def scan_doc(k,meta,archive,managers):
    from scan25 import LAYOUT
    record=archive[k]
    check(meta['SHA256']==record["sha256"],"未复核扫描版")
    cells=record["cells"]
    tables=[]
    used=set()
    def entry(p,t,r,j):
        token=f"{p}/{t}/{r}/{j}"
        used.add(token)
        return cells[token]
    def save(p,t,rows,boxes):
        tables.append(dict(p=p,t=t,rows=rows,boxes=boxes))
    if k.startswith("M"):
        for t in (1,2):
            head=(['期末组合数（个）','期末组合资产净值（万元）','本期投资收益（万元）','本年累计投资收益（万元）'] if t==1
                  else ['机构名称','计划类型','组合类型','样本组合数（个）','样本组合期末资产净值（万元）','本年以来加权平均收益率（%）'])
            rows=[head];boxes=[[None]*len(head)]
            for i in range(1 if t==1 else 6):
                data=[entry(1,t,i+2,col) for col in (range(1,5) if t==1 else range(4,7))]
                labels=[] if t==1 else [managers['M12'],PLANS[SIX[i][0]],KINDS[SIX[i][1]]]
                rows.append(labels+[v["text"] for v in data])
                boxes.append([None]*len(labels)+[v["bbox"] for v in data])
            save(1,t,rows,boxes)
        note=f"p1–2 样本为{k[4:8]}年1月1日以前正式投资运作的组合，包括指定方向被动投资。上年末及本年各季度末平均资产规模加权。"
    else:
        labels=["建立企业（个）","参加职工（万人）","积累基金（亿元）","建立计划数（个）","单一计划",
                "集合计划","其他计划","投资资产净值（亿元）","建立组合数（个）"]
        labels+=["当年投资收益（亿元）","当年加权平均收益率（%）"] if k=="N-2023Q4" else ["近三年累计收益率（%）"]
        rows=[];boxes=[]
        for r,h in enumerate(labels,1):
            v=entry(4,1,r,2)
            rows.append([h,v["text"]]);boxes.append([None,v["bbox"]])
        save(4,1,rows,boxes)
        offset=0
        for p,xs,ys in LAYOUT[k]:
            width=len(xs)-1
            if width==7:offset=0
            scale=['企业年金基金管理机构','组合数（个）','组合资产金额（万元）']
            if width==3:rows=[scale]
            else:
                first=scale if width==9 else scale[:1]
                rows=[first+["近三年累计收益率（%）" if width==9 else "当年加权平均收益率（%）"]+[None]*5,
                      [None]*len(first)+[x for v in PLANS.values() for x in [v,None]],
                      [None]*len(first)+[KINDS[b]+"组合" for a,b in SIX]]
            boxes=[[None]*width for r in rows]
            for i in range(1,len(ys)):
                offset+=1
                label=managers[f"M{offset:02}"] if offset<=22 else '合计'
                values=[entry(p,1,i,j) for j in range(2,width+1)]
                rows.append([label]+[v['text'] for v in values]);boxes.append([None]+[v['bbox'] for v in values])
            save(p,1,rows,boxes)
        note=("p4 运作满当年组合，以上年末和当年4个季度末平均资产规模加权。" if k=="N-2023Q4"
              else f"p{LAYOUT[k][-1][0]} 表4近三年累计采用时间加权法，横线包括运作未满三年或无该类组合。")
    check(used==set(cells),"OCR 位置与网格不符")
    return dict(tables=tables,note=note)

def extract(text_only=False):
    inv=index()
    tasks=c.tasks()
    names={t['code']:t['full'] for t in tasks.values() if t['code']!='N'}
    if not text_only:
        from scan25 import reviewed
        scans=reviewed()
    out={};errors={}
    for k,r in inv.items():
        try:
            if r["处理"]=="OCR复核":
                if text_only:continue
                d=scan_doc(k,r,scans,names)
            else:d=text_doc(k,r)
            d.update(sha256=r["SHA256"],format=r["格式"],ocr=r["处理"]=="OCR复核")
            out[k]=d
        except Exception as exc:errors[k]=str(exc)
    put(GRIDS/("text_preview.json" if text_only else "tables.json"),out)
    if errors:raise ValueError(errors)
    return out
if __name__=="__main__":print(len(extract("--text-only" in sys.argv)))
