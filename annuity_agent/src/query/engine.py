"""编译已核准条件，检查候选 SQL 语法树，执行与复核。"""
import re, sqlite3, time, operator
from contextlib import closing
from query_catalog import CACHE, KNOW, DIM, NAT, LABELS, FORMULAS, read, ro, q, D
import sqlglot
from sqlglot import exp
from intent import refuse,absent

TOPICS={'overview':'v_industry_overview','scale':'v_manager_scale_rank','performance':'v_manager_performance_rank'}
OPS={'>':operator.gt,'>=':operator.ge,'<':operator.lt,'<=':operator.le}
MAX_ROWS=500
class Rejected(ValueError):pass

def top_order(p):
    if not p.get('limit') or p['start']!=p['end'] or p.get('combined') or p['ids']:return ''
    if p['topic']=='performance' and any(p.get(k)=='*' for k in DIM):return ''
    key={'assets_wan':'assets_100','assets_yi':'assets_100','delta_wan':'delta_100','portfolio_count':'portfolio_count','return_pct':'return_scaled'}.get(p['metric'])
    if not key:return ''
    return ' ORDER BY '+key+(' ASC' if p.get('asc') else ' DESC')+', manager_id ASC LIMIT :n'

def compile_sql(p):
    view=TOPICS[p['topic']]
    args={};where=[]
    def cond(col,op,key,value):
        where.append(f'{col} {op} :{key}');args[key]=value
    if p['start']==p['end']:cond('report_q','=','q',p['end'])
    else:
        cond('report_q','>=','start',p['start']);cond('report_q','<=','end',p['end'])
    if len(p['ids'])==1:cond('manager_id','=','m0',p['ids'][0])
    elif p['ids']:
        vals={'m'+str(i):v for i,v in enumerate(p['ids'])}
        args.update(vals);where.append('manager_id IN ('+', '.join(':'+k for k in vals)+')')
    cols=['record_id','report_q']
    if p['topic']=='performance':
        cols+=['manager_id','return_pct','rank','valid_count','return_pct_status']
        for key,col in [('plan','plan_type'),('category','portfolio_type'),('kind','return_kind')]:
            if p[key]!='*':cond(col,'=',key,p[key])
        if p.get('negative'):cond('return_scaled','<','zero',0)
        if p.get('negative') or (p.get('limit') and not p.get('combined')):cond('return_pct_status','=','valid','VALID')
    elif p['topic']=='scale':
        cols+=['manager_id','assets_wan','rank']
        if 'cut' in p:cond('assets_100',p['op'],'threshold',p['cut'])
    if p['metric']=='overview':cols+=NAT
    elif p['metric'] not in cols:cols.append(p['metric'])
    sql='SELECT '+', '.join(cols)+' FROM '+view+' WHERE '+' AND '.join(where)
    if top_order(p):
        sql+=top_order(p)
        args['n']=p['limit']
    return sql,args,view,cols,where

def route(p):
    if p.get('combined'):return 'combined'
    if p['topic']=='performance' and not (p.get('negative') or p.get('limit')):return 'performance'
    if p['topic']=='scale' and p['metric'] not in ('assets_wan','assets_yi','portfolio_count') and 'cut' not in p:return 'scale'
    return 'sql'

def tree(sql,view):
    if not isinstance(sql,str) or len(sql)>2200 or not re.fullmatch(r'[a-zA-Z0-9_ \t\r\n=:,()><*]+',sql) or sql.count('(')>8 or sql.count(',')>55:
        raise Rejected('syntax')
    try: a=sqlglot.parse(sql,read='sqlite')
    except Exception:raise Rejected('syntax') from None
    if len(a)!=1 or not isinstance(a[0],exp.Select):raise Rejected('statement')
    t=a[0]
    # 仅接受单个透明、非递归、无额外子句的命名 CTE 包装。
    if t.args.get('with'):
        w=t.args['with']
        if len(w.expressions)!=1 or w.args.get('recursive'):raise Rejected('cte')
        inner=w.expressions[0].this
        if not isinstance(inner,exp.Select):raise Rejected('cte')
        if t.sql(dialect='sqlite',normalize=True)!='WITH result AS ('+inner.sql(dialect='sqlite',normalize=True)+') SELECT * FROM result':raise Rejected('cte')
        t=inner
    nodes=list(t.walk())
    if len(nodes)>200 or any(n.key not in {'select','from','where','table','column','identifier','placeholder','and','lt','lte','gt','gte','eq','in','paren','order','ordered','limit'} for n in nodes):
        raise Rejected('shape')
    if [n.name.lower() for n in t.find_all(exp.Table)]!=[view]:raise Rejected('view')
    if sum(isinstance(x,exp.Select) for x in nodes)!=1:raise Rejected('subquery')
    def flat(n):
        if isinstance(n,exp.Paren):return flat(n.this)
        if isinstance(n,exp.And):return flat(n.left)+flat(n.right)
        return [n.sql(dialect='sqlite',normalize=True)]
    if not t.args.get('where'):raise Rejected('scope')
    if t.args.get('distinct') or not all(isinstance(x,exp.Column) for x in t.expressions):raise Rejected('columns')
    suffix=[t.args[key].sql(dialect='sqlite',normalize=True) if t.args.get(key) else '' for key in ('order','limit')]
    return sorted(x.sql(normalize=True) for x in t.expressions),sorted(flat(t.args['where'].this)),suffix

def validate(sql,params,p):
    expected,bindings,view,_,_=compile_sql(p)
    if not isinstance(params,dict) or set(params)!=set(bindings) or any(type(v)!=type(bindings[k]) or v!=bindings[k] for k,v in params.items()):
        raise Rejected('binding')
    if tree(sql,view)!=tree(expected,view) or set(re.findall(r':(\w+)',sql))!=set(bindings):raise Rejected('scope')
    return view

def execute(sql,params,p,budget=.6):
    view=validate(sql,params,p)
    schema=read(KNOW/'schema.json')[view]['columns']
    base={'overview':'_nation','scale':'_scale','performance':'_perf'}[p['topic']]
    def auth(action,table,field,db,source):
        if action==sqlite3.SQLITE_SELECT:return sqlite3.SQLITE_OK
        if action==sqlite3.SQLITE_READ and db=='main' and ((table==view and field in schema) or (source==view and table==base and field in schema)):
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY
    with closing(ro(CACHE)) as db:
        db.set_authorizer(auth)
        deadline=time.monotonic()+budget
        db.set_progress_handler(lambda:time.monotonic()>deadline,250)
        rows=db.execute(sql,params).fetchmany(MAX_ROWS+1)
        if len(rows)>MAX_ROWS:refuse('结果超过 500 行，未截断计算。请缩短期间或减少机构与类别。')
        return [dict(r) for r in rows]

def details(p,records):
    """独立按期间取已复算全组，按机构和业务规则核对候选结果，避免错误空集与漏行。"""
    view=TOPICS[p['topic']]
    with closing(ro(CACHE)) as db:
        universe=[dict(x) for x in db.execute(f'SELECT * FROM {view} WHERE report_q BETWEEN ? AND ?',(p['start'],p['end']))]
    def ok(x):
        if p['ids'] and x['manager_id'] not in p['ids']:return False
        if p['topic']=='scale' and 'cut' in p:return OPS[p['op']](x['assets_100'],p['cut'])
        if p['topic']=='performance':
            if any(p[k]!='*' and x[f]!=p[k] for k,f in [('plan','plan_type'),('category','portfolio_type'),('kind','return_kind')]):return False
            if (p.get('negative') or (p.get('limit') and not p.get('combined'))) and x['return_pct_status']!='VALID':return False
            if p.get('negative') and not x['return_scaled']<0:return False
        return True
    selected={r['record_id']:r for r in universe if ok(r)}
    if top_order(p):
        k=p['metric']
        first=sorted(selected.values(),key=lambda x:(D(x[k])*(1 if p.get('asc') else -1),x['manager_id']))[:p['limit']]
        if [x['record_id'] for x in first]!=[x['record_id'] for x in records]:raise Rejected('order')
        selected={x['record_id']:x for x in first}
    if len(records)!=len(selected) or {r['record_id'] for r in records}!=set(selected) or any(any(selected[r['record_id']][k]!=v for k,v in r.items()) for r in records):
        raise Rejected('result')
    rows=list(selected.values())
    if not rows:absent('没有符合筛选条件的已发布记录。')
    exclusions={}
    if p['topic']=='performance':
        for r in universe:
            if r['return_pct_status']!='VALID' and any(all(x[k]==r[k] for k in ('report_q','plan_type','portfolio_type','return_kind')) for x in rows):
                key='/'.join(r[k] for k in ('report_q','plan_type','portfolio_type','return_kind'))
                exclusions.setdefault(key,{})[r['name']]=r['return_pct_status']
    if p.get('combined'):
        start,end=p['start'],p['end']
        with closing(ro()) as db:
            base={r['manager_id']:r for r in q.scale(db,start)['items']}
            now=q.scale(db,end)['items']
        gains={}
        for x in now:
            mid=x['manager_id'];old=base.get(mid)
            if not old or not old.get('assets_wan') or D(old['assets_wan'])<=0:continue
            diff=D(x['assets_wan'])-D(old['assets_wan'])
            gains[mid]=dict(period_gain_pct=q.fmt(diff*100/D(old['assets_wan']),6),period_gain_wan=str(diff),
                            basis_records=[old['source']['record_id'],x['source']['record_id']])
        rows=[dict(r,**gains[r['manager_id']]) for r in rows if r['report_q']==end and r['manager_id'] in gains]
    if not rows:absent('没有可比的期初期末记录。')
    key=p['metric']
    if p['topic']=='overview':return sorted(rows,key=lambda r:r['report_q']),exclusions
    if key in ('total_wan','cr5_pct'):
        per_season={r['report_q']:r for r in rows}
        return [dict(report_q=d,**{key:x[key]},valid_count=x['valid_count'],record_id=x['record_id']) for d,x in sorted(per_season.items())],exclusions
    sortkey=('period_gain_pct' if p.get('by_rate') else 'period_gain_wan') if p.get('combined') else key
    def ordering(x):
        v=x.get(sortkey)
        return (x['report_q'], x.get('plan_type',''),x.get('portfolio_type',''),x.get('return_kind',''),
           p['ids'].index(x['manager_id']) if p['ids'] and not p.get('limit') else 0,
           v is None, D(v or 0)*(1 if p.get('asc') else -1),x['manager_id'])
    rows.sort(key=ordering)
    if p.get('limit'):
        from itertools import groupby
        rows=[r for _,g in groupby(rows,key=lambda x:x['report_q']) for r in list(g)[:p['limit']]]
    return rows,exclusions

def verify(p,rows):
    """正式库接口独立复查选中的值，双机构差值必须通过原有 compare。"""
    from itertools import groupby
    diff=[]
    with closing(ro()) as db:
        db.execute('BEGIN')
        if p['topic']=='overview':
            check=q.overview(db,p['start'],p['end'])['items']
            if any(any(x.get(k)!=r[k] for k in NAT) for x,r in zip(check,rows) if x.get('source')):raise Rejected('overview')
        elif p['topic']=='scale':
            for season,g in groupby(rows,lambda x:x['report_q']):
                s=q.scale(db,season)
                ref={x['manager_id']:x for x in s['items']}
                for x in g:
                    if 'manager_id' not in x:
                        if x[p['metric']]!=s[p['metric']]:raise Rejected('aggregate')
                    else:
                        z=ref[x['manager_id']]
                        if any(x[k]!=z[k] for k in ('assets_wan','rank','portfolio_count','delta_wan','share_pct','share_change_pp')):raise Rejected('scale')
        else:
            for (season,plan,cat,kind),g in groupby(rows,key=lambda x:tuple(x[k] for k in ('report_q','plan_type','portfolio_type','return_kind'))):
                group=list(g);ids=[r['manager_id'] for r in group]
                res=q.performance(db,season,plan,cat,kind,ids)
                for x,z in zip(group,res['items']):
                    if x['return_pct']!=z['return_pct'] or x['rank']!=z['rank'] or x['valid_count']!=res['valid_count'] or x['return_pct_status']!=(z['excluded'] or 'VALID'):raise Rejected('performance')
                if len(ids)==2 and len(p['ids'])==2:
                    diff.append(dict(report_q=season,first=group[0]['name'],second=group[1]['name'],plan=plan,category=cat,kind=kind,difference_pp=res['difference_pp'],reason=res['unavailable']))
    return diff
