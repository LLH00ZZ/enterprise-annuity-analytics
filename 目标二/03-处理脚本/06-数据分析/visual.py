"""可离线打开的试验页。仅嵌入本次公开事实、已核验短评和脱敏评分。"""
from cases import *
def generate(tag,rows,selected):
    dest=OUT/tag
    with closing(q.db24.connect(DB,True)) as db:
        db.execute('PRAGMA query_only=ON')
        trends=[]
        for r in q.overview(db)['items']:
            item=[r['report_q']]
            for k in ('accumulated_yi','enterprise_count','employee_wan'):
                item.append([r[k],r['qoq'][k]['pct'],r['yoy'][k]['pct'],r['qoq'][k]['delta']])
            trends.append(item)
        scale=q.scale(db,'2026Q3')
        sizes=[[x[k] for k in ('name','rank','assets_yi','delta_yi','share_pct','share_change_pp')] for x in scale['items']]
        p=q.performance(db,'2026Q3',category='EQ')
        perf=[[x[k] for k in ('name','rank','return_pct','sample_count','vs_median_pp')] for x in p['items']]
    evidence=read(dest/'evidence.json')
    model=next(r for r in rows if r['model']==selected)
    comments=[]
    for k in ('D1','D2','D3'):
        record=read(dest/selected/(k+'.json'))
        approved=next(e for e in model['detail'] if e['id']==k)['accepted']
        comments.append({'note':record.get('note') if approved else '未通过自动核对，隐藏本条解读。','data':evidence[k]['data']})
    scores=[{k:r[k] for k in ('model','ok','requests','status','score','topics','median','errors')} for r in rows]
    payload=compact(dict(model=selected,comments=comments,trends=trends,sizes=sizes,perf=perf,scores=scores,cr=evidence['D2']['data']['甲']['2026Q3招商份额变动_百分点']))
    text=(HERE/'template.html').read_text(encoding='utf8').replace('/*PAYLOAD*/',payload.replace('<','\\u003c'))
    (HERE/'三类分析与模型实测.html').write_text(text,encoding='utf8')
