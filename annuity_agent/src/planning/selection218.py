"""Derive fixed candidate lists before compiling the bounded v3 query."""
import re,operator
from decimal import Decimal as D
from .contracts import require
from intent import ask,absent,refuse
OPS={'超过':'>','大于':'>','高于':'>','低于':'<','小于':'<','少于':'<','不足':'<','多于':'>','至少':'>=','不低于':'>=','不少于':'>=','大于等于':'>=','至多':'<=','不超过':'<=','不高于':'<=','小于等于':'<=','等于':'=','达到':'>=','≥':'>=','≤':'<='}
TEST={'>':operator.gt,'>=':operator.ge,'<':operator.lt,'<=':operator.le,'=':operator.eq}
OP='|'.join(sorted([*OPS,*TEST],key=len,reverse=True))
N=r'(-?\d+(?:\.\d+)?)'
U=r'(亿元?|万元?|元|%|％|个|家|名)?'
def conditions(s):
    out=[]
    def add(m,v,u,op):
        prefix=s[:m.start()]
        names=re.findall('规模|份额|占比|组合数量|组合数|收益率|增速|名次|排名|样本数',prefix)
        field=names[-1] if names else ''
        if field in ('收益率','增速','排名','名次','样本数') or u in ('家','名'):
            refuse('该筛选条件需要指定可比口径。当前可按管理规模、市场份额或组合数筛选。')
        if u in ('%','％') or field in ('份额','占比'):k='share_pct'
        elif u=='个' or field.startswith('组合'):k='portfolio_count'
        elif u in ('亿','亿元','万','万元','元'):k='assets_wan'
        else:ask('请补充筛选值的单位，例如亿元、万元或个。',[],{'blocked':['unit']})
        factor={'亿':10000,'亿元':10000,'元':D('.0001')}.get(u,1)
        out.append(dict(metric=k,op=OPS.get(op,op),raw=v,unit=u,value=str(D(v)*factor),span=list(m.span())))
    rng=re.search(r'(?:在|介于|范围为|区间为)'+N+U+r'(?:至|到|和|~|—|-)'+N+U,s)
    if rng and not re.search(r'Q\d|年',rng[0],re.I) and (rng[2] or rng[4]):
        add(rng,rng[1],rng[2] or rng[4],'>' if re.search('不含下限|不含端点',s) else '>=')
        add(rng,rng[3],rng[4] or rng[2],'<' if re.search('不含上限|不含端点',s) else '<=')
    for m in re.finditer('('+OP+')'+N+U,s):
        if m[3]=='家' and '前' in s:continue
        add(m,m[2],m[3],m[1])
    for m in re.finditer(N+U+'(?:及)?(以上|以下)',s):
        add(m,m[1],m[2],'>=' if m[3]=='以上' else '<=')
    if len(out)>1 and '或' in s:refuse('请将“或”连接的多个范围拆开查询。')
    return out

def value(x,k,total):
    if k=='share_pct':return D(x['assets_wan'])*100/D(total)
    if k=='assets_yi':return D(x['assets_wan'])/10000
    return D(x[k]) if x.get(k)!=None else None

def choose(market,rule):
    rows=market['rows'];total=market['total']
    ids=rule['candidates'] or list(rows)
    require(set(ids)<=rows.keys(),'missing_actor')
    keep=[]
    for i in ids:
        for c in rule['conditions']:
            v=value(rows[i],c['metric'],total)
            if v is None or not TEST[c['op']](v,D(c['value'])):break
        else:keep.append(i)
    for stage in rule['stages']:
        def key(i):return value(rows[i],stage['metric'],total)
        keep=sorted((i for i in keep if key(i)!=None),key=lambda i:(key(i)*(1 if stage['asc'] else -1),i))
        n=stage['limit']
        if n and len(keep)>n:
            if stage['ties']:
                edge=key(keep[n-1])
                while n<len(keep) and key(keep[n])==edge:n+=1
            keep=keep[:n]
    return keep

def prepare(s,q,b,ids,ks,top,svc,tr):
    cond=tr.get('conditions',[])
    nested=bool(top and re.search('前.+(?:里|内|当中|之中|中|再).*(?:最少|最多|最大|最低|最小|最高)',s))
    if not (cond or (top and ids) or nested):return ids,ks,top
    if q!=b:ask('请先指定用于筛选名单的一个报告季，再回看这批机构的走势。',[],{'blocked':['period']})
    from metrics.projection import load
    allowed=('assets_yi','assets_wan','portfolio_count','share_pct')
    named=[k for k in ks if k in allowed]
    sort=named[0] if named else 'assets_yi'
    if cond and top:
        if re.search('规模(?:排名|排)?前',s):sort='assets_wan' if '万元' in s else 'assets_yi'
        elif re.search('组合数(?:量)?(?:排名|排)?前',s):sort='portfolio_count'
    if not named and not cond:refuse('该名单内排序暂支持管理规模、市场份额和组合数。')
    low=bool(re.search('最少|最低|最小|倒数|升序|从低到高|垫底',s))
    ties=bool(re.search('并列|前[一二三四五六七八九十0-9]+名',s))
    stages=[dict(metric=sort,asc=low and not nested,limit=top,ties=ties)]
    if nested:
        sort='portfolio_count' if re.search('组合数.*最',s) else 'assets_yi'
        stages.append(dict(metric=sort,asc=low,limit=1,ties=True))
        named=[sort]
    if cond and not named:named=['assets_yi' if cond[0]['metric']=='assets_wan' else cond[0]['metric']]
    rule=dict(candidates=ids,conditions=cond,stages=stages,q=q)
    market=load(svc.meta['version'])[q]
    chosen=choose(market,rule)
    if not chosen:absent('当季没有满足全部筛选条件的投管人。')
    rule.update(ids=chosen,version=svc.meta['version'],evidence=[market['rows'][i]['record_id'] for i in ids or market['rows']])
    tr['selection']=rule
    return chosen,named,None

def verify(groups,tr,version):
    rule=tr.get('selection')
    if not rule:return
    from metrics.projection import load
    market=load(version)[rule['q']]
    require(rule['version']==version and choose(market,rule)==rule['ids'],'selection_failed')
    for g in groups:
        require([r['manager_id'] for r in g['rows']]==rule['ids'],'scope_mismatch')
        require(all(r['record_id'] in rule['evidence'] and r['report_q']==rule['q'] for r in g['rows']),'scope_evidence')
def describe(r,tr):
    if r['status']!='ok' or not r.get('groups'):return
    parts=[]
    if tr.get('scope') and len(tr['scope']['ids'])>1 and not tr.get('reference'):
        sc=tr['scope']
        parts.append(f"在第 {sc['base'][1:]} 轮的 {len(sc['ids'])} 家机构中比较")
    if tr.get('selection'):
        rule=tr['selection'];r['selection']=rule
        fields={'assets_wan':'管理规模','portfolio_count':'组合数','share_pct':'市场份额'}
        parts.extend(f"{fields[c['metric']]} {c['op']} {c['raw']} {c['unit'] or ''}" for c in rule['conditions'])
        if rule['conditions']:parts.append(f"符合条件的机构共 {len(rule['ids'])} 家")
        if rule['stages'][-1]['limit']:parts.append('包含边界并列' if rule['stages'][-1]['ties'] else '同值按机构编号排序')
    if tr.get('dynamic'):
        g=r['groups'][0];last=None
        for q in g['quarters']:
            names=[x['name'] for x in g['rows'] if x['report_q']==q]
            line=q+'　'+'、'.join(names)
            if last:
                line+='。新进 '+('、'.join(x for x in names if x not in last) or '无')+'，退出 '+('、'.join(x for x in last if x not in names) or '无')
            parts.append(line);last=names
    if parts:r['answer']='。\n'.join(parts)+'。\n'+r['answer']
