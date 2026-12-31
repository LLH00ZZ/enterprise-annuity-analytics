"""Small multiples with independent scales, using the original gap flags."""
from .draw import fmt, extent, INK, GREY, FAINT, COLORS, NEG


def facets(spec):
    names, periods = spec['names'], spec['periods']
    by_key = {(point['name'], point['q']): point for point in spec['points']}
    out = []
    width, row_h = 912, 162
    height = 85 + row_h*((len(names)+1)//2)
    def text(x,y,label,size=14,fill=GREY,anchor='start',tip=''):
        out.append(['text', x,y, str(label),size,fill,anchor,tip])
    def line(x,y,X,Y,c=FAINT,w=1):
        out.append(['line', x,y,X,Y,c,w])
    text(18,29, spec['title']+'（'+spec['unit']+'）',19,INK)
    text(width-16,29, periods[0]+' — '+periods[-1],15,GREY,'end')
    text(18,55,'  /  '.join(filter(None,[spec['basis'],'各图纵轴独立，空缺及口径变化处断线',*spec['notes']])),13)
    places = 4 if spec['field']=='share_pct' else 2
    for i,name in enumerate(names):
        x, y = 20 + 452*(i%2), 82 + row_h*(i//2)
        series = [by_key.get((name,q)) for q in periods]
        values = [float(t['value']) for t in series if t and t['value'] is not None]
        low, high = extent(values)
        if spec['rank']:low,high=high,low
        text(x,y+8,name,16,INK)
        last = series[-1]
        end = (fmt(last['value'],places)+spec['unit'] if last['value'] is not None else last['missing']) if last else '无记录'
        text(x+414,y+8,periods[-1]+'   '+end,14,INK,'end')
        for dy in (24,108):line(x,y+dy,x+414,y+dy)
        def Y(v):return y+108-84*(v-low)/(high-low)
        if min(low,high)<0<max(low,high):line(x,Y(0),x+414,Y(0),'#b0bfc8')
        prev = None
        for j,(q,t) in enumerate(zip(periods,series)):
            X=x+6+402*j/max(1,len(periods)-1)
            if not t or t['value'] is None:
                prev=None
                text(X,y+75,'缺',12,NEG,'middle',q+' '+(t['missing'] if t else '无记录'))
                continue
            py=Y(float(t['value']))
            if prev and not t['start']:line(*prev,X,py,COLORS[0],2)
            label=' · '.join([name,q,fmt(t['value'],places)+spec['unit'],str(t['report'])])
            out.append(['circle',X,py,3.5,COLORS[0],label])
            prev=(X,py)
        text(x,y+131,periods[0],13)
        text(x+414,y+131,periods[-1],13,GREY,'end')
        if values:
            label=fmt(min(values),places)+' 至 '+fmt(max(values),places)
            text(x+207,y+131,label,12,GREY,'middle')
        else:
            text(x+207,y+131,'无有效值',13,GREY,'middle')
    return dict(width=width,height=height,items=out)
