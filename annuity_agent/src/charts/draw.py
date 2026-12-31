"""Small device independent drawing primitives shared by SVG and slide images."""
from collections import defaultdict
from decimal import Decimal
INK='#1c3249';GREY='#506477';FAINT='#dee6eb';NEG='#98553f'
COLORS=['#206c72','#a56539','#4867a0','#956080','#647c43','#6859a3']
def fmt(x,d=2):
    if x==None:return '—'
    v=Decimal(str(x))
    if v and abs(v)<Decimal('0.01'):d=max(d,6)
    return format(v,f',.{d}f').rstrip('0').rstrip('.') if d else format(v,',.0f')
def extent(values):
    a,b=(min(values),max(values)) if values else (0,1)
    pad=(b-a)*0.09 or max(1,abs(b)*.06)
    return a-pad,b+pad
def scale_ticks(data,rank=False):
    import math
    if rank and data:
        lo=max(1,math.floor(min(data))-1)
        hi=math.ceil(max(data))+1
        step=max(1,math.ceil((hi-lo)/5))
        return hi,lo,list(range(lo,hi+1,step)),0
    a,b=extent(data)
    precision=min(8,max(2,1-math.floor(math.log10((b-a)/4))))
    return a,b,[a+(b-a)*j/4 for j in range(5)],precision
def scene(spec,kind=None,peer=True):
    c=spec;kind=kind or c['kind']
    if kind not in c['kinds']:raise ValueError('kind')
    if kind=='facets':
        from .facets import facets
        return facets(c)
    out=[];points=c['points'];qs=c['periods'];names=c['names'];unit=c['unit']
    compare=peer and len(names)==1 and any(t['peer']!=None for t in points)
    title=c['title']+'（'+unit+'）';dates=qs[0]+(' — '+qs[-1] if len(qs)>1 else '')
    data=[float(t['value']) for t in points if t['value']!=None]
    W=max(860,156+len(qs)*94) if kind=='heat' else 860
    H=365
    def txt(x,y,s,size=15,color=GREY,align='start',tip=''):out.append(['text',x,y,str(s),size,color,align,tip])
    def line(x,y,X,Y,color=FAINT,d=1):out.append(['line',x,y,X,Y,color,d])
    def box(x,y,w,h,color,tip=''):out.append(['rect',x,y,w,h,color,tip])
    def dot(x,y,color,tip,r=5):out.append(['circle',x,y,r,color,tip])
    def val(t):return t['missing'] or fmt(t['value'],4 if c['field']=='share_pct' else 2)
    def hint(t):
        return ' · '.join(str(x) for x in [t['name'],t['q'],t['period'],c['basis'],str(t.get('x',''))+c.get('xunit',''),t['missing'] or str(t['value'])+('' if t['missing'] else unit),'样本 '+str(t['sample']) if t['sample']!=None else '',t['report']] if x)
    if kind=='bar' and 'horizontal' in c['kinds']:
        from .columns import columns
        W,H=columns(c,txt,line,box,dot,hint)
        return dict(width=W,height=H,items=out)
    txt(20,30,title,19,INK);txt(W-20,30,dates,16,GREY,'end')
    notes=[n.replace('跨年断线','按年重置') for n in c['notes']] if kind in ('dot','range') else c['notes']
    txt(20,56,'   /   '.join(filter(None,[c['basis'],'有效 '+str(len(data))+' / '+str(len(points)),*notes])),14)
    if kind in ('dot','rankbar','slope','range'):
        from .variants import draw_variant
        H=draw_variant(c,kind,compare,txt,line,box,dot,hint)
    elif kind=='card':
        t=points[0];H=201
        txt(20,106,t['name'],18);txt(20,163,val(t),37,COLORS[0],tip=hint(t))
        if compare:txt(W-26,158,'同业中位数   '+fmt(t['peer'])+'%',19,GREY,'end')
    elif kind=='heat':
        by={(t['name'],t['q']):t for t in points}
        a,b=extent(data);dx=(W-156)/len(qs)
        for j,q in enumerate(qs):txt(138+(j+.5)*dx,93,q,14,INK,'middle')
        for i,name in enumerate(names):
            y=107+i*34;txt(18,y+21,name)
            for j,q in enumerate(qs):
                t=by.get((name,q));x=138+j*dx;score=0
                if not t or t['value']==None:fill='#f3f3f3'
                else:
                    v=float(t['value']);score=(v-a)/(b-a)
                    if c['rank']:score=1-score
                    fill='#%02x%02x%02x'%(int(236-205*score),int(244-143*score),int(245-140*score))
                box(x,y,dx-2,32,fill,hint(t) if t else '不在本轮范围')
                txt(x+dx/2,y+21,val(t) if t else '—',12,'white' if score>.63 else INK,'middle',hint(t) if t else '')
        H=119+len(names)*34
    elif kind in ('bar','horizontal'):
        a=min([0]+data);b=max([0]+data)
        X=lambda v:217+490*(v-a)/(b-a or 1)
        H=97+len(points)*32
        line(X(0),77,X(0),H-15,GREY)
        for i,t in enumerate(points):
            y=95+32*i
            txt(18,y+3,t['name']+('  '+t['q'] if len(qs)>1 else ''),14)
            if t['value']!=None:
                v=float(t['value'])
                color=COLORS[0] if v>=0 else NEG
                if t.get('actor') in c.get('focus_ids',()):
                    from .columns import ORANGE
                    color=ORANGE
                if v==0:dot(X(0),y-2,color,hint(t))
                else:box(min(X(v),X(0)),y-11,abs(X(v)-X(0)),18,color,hint(t))
            txt(W-20,y+3,val(t),15,INK,'end',hint(t))
    else:
        if compare:data+=[float(t['peer']) for t in points if t['peer']!=None]
        a,b=extent(data)
        a,b,ticks,precision=scale_ticks(data,c['rank'])
        Y=lambda v:300-176*(float(v)-a)/(b-a)
        for v in ticks:
            y=Y(v)
            line(126,y,816,y);txt(112,y+5,fmt(v,precision),min(14,int(156/max(1,len(fmt(v,precision))))),GREY,'end')
        if kind=='scatter':
            l,r=extent([float(t['x']) for t in points])
            _,_,xs,d=scale_ticks([float(t['x']) for t in points])
            for i,v in enumerate(xs):
                label=fmt(v,d)
                txt(126+690*i/4,326,label,min(14,int(148/max(1,len(label)))),GREY,'start' if i==0 else 'end' if i==4 else 'middle')
            txt(474,353,c['xtitle']+'（'+c['xunit']+'）',15,GREY,'middle')
            for t in points:dot(126+690*(float(t['x'])-l)/(r-l),Y(t['value']),COLORS[0],hint(t))
        else:
            X=lambda i:152+658*i/max(1,len(qs)-1)
            for i,q in enumerate(qs):
                if len(qs)<=9 or i%3==0 and i+1!=len(qs)-1 or i==len(qs)-1:txt(X(i),333,q,14,GREY,'middle')
            for i,name in enumerate(names+(['同业中位数'] if compare else [])):
                ispeer=i>=len(names);color=COLORS[i]
                box(20+i*139,81,13,5,color);txt(40+i*139,88,name,14,INK)
                last=None
                for t in points:
                    if not ispeer and t['name']!=name:continue
                    v=t['peer'] if ispeer else t['value']
                    x=X(qs.index(t['q']))
                    if v==None:
                        if not ispeer:txt(x,355,'缺',13,NEG,'middle',hint(t))
                        last=None;continue
                    y=Y(v)
                    if last and not t['start']:line(*last,x,y,color,2.5)
                    last=(x,y);tip=hint(t) if not ispeer else name+' '+t['q']+' '+fmt(v)+unit
                    dot(x,y,color,tip)
                    if len(names)==1 and len(qs)<=8 and len(fmt(v))<=10:
                        offset=17 if compare and t['peer']!=None and t['value']!=None and (float(t['peer'])>=float(t['value']))!=ispeer else -10
                        txt(x,y+offset,fmt(v,precision),13,color,'end' if x>770 else 'middle',tip)
    return dict(width=W,height=H,items=out)
