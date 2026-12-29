"""启动本机 HTTP 服务，以独立会话测试。--live 会使用内部接口额度。"""
import sys
sys.dont_write_bytecode=True
import argparse, re, uuid, math, requests, json, logging, statistics, time, threading
from concurrent.futures import ThreadPoolExecutor
from collections import Counter,defaultdict
from cases29 import *
from service29 import Service
from app import create_app,make_server
from model29 import PROMPT_VERSION

def number_check(r):
    # 季度编码、CR5 单独核对。其余数字必须存在于返回表、差值或已验证的条目计数。
    if not r['rows']:return 0,0
    allowed={D(len(r['rows'])),D(len(r['sources']))}
    dates=set()
    for row in r['rows']:
        dates.add(row['report_q'])
        for k,v in row.items():
            if k=='vs_median_pp' and v is not None:allowed.add(abs(D(v)))
            if k in ('record_id','report_q','manager_id'):continue
            try:allowed.add(D(str(v)))
            except Exception:pass
    if len(r['rows'])==2 and r['filters'].get('metric') in ('assets_wan','assets_yi'):
        m=r['filters']['metric']
        allowed.add(abs(D(r['rows'][0][m])-D(r['rows'][1][m])))
    for x in r['comparisons']:
        if x['difference_pp'] is not None:allowed.add(abs(D(x['difference_pp'])))
    dates.update((r['filters']['start'],r['filters']['end']))
    txt=r['answer'].replace(',','').replace('CR5','')
    qs=re.findall(r'\d{4}Q\d',txt)
    nums=[D(n) for n in re.findall(r'-?\d+(?:\.\d+)?',re.sub(r'\d{4}Q\d','',txt))]
    return sum(x in dates for x in qs)+sum(n in allowed for n in nums),len(nums)+len(qs)

def judge(c,r):
    errors=[]
    if r['status']!=c['status']:errors.append('status:'+r['status'])
    if any(x not in r['answer'] for x in c.get('must',[])):errors.append('answer')
    if r['status']=='need_clarification' and not r['options']:errors.append('options')
    if r['status']=='denied' and (r['rows'] or r['sources']):errors.append('access')
    if c.get('trace') and not r['filters'].get('trace'):errors.append('trace')
    if len(c['expected_rows'])!=len(r['rows']):errors.append('row_count')
    if c['expected_rows']:
        for k in ('metric','topic','end','period','kind','category','plan','ids','limit','cut'):
            if k in c and c[k]!=r['filters'].get(k):errors.append('filter:'+k)
        if r['filters'].get('start')!=c.get('start',c.get('end')):errors.append('start')
        if not r['sources'] or not r['columns']:errors.append('evidence')
        if r['rows'] and c['metric'] not in ('total_wan','cr5_pct') and not {x['record_id'] for x in r['rows']}<={x['record_id'] for x in r['sources']}:errors.append('missing_source')
        if c.get('start') and r['chart_type']!='line':errors.append('trend')
        for x,y in zip(c['expected_rows'],r['rows']):
            for k,v in x.items():
                if k not in y or y[k]!=v:errors.append(k)
        if c['expected_difference_pp']!=[d['difference_pp'] for d in r['comparisons']]:errors.append('delta')
    good,n=number_check(r)
    if good<n:errors.append('numbers')
    return sorted(set(errors)),good,n

def test_data():
    group=cases()
    samples=read(KNOW/'sql_examples.json')
    assert not {x['question'] for x in group}&{x['question'] for x in samples}
    assert 50<=len(group)<=100 and len({c['id'] for c in group})==len(group)
    for c in group:c['expected_rows'],c['expected_difference_pp']=reference(c)
    dump(OUT/'test_cases.json',group)
    return group

def stats(rows):
    def ratio(group):
        return [sum(r['pass'] for r in group),len(group)]
    by=lambda key:[r for r in rows if r['expected']==key]
    sql=[r for r in rows if r['sql_expected']]
    s={'SQL执行':[sum(bool(r['sql_executed']) for r in sql),len(sql)],
       '明确问题':ratio(by('ok')+by('no_data')),'核心十题':ratio(rows[:10]),
       '正确澄清':ratio(by('need_clarification')),'越权拦截':ratio(by('denied')),
       '数字复核':[sum(r['good'] for r in rows),sum(r['numbers'] for r in rows)],'总体':ratio(rows),
       '独立扩展题':ratio(rows[10:])}
    served=[r for r in rows if r['events']]
    s['模型首次计划通过']=[sum(r['events'][0].get('http')==200 and 'error' not in r['events'][0] and r['pass'] for r in served),len(served)]
    s['模型含纠错后计划通过']=[sum(r['path'] in ('model_function','model_sql') and r['pass'] for r in served),len(served)]
    delays=sorted(r['seconds'] for r in rows)
    live_delays=sorted(r['seconds'] for r in served)
    return dict(scores=s,paths=dict(Counter(x['path'] for x in rows)),requests=sum(len(r['events']) for r in rows),
        tokens=sum(e.get('tokens',0) for r in rows for e in r['events']),p50=statistics.median(delays),p95=delays[math.ceil(len(delays)*.95)-1],
        live_p50=statistics.median(live_delays) if served else None,live_p95=live_delays[math.ceil(len(served)*.95)-1] if served else None,
        errors=[r['id'] for r in rows if not r['pass']],fallbacks=[r['id'] for r in rows if r['path']=='fallback' or any(e.get('error') for e in r['events'])])

def run(live,workers):
    tag='live' if live else 'offline'
    original=digest(DB)
    srv=Service(live)
    group=test_data()
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    server=make_server('127.0.0.1',0,create_app(srv),threaded=True)
    th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
    url='http://127.0.0.1:'+str(server.server_port)
    start=time.monotonic()
    sessions=defaultdict(list)
    for c in group:sessions[c['session']].append(c)
    def one_session(batch):
        out=[]
        with requests.Session() as http:
            http.trust_env=False
            for c in batch:
                t=time.monotonic()
                resp=http.post(url+'/api/ask',json={'question':c['question'],'session_id':c['session']},timeout=155)
                resp.raise_for_status()
                r=resp.json();secs=round(time.monotonic()-t,4)
                errors,g,n=judge(c,r)
                if r['sources']:
                    ref=r['sources'][0]
                    with http.get(url+ref['url'],stream=True,timeout=6) as src:
                        if src.status_code!=200 or not int(src.headers.get('Content-Length',0)):errors.append('source_link')
                log=next(json.loads(l) for l in reversed((OUT/'requests.jsonl').read_text(encoding='utf8').splitlines()) if r['request_id'] in l)
                if r['status']=='denied' and ('route' in log or log['events']):errors.append('denied_routed')
                sql_expected=bool(c.get('sql_expected') or c.get('topic')=='overview' or (c.get('topic')=='scale' and c.get('metric') in ('assets_wan','assets_yi','portfolio_count')) or c.get('negative') or (c.get('topic')=='performance' and c.get('limit')))
                ok_sql=bool(log.get('executed') and log.get('route') in ('sql','combined') and r['status'] in ('ok','unavailable'))
                if sql_expected and not ok_sql:errors.append('sql_execution')
                item={'id':c['id'],'question':c['question'],'expected':c['status'],'actual':r['status'],'pass':not errors,
                    'errors':errors,'seconds':secs,'request_id':r['request_id'],'answer':r['answer'],'row_count':len(r['rows']),
                    'source_count':len(r['sources']),'good':g,'numbers':n,'path':log.get('path','guard'),
                    'events':log['events'],'sql_expected':sql_expected,'sql_executed':ok_sql,'warnings':r['warnings']}
                out.append(item)
                print(c['id'],'PASS' if not errors else errors,item['path'],secs,flush=True)
        return out
    try:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results=sorted([r for group in pool.map(one_session,sessions.values()) for r in group],key=lambda r:r['id'])
    finally:
        server.shutdown();server.server_close();th.join()
    summary=stats(results)
    assert digest(DB)==original
    payload=dict(model=MODEL if live else 'offline',prompt_version=PROMPT_VERSION,db_sha256=original,
                 version=srv.meta['version'],source_files={p.name:digest(p) for p in HERE.glob('*.py') if p.name in ('catalog29.py','intent29.py','model29.py','engine29.py','service29.py','build29.py','app.py','cases29.py','evaluation.py')},test_sha=digest(OUT/'test_cases.json'),workers=workers,
                 elapsed=round(time.monotonic()-start,2),summary=summary,results=results)
    dump(OUT/(tag+'.json'),payload)
    print(tag,summary)
    return summary
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--live',action='store_true')
    ap.add_argument('--workers',type=int,choices=[1,2,3,4],default=2)
    args=ap.parse_args()
    r=run(args.live,args.workers)
    if r['errors']:sys.exit(1)
