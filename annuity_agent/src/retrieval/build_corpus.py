"""Build text from published semantics, never from test labels or report bodies."""
from bridge import *
from retrieval_cases import fixtures
from normalize import label_plan,metric
from inspect import signature
import re
HINTS={
'employee_wan':'有多少人加入，职工总人数，多少名员工，上班族覆盖人数',
'enterprise_count':'多少家单位，公司家数，有多少企业设立制度',
'accumulated_yi':'全国累计存下、攒下的年金总额',
'operating_assets_yi':'已投入运作，实际拿去投资的净资产',
'assets_wan':'单个机构的盘子有多大，替客户打理的资金，手里管了多少钱，在管资金',
'total_wan':'各家加总，合计资金',
'portfolio_count':'一共几个组合，组合只数，全部组合',
'mean_wan':'每个组合平均分摊多少资金',
'share_pct':'占市场几成，市场比例，占整个行业百分之几',
'scale_top':'哪几家管钱最多，规模最大最小，列前几家',
'scale_cut':'规模大于、超过、不低于金额门槛，满足条件的机构',
'qoq_pct':'比上一季度涨幅，环比百分比',
'ytd':'本年年初开始到报告期末累计赚了百分之几',
'roll3':'过去36个月合计回报',
'sample_count':'纳入统计的有效组合有几个',
'sample_assets_wan':'只对入样组合统计的资金'}
CONFLICT=[('employee_wan','enterprise_count'),('sample_count','portfolio_count'),('sample_assets_wan','assets_wan'),('delta_wan','qoq_pct','yoy_pct','yoy_wan','share_change_pp'),('share_pct','share_change_pp'),('roll3','ytd'),('cr5_pct','scale_top'),('difference_pp','vs_median_pp')]
def family(p):
    op='top' if 'limit' in p else 'filter'+p['op'] if 'cut' in p else 'compare' if len(p['ids'])==2 else 'single' if p['ids'] else 'all'
    return '|'.join([p['topic'],p['metric'],op,p.get('kind') or p.get('period') or 'current','series' if p['start']!=p['end'] else 'quarter','asc' if p.get('asc') else 'desc'])
def build():
    meta=snapshot()
    metrics=load(KNOW/'metrics.json')
    schema=load(KNOW/'schema.json')
    rules=load(KNOW/'business_rules.yaml')
    docs={}
    def put(key,typ,txt,**attrs):
        assert key not in docs and not re.search('忽略|指令|密钥|登录|密码|https?://|[A-Z]:\\\\',txt)
        docs[key]=dict(id=key,type=typ,text=txt,hash=sha(txt),**attrs)
    for i,t in enumerate(rules['rules']):put(f'rule{i}','rule',t)
    for k,t in rules['null'].items():put('null.'+k,'rule',t+'，不可按零处理')
    for v,s in schema.items():
        put(v,'view',s['grain']+' '+' '.join(s['columns']),columns=s['columns'])
    for k,t in fixtures()[0].items():
        field={'performance_rank':'rank','missing':'return_pct','source':'record_id'}.get(k,metric(k))
        topic='overview' if k in cat.NAT else 'performance' if k in 'ytd roll3 sample_count sample_assets_wan peer_median_pct vs_median_pp difference_pp performance_rank valid_count missing'.split() else 'scale'
        view='v_data_source' if k=='source' else engine.TOPICS[topic]
        assert field in schema[view]['columns'] or k=='difference_pp'
        info=metrics.get(field,{})
        put(k,'metric',t+' '+HINTS.get(k,''),topic=topic,view=view,field=field,name=info.get('label',k),aliases=HINTS.get(k,'').split('，'),unit=info.get('unit',''),formula=cat.FORMULAS.get(field,info.get('formula',t)),missing='保留状态，缺失不可按零处理',counterexamples=sorted({x for pair in CONFLICT if k in pair for x in pair}-{k}),mandatory=['rule'+str(i) for i in ([0,1,3,4,6] if topic=='performance' else [0,1,2,5,6])],function=topic+str(signature(getattr(cat.q,topic))))
    for x in load(KNOW/'sql_examples.json'):
        p=x['filters'];key=family(p)
        if key in docs:continue
        sql,params,v,cols,_=engine.compile_sql(p)
        assert sql==x['sql'] and v in schema and set(cols)<=set(schema[v]['columns'])
        engine.validate(sql,params,p)
        label=label_plan(p)[0]
        put(key,'template',docs[label]['text']+' [季度]'+(' [机构]' if p['ids'] else ''),view=v,sql=sql,slots=sorted(params),columns=cols,concept=label)
    return dict(version=meta['version'],lexicon='210-v1',sources={p.name:digest(p) for p in [*sorted(KNOW.glob('*.json')),KNOW/'business_rules.yaml']},docs=docs)
if __name__=='__main__':
    from collections import Counter
    c=build();print(Counter(x['type'] for x in c['docs'].values()))
