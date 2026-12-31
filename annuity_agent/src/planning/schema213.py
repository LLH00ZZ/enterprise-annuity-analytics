"""Typed compact transport. Local schema expands shared scopes into bound targets."""
from .contracts import require,pack,decode,graph
from . import adapter as ad
import re
NAT={'enterprise_count','employee_wan','accumulated_yi','operating_assets_yi','overview'}
# Scale rank is supplied with the asset rows, not a fourth independent query.
MANAGER_OVERVIEW=('assets_yi','share_pct','portfolio_count')
PERF={'return_pct','sample_count','sample_assets_wan','peer_median_pct','vs_median_pp'}
SCALE=set('assets_wan assets_yi portfolio_count share_pct mean_wan delta_wan qoq_pct yoy_pct yoy_wan share_change_pp cr5_pct total_wan'.split())
MATRIX={k:dict(topic='overview' if k in NAT else 'performance' if k in PERF else 'scale',
        label=ad.cat.LABELS.get(k,('全国概况',''))[0],unit=ad.cat.LABELS.get(k,('',''))[1],
        grain='national' if k in NAT or k in ('total_wan','cr5_pct') else 'manager',
        basis=k in PERF,formula=ad.cat.FORMULAS.get(k,'')) for k in sorted(NAT|PERF|SCALE)}
ROUTES='query retrieve clarify knowledge source visualize reuse boundary chat cancel'.split()
OPS='new keep replace add remove only reorder compare all resume'.split()
ORIGINS='input history choice catalog retrieval derived'.split()
BASIS=[['SINGLE','COLLECTIVE','OTHER'],['FI','EQ'],['YTD','ROLL3_CUM']]
SCHEMA={'$schema':'https://json-schema.org/draft/2020-12/schema','title':'plan.proposal.v2.compact','type':'object','additionalProperties':False,
 'required':['route','base','op','ids','time','metrics'],
 'properties':dict(route={'enum':ROUTES},base={'type':'string','pattern':'^(t[0-9]+)?$'},op={'enum':OPS},
    ids={'type':'array','items':{'type':'string','pattern':'^M[0-9]{2}$'},'uniqueItems':True,'maxItems':22},
    time={'type':'string','pattern':r'^(|latest|yearend|[+-][0-9]{1,2}|20[0-9]{2}Q[1-4](:20[0-9]{2}Q[1-4])?)$'},
    metrics={'type':'array','items':{'enum':list(MATRIX)},'maxItems':8,'uniqueItems':True},
    basis={'type':'array','prefixItems':[{'enum':['']+a} for a in BASIS],'minItems':3,'maxItems':3},
    view={'enum':['bar','line','table']},quote={'type':'string','maxLength':360},missing={'enum':['actor','period','metric','basis','denominator','reference','scope']},
    group={'type':'integer','minimum':1,'maximum':8},row={'type':'integer','minimum':1,'maximum':500},
    top={'type':'integer','minimum':1,'maximum':22},asc={'type':'boolean'},relative={'type':'boolean'},dependent={'type':'boolean'},
    negative={'type':'boolean'},removed={'type':'array','uniqueItems':True,'items':{'type':'string','pattern':'^M[0-9]{2}$'}},
    excluded={'type':'array','uniqueItems':True,'items':{'enum':list(MATRIX)}},
    periods={'type':'array','items':{'type':'string','pattern':'^20[0-9]{2}Q[1-4]$'},'minItems':2,'maxItems':2})}
def check(v,rule,k):
    if 'enum' in rule:require(type(v)==str and v in rule['enum'],k)
    t=rule.get('type')
    if t=='array':
        require(type(v)==list and rule.get('minItems',0)<=len(v)<=rule.get('maxItems',22),k)
        for i,x in enumerate(v):check(x,rule['prefixItems'][i] if 'prefixItems' in rule else rule['items'],k)
        if rule.get('uniqueItems'):require(len(set(v))==len(v),k)
    if t=='string':
        require(type(v)==str and len(v)<=rule.get('maxLength',360),k)
        if 'pattern' in rule:require(re.fullmatch(rule['pattern'],v),k)
    if t=='integer':require(type(v)==int and rule['minimum']<=v<=rule['maximum'],k)
    if t=='boolean':require(type(v)==bool,k)
def parse(o,text,history):
    o=decode(pack(o))
    # Omitted optional dimensions may be serialized as empty by the gateway.
    for k in ('basis','missing','quote','view','group','periods','row','top'):
        if k in o and o[k] in (None,'',[]):o.pop(k)
    require(set(SCHEMA['required'])<=o.keys()<=SCHEMA['properties'].keys(),'keys')
    for k,v in o.items():check(v,SCHEMA['properties'][k],k)
    require(not o['base'] or o['base'] in history,'anchor')
    require(o.get('quote','') in text,'evidence')
    if o['route'] in ('retrieve','knowledge'):require(o.get('quote',''),'fragment')
    require(not set(o.get('removed',[]))&set(o['ids']),'removed')
    require(not set(o.get('excluded',[]))&set(o['metrics']),'excluded')
    return o
def frozen(plans,origins):
    require(all(v in ORIGINS for d in origins for v in d.values()),'origin')
    return pack(dict(schema='verified.v2',targets=plans,origins=origins))
