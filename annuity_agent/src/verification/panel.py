from planning import adapter as ad
from planning.webapp import application
from planning.memory import key
def query(metrics=('assets_yi','portfolio_count','return_pct'),ids=('M06',),start='2025Q1',end='latest',**kwargs):
    from metrics.catalog import CATALOG
    series=[dict(metric=k,**(dict(plan='SINGLE',category='FI',kind='YTD') if CATALOG[k]['basis'] else {})) for k in metrics]
    o=dict(manager_ids=list(ids),session_id=key(),client_request_id=key(),expected_revision=0,period=dict(start=start,end=end),series=series,view='auto')
    o.update(kwargs)
    return o
if __name__=='__main__':
    app,_=application(ad.configured(False),False,planner_strategy='v3')
    s=app.extensions['planning'];s.inner.capture=True
    with app.test_client() as c:
        for o in [query(),query(('overview',),[]),query(('cr5_pct',),[])]:
            r=c.post('/api/series',json=o).get_json()
            print(r['status'],r.get('answer','')[:60],r.get('warnings'),list(r))
            if not r.get('groups'):print(str(s.audit)[-450:])
            for g in r.get('groups',[]):
                print(g['title'],g['rows'][-1])
                if g['filters']['metric']=='assets_yi':print(g['sources'][0],g['columns'])
