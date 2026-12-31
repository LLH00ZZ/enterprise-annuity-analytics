"""One-quarter manager comparisons. Shared by web SVG and the report renderer."""
from decimal import Decimal as D, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP

BLUE = '#457AAC'
ORANGE = '#E66C22'
EMPHASIS = '#A9470D'
INK = '#182532'
MUTED = '#526475'
GRID = '#E1E9EF'


def ticks(values, integral=False):
    """A zero baseline and about four ticks, including signed and all-zero series."""
    lo, hi = min([D(0), *values]), max([D(0), *values])
    if lo == hi:
        return [D(0), D(1)]
    raw = (hi-lo) / 4
    power = D(10) ** raw.adjusted()
    step = next(power*n for n in (1, 2, D('2.5'), 5, 10) if power*n >= raw)
    if integral:
        step = step.to_integral_value(rounding=ROUND_CEILING)
    start = int((lo/step).to_integral_value(rounding=ROUND_FLOOR))
    end = int((hi/step).to_integral_value(rounding=ROUND_CEILING))
    return [step*i for i in range(start, end+1)]


def name_lines(name, slot):
    # Keep the legal suffixes legible without rotating Chinese text.
    if len(name)*16 <= slot-6:
        return [name]
    if len(name) == 5:
        return [name[:2], name[2:]] if name.endswith('养老金') else [name[:3], name[3:]]
    return [name[i:i+2] for i in range(0,len(name),2)]


def point_label(value, rounded, precision):
    if value is None:
        return '—'
    if rounded and abs(value) >= 1:
        return str(value.quantize(D(1), rounding=ROUND_HALF_UP))
    if value == 0:
        return '0'
    # Avoid labelling a small, valid non-zero return as zero.
    places = max(precision, -value.copy_abs().adjusted())
    return f'{value:.{places}f}'.rstrip('0').rstrip('.') if places else f'{value:.0f}'


def columns(c, text, line, rect, dot, hint):
    pp = c['points']
    n = len(pp)
    values = [D(str(t['value'])) if t['value'] is not None else None for t in pp]
    valid = [v for v in values if v is not None]
    whole = c['unit'] in ('个','名','家')
    rounded = n > 10 and c['unit'] in ('万元','亿元') and any(abs(v)>=100 for v in valid)
    places = 0 if whole else 4 if c['field']=='share_pct' and n <= 10 else 2
    labels = [point_label(v,rounded,places) for v in values]
    scale = ticks(valid,whole)
    tick_labels = [format(t,',f').rstrip('0').rstrip('.') if '.' in format(t,'f') else format(t,',f') for t in scale]
    left = max(65, 24+9*max(map(len,tick_labels)))
    step_min = max(47, 7+max(len(s) for s in labels)*8)
    width = max(860, left+20+n*step_min)
    slot = (width-left-20)/n
    bar = min(88,slot*.68)
    top, bottom = 100, 346
    low, high = scale[0],scale[-1]
    def y(v):
        return bottom-float((v-low)/(high-low))*(bottom-top)
    base = y(D(0))
    focus = set(c.get('focus_ids',()))
    names = [p['name'] for p in pp if p['actor'] in focus]
    split = [name_lines(p['name'],slot) for p in pp]
    name_y = bottom + (49 if low < 0 else 30)
    height = name_y+20*(max(map(len,split))-1)+17
    text(20,31,c['title']+'（'+c['unit']+'）',21,INK)
    text(width-20,31,c['periods'][0],18,MUTED,'end')
    infos = [c['basis'],f'{n} 家投管人']
    if len(valid)<n:
        infos.append(f'{len(valid)} 家有有效值，缺失以横线表示')
    if rounded:
        infos.append('柱顶数值取整')
    if c['rank']:
        infos.append('名次数值越小，排名越靠前')
    infos.extend(c['notes'])
    sub = '　·　'.join(filter(None,infos))
    text(20,60,sub,15,MUTED)
    if names:
        caption = '、'.join(names)
        if len(caption)>14 or len(caption)+len(sub)>47:
            caption = f'{len(names)} 家机构'
        text(width-20,60,'重点关注　'+caption,15,EMPHASIS,'end')
    for tick,label in zip(scale,tick_labels):
        pos = y(tick)
        line(left,pos,width-20,pos,'#AAB9C6' if tick==0 else GRID,1.3 if tick==0 else 1)
        text(left-11,pos+5,label,14,MUTED,'end')
    line(left,top,left,bottom,GRID)
    for i,(point,v,value,parts) in enumerate(zip(pp,values,labels,split)):
        x = left+(i+.5)*slot
        tip = hint(point)
        selected = point['actor'] in focus
        color = ORANGE if selected else BLUE
        ink = EMPHASIS if selected else INK
        if v is None:
            text(x,base-10,value,16,MUTED,'middle',tip)
        else:
            pos=y(v)
            if v==0:
                dot(x,base,color,tip,3.5)
            else:
                rect(x-bar/2,min(base,pos),bar,abs(base-pos),color,tip)
            fs = min(17 if n<=12 else 16, int((slot-4)/(.62*len(value))))
            text(x,pos+(20 if v<0 else -10),value,fs,ink,'middle',tip)
        for j,part in enumerate(parts):
            size=min(16,int((slot-4)/max(1,len(part))))
            text(x,name_y+20*j,part,size,ink,'middle',tip)
    return width,height
