"""扫描件确定性模板。坐标按 PDF 渲染比例 1.25 标定，识别使用 3.75 倍。"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import workspace
from workspace import OCR,ROOT,check,digest,stable,put,get,index
import re

# 以档案指纹识别固定模板，任何新版先隔离，禁止套用历史坐标。
LAYOUT={
    "N-2023Q4":[(12,[90,333,450,655], [204+i*30.1 for i in range(24)]),
                (13,[78,276,344,409,475,539,605,668],[215+i*29.62 for i in range(24)])],
    "N-2025Q4":[(11,[74,168,218,307,375,431,499,557,624,680],[261+i*39.02 for i in range(18)]),
                (12,[64,158,208,296,364,420,488,546,614,670],[201,240,298,356,414,453,492])],
    "N-2026Q3":[(9,[74,170,218,309,377,430,498,557,624,682],[242+i*45.06 for i in range(16)]),
                (10,[64,159,208,298,366,420,487,546,614,672],[201,246,291,336,405,450,507,552,597])]}
OVERVIEW={"N-2023Q4":[181,205,229,277,300,373,396,445,470,495,520],
          "N-2025Q4":[206,233,260,312,338,418,444,499,525,552],
          "N-2026Q3":[204,231,257,308,335,416,442,497,523,550]}
OCRFILE=OCR/"cells.json"
LOCK=OCR/"review.json"

def grid_boxes(key,images):
    if key in LAYOUT:
        for i,y in enumerate(OVERVIEW[key]):
            yield 4,1,i+1,2,(510,y-10,665,y+10)
        for page,xs,ys in LAYOUT[key]:
            for r,(a,b) in enumerate(zip(ys,ys[1:]),1):
                for j in range(1,len(xs)-1):
                    yield page,1,r,j+1,(xs[j]+1,a+2,xs[j+1]-1,b-2)
    else:
        import numpy as np
        ink=images[1][:,:,2]<160
        def near(axis,positions):
            return [round((v*3-36+np.argmax(axis[v*3-36:v*3+37]))/3,2) for v in positions]
        # 黑框水平线按各扫描件微小平移定位，每格裁掉边线。
        ys=near(ink[:,330:1920].sum(1),[287,320,585,617,649,681,712,744,775])
        xa=near(ink[795:945,:].sum(0),[94,191,357,507,647])
        xb=near(ink[1710:2310,:].sum(0),[324,411,526,649])
        for j in range(4):
            yield 1,1,2,j+1,(xa[j]+3,ys[0]+5,xa[j+1]-3,ys[1]-4)
        for i in range(6):
            for j in range(3):
                yield 1,2,i+2,j+4,(xb[j]+3,ys[i+2]+4,xb[j+1]-3,ys[i+3]-4)

def recognize():
    import cv2,numpy as np,pypdfium2 as pdf
    from rapidocr_onnxruntime import RapidOCR
    engine=RapidOCR(intra_op_num_threads=3,inter_op_num_threads=1)
    data={}
    for k,meta in index().items():
        if meta["处理"]!="OCR复核":continue
        images={}
        with pdf.PdfDocument((ROOT/meta["路径"]).read_bytes()) as doc:
            for pn in ([4]+[n for n,_,_ in LAYOUT[k]] if k in LAYOUT else [1,2]):
                page=doc[pn-1]
                images[pn]=np.array(page.render(scale=3.75).to_pil().convert("RGB"))[:,:,::-1].copy()
                page.close()
        cells={};queue=[];crops=[]
        for pn,tn,row,col,box in grid_boxes(k,images):
            x,y,x2,y2=[round(v*3) for v in box]
            cut=images[pn][y:y2,x:x2]
            red=cut[:,:,2]
            mask=(red<150).astype(np.uint8)
            rx,ry,rw,rh=cv2.boundingRect(mask)
            token=f"{pn}/{tn}/{row}/{col}"
            check(rh>0,f"空白格 {k} {token}")
            item=cells[token]=dict(bbox=[round(v/1.25,2) for v in box])
            # 单独横线用连通区域确认，负数符号与数字一起送识别。
            if rh<14 and rw>10:
                item.update(text="—",method="line",scores=[])
                continue
            mono=np.where(red<160,red,255).astype(np.uint8)
            for pad in [5,10]:
                roi=mono[ry:ry+rh,rx:rx+rw]
                if pad==10:roi=cv2.threshold(roi,145,255,cv2.THRESH_BINARY)[1]
                roi=cv2.copyMakeBorder(roi,pad,pad,pad,pad,cv2.BORDER_CONSTANT,value=255)
                crops.append(cv2.cvtColor(roi,cv2.COLOR_GRAY2BGR))
            queue.append(token)
        pred,_=engine.text_rec(crops)
        for i,token in enumerate(queue):
            pair=pred[2*i:2*i+2]
            choices=[s[0].replace("，",",").replace("−","-").strip() for s in pair]
            scores=[round(float(s[1]),6) for s in pair]
            cells[token].update(text=choices[int(scores[1]>scores[0])],method="RapidOCR",choices=choices,scores=scores)
        data[k]=dict(sha256=meta["SHA256"],cells=cells)
        print(k,len(cells),flush=True)
    if LOCK.exists():
        baseline=reviewed()
        def values(a):
            return {k:(v['sha256'],{t:(r['text'],r['bbox']) for t,r in v['cells'].items()}) for k,v in a.items()}
        if values(data)!=values(baseline):
            put(OCR/"candidate.json",data)
            raise ValueError("OCR复跑差异已写入 candidate.json，原核准版本保留")
        print("已重识别并核实",sum(len(r["cells"]) for r in data.values()),"格")
    else:
        put(OCRFILE,data)
        print('候选已生成。复核后再生成核准清单。')

def reviewed():
    raw=get(OCRFILE)
    record=get(LOCK)
    check(digest(stable(raw).encode())==record["hash"],"OCR候选与核准批次不一致")
    for k,fixes in record["corrections"].items():
        for loc,(before,after) in fixes.items():
            item=raw[k]["cells"][loc]
            check(item["text"]==before,"OCR复核原值变更")
            item["original"]=before
            item["text"]=after
    return raw

if __name__=="__main__":
    recognize()
