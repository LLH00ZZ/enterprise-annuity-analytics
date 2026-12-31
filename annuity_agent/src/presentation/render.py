"""A small, testable subset of OOXML. Re-open each file and render the actual shapes."""
from pathlib import Path
from io import BytesIO
import sys,json,hashlib,zipfile,re,functools
sys.path.insert(0,str(Path(__file__).parent/'.deps'))
from pptx import Presentation
from pptx.util import Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_AUTO_SIZE,MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE_TYPE
from PIL import Image,ImageDraw,ImageFont
from charts.draw import scene,fmt,COLORS
from planning.contracts import require,pack
from .outline import pieces
W,H=1280,720
INK='#000000'
@functools.lru_cache(maxsize=96)
def font(size,bold=False):return ImageFont.truetype('msyhbd.ttc' if bold else 'msyh.ttc',int(size))
def wrap(s,width,size,bold):
    f=font(size,bold);lines=[];line=''
    # Keep decimal values and closing punctuation intact, preferring clause breaks.
    for part in re.findall(r'(?:[0-9a-zA-Z,.%−+-]+|.)[，。、；！？）]*',s.replace('\n',' ')):
        if line and f.getlength(line+part)>width-12:
            cut=max(line.rfind('。'),line.rfind('，'))+1
            if cut and f.getlength(line[:cut])>.55*width and f.getlength(line[cut:]+part)<=width-12:
                lines.append(line[:cut]);line=line[cut:]
            else:lines.append(line);line=''
        line+=part
    return lines+[line]
def picture(c,comparables=None):
    layout=scene(c,peer=c.get('peer_visible',True));scale=2
    if c['kind']=='card':
        # The slide already shows the measure and scope. Give the observation
        # and optional peer benchmark a common baseline instead of a second title.
        t=c['points'][0]
        peer=c.get('peer_visible',True) and t['peer'] is not None
        value=t['missing'] or fmt(t['value'],4 if c['field']=='share_pct' else 2)+' '+c['unit']
        entries=[(t['q']+'  '+t['name'],value)]
        if comparables:
            from calculations216 import number
            places=0 if c['unit'] in ('个','名') else 4 if c['field']=='share_pct' else 2
            entries=[(v['q'],number(v['value'],places)+' '+c['unit']) for v in comparables]
        elif peer:entries.append(('同业中位数',fmt(t['peer'])+'%'))
        layout['items']=[]
        for i,(name,val) in enumerate(entries):
            x=(i+.5)*layout['width']/len(entries)
            size=38 if comparables else 44
            while size>17 and max(font(size).getlength(s) for _,s in entries)>layout['width']/len(entries)-40:size-=1
            layout['items'].extend([['text',x,60,name,19,INK,'middle',''],
                                    ['text',x,135,val,size,COLORS[0 if comparables else i],'middle','']])
    im=Image.new('RGB',(layout['width']*scale,layout['height']*scale),'white')
    pen=ImageDraw.Draw(im)
    for kind,x,y,*vs in layout['items']:
        x*=scale;y*=scale
        if kind=='rect':
            w,h,fill,_=vs;pen.rectangle([x,y,x+w*scale,y+h*scale],fill)
        elif kind=='line':
            a,b,fill,d=vs;pen.line([x,y,a*scale,b*scale],fill,int(d*scale))
        elif kind=='circle':
            r,fill,_=vs;r*=scale;pen.ellipse([x-r,y-r,x+r,y+r],fill)
        elif kind=='text':
            s,size,fill,pos,_=vs
            f=font(size*scale);anchor={'start':'ls','middle':'ms','end':'rs'}[pos]
            a,b,d,e=pen.textbbox((x,y),s,font=f,anchor=anchor)
            require(a>=0 and b>=0 and d<=im.width and e<=im.height,'chart_overflow')
            pen.text((x,y),s,font=f,fill=fill,anchor=anchor)
    buf=BytesIO();im.save(buf,'PNG');return buf.getvalue(),im.width/im.height
def return_table(slide,pg,check):
    """Editable PowerPoint table. Every displayed string comes from the frozen receipt."""
    from pptx.enum.text import PP_ALIGN
    from pptx.oxml.xmlchemy import OxmlElement
    t=pg['table'];rows=[t['header'],*t['body']]
    n=len(rows);m=len(rows[0])
    require(2<=n<=13 and 3<=m<=8 and all(len(r)==m for r in rows),'table_size')
    width=1156
    if t['detail']:
        widths=[174,190,218,178,218,178] if m==6 else [239,269,344,304]
    else:
        widths=[168,122]+[(width-290)//(m-2)]*(m-2)
        widths[-1]+=width-sum(widths)
    require(sum(widths)==width,'table_width')
    rh=min(68,378//n)
    frame=slide.shapes.add_table(n,m,Pt(62),Pt(200+(378-rh*n)//2),Pt(width),Pt(rh*n))
    tbl=frame.table
    tbl.first_row=tbl.horz_banding=False
    for i,w in enumerate(widths):tbl.columns[i].width=Pt(w)
    for i,row in enumerate(rows):
        tbl.rows[i].height=Pt(rh)
        for j,text in enumerate(row):
            c=tbl.cell(i,j)
            c.fill.solid()
            c.fill.fore_color.rgb=RGBColor.from_string('FFFFFF')
            # Explicit horizontal rules prevent the active Office theme from changing
            # the table into a colored grid. Keep data as real editable cells.
            pr=c._tc.get_or_add_tcPr()
            for side in ('B','T','R','L'):
                line=OxmlElement('a:ln'+side)
                if side=='B':
                    line.set('w',str(int(Pt(1.4 if i==0 else .8))))
                    fill=OxmlElement('a:solidFill');color=OxmlElement('a:srgbClr')
                    color.set('val','000000' if not i else 'D5D5D5')
                    fill.append(color);line.append(fill)
                else:line.append(OxmlElement('a:noFill'))
                pr.insert(0,line)
            c.margin_top=c.margin_bottom=c.margin_left=c.margin_right=Pt(0)
            c.vertical_anchor=MSO_ANCHOR.MIDDLE
            tf=c.text_frame;tf.word_wrap=False
            p=tf.paragraphs[0];p.alignment=PP_ALIGN.CENTER
            p.space_before=p.space_after=Pt(0);p.line_spacing=1.0
            run=p.add_run();run.text=text
            f=run.font;f.name='Microsoft YaHei';f.bold=not i
            f.color.rgb=RGBColor.from_string('000000')
            east=OxmlElement('a:ea');east.set('typeface','Microsoft YaHei');run._r.get_or_add_rPr().append(east)
            size=min(22 if t['detail'] else 18,rh//2+3)
            while size>14 and font(size,f.bold).getlength(text)>widths[j]-12:size-=1
            f.size=Pt(size)
    check['table']=rows

def inspect_table(tbl,draw,x,y,w,h,expected):
    """Reopen native table contents and check both geometry and content before download."""
    actual=[]
    top=y
    for i,row in enumerate(tbl.rows):
        left=x;size=round(row.height.pt);vals=[]
        for col,cell in zip(tbl.columns,row.cells):
            width=round(col.width.pt)
            text=cell.text;vals.append(text)
            f=cell.text_frame.paragraphs[0].runs[0].font
            face=font(round(f.size.pt),bool(f.bold))
            require(str(f.color.rgb)=='000000' and str(cell.fill.fore_color.rgb)=='FFFFFF','table_palette')
            require(face.getlength(text)<=width-8 and f.size.pt*1.38<size and not re.search('[�□]',text),'table_overflow')
            draw.rectangle((left,top,left+width-1,top+size-1),fill='#'+str(cell.fill.fore_color.rgb))
            draw.text((left+width/2,top+size/2),text,font=face,anchor='mm',fill='#'+str(f.color.rgb))
            left+=width
        require(left==x+w,'table_width')
        draw.line((x,top+size-1,left-1,top+size-1),fill=INK if not i else '#D5D5D5',width=2 if not i else 1)
        actual.append(vals)
        top+=size
    require(top==y+h and actual==expected,'table_content')

def write(plan,path):
    deck=Presentation();deck.slide_width=Pt(W);deck.slide_height=Pt(H)
    checks=[]
    def note(text):
        slide.notes_slide.notes_text_frame.text=text
        check['notes']=text
    def label(x,y,w,h,s,size=22,bold=False,minimum=17):
        while size>=minimum:
            lines=wrap(s,w,size,bold)
            if len(lines)*(size*1.38)<=h:break
            size-=1
        require(size>=minimum,'text_overflow')
        for i,line in enumerate(lines):
            top=y+i*size*1.38
            shape=slide.shapes.add_textbox(Pt(x),Pt(top),Pt(w),Pt(size*1.38))
            tf=shape.text_frame;tf.clear();tf.auto_size=MSO_AUTO_SIZE.NONE;tf.word_wrap=False
            tf.margin_left=tf.margin_top=tf.margin_bottom=tf.margin_right=0;tf.vertical_anchor=MSO_ANCHOR.MIDDLE
            par=tf.paragraphs[0];par.space_before=par.space_after=Pt(0);par.line_spacing=1.0
            run=par.add_run();run.text=line;f=run.font;f.name='Microsoft YaHei';f.size=Pt(size);f.bold=bold;f.color.rgb=RGBColor.from_string('000000')
            from pptx.oxml.xmlchemy import OxmlElement
            ea=OxmlElement('a:ea');ea.set('typeface','Microsoft YaHei');run._r.get_or_add_rPr().append(ea)
            check['texts'].append(line)
    def start():
        nonlocal slide,check
        slide=deck.slides.add_slide(deck.slide_layouts[6]);check=dict(texts=[],photos=[]);checks.append(check)
        bg=slide.background.fill;bg.solid();bg.fore_color.rgb=RGBColor.from_string('FFFFFF')
        if len(checks)>1:label(1190,663,42,33,str(len(checks)).zfill(2),18)
    slide=check=None
    period=' 至 '.join(dict.fromkeys(plan['range']))
    start()
    title=plan['subject']+'企业年金业务分析'
    label(88,254,1120,104,title,54,True)
    label(90,388,1110,56,period,29)
    note('本次纳入轮次 '+pack(plan['summary'])+'\n主要发现\n'+'\n'.join(plan['brief'])+'\n数据版本 '+plan['version'])
    for pg in plan['pages']:
        ref=pg['ref'];start()
        trace='核验编号 '+ref['ref']+'\n对应轮次 '+'、'.join(ref['turns'])+'\n'
        if 'table' in pg:
            t=pg['table']
            label(62,66,1156,58,pg['label'],38,True)
            label(62,126,1156,67,pg['claim'],23)
            return_table(slide,pg,check)
            label(62,604,1156,32,t['legend'],18)
            label(62,641,1100,36,t['description'],17)
            note(trace+ref['method']+'\n'+pg['claim']+
                 '\n同类名次按同一季、计划、组合及期间的有效收益率降序排列，并列值同名次。'+
                 '\n原始记录\n'+'\n'.join(pack(t) for t in pg['records'])+'\n来源\n'+'\n'.join(ref['sources']))
            continue
        c=pg['chart']
        subtitle=c['basis'] if c['basis'] else ('、'.join(c['names']) if len(c['names'])<=3 else '投管人对比')
        label(62,66,1160,58,pg['label']+'    '+subtitle,37,True)
        label(63,129,1150,94,pg['claim'],23)
        raw,aspect=picture(c,ref.get('comparables'))
        w=min(1156,432*aspect);h=w/aspect
        slide.shapes.add_picture(BytesIO(raw),Pt((W-w)/2),Pt(224+(432-h)/2),Pt(w),Pt(h))
        check['photos'].append(hashlib.sha256(raw).hexdigest())
        note(trace+'图表 '+c['id']+'，单位 '+c['unit']+'。\n'+ref['method']+'\n'+
            '\n'.join(ref['limits'])+'\n主结论 '+pg['claim']+'\n数据点\n'+'\n'.join(pack({k:v for k,v in t.items() if k!='url'}) for t in c['points'])+'\n来源\n'+'\n'.join(ref['sources']))
    start()
    label(62,66,1156,58,'数据来源与统计口径',38,True)
    labels=['报告范围','统计口径','使用限制']
    has_returns=any('table' in pg or pg['chart']['field']=='return_pct' for pg in plan['pages'])
    scope='收益率按计划、组合类别和收益期间分别比较。' if has_returns else '各项指标按图中标注的单位和报告期展示。'
    lines=[f"本次分析引用了 {len(plan['sources'])} 份公开报告，来源为人社部或投管人官网。",
           scope+'每页备注列出了原表位置和计算方法。',
           '未披露或无样本的记录不计为零。'+(plan['limits'][0] if plan['limits'] else '')]
    if plan['summary']['skipped']:lines[2]+=' 未单独展示的轮次见备注。'
    for i,(tit,s) in enumerate(zip(labels,lines)):
        label(64,200+i*143,186,45,tit,25,True);label(255,202+i*143,945,127,s,24)
    note('引用报告与版本\n'+pack(plan['sources'])+'\n覆盖情况\n'+pack(plan['summary'])+'\n'+pack(plan['limits']))
    deck.save(path)
    return checks

def verify(path,checks,folder):
    require(path.stat().st_size<30*1024**2,'too_large')
    with zipfile.ZipFile(path) as z:
        require(z.testzip()==None and not any(x.endswith('.bin') and x!='ppt/printerSettings/printerSettings1.bin' for x in z.namelist()),'zip')
        for name in z.namelist():
            if name.endswith('.rels'):require(b'TargetMode="External"' not in z.read(name),'external')
    deck=Presentation(path)
    require(len(deck.slides)==len(checks)>=3,'pages')
    for i,(sl,ck) in enumerate(zip(deck.slides,checks)):
        require(str(sl.background.fill.fore_color.rgb)=='FFFFFF','paper')
        im=Image.new('RGB',(W,H),'white');d=ImageDraw.Draw(im);occupied=[];texts=[];photos=[]
        tables=0
        for shape in sl.shapes:
            x,y,w,h=[round(getattr(shape,k).pt) for k in ('left','top','width','height')]
            require(0<=x<x+w<=W and 0<=y<y+h<=H,'overflow')
            for a,b,l,m in occupied:require(min(x+w,a+l)-max(x,a)<=1 or min(y+h,b+m)-max(y,b)<=1,'overlap')
            occupied.append((x,y,w,h))
            if shape.has_table:
                tables+=1
                inspect_table(shape.table,d,x,y,w,h,ck['table'])
            elif shape.shape_type==MSO_SHAPE_TYPE.PICTURE:
                data=shape.image.blob;photos.append(hashlib.sha256(data).hexdigest())
                im.paste(Image.open(BytesIO(data)).resize((w,h),Image.Resampling.LANCZOS),(x,y))
            else:
                text=shape.text;texts.append(text);f=shape.text_frame.paragraphs[0].runs[0].font
                require(str(f.color.rgb)=='000000','ink')
                face=font(round(f.size.pt),bool(f.bold))
                require(face.getlength(text)<=w and not re.search('[�□]',text),'glyph')
                d.text((x,y+h/2),text,font=face,anchor='lm',fill='#'+str(f.color.rgb))
        require(tables==int('table' in ck),'table_missing')
        require(texts==ck['texts'] and photos==ck['photos'] and sl.notes_slide.notes_text_frame.text==ck['notes'],'content')
        require(len(texts)>=(2 if i==0 else 3) and im.convert('L').getextrema()[0]<100,'blank')
        im.save(folder/f'page-{i+1:02d}.png')
    return len(deck.slides)
