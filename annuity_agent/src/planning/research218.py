"""Read-only, locally verified research lenses. No model arithmetic."""
import io,csv,time,json
from decimal import Decimal as D
from collections import Counter
from contextlib import closing
from flask import request,jsonify,abort,send_file
from . import adapter as ad
from .contracts import require
from metrics.projection import load
from metrics.catalog import CATALOG
from materials import decode
def calendar(meta,actors=()):
    result=[]
    with closing(ad.cat.ro()) as db:
        for q in meta['quarters']:
            roster=meta['rosters'][q]
            if actors:roster={m:roster.get(m,m) for m in actors}
            coverage={}
            for topic,table,cond,expected in [('national','national_snapshot','1',1),('scale','manager_scale','1',len(roster)),
                       ('YTD','performance',"return_kind='YTD'",len(roster)*6),('ROLL3_CUM','performance',"return_kind='ROLL3_CUM'",len(roster)*6)]:
                ids=Counter(r[0] for r in db.execute('select manager_id from '+table+' where report_q=? and '+cond,(q,)))
                missing=[]
                if topic=='national' and not ids:missing=['全国概况未入库']
                if topic!='national':
                    ids=Counter({m:ids[m] for m in roster})
                    available=set()
                    if topic!='scale' and any(v<6 for v in ids.values()):
                        available=set(tuple(r) for r in db.execute('select manager_id,plan_type,portfolio_type from performance where report_q=? and return_kind=?',(q,topic)))
                    for m,name in roster.items():
                        if topic=='scale':
                            if not ids[m]:missing.append(name+'（未取得规模记录）')
                        elif ids[m]<6:
                            actual={(i,j) for actor,i,j in available if actor==m}
                            gaps=[a+b for i,a in [('SINGLE','单一'),('COLLECTIVE','集合'),('OTHER','其他')] for j,b in [('FI','固收'),('EQ','含权')] if (i,j) not in actual]
                            missing.append(name+'（缺少已发布记录，'+'、'.join(gaps)+'）')
                coverage[topic]=dict(expected=expected,actual=sum(ids.values()),missing=missing,complete=sum(ids.values())==expected and not missing)
            result.append(dict(q=q,coverage=coverage))
    return {k:dict(latest=next((x['q'] for x in result[::-1] if x['coverage'][k]['actual']),None),
                    complete=next((x['q'] for x in result[::-1] if x['coverage'][k]['complete']),None),
                    periods=[dict(q=x['q'],**x['coverage'][k]) for x in result]) for k in result[0]['coverage']}
def research(meta,q,mode,ids,kind='YTD',plan='',category=''):
    quarters=load(meta['version']);idx=meta['quarters'].index(q)
    prev=meta['quarters'][idx-1] if idx else None
    def pick(d):
        if not d:return []
        a=quarters[d];di=meta['quarters'].index(d);old=quarters.get(meta['quarters'][di-1]) if di else None
        rows=[]
        for m,x in a['rows'].items():
            if ids and m not in ids:continue
            z=old and old['rows'].get(m)
            if not z and mode!='fixed':continue
            amt=D(x['assets_wan']);total=D(a['total'])
            if not amt.is_finite() or total<=0:continue
            row=dict(id=m,name=meta['rosters'][d][m],rank=x['rank'],assets=str(amt),share=str(amt*100/total),
                     denominator=str(total),record=x['record_id'],count=x['portfolio_count'],gap=None)
            if z and D(z['assets_wan'])>0:
                prior=D(z['assets_wan']);base=D(old['total']);growth=(amt/prior-1)*100
                industry=(total/base-1)*100;gap=growth-industry
                if mode=='dilution' and not (amt>prior and amt*base<prior*total):continue
                if mode=='rank' and not (z['rank']>x['rank'] and amt*base<prior*total):continue
                row.update(growth=str(growth),industry=str(industry),gap=str(gap),gain=z['rank']-x['rank'],
                           base_record=z['record_id'],base_assets=str(prior),base_total=str(base))
            elif mode!='fixed':continue
            rows.append(row)
        for x in rows:
            x['group_rank']=1+sum(D(r['assets'])>D(x['assets']) for r in rows)
            x['group_share']=str(D(x['assets'])*100/sum(D(r['assets']) for r in rows))
        return sorted(rows,key=lambda r:r['rank'] if mode=='fixed' else -D(r['gap']))
    rows=pick(q);old=pick(prev)
    current={x['name'] for x in rows};prior={x['name'] for x in old}
    with closing(ad.cat.ro()) as db:
        raw=[dict(r) for r in db.execute('select manager_id,plan_type,portfolio_type,return_kind,return_pct,return_pct_status,sample_count,record_id from performance where report_q=? and return_kind=?',(q,kind))
             if (not ids or r[0] in ids) and (not plan or r[1]==plan) and (not category or r[2]==category)]
    return dict(q=q,prev=prev,mode=mode,rows=rows,added=sorted(current-prior) if prev else [],removed=sorted(prior-current),
        coverage=dict(cells=len(raw),expected=(len(ids) or len(meta['rosters'][q]))*(1 if plan else 3)*(1 if category else 2),
            managers=len({r['manager_id'] for r in raw}),states=Counter(r['return_pct_status'] for r in raw),items=raw),
        version=meta['version'])
def detail(item,version):
    yield ['报告季','投管人','计划','组合','期间','指标','原精度数值','单位','状态或缺失原因','公式','记录编号','报告及字段','数据版本']
    for g in item['groups']:
        f=g['filters']
        for row in g['rows']:
            for k in ad.cat.NAT if f['metric']=='overview' else [f['metric']]:
                v=row.get(k);spec=CATALOG[k]
                links=['%s v%s %s 页%s 行%s 列%s'%(s['report_id'],s['version'],s['field_name'],s.get('page'),s.get('row_no'),s.get('col_no')) for s in g['sources'] if s['record_id']==row['record_id']]
                yield [row['report_q'],row.get('name','全国'),f.get('plan',''),f.get('category',''),f.get('kind',''),spec['label'],
                       '' if v is None else str(v),spec['unit'],'VALID' if v is not None else row.get('metric_reason') or row.get('return_pct_status') or row.get('reason') or '未披露',
                       spec['formula'],row['record_id'],' / '.join(links),version]
def download(rows,fmt):
    stream=io.BytesIO()
    if fmt=='csv':
        text=io.StringIO(newline='');w=csv.writer(text)
        for row in rows:w.writerow([("'"+v if isinstance(v,str) and v.startswith(('=','+','@')) else v) for v in row])
        stream.write(text.getvalue().encode('utf-8-sig'))
    else:
        from presentation import render
        import xlsxwriter
        with xlsxwriter.Workbook(stream,{'in_memory':True,'strings_to_formulas':False,'strings_to_urls':False}) as book:
            ws=book.add_worksheet('企业年金明细')
            title=book.add_format({'bold':True,'bg_color':'#E2EFEA'})
            ws.freeze_panes(1,2);ws.set_column(0,12,18);ws.set_column(9,9,48);ws.set_column(11,11,55)
            for i,row in enumerate(rows):ws.write_row(i,0,row,title if not i else None)
            ws.autofilter(0,0,i,12)
    stream.seek(0)
    return send_file(stream,as_attachment=True,download_name='annuity.'+fmt)
def install(app,core):
    @app.get('/api/calendar')
    def disclosure():
        if core.signature()!=core.dbstate:abort(409)
        ids=request.args.getlist('id')
        if len(set(ids))!=len(ids) or not set(ids)<=set(core.meta['rosters'][core.meta['quarters'][-1]]):abort(400)
        return jsonify(calendar(core.meta,ids))
    @app.post('/api/research')
    def view_research():
        if core.signature()!=core.dbstate:abort(409)
        o=request.get_json(silent=True)
        if type(o)!=dict or set(o)-{'q','mode','ids','kind','plan','category'}:abort(400)
        q=o.get('q');ids=o.get('ids',[])
        if type(q)!=str or q not in core.meta['quarters'] or o.get('mode') not in ('fixed','rank','dilution'):abort(400)
        if type(ids)!=list or not all(type(i)==str and i in core.meta['rosters'][q] for i in ids) or len(ids)!=len(set(ids)):abort(400)
        for k in ('kind','plan','category'):
            if o.get(k) and (type(o[k])!=str or o[k] not in ad.cat.DIM[k]):abort(400)
        if core.signature()!=core.dbstate:abort(409)
        return jsonify(research(core.meta,**dict(o,ids=ids)))
    @app.post('/api/star')
    def star():
        from materials import encode
        o=request.get_json()
        if set(o)!={'session_id','turn','expected_revision','facts'} or type(o['facts'])!=list or not all(type(v)==str for v in o['facts']):abort(400)
        with core.store.guard:
            m=core.store.sessions.get(o['session_id'])
            if not m or m.version!=core.signature() or m.until<=time.monotonic() or m.revision!=o['expected_revision'] or not hasattr(m,'materials'):abort(409)
            for ident,data in m.materials.entries.items():
                item=decode(data)
                if o['turn'] in item['turns']:
                    if not set(o['facts'])<={f['id'] for f in item['facts'].get('choices',[])}:abort(400)
                    item['starred']=list(dict.fromkeys(o['facts']))
                    m.materials.entries[ident]=encode(item)
                    return jsonify(facts=item['starred'])
        abort(410)
    @app.post('/api/detail')
    def get_detail():
        o=request.get_json()
        if set(o)!={'session_id','turn','format','expected_revision'} or o['format'] not in ('csv','xlsx'):abort(400)
        with core.store.guard:
            m=core.store.sessions.get(o['session_id'])
            if not m or m.version!=core.signature() or m.until<=time.monotonic() or m.revision!=o['expected_revision'] or not hasattr(m,'materials'):abort(409)
            for data in m.materials.entries.values():
                item=decode(data)
                if o['turn'] in item['turns']:return download(detail(item,m.materials.version),o['format'])
        abort(410)
