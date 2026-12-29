"""无数据库清洗。先冻结来源、坐标和标准值，再交建库阶段二次校验。"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import workspace
from workspace import ROOT,GRIDS,DATA,LOG,check,digest,stable,get,put,writecsv,index
import clean24 as c
import schema24 as sc
import crawler
import extract25
import mapping25
import argparse, re
from collections import defaultdict, Counter
from decimal import Decimal

def txt(s):return c.norm(s or "").replace("·","")
def key(row):return tuple(row[f] for f in ("report","topic","manager","plan","category","kind"))

class Parser:
    def __init__(self,k,doc,names,approved):
        self.k=k
        self.q=k.split("-")[1]
        self.doc=doc
        self.byname={txt(v):i for i,v in names.items()}
        self.meta=approved
        self.items={}
        self.is_nat=k.startswith("N-")
        self.default=None if self.is_nat else k[:3]
        self.exceptions=[]

    def add(self,table,i,j,field,header,label,manager=None,pair=("",""),kind="POINT",extra=""):
        k=self.k;topic,unit,_=sc.FIELDS[field]
        h=txt(header)
        check(f"({unit})" in h, f"{k} 单位冲突 {header}/{field}")
        if field in c.LABELS:check(any(x in h for x in c.LABELS[field]),f"{k} 列名冲突 {header}")
        if field.endswith("_pct"):check(c.classify(self.q,h)==kind,f"{k} 期间冲突 {header}")
        if field=="operating_assets_yi":
            check(("实际运作资产金额" if self.q<"2022Q4" else "投资资产净值") in h,k+" 概况资产口径冲突")
        group=(k,topic,manager or self.default,*pair,kind)
        start,end=c.quarter_dates(self.q,kind)
        row=self.items.setdefault(group,dict(report=k,report_q=self.q,topic=topic,manager=group[2],plan=pair[0],
            category=pair[1],kind=kind,start=start,end=end,cells={}))
        raw=table['rows'][i][j]
        check(isinstance(raw,str) and field not in row["cells"],f"{k} 错列或重复 {field} {group}")
        blank=k=="M03-2025Q4" and not raw.strip() and (i,j) in [(5,5),(6,4),(6,5)] and pair[0]=="OTHER"
        sample=None
        if field=="return_pct" and not self.is_nat:
            sample=c.Value(*row["cells"]["sample_count"]["clean"])
        val=c.clean(field,raw,unit,sample,source=k,verified_blank=blank)
        check(val.status in sc.OK,f"{k} r{i+1}c{j+1} {field} {raw!r} {val}")
        boxes=table.get("boxes")
        fmt=self.doc["format"]
        page=table["p"];r=i+1;t=table["t"]
        if self.doc["ocr"] and self.is_nat and page==4:r=[2,3,4,6,7,10,11,13,14,15,16][i]
        pos=dict(page=page,table_no=t,row_no=r,col_no=j+1,
            bbox=stable(boxes[i][j]) if boxes and boxes[i][j] else None,
            dom_path=f"table[{t}]/tr[{r}]/grid-column[{j+1}]" if fmt=="HTML" else None,
            xml_path=f"word/document.xml//w:tbl[{t}]/w:tr[{r}]/w:tc[{j+1}]" if fmt=="DOCX" else None)
        if blank:extra="核对 HTML td 原格为空且样本数为横线，维持未列值，不能推断收益或样本数量。"
        if extra:self.exceptions.append(dict(report=k,location=f"t{t}/r{r}/c{j+1}",decision=extra))
        row['cells'][field]=dict(raw=raw,unit=unit,header=header,label=label,clean=list(val),
            number=None if val.number is None else str(val.number),position=pos,review=extra)
    def national(self):
        q=self.q;d=self.doc
        main="ROLL3_CUM" if q>="2025Q1" else "YTD"
        for t in d["tables"]:
            grid=t['rows']
            top=list(map(txt,grid[0]))
            if len(top) in (2,4):
                for i,r in enumerate(grid):
                    label=txt(r[0])
                    for word,f in [('建立企业','enterprise_count'),('参加职工','employee_wan'),('积累基金','accumulated_yi'),
                        ('实际运作资产金额','operating_assets_yi'),('投资资产净值','operating_assets_yi')]:
                        if label.startswith(word):self.add(t,i,1,f,r[0],r[0])
                    if q=="2021Q3":continue
                    if label in sc.PLANS.values():
                        plan=next(a for a,b in sc.PLANS.items() if label==b)
                        self.add(t,i,1,'plan_count',"建立计划数（个）/"+r[0],r[0],pair=(plan,''))
                    if label.startswith('建立计划数'):self.add(t,i,1,'plan_count',r[0],r[0])
                    if label.startswith('建立组合数'):self.add(t,i,1,'national_portfolio_count',r[0],r[0])
                    if label.startswith(('本季度投资收益','本年以来累计收益','当年投资收益')):
                        self.add(t,i,1,'income_yi',r[0],r[0],kind="QTR" if label.startswith("本季度") else "YTD")
                    if "收益率" in label:
                        self.add(t,i,1,'national_return_pct',r[0],r[0],kind=c.classify(q,label))
                continue
            if top[0]!='企业年金基金管理机构':continue
            width=len(top);has_scale=width in (3,9)
            check(width in (3,7,9),self.k+" 表4未知列数")
            header_rows=1 if width==3 else 3
            if width!=3:
                offset=width-6
                heading=grid[0][offset]
                if c.classify(q,heading)=="ROLL3_AVG": continue
                check(c.classify(q,heading)==main,self.k+" 表4标题冲突")
                for j,(plan,cat) in enumerate(sc.SIX):
                    check(txt(grid[1][offset+j//2*2])==sc.PLANS[plan] and
                          txt(grid[2][offset+j]).removesuffix("组合")==sc.KINDS[cat],self.k+" 表4分组错位")
            for i in range(header_rows,len(grid)):
                label=txt(grid[i][0]);total=label=="合计"
                code=None if total else self.byname[label]
                if has_scale:
                    for col,field in enumerate(("total_count","total_assets_wan") if total else ("portfolio_count","assets_wan"),1):
                        self.add(t,i,col,field,grid[0][col],grid[i][0],code)
                if width>3 and q!="2021Q3":
                    for j,(plan,cat) in enumerate(sc.SIX):
                        self.add(t,i,offset+j,'aggregate_return_pct' if total else 'return_pct',
                          heading+"/"+sc.PLANS[plan]+"/"+sc.KINDS[cat],grid[i][0],code,(plan,cat),main)
    def manager(self):
        k=self.k
        for t in self.doc['tables']:
            grid=t["rows"]
            for hi,hdr in enumerate(grid[:2]):
                head=list(map(txt,hdr))
                if '期末组合数(个)' in head:
                    check(len(hdr)==4,k+" 机构表一列数不符")
                    for j,(field,_,_) in enumerate(sc.TOPICS["manager_check"][1]):
                        self.add(t,hi+1,j,field,hdr[j],k,extra="银华表一按四列标题与同一行坐标还原" if k=="M09-2025Q4" else "")
                if '样本组合数(个)' not in head:continue
                width=len(head)
                check(width in (5,6) and head[-5:-3]==["计划类型","组合类型"],k+" 机构表二列头冲突")
                if width==6:
                    name=txt(grid[hi+1][0])
                    if k.startswith("M07-") and name=="富国基金有限公司":

                        check(self.doc['title_match'],k+" 富国标题未核")
                        self.exceptions.append(dict(report=k,location="表二机构名",decision="表内富国基金有限公司，按已核页首全称和公告发布方绑定 M07"))
                    else: check(self.byname.get(name)==k[:3],k+" 原表机构冲突 "+name)
                plan=None;seen=set()
                for i in range(hi+1,len(grid)):
                    r=grid[i]
                    if k=="M03-2025Q1" and i==3 and len(r)==3:continue
                    check(len(r)==width,k+" 表二行宽不符")
                    extra=""
                    if r[-5]:plan=txt(r[-5])
                    cat=txt(r[-4])
                    if k=="M03-2025Q1" and i==2 and not cat:
                        cat=txt(grid[i+1][2]);extra="原表三个数值跨两行，与紧邻含权益类标签共用，按同一单一计划第二组取数"
                    if k=="M03-2026Q1" and plan=="其他计划-":
                        plan="其他计划";extra="计划标签末尾短横不进入数值列"
                    if k=="M04-2026Q1" and cat.startswith(plan):
                        cat=cat.removeprefix(plan);extra="同一计划在组合栏重复出现，核对后保留组合标签"
                    pair=c.category(plan,cat)
                    check(pair not in seen,k+" 分类重复");seen.add(pair)
                    for col,field in enumerate(('sample_count','sample_assets_wan','return_pct'),width-3):
                        self.add(t,i,col,field,hdr[col],plan+"/"+cat,pair=pair,kind="YTD",extra=extra)
                check(seen==set(sc.SIX),k+" 分类不完整")
    def parse(self):
        if self.is_nat:self.national()
        else:self.manager()
        groups=Counter(row["topic"] for row in self.items.values())
        if self.is_nat:
            check(groups['national_snapshot']==1 and groups['manager_scale']==22 and groups["scale_total"]==1,self.k+" 规模缺行")
            if self.q!="2021Q3":check(groups["performance"]==132 and groups["return_total"]==6,self.k+" 业绩缺行")
        else:check(groups=={"manager_check":1,"performance":6},self.k+" 机构表不完整")
        for row in self.items.values():
            topic=row["topic"]
            if topic=="national_aux":continue
            required={f for f,_,_ in sc.TOPICS[topic][1]}
            if self.is_nat and topic=="performance":required={"return_pct"}
            check(set(row["cells"])==required,self.k+" 关键字段不全")
        return list(self.items.values())

def basis(row,approved):
    q=row['report_q'];topic=row["topic"];kind=row["kind"]
    group=approved['output'];nat=row['report'].startswith('N-')
    if topic in ("national_snapshot","national_aux"):
        asset="实际运作资产金额" if q<"2022Q4" else "投资资产净值"
        pop="全国含受托直投"
    elif topic in ('performance','return_total'):
        pop="表4同类汇总" if topic=="return_total" else "合资格组合"
        asset=None
    else:pop="全部组合";asset=None
    method="期末"
    rule="全部"
    eligibility=None;passive=None;weights=None
    if kind in ("YTD","QTR") and any(f.endswith('_pct') for f in row["cells"]):
        method=group['N1']
        if nat:rule="全国表内同列"+kind
        else:
            check(kind==group['H1'] and group['N4']=="PASSIVE_INCLUDED","机构口径")
            rule=group['N3'];passive=1
        eligibility=row['start']
        weights=",".join([str(int(q[:4])-1)+"-12-31"]+[c.quarter_dates(q[:5]+str(j))[1] for j in range(1,int(q[-1])+1)])
    elif kind=="ROLL3_CUM":
        check(kind==group['H2'],"三年窗口")
        method=group['N2'];rule="原表近三年累计"
    elif kind!="POINT":method="金额累计"
    return [f"{q}-{topic if topic=='national_aux' else pop}-{kind}",pop,method,rule,eligibility,passive,weights,asset]

def normalize(docs,live=False):
    inv=index()
    lookup=mapping25.approved(live)
    check(set(docs)==set(inv),"缺报告")
    names={r['code']:r['full'] for r in crawler.tasks().values() if r["code"]!="N"}
    allrows=[];reviews=[];errors=[]
    for k,d in docs.items():
        try:
            check(inv[k]['SHA256']==d['sha256'],k+" 与归档不一致")
            p=Parser(k,d,names,lookup)
            rows=p.parse()
            for r in rows:r['basis']=basis(r,lookup)
            allrows.extend(rows)
            reviews.extend(p.exceptions)
        except Exception as exc:
            errors.append(dict(report=k,error=type(exc).__name__,reason=str(exc)))
    writecsv(LOG/"清洗待核.csv",errors,["report","error","reason"])
    check(not errors,str(errors[:8]))
    check(len(set(map(key,allrows)))==len(allrows),"重复业务键")
    allrows.sort(key=lambda r:(r["report"][0]!="N",r["report_q"],r["report"],r["topic"],r["manager"] or "",r["plan"],r["category"],r["kind"]))
    stats=Counter((r['topic'],r['kind']) for r in allrows)
    check(stats['performance','YTD']==2640 and stats['performance','ROLL3_CUM']==924,"业绩覆盖范围不符")
    groups=defaultdict(list)
    for r in allrows:groups[r["topic"]].append(r)
    scale={(r['report_q'],r['manager']):r['cells'] for r in groups['manager_scale']}
    diffs=[]
    for r in groups['manager_check']:
        for f,g in [('portfolio_count','all_count'),('assets_wan','all_nav_wan')]:
            a=scale[r['report_q'],r['manager']][f]['number']
            b=r['cells'][g]['number']
            if Decimal(a)!=Decimal(b):diffs.append(dict(report=r['report'],field=f,national=a,manager=b))
    writecsv(LOG/"跨来源差异.csv",diffs,["report","field","national","manager"])
    print("跨来源差异",diffs[:10])
    check(not diffs,"机构与全国口径数据不一致，详见跨来源差异.csv，已停止输出新批次")
    writecsv(LOG/"版式复核.csv",reviews)
    for topic,rows in groups.items():
        result=[]
        for row in rows:
            flat={k:v for k,v in row.items() if k not in ('basis','cells')}
            flat["basis_id"]=row["basis"][0]
            for field,_,_ in sc.TOPICS[topic][1]:
                cell=row["cells"].get(field)
                flat[field]=cell['number'] if cell else None
                flat[field+"_status"]=cell['clean'][2] if cell else 'NOT_APPLICABLE'
            result.append(flat)
        writecsv(DATA/(topic+".csv"),result)
    package=dict(parser='2.6.1',mapping=lookup['key'],reports={k:{a:v for a,v in d.items() if a!='tables'} for k,d in docs.items()},rows=allrows)
    put(DATA/'records.json',package)
    put(DATA/'manifest.json',dict(sha256=digest(stable(package).encode()),reports=len(docs),rows=len(allrows),
          cells=sum(len(r["cells"]) for r in allrows),topics={t:len(v) for t,v in groups.items()}))
    print("清洗完成",get(DATA/'manifest.json'))
    return package

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--reuse-grids",action="store_true",help="仅调试。复用已核网格")
    ap.add_argument("--llm",action="store_true",help="无可用映射时请求内部模型")
    a=ap.parse_args()
    docs=get(GRIDS/'tables.json') if a.reuse_grids else extract25.extract()
    normalize(docs,a.llm)

if __name__=="__main__":main()
