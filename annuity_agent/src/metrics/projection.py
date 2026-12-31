"""Derived read-only index and field-level evidence independent from the v2 release cache."""
import json,hashlib,sqlite3,threading,os,statistics
from pathlib import Path
from decimal import Decimal as D
from functools import lru_cache
from contextlib import closing
from planning import adapter as ad
from planning.contracts import require,pack
from .catalog import *
C=ad.cat
ROOT=Path(__file__).resolve().parent
LOCK=threading.RLock()
def index_key(version):
    return hashlib.sha256((version+json.dumps(CATALOG,sort_keys=True)+C.digest(Path(__file__))+C.digest(ROOT/'catalog.py')).encode()).hexdigest()[:20]
def market(rows,roster):
    if set(rows)!=set(roster) or not roster or any(r.get('assets_wan') is None for r in rows.values()):return {}
    amounts=sorted((D(x['assets_wan']) for x in rows.values()),reverse=True)
    total=sum(amounts)
    if total<=0 or min(amounts)<0:return {}
    return dict(total=total,hhi=sum((x/total)**2 for x in amounts)*10000,**{'cr'+str(n)+'_pct':sum(amounts[:n])*100/total for n in (3,5,10) if len(rows)>=n})
def compute(db):
    result={}
    roster={}
    for q,m in db.execute('select report_q,manager_id from roster order by 1,2'):roster.setdefault(q,set()).add(m)
    for r in db.execute('select report_q,manager_id,record_id,assets_wan,portfolio_count from manager_scale order by report_q,manager_id'):
        q,m=r[:2]
        result.setdefault(q,dict(rows={}))['rows'][m]=dict(r)
    for q,part in result.items():
        part.update(market(part['rows'],roster[q]))
        require(part.get('total'),'incomplete_market')
        for r in part['rows'].values():
            r['rank']=1+sum(D(x['assets_wan'])>D(r['assets_wan']) for x in part['rows'].values())
    return result
def build(version,force=False):
    path=ROOT/'.cache'/('metrics-'+index_key(version)+'.json')
    with LOCK:
        if force or not path.exists():
            path.parent.mkdir(exist_ok=True)
            with closing(C.ro()) as db:markets=compute(db)
            # Serialize decimal values as base-10 text. The index can always be rebuilt.
            doc=json.loads(json.dumps(dict(version=version,catalog=CATALOG,quarters=markets),default=str,ensure_ascii=False))
            doc['hash']=hashlib.sha256(pack(doc).encode()).hexdigest()
            C.dump(path,doc)
            load.cache_clear()
        return path
@lru_cache(maxsize=3)
def load(version):
    path=build(version)
    doc=json.loads(path.read_text('utf8'))
    sha=doc.pop('hash')
    require(sha==hashlib.sha256(pack(doc).encode()).hexdigest() and doc['version']==version and doc['catalog']==CATALOG,'metric_index')
    return doc['quarters']
def f(value,n=6):
    if value is None:return None
    return format(D(value).quantize(D(1).scaleb(-n)),'f')
def change(a,b,t,t0):
    if not (a and b and t and t0):return {}
    now,old,total,base=map(D,(a['assets_wan'],b['assets_wan'],t,t0))
    n,n0=a['portfolio_count'],b['portfolio_count']
    delta=now-old
    industry=(total-base)*old/base
    share=now-total*old/base
    require(abs(industry+share-delta)<D('0.0000001'),'decomposition')
    count=n-n0 if n is not None and n0 is not None else None
    return dict(rank_gain=b['rank']-a['rank'],count_delta=count,count_growth_pct=f(D(count)*100/n0) if n0 and count is not None else None,
                period_gain_wan=f(delta,2),period_gain_pct=f(delta*100/old) if old>0 else None,
                period_share_pp=f(100*(now/total-old/base)),industry_effect_wan=f(industry,4),share_effect_wan=f(share,4))

def refs_for(p,rows,quarters):
    k=p['metric'];wanted=set()
    def market_refs(q):
        wanted.update((x['record_id'],'assets_wan') for x in quarters.get(q,{}).get('rows',{}).values())
    if p['topic']=='scale':
        for r in rows:
            q=r['report_q']
            if k in MARKET:market_refs(q)
            if k in CHANGE|INTERVAL|{'share_change_pp'}:
                base=baseline(p,q)
                if k in MARKET:market_refs(base)
                old=quarters.get(base,{}).get('rows',{}).get(r.get('manager_id'))
                if old:wanted.add((old['record_id'],'portfolio_count' if k.startswith('count_') else 'assets_wan'))
            if k.startswith('count_'):wanted.add((r['record_id'],'portfolio_count'))
    if k in ('return_pct','peer_median_pct','vs_median_pp','leading_pct','performance_rank'):
        with closing(C.ro(C.CACHE)) as db:
            wanted.update((r[0],'return_pct') for r in db.execute('SELECT record_id FROM v_manager_performance WHERE report_q BETWEEN ? AND ? AND plan_type=? AND portfolio_type=? AND return_kind=?',(p['start'],p['end'],p['plan'],p['category'],p['kind'])))
    if not wanted:return []
    result=[]
    with closing(C.ro(C.CACHE)) as db:
        for rid,field in sorted(wanted):
            r=db.execute('SELECT * FROM v_data_source WHERE record_id=? AND field_name=?',(rid,field)).fetchone()
            require(r is not None,'missing_proof')
            result.append(dict(r,report_q=r['report_id'].split('-')[-1],url=f'/api/source/{rid}/{field}'+(f"#page={r['page']}" if r['page'] else '')))
    return result
def baseline(p,q):
    if p['metric'] in INTERVAL or p.get('baseline')=='start':return p['start']
    return C.q.prev(q,4 if p.get('baseline')=='year' else 1)
def enrich(p,rows,quarters):
    k=p['metric']
    if k not in EXTRA:return rows
    result=[];stats={}
    for r in rows:
        q=r['report_q'];m=r.get('manager_id')
        if k in INDUSTRY:
            if result and result[-1]['report_q']==q:continue
            result.append(dict(report_q=q,record_id=r['record_id'],valid_count=r['valid_count'],**{k:f(quarters[q].get(k))}))
            continue
        x=dict(r)
        if k in ('performance_rank','scale_rank'):v=r['rank']
        elif k=='group_share_pct':
            members=p['ids'] or list(quarters[q]['rows'])
            amount=sum(D(quarters[q]['rows'][i]['assets_wan']) for i in members)
            x['group_total_wan']=str(amount)
            v=f(D(x['assets_wan'])*100/amount) if amount else None
        elif k=='annualized_pct':v=f(annualized(r))
        elif k=='leading_pct':
            tally=stats.setdefault(m,dict(ahead=0,tied=0,behind=0,missing=0))
            d=r['vs_median_pp']
            tally['missing' if d==None else 'ahead' if D(d)>0 else 'behind' if D(d)<0 else 'tied']+=1
            n=sum(tally.values())-tally['missing']
            v=f(D(tally['ahead'])*100/n) if n else None
            x.update(tally,comparable=n)
        else:
            base=baseline(p,q);x['baseline_q']=base
            b=quarters.get(base,{})
            v=change(quarters[q]['rows'][m],b.get('rows',{}).get(m),quarters[q]['total'],b.get('total')).get(k)
            x['base_record_id']=b.get('rows',{}).get(m,{}).get('record_id')
        x[k]=v
        if v==None:x['metric_reason']='缺少可比基期、有效样本或口径'
        result.append(x)
    if p.get('limit'):
        import itertools
        def take(rr):
            seq=sorted([r for r in rr if r.get(k) is not None],key=lambda r:((1 if p.get('asc') else -1)*D(r[k]),r['manager_id']))
            end=min(len(seq),p['limit'])
            if p.get('include_ties'):
                while end and end<len(seq) and D(seq[end][k])==D(seq[end-1][k]):end+=1
            return seq[:end]
        result=[r for _,rr in itertools.groupby(result,key=lambda r:r['report_q']) for r in take(rr)]
    return result
def enhance_group(g,p,base,ver):
    k=p['metric']
    if k not in EXTRA and k not in ('return_pct','peer_median_pct','vs_median_pp','share_change_pp'):return g
    quarters=load(ver)
    refs=refs_for(p,g['rows'],quarters)
    g['sources']=list({(r['record_id'],r['field_name']):r for r in g['sources']+refs}.values())
    if k not in EXTRA:return g
    from planning.executor import delta
    rows=enrich(p,g['rows'],quarters)
    if not rows:
        from intent import absent
        absent('没有该指标的有效数据。')
    v=CATALOG[k];title=v['label'];unit=v['unit']
    g.update(filters=p,title=title,rows=rows,method=v['formula'],delta=None)
    group_cols=['report_q']+([] if k in INDUSTRY else ['name'])+[k]
    if k in CHANGE|INTERVAL and k!='leading_pct':group_cols+=['baseline_q']
    if k=='leading_pct':group_cols+=['ahead','tied','behind','missing','comparable']
    if k in PERFORMANCE:group_cols+=['plan_type','portfolio_type','return_kind','return_pct_status']
    display=dict(baseline_q='基期',ahead='领先期数',tied='持平期数',behind='落后期数',missing='缺失期数',comparable='有效期数')
    g['columns']=[dict(key=fld,label=display.get(fld,label(fld)[0]),unit=label(fld)[1]) for fld in group_cols]
    g['valid']=sum(r[k] is not None for r in rows)
    g['status']='ok' if g['valid'] else 'no_data'
    g['delta']=delta(p,rows,g['comparisons'])
    shown=rows if len(rows)<=4 else [rows[0],rows[-1]]
    def summarize(r):
        value=(format(D(r[k]),',f')+' '+unit) if r[k]!=None else '暂无可比值'
        return ' '.join([r['report_q'],r.get('name','全市场'),title,value])
    g['answer']='。'.join(summarize(r) for r in shown)+'。'
    # The physical return check is retained for receipt validation only.
    if g['delta']:g['answer']+=g['delta']['text']+'。'
    if len(rows)>4:g['answer']+=f"共 {len(rows)} 条，完整结果见表格。"
    if k=='group_share_pct':
        g['answer']+='按选中机构的当季规模合计为分母。'+ '。'.join(q+' 合计 '+amount+' 万元' for q,amount in dict((r['report_q'],r['group_total_wan']) for r in rows).items())
    if k in ('industry_effect_wan','share_effect_wan'):g['warnings'].append('按市场规模与份额变化作算术拆解，无法据此识别资金流入流出。')
    if k=='leading_pct':g['warnings'].append('统计区间内可比披露期。相邻累计收益窗口可能重叠。')
    if k=='annualized_pct':g['warnings'].append('根据完整三年累计收益率推算年化。')
    return g
