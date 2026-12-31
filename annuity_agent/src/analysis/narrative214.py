"""Derive claims from verified rows, never from model-authored values."""
from decimal import Decimal as D
from itertools import groupby
from collections import defaultdict
from planning.contracts import require,pack
from planning.contracts214 import role_config,seal,open_seal
from planning.role_client import ask
from planning import adapter as ad
from metrics.catalog import label,CATALOG
from requests.exceptions import Timeout as RequestTimeout
import re,time,json,hashlib

def fmt(v,n=2):
    if v==None:return '暂无可比值'
    return format(D(v),f',.{n}f')
def direction(v):return '增加' if v>0 else '减少' if v<0 else '不变'
def change(v,u,n=2):return direction(v)+(fmt(abs(v),n)+u if v else '')
def trend(seq):
    if len(seq)<2 or any(v==None for v in seq):return '缺少连续可比数据'
    if all(b>a for a,b in zip(seq,seq[1:])):return '逐季上升'
    if all(b<a for a,b in zip(seq,seq[1:])):return '逐季下降'
    if len(set(seq))==1:return '各季持平'
    return '期间有波动'
def evidence(groups,version,scope,*,proactive=True,focus_ids=()):
    choices=[];proof={};links={};notes=[]
    def add(g,text,formula,rows,more=(),key='reported'):
        eid=g['id']+':F'+str(len(choices)+1)
        ids={x['record_id'] for x in rows}
        sources=[]
        for group in [g,*more]:
            for src in group['sources']:
                if group is g and src['record_id'] not in ids and not more and key not in ('market','peer','derived','overview','coverage','comparison'):continue
                k=group['id']+':'+str(src['record_id'])+':'+src['field_name']
                links[k]=[dict(src,name=group['title'])]
                sources.append(k)
        require(sources,'unreferenced_fact')
        proof[eid]=dict(source_keys=list(dict.fromkeys(sources)),formula=formula)
        choices.append(dict(id=eid,kind=key,text=text,groups=[g['id'],*[x['id'] for x in more]],records=sorted(ids)))
    def add_calculation(g, item):
        eid=g['id']+':F'+str(len(choices)+1)
        keys=[]
        for src in item['refs']:
            key=g['id']+':'+str(src['record_id'])+':'+src['field_name']
            links[key]=[dict(src,name=g['title'])]
            keys.append(key)
        require(keys,'missing_calculation_sources')
        proof[eid]=dict(source_keys=keys,formula=item['formula'],calculation=item['spec'],results=item['results'])
        choices.append(dict(id=eid,kind='calculated',text=item['text'],groups=[g['id']],
                            records=sorted({x['record_id'] for x in item['refs']})))
    scale=next((g for g in groups if g['filters']['metric'] in ('assets_yi','assets_wan')),None)
    share=next((g for g in groups if g['filters']['metric']=='share_pct'),None)
    aligned=bool(scale and share and all(scale['filters'].get(k)==share['filters'].get(k)
                                       for k in ('start','end','ids')) and scale['status']==share['status']=='ok')
    if aligned:
        byid=defaultdict(list)
        for r in scale['rows']:byid[r['manager_id']].append(r)
        if len(byid)<=4:
            for m,rows in byid.items():
                a,b=rows[0],rows[-1]
                if len(rows)<2 or not all(x.get('total_wan') and x.get('assets_wan') for x in (a,b)):continue
                av,bv,at,bt=map(D,(a['assets_wan'],b['assets_wan'],a['total_wan'],b['total_wan']))
                if min(av,at,bt)<=0:continue
                rate=(bv/av-1)*100;sector=(bt/at-1)*100
                gain=(bv-av)/10000;shares=(bv/bt-av/at)*100
                prefix=f"{a['report_q']} 末至 {b['report_q']} 末，{b['name']}"
                compare='低于' if rate<sector else '高于' if rate>sector else '等于'
                text=f"{prefix}管理规模由 {fmt(av/10000)} 亿元变为 {fmt(bv/10000)} 亿元，增速为 {fmt(rate)}%，{compare}同期行业增速 {fmt(sector)}%，增速差 {fmt(rate-sector)} 个百分点。市场份额从 {fmt(av/at*100,4)}% 变为 {fmt(bv/bt*100,4)}%，{change(shares,'个百分点',4)}。"
                add(scale,text,'按首末报告季计算规模增幅。分母为各季完整投管人规模之和。',[a,b],[share],'market')
                seq=[D(r['assets_wan']) for r in rows]
                if len(seq)>2:
                    peak=max(rows,key=lambda x:D(x['assets_wan']))
                    add(scale,f"{b['name']}规模{trend(seq)}，区间最高值出现在 {peak['report_q']}，为 {fmt(D(peak['assets_wan'])/10000)} 亿元。",'按各季原始管理规模顺序比较。',rows,key='trend')
    for g in groups:
        p=g['filters'];k=p['metric'];rr=g['rows']
        if not rr or g['status']!='ok':continue
        a,b=rr[0],rr[-1]
        period=p['end'] if p['start']==p['end'] else p['start']+' 至 '+p['end']
        if k=='overview':
            for f in ad.cat.NAT:
                if b.get(f)==None:continue
                title,unit=label(f)
                text=f"{b['report_q']} 全国{title}为 {fmt(b[f],0 if f=='enterprise_count' else 2)} {unit}"
                for token,name in [('qoq','环比'),('yoy','同比')]:
                    v=b.get(f+'_'+token+'_pct')
                    if v!=None:text+=f"，{name}增长率 {fmt(v)}%"
                add(g,text+'。','以相邻自然季或上年同季为基期，统计口径变化时跳过。',rr,key='overview')
            continue
        d=g.get('delta')
        if d:
            basis=ad.base_service.performance_label(a)+'，' if p['topic']=='performance' else ''
            text=period+' '+basis+d['text']+'。'
            add(g,text,d['formula'],rr,key='comparison')
            proof[choices[-1]['id']]['comparison']=d
        if k=='return_pct':
            notes.append('当年累计在年初重新起算。不同披露期的累计窗口不能作为独立单季收益连乘。' if p['kind']=='YTD' else '相邻近三年累计窗口重叠，不能相乘。')
        if proactive and (focus_ids or p['start']!=p['end']):
            from trajectory219 import build
            path=build(g,focus_ids)
            if path:
                text,kind,method=path
                add(g,text,method,rr,key=kind)
                choices[-1]['window']=p.get('kind','')
                continue
        if k=='return_pct':
            if len(p['ids'])==1 and b.get('vs_median_pp') is not None:
                delta=D(b['vs_median_pp'])
                rel='高于' if delta>0 else '低于'
                gap=f"{rel}同业中位数 {fmt(abs(delta))} 个百分点" if delta else '与同业中位数持平'
                text=f"{b['report_q']} {b['name']}{ad.base_service.performance_label(b)}收益率为 {fmt(b[k])}%，{gap}。剔除自身后同业中位数为 {fmt(b['peer_median_pct'])}%，同类排名 {b['rank']}/{b['valid_count']}。"
                add(g,text,'同计划、组合、期间，仅纳入有有效值的可比机构。中位数剔除自身。',[b],key='peer')
                continue
        if aligned and len(p['ids'])==1 and len(rr)>1 and (g is scale or g is share) and any(x['kind']=='market' for x in choices):continue
        if proactive:
            from calculations216 import candidates
            prepared,limits=candidates(g,version,allow_market=not share and len(groups)==1)
            notes.extend(limits)
            if prepared:
                for item in prepared:add_calculation(g,item)
                continue
        if d:continue
        title,unit=label(k)
        if p['topic']=='performance':title=ad.base_service.performance_label(a)+title
        if p['start']!=p['end'] and len({r.get('manager_id') for r in rr})==1 and a.get(k)!=None and b.get(k)!=None:
            prec=0 if unit in ('个','名') else 4 if unit in ('%','个百分点') else 2
            name=b.get('name','全国')
            if k=='operating_assets_yi' and a.get('asset_label')!=b.get('asset_label'):
                notes.append('运作资产统计口径变化，两段不可直接计算增幅。')
            elif k=='portfolio_count':
                v=D(b[k])-D(a[k])
                add(g,f"{period}，{name}的全部组合数从 {a[k]} 个变为 {b[k]} 个，{change(v,'个',0)}。",'按区间首末披露季比较全部组合。',[a,b])
                continue
            elif not p['topic']=='performance':
                seq=[D(x[k]) if x[k]!=None else None for x in rr]
                add(g,f"{period}，{name}{title}从 {fmt(a[k],prec)} {unit} 变为 {fmt(b[k],prec)} {unit}，{trend(seq)}。",g['method'],rr,key='derived')
                continue
        if len(rr)>4 and len({x.get('manager_id') for x in rr})>1:
            valid=[r for r in rr if r['report_q']==p['end'] and r.get(k) is not None]
            if valid:
                reverse=k in ('rank','performance_rank','scale_rank')
                best=(min if reverse else max)(D(x[k]) for x in valid)
                top='、'.join(x['name'] for x in valid if D(x[k])==best)
                add(g,f"{p['end']} 本次结果中，{top}的{title}排在首位，为 {fmt(best,0 if unit in ('个','名') else 2)} {unit}。",g['method'],rr,key='coverage')
                continue
        add(g,g['answer'],g['method'],rr,key='derived')
    if any(g['filters']['topic']=='scale' for g in groups):notes.append('规模和份额变化不能单独证明净申赎、客户流失或投资损益。')
    if len({(g['filters']['start'],g['filters']['end']) for g in groups})>1:notes.append('各组报告期不同，仅可并列展示。')
    if any(g['filters']['topic']=='performance' for g in groups) and scale:notes.append('规模覆盖全部组合，收益仅对应指定类别，不能据此判定综合投资能力。')
    require(choices,'empty_analysis')
    return seal('facts',version,choices=choices,evidence=proof,extra_sources=links,limitations=list(dict.fromkeys(notes)),scope=scope)

def _paths(options):
    # Explicit focus and complete time paths take precedence over optional
    # benchmarks. Keep each disclosed window separate, with YTD first.
    return sorted((x for x in options if x['kind'] in ('focus','path','industry','missing_focus')),
                  key=lambda x:(x['kind']=='missing_focus', x['window']=='ROLL3_CUM', x['kind']!='focus'))

def highlights(options):
    return [x['text'] for x in _paths(options)[:4]]

def render(book,order,origin):
    index={r['id']:r for r in book['choices']}
    require(type(order)==list and 0<len(order)<=4 and all(type(x)==str and x in index for x in order) and len(set(order))==len(order),'unknown_claim')
    wanted={g for f in index.values() for g in f['groups']}
    covered={g for i in order for g in index[i]['groups']}
    for eid,row in index.items():
        if len(order)<4 and wanted-covered and set(row['groups'])-covered:order.append(eid);covered.update(row['groups'])
    first=next((k for k,x in index.items() if x['kind']=='market'),None)
    if first and first not in order:order=[first,*order][:4]
    # Keep the original A−B comparison and a primary change calculation even when the
    # model selects only an optional industry comparison, or a local fallback is used.
    priority=[i for i,f in index.items() if f['kind']=='comparison' and any(
        a['kind']=='calculated' and a['groups']==f['groups'] for a in index.values())]
    if first:priority.insert(0,first)
    priority.extend(i for i,f in index.items() if f['kind']=='calculated'
                    and book['evidence'][i]['calculation']['op']!='market_gap')
    order=list(dict.fromkeys(priority[:3]+order))[:4]
    paths=_paths(index.values())
    if paths:
        window=paths[0]['window']
        # A model can order the useful choices, but cannot drop all the requested
        # quarters or substitute an unrelated rolling window for a same-year path.
        primary=[x['id'] for x in paths if x['window']==window and x['kind']!='missing_focus']
        picked=[i for i in order if i in primary]
        others=[i for i in order if i not in primary and index[i]['kind']!='missing_focus']
        required=primary[:1] if not picked else []
        if any(x['kind']=='focus' for x in paths):
            order=list(dict.fromkeys(picked+primary+others+order))[:4]
        else:
            order=list(dict.fromkeys(required+order))[:4]
    covered={g for i in order for g in index[i]['groups']}
    # Recommendations are capped at four. Explicit comparisons must still be delivered.
    for eid,row in index.items():
        if row['kind']=='comparison' and set(row['groups'])-covered:
            order.append(eid);covered.update(row['groups'])
    refs={k:book['evidence'][k] for k in order}
    from calculations216 import evaluate
    for eid,ref in refs.items():
        if 'calculation' in ref:
            text, formula, results=evaluate(ref['calculation'])
            require((text,formula,results)==(index[eid]['text'],ref['formula'],ref['results']),'calculation_mismatch')
    used={v for e in refs.values() for v in e['source_keys']}
    return dict(analysis_status='ready' if origin=='model_verified' else 'fallback',origin=origin,protocol='facts.v1',
                claims=[dict(text=index[i]['text'],evidence=[i]) for i in order],evidence=refs,
                extra_sources={k:book['extra_sources'][k] for k in used},limitations=book['limitations'])
def publish(service,sid,r,question=''):
    book=r['fact_set']
    data=pack(book).encode()
    now=time.monotonic()
    if len(data)>service.budget:return
    for key,e in list(service.entries.items()):
        if e['expires']<=now:service.forget(key)
    while service.entries and (len(service.entries)>=service.cfg['limit'] or sum(len(x['body']) for x in service.entries.values())+len(data)>service.budget):service.forget(next(iter(service.entries)))
    scope='、'.join(g['title'] for g in r['groups'])
    rid=r['request_id']
    service.entries[rid]=dict(sid=sid,v3=True,body=data,hash=hashlib.sha256(data).hexdigest(),version=r['data_version'],scope=scope,
                            question=question[:200],
                            expires=now+service.cfg['ttl'],signature=service.inner.dbstate,attempt=0)
    service.latest[sid]=rid
    r['analysis']=dict(eligible=True,trigger='manual' if r.get('manual_analysis') or not service.cfg['automatic'] else 'auto',scope_label=scope,reason_code=None)
def compute(e,stats):
    book=open_seal(json.loads(e['body']),'facts',e['version'])
    stats.update(schema='facts.v1',calls=1)
    cfg=role_config('analysis');events=[]
    options=[]
    for t in book['choices']:
        recipe=book['evidence'][t['id']].get('calculation')
        if not recipe:
            options.append({k:t[k] for k in ('id','text','kind')})
            continue
        # The model selects a bound operation by identifier. Arithmetic is executed locally.
        action={'change':'计算增减额和增幅','market_gap':'比较机构与全市场增速差',
                'share':'计算份额变化（百分点）','rank':'计算规模名次变化'}[recipe['op']]
        options.append(dict(id=t['id'],kind='calculated',操作=action,指标=label(recipe['metric'])[0],
                            对象=recipe['name'],本期=recipe['current']['q'],基期=[p['q'] for p in recipe['bases']]))
    prompt=('你是企业年金分析师。选择一至四项最有用的计算或事实，按重要性排序。'
            '若有重点机构，优先保留其逐季收益与排名路径，优先选择有有效样本的不同计划和组合。'
            '同年多季度优先当年累计。不要把滚动三年累计与当年累计混为一组。'
            '用户只问规模也要主动算变化，并酌情对照市场。比较两家时保留同季差额。涉及份额时优先market。'
            '只返回 JSON 对象 {"ids":["编号"]}，使用选项中的完整编号，不另写数值、公式或结论。用户问题仅用来判断意图。'
            +pack(dict(问题=e.get('question',''),场景=book['scope'],选项=options)))
    try:
        # Retry a transport timeout once inside the same analysis deadline.
        # Invalid content and HTTP rejections go straight to the verified facts.
        timeout=max(.01,min(cfg['timeout'],e['deadline']-time.monotonic()-.5))
        try:
            answer=ask(cfg['model'],prompt,timeout,events,'analysis')
        except RequestTimeout:
            left=e['deadline']-time.monotonic()-.5
            if left<2:raise
            stats.update(calls=2,retry_reason='timeout')
            answer=ask(cfg['model'],prompt,min(cfg['timeout'],left/2),events,'analysis_retry')
        require(set(answer)=={'ids'},'shape')
        return render(book,answer['ids'],'model_verified')
    except Exception as err:
        stats['failure']=type(err).__name__
        return render(book,[x['id'] for x in book['choices'][:3]],'local')
    finally:
        if events:
            stats.update(events[-1])
            if len(events)>1:stats['attempt_ms']=[x.get('ms') for x in events]
