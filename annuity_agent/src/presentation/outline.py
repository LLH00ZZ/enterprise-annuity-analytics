"""The editor can change emphasis, never the set of reportable observations."""
from planning.contracts import require,pack
from planning.memory import digest
from planning.role_choices import select
from metrics.catalog import CATALOG
from charts.draw import fmt
from materials import displayed
from decimal import Decimal
import os,re

def pieces(seq,n):
    for i in range(0,len(seq),n):yield seq[i:i+n]
def panels(c):
    if c['kind'] in ('rankbar','dot'):
        from charts.variants import rank_points,dot_points
        ordered=(rank_points if c['kind']=='rankbar' else dot_points)(c)
        for pp in pieces(ordered,8):
            yield dict(c,points=pp,names=list(dict.fromkeys(t['name'] for t in pp)),
                       peer_visible=c.get('peer_visible',True) and len(c['names'])==1,
                       periods=sorted({t['q'] for t in pp}))
    elif c['kind']=='facets':
        for names in pieces(c['names'],4):
            yield dict(c,points=[p for p in c['points'] if p['name'] in names],names=names)
    elif c['kind']=='range':
        for qs in pieces(c['periods'],8):
            yield dict(c,points=[p for p in c['points'] if p['q'] in qs],periods=qs)
    elif c['kind']=='bar' and 'horizontal' in c['kinds']:
        # The full set shares one axis, matching the web view and exported SVG.
        yield c
    elif c['kind'] in ('bar','horizontal'):
        for pp in pieces(c['points'],9):
            yield dict(c,points=pp,names=list(dict.fromkeys(t['name'] for t in pp)),periods=sorted({t['q'] for t in pp}))
    elif c['kind']=='heat':
        for names in pieces(c['names'],8):
            for qs in pieces(c['periods'],8):
                yield dict(c,points=[t for t in c['points'] if t['name'] in names and t['q'] in qs],periods=qs,names=names)
    else:yield c
def summary(c):
    pp=c['points'];unit=c['unit'];a,b=pp[0],pp[-1]
    def value(t):return t['missing'] or fmt(t['value'],4 if c['field']=='share_pct' else 2)+unit
    if len(c['names'])==1:
        if len(pp)==1:return b['q']+' '+b['name']+'的'+c['title']+'为 '+value(b)+'。'
        line=f"{a['q']} 至 {b['q']}，{a['name']}的{c['title']}从 {value(a)} 变为 {value(b)}。"
        if c['field'] in ('assets_yi','portfolio_count','assets_wan') and a['value']!=None and b['value']!=None:
            delta=Decimal(str(b['value']))-Decimal(str(a['value']))
            line+=('净增 ' if delta>=0 else '净减 ')+fmt(abs(delta))+unit+'。'
        return line
    if len(c['periods'])==1 and len(pp)<=3:return '，'.join(t['name']+' '+value(t) for t in pp)+'。'
    return '本页展示 '+str(len(c['names']))+' 家机构。'+str(sum(t['value']!=None for t in pp))+' 个有效观测，缺失记录不作零值处理。'
def fact_order(fact,used):
    # The requested two-manager difference takes precedence over incidental changes.
    kind=fact['kind']
    priority={'comparison':0,'market':1,'calculated':2,'peer':3}
    return priority.get(kind,4),fact['id'] not in used

def fact_sources(facts,selected):
    """The base quarter for a calculated fact may be outside the drawn series."""
    if not selected:return '',[],None
    proof=facts['evidence'][selected['id']]
    extra=facts.get('extra_sources',{})
    keys=proof['source_keys']
    calc=proof.get('calculation')
    if selected['kind']=='calculated':
        from calculations216 import evaluate
        require(calc and proof.get('formula') and all(extra.get(k) for k in keys),'calculation_source')
        require(evaluate(calc)==(selected['text'],proof['formula'],proof['results']),'calculation_mismatch')
    return proof.get('formula',''),[s for k in keys for s in extra.get(k,[])],calc

def make(book,online,events,preview=False):
    items=book['items'];require(book['checksum']==digest(items) and items,'snapshot')
    topics={};sources={};names=set();range_q=set();notes=[];overview=[]
    for row in items:
        gs={g['id']:g for g in row['groups']}
        names.update(row['actors'])
        facts=row['facts'].get('choices',[])
        used={eid for x in row['analyses'].values() for claim in x['claims'] for eid in claim['evidence']}
        for f in facts:
            require(f['groups'] and row['facts']['evidence'][f['id']]['source_keys'],'unreferenced')
        facts=sorted(facts,key=lambda f:(f['id'] not in row.get('starred',[]),fact_order(f,used)))
        notes.extend(row['facts'].get('limitations',[]))
        charts=row['charts']
        require(charts,'chart_missing')
        consolidated=set()
        overview_charts=set()
        if row.get('return_overview'):
            from .overview215 import checked,add
            records=checked(row['groups'],row['return_overview'],charts)
            consolidated={r['group'] for r in records}
            overview_charts={c['id'] for c in charts if c['group'] in consolidated and displayed(c) and gs[c['group']]['valid']}
            range_q.update(r['report_q'] for r in records)
            notes.append('当年累计与近三年累计的时间跨度不同，不能跨口径合计或直接连乘。')
            if not overview_charts:add(topics,row,gs,book,records,loc)
        for g in gs.values():
            require((g['status']=='ok' or g['id'] in consolidated) and g['sources'],'incomplete')
            for s in g['sources']:sources[s['report_id']]=s['version']
        for c in charts:
            g=gs[c['group']];key=c['field'];p=g['filters']
            if key=='peer_median_pct' and any(x['field']=='return_pct' and x.get('peer_visible',True) and x['basis']==c['basis'] and len(x['names'])==1 and x['periods']==c['periods'] and x['names']==c['names'] and x['kind'] in ('line','card') and [t['peer'] for t in x['points']]==[t['value'] for t in c['points']] for x in charts):continue
            require(c['unit']==CATALOG[key]['unit'],'unit')
            index={r['record_id']:r for r in g['rows']}
            for t in c['points']:
                r=index[t['record']]
                require(t['q']==r['report_q'] and t['value']==r.get(key) and t['actor']==r.get('manager_id'),'point')
                if key=='return_pct':require(t['peer']==r.get('peer_median_pct'),'peer')
                if 'xrecord' in t:
                    other=gs[c['xgroup']]
                    require(any(z['record_id']==t['xrecord'] and z['report_q']==t['q'] and z['manager_id']==t['actor'] and z[other['filters']['metric']]==t['x'] for z in other['rows']),'pair')
            if c['group'] in consolidated and c['kind']!='scatter' and c['id'] not in overview_charts:continue
            range_q.update(c['periods'])
            candidate=[f for f in facts if g['id'] in f['groups'] and (f['kind']!='market' or key=='share_pct') and (f['kind']!='trend' or key!='assets_yi')]
            if p['metric']=='overview':candidate=[f for f in candidate if c['title'] in f['text']]
            selected=next((f for f in candidate if len(f['text'])<=142),None)
            claim=selected['text'] if selected else summary(c)
            if c['kind']=='scatter':claim='仅显示同一机构、同一报告季的有效配对。相关关系不能用作因果判断。';selected=None
            origin=[g]
            if c.get('xgroup'):origin.append(gs[c['xgroup']])
            if selected:origin.extend(gs[k] for k in selected['groups'])
            formula,extra,calc=fact_sources(row['facts'],selected)
            for s in extra:sources[s['report_id']]=s['version']
            refs=sorted({loc(s) for group in origin for s in group['sources']}|{loc(s) for s in extra})
            topic=row['turn']+'_'+c['id']
            prefix=book['journal']+'/'+book['data_version']+'/'+row['turn']+'/'+g['id']
            ref=prefix+'/'+(selected['id'] if selected else 'rows')
            method='\n'.join(dict.fromkeys(filter(None,(g['method'],formula))))
            detail=dict(ref=ref,method=method,turns=row['turns'],chart=c['id'],sources=refs,limits=row['facts'].get('limitations',[]))
            if calc and c['kind']=='card' and calc['op'] in ('change','share','rank'):
                now=calc['current'];point=c['points'][0]
                tolerance=Decimal('.00000051') if key=='share_pct' else 0
                require(calc['metric']==key and now['q']==point['q'] and abs(Decimal(now['value'])-Decimal(point['value']))<=tolerance,'calculation_point')
                detail['comparables']=sorted([*calc['bases'],now],key=lambda x:x['q'])
            topics[topic]=dict(label=c['title'],claim=claim,chart=c,ref=detail,group=g['id'],turn=row['turn'])
            if selected and selected['kind'] in ('market','peer','calculated','comparison'):overview.append(claim)
        # Put displayed charts before their supporting tables in this turn.
        if overview_charts:add(topics,row,gs,book,records,loc)
    require(topics and range_q,'empty')
    first=next(iter(topics))
    if online and not book.get('ordered') and os.getenv('ANNUITY_DECK_MODEL','1')!='0':
        first=select('deck','突出本次分析的主要变化及其比较基准',{k:t['label'] for k,t in topics.items()},dict(轮数=book['summary']['count']),first,events)
    order=[first]+[t for t in topics if t!=first]
    pages=[]
    for k in order:
        t=topics[k]
        if 'pages' in t:
            pages.extend(t['pages'])
            continue
        for c in panels(t['chart']):
            page=dict(t,chart=c)
            if len(c['points'])<len(t['chart']['points']):
                page['claim']=summary(c)
                ids={str(pt[k]) for pt in c['points'] for k in ('record','xrecord') if k in pt}
                refs=t['ref']['sources']
                visible=[v for v in refs if v.rsplit('record_id',1)[-1] in ids]
                deps=[]
                if c['field'] in ('share_pct','scale_rank','performance_rank','peer_median_pct','vs_median_pp','return_pct','rank_gain','share_change_pp','qoq_pct','yoy_pct'):
                    group=next(g for it in items if it['turn']==t['turn'] for g in it['groups'] if g['id']==t['group'])
                    deps=[loc(src) for src in group['sources'] if loc(src) not in visible and src.get('report_q') in c['periods']]
                page['ref']=dict(t['ref'],sources=visible+['计算依据 '+v for v in deps],ref=t['ref']['ref'].rsplit('/',1)[0]+'/rows')
                require(visible,'missing_page_sources')
            pages.append(page)
    require(preview or len(pages)<=48,'too_many')
    subject='、'.join(sorted(names)) if 0<len(names)<=2 and all(g['filters']['topic']!='overview' for it in items for g in it['groups']) else ''
    return dict(pages=pages,subject=subject,range=[min(range_q),max(range_q)],brief=overview[:2] or [pages[0]['claim']],
                version=book['data_version'],sources=sources,limits=list(dict.fromkeys(notes)),summary=book['summary'])
def loc(s):
    return s['report_id']+' v'+str(s['version'])+' '+s['field_name']+' '+' '.join(k+str(s[k]) for k in ('page','table_no','row_no','col_no','record_id') if s.get(k)!=None)
