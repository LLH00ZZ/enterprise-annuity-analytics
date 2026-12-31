"""Bind chart dimensions to verified group rows. Never parse numbers out of text."""
from planning import adapter as ad
from planning.role_choices import select,TYPES
from metrics.catalog import CATALOG
from collections import defaultdict
from decimal import Decimal
import re,os
MISSING={'NO_SAMPLE':'无样本','NOT_DISCLOSED':'未披露','DASH':'原表横线','NOT_APPLICABLE':'不适用','NO_BASE':'缺基期','MISSING':'缺失'}
def qn(q):return int(q[:4])*4+int(q[-1])
def make(g,k,rid,view,focus_ids=()):
    p=g['filters'];spec=CATALOG[k];label=spec['label'];unit=spec['unit']
    fields=[ad.cat.DIM[key][p[key]] for key in ad.cat.DIM if key in p]
    seq=defaultdict(list)
    for r in g['rows']:
        seq[r.get('name') or ('全国' if p['topic']=='overview' else '行业')].append(r)
    points=[];periods=sorted(set(r['report_q'] for r in g['rows']))
    for name,rows in seq.items():
        prev=None
        for r in sorted(rows,key=lambda x:x['report_q']):
            q=r['report_q'];val=r.get(k)
            gap=(not prev or prev['value'] is None or val is None or qn(q)-qn(prev['q'])!=1 or
                 p.get('kind')=='YTD' and q.endswith('Q1') or
                 k=='operating_assets_yi' and q=='2022Q4')
            status=r.get(k+'_status') or r.get('reason') or ('VALID' if val!=None else 'MISSING')
            if val is None and status=='VALID':status='MISSING'
            loc=next((x for x in g['sources'] if x['record_id']==r['record_id'] and x['field_name']==k),None)
            if not loc:loc=next((x for x in g['sources'] if x['record_id']==r['record_id']),{})
            point=dict(q=q,name=name,actor=r.get('manager_id'),value=val,missing=MISSING.get(status,status) if val is None else '',
                       start=bool(gap),record=r['record_id'],report=loc.get('report_id','见明细'),url=loc.get('url',''),
                       sample=r.get('sample_count'),valid=r.get('valid_count'),peer=r.get('peer_median_pct') if k=='return_pct' else None,
                       period=' 至 '.join(str(x) for x in (r.get('period_start'),r.get('period_end')) if x))
            prev=point;points.append(point)
    n=len(seq);multi=len(periods)>1
    if not multi and not p['ids']:
        points.sort(key=lambda t:(t['value'] is None,Decimal(str(t['value'] or 0))*(1 if p.get('asc') or k.endswith('_rank') or k=='rank' else -1)))
    if not multi and n==1:kinds=['card','bar']
    elif not multi:kinds=['bar','horizontal','heat']
    elif n>6:kinds=['heat','bar']
    else:kinds=['line','bar','heat']
    if not multi or n<=6:kinds.append('dot')
    if not multi and n>1:kinds.append('rankbar')
    if n>=3:kinds.append('range')
    if multi and n<=6:kinds.append('slope')
    if multi and n>=2:kinds.append('facets')
    if view=='horizontal' and 'horizontal' not in kinds:view='bar'
    if view in kinds:kinds.insert(0,kinds.pop(kinds.index(view)))
    count=sum(t['value'] is not None for t in points)
    notes=[]
    if p.get('kind')=='YTD' and multi:notes.append('年初至季末，跨年断线')
    if k=='operating_assets_yi' and p['start']<'2022Q4'<=p['end']:notes.append('2022Q4 起统计口径变化')
    if k=='share_pct':notes.append('分母为当季全体投管人规模')
    if k=='return_pct' and n==1 and any(x['peer']!=None for x in points):notes.append('同业中位数剔除自身')
    actors={t['actor'] for t in points if t['actor']}
    return dict(id=g['id']+'-'+k,group=g['id'],result=rid,field=k,title=label,unit=unit,rank=k.endswith('_rank') or k=='rank',
                focus_ids=[mid for mid in focus_ids if mid in actors],
                basis=' · '.join(fields),periods=periods,names=list(dict.fromkeys(t['name'] for t in points)),notes=notes,
                points=points,valid=count,kind=kinds[0],kinds=kinds)
def paired(a,b):
    if len(a['periods'])!=1 or a['periods']!=b['periods'] or a['field']==b['field']:return
    if a['basis'] and b['basis'] and a['basis']!=b['basis']:return
    if a['rank'] or b['rank']:return
    index={(t['actor'],t['q']):t for t in a['points'] if t['actor']}
    pairs=[]
    for y in b['points']:
        x=index.get((y['actor'],y['q']))
        if x and x['value']!=None and y['value']!=None:pairs.append(dict(y,x=x['value'],xrecord=x['record']))
    if len(pairs)<2:return
    return dict(b,id=a['id']+'__'+b['id'],xgroup=a['group'],points=pairs,kind='scatter',kinds=['scatter'],
                title=a['title']+' × '+b['title'],xunit=a['unit'],xtitle=a['title'],valid=len(pairs),
                notes=['同季同机构匹配，不推断因果'],basis=b['basis'] or a['basis'])
# The view is only a preference. Availability is determined by the verified rows.
def preferred_view(s):
    for pattern,view in (
        ('分面折线|分面图|各自的走势|每家.{0,5}(?:单独|一张|一个)|分别画.*小图','facets'),
        ('横向条形|横条|横向柱|水平条形|横排条形','horizontal'),('柱状|柱形|竖柱','bar'),
        ('排序点图|排序条形|排名图|排行图','rankbar'),
        ('首尾对照|首尾对比图|哑铃图','slope'),('分布区间|区间图|极差图','range'),
        ('散点图','scatter'),('点图|点状图','dot'),('数值卡|数字卡','card'),
        ('条形','horizontal'),('折线','line'),('热力','heat')):
        if re.search(pattern,s):return view
    return 'auto'

def bind(groups,rid,s,panel,tr,events):
    view=panel['view'] if panel else preferred_view(s)
    if view=='auto' and not panel:view=tr.get('model_view',tr.get('prior_view',view))
    tr['requested_view']=view
    out=[]
    for g in groups:
        if not g['rows'] or g['status']=='error':continue
        k=g['filters']['metric']
        for field in (ad.cat.NAT if k=='overview' else [k]):
            prior=tr.get('prior_kinds',{}).get(g['id']+'-'+field,view)
            out.append(make(g,field,rid,prior,tr.get('focus_ids',())))
    relation=paired(*out) if len(out)==2 else None
    if relation and (view=='scatter' or view=='auto' and not panel and re.search('相关|关联|关系|散点|越大',s)):out.insert(0,relation)
    if view=='scatter' and not relation:tr['incompatible']=True
    if out and not panel and view=='auto' and re.search('最合适的图|什么图|选个图|选图|相关|关联|关系',s) and os.getenv('ANNUITY_CHART_MODEL','1')!='0':
        options=out[0]['kinds'] if len(out)==1 else ['small']+(['scatter'] if relation else [])
        default='scatter' if relation and out[0] is relation else options[0]
        result=select('chart',s,{k:TYPES[k] for k in options},[x['title'] for x in out],default,events)
        tr['chart_choice']=result
        if len(out)==1:out[0]['kind']=result
        if result=='small' and out[0] is relation:out=out[1:]
    return out
