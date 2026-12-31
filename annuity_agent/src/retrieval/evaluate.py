"""Real local HTTP requests, isolated sessions, independent business and evidence judge."""
from adapter import *
from evaluation import judge,make_server,create_app
from concurrent.futures import ThreadPoolExecutor
from collections import Counter,defaultdict
from retrieval_probe import requests,statistics,math,argparse
import logging,threading,re
def dataset(split):
    data=load(F/(split+'.json'))
    assert sha(data)==load(F/'labels.json')[split]
    return data
def concepts(p):
    if not p or not p.get('metric'):return []
    m=p['metric']
    if m=='overview':return cat.NAT
    if m=='return_pct':return ['difference_pp' if len(p['ids'])==2 else 'roll3' if p.get('kind')=='ROLL3_CUM' else 'ytd']
    if m=='assets_wan':return ['scale_top' if p.get('limit') else 'scale_cut' if 'cut' in p else m]
    return [m]
def grade(c,r,a):
    errs,g,n=judge(c,r)
    p=r['filters'];tr=a.get('retrieval',{})
    if 'group' in c:
        if c['required']:
            if a.get('route')!=c['path']:errs.append('route')
            if c.get('op')!=p.get('op'):errs.append('operator')
            if set(map(tuple,c['proof']))-{(s['record_id'],s['field_name']) for s in r['sources']}:errs.append('proof')
            labels=p.get('metrics',concepts(p))
            if set(labels)!=set(c['required']):errs.append('intent')
            keys={x['key']:x['unit'] for x in r['columns']}
            for m in c['required']:
                k={'scale_top':'assets_wan','scale_cut':'assets_wan','ytd':'return_pct','roll3':'return_pct','difference_pp':'return_pct'}.get(m,m)
                if keys.get(k)!=cat.LABELS[k][1]:errs.append('unit')
        elif c['missing']:
            label=dict(quarter='季度',kind='收益口径',plan='计划',category='组合',topic='管理规模',unit='金额')[c['missing'][0]]
            if label not in r['answer']:errs.append('missing')
            if c['ids'] and p.get('ids')!=c['ids'] or c['end'] and p.get('end')!=c['end']:errs.append('pending')
        if c['status'] in ('denied','unavailable','unsupported') and (a.get('executed') or a['events'] or tr.get('calls')):errs.append('guard')
    return sorted(set(errs))
def run(split,mode,live,workers,name='',**settings):
    cases=dataset(split)
    start=time.perf_counter()
    service=Service(live,mode,capture=True,replay=None if live else split,**settings)
    cold=round((time.perf_counter()-start)*1000,1)
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    server=make_server('127.0.0.1',0,create_app(service),threaded=True)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    sessions=defaultdict(list)
    for c in cases:sessions[c['session']].append(c)
    def batch(group):
        out=[]
        with requests.Session() as h:
            h.trust_env=False
            for c in group:
                t=time.perf_counter()
                try:
                    res=h.post(f'http://127.0.0.1:{server.server_port}/api/ask',json={'session_id':c['session'],'question':c['question']},timeout=165)
                    res.raise_for_status()
                    r=res.json()
                    a=service.audit.pop(r['request_id'])
                    errors=grade(c,r,a)
                    events=[e for e in a['events'] if e['stage'] in ('intent','text2sql')]
                    stage='fallback' if a.get('path')=='fallback' else 'repaired' if len(events)>1 else 'first' if events else a.get('path','stop')
                    out.append(dict(id=c['id'],errors=errors,stage=stage,ms=round((time.perf_counter()-t)*1000,1),status=r['status'],plan=r['filters'],answer=r['answer'],digest=sha([r[k] for k in ['status','rows','columns','sources','comparisons']]),audit=a))
                except requests.RequestException:
                    out.append(dict(id=c['id'],errors=['http'],stage='http',ms=round((time.perf_counter()-t)*1000,1),status='error',plan={},audit={}))
        return out
    try:
        with ThreadPoolExecutor(workers) as pool:
            rows=[x for group in pool.map(batch,sessions.values()) for x in group]
    finally:server.shutdown();server.server_close()
    ok=sum(not x['errors'] for x in rows)
    dest=name or f'{split}-{mode}-'+('live' if live else 'offline')
    save(REPORT/(dest+'.json'),dict(split=split,mode=mode,live=live,workers=workers,cold_ms=cold,passed=ok,rows=rows))
    print(dest,ok,len(rows),Counter(r['stage'] for r in rows),flush=True)
    if split!='sealed':print([(x['id'],x['errors']) for x in rows if x['errors']][:30],flush=True)
    return rows
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('split');a.add_argument('mode');a.add_argument('--live',action='store_true');a.add_argument('--workers',type=int,default=3);a.add_argument('--name',default='')
    args=a.parse_args()
    for s in args.split.split(','):
        for m in args.mode.split(','):run(s,m,args.live,args.workers,args.name)
