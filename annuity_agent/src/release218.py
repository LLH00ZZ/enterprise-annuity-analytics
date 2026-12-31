"""Incremental source inventory, isolated publication checks and aggregated operational metrics."""
from pathlib import Path
import hashlib,sys,sqlite3,json,argparse,os,shutil,statistics,math,time
from collections import Counter,defaultdict
from contextlib import closing
import workspace
import crawler,clean,publish,db
ROOT=workspace.ROOT
def check(x,reason):
    if not x:raise ValueError(reason)
def sha(b):return hashlib.sha256(b).hexdigest()
def state(before,after,error=None):
    if error:return 'failed'
    if after is None:return 'unpublished'
    if not before:return 'new'
    return 'same' if before==after else 'revision'
def queue(q):
    known=crawler.tasks()
    with closing(db.connect(db.DB,True)) as c:
        ids=['N']+[r[0] for r in c.execute('select manager_id from roster where report_q=(select max(report_q) from roster where report_q<=?) order by 1',(q,))]
        version={row[0]:row[1] for row in c.execute("select b.report_id,sha256 from batch b join report_version v on b.version_id=v.version_id where status='ACTIVE'")}
    return [dict(id=k,registered=k in known,previous=version.get(k),status='registered' if k in known else 'unpublished',
                 retry=['crawler/crawler.py','--ids',k,'--refresh'] if k in known else None)
            for k in (i+'-'+q for i in ids)]
def stage(folder,t,content,previous):
    if content is None:return dict(status='unpublished')
    h=sha(content);result=state(previous,h)
    check(t['id']==t['code']+'-'+t['q'] and t['code'] in ['N',*['M%02d'%i for i in range(1,23)]],'report')
    clean.quarter_dates(t['q'])
    try:crawler.validate(t,content)
    except Exception as e:return dict(status='revision' if result=='revision' else 'failed',valid=False,reason=str(e)[:120],sha=h)
    path=folder/t['id']/(h+'.'+crawler.EXT[t['fmt']])
    path.parent.mkdir(parents=True,exist_ok=True)
    if not path.exists():
        with path.open('xb') as f:f.write(content)
    check(sha(path.read_bytes())==h,'archive')
    return dict(status=result,sha=h,valid=True,requires_review=result in ('new','revision'))
def gate(path,check_files=True):
    summary=defaultdict(Counter)
    with closing(db.connect(path,True)) as c:
        db.integrity(c)
        reports=list(c.execute("""select r.report_q,r.report_id,v.path,v.sha256,b.batch_id
            from report r left join batch b on r.report_id=b.report_id and b.status='ACTIVE'
            left join report_version v on v.version_id=b.version_id"""))
        check(reports and len(reports)==len(set(r[1] for r in reports)),'duplicate_report')
        for q,k,p,expected,bid in reports:
            counts=summary[q+'/'+('全国' if k.startswith('N-') else '投管人')]
            counts['expected']+=1
            check(p and expected and bid,'unpublished '+k)
            if check_files:
                src=(ROOT/p).resolve()
                check(src.is_relative_to(workspace.RAW.resolve()) and sha(src.read_bytes())==expected,'source '+k)
            counts['collected']+=1
            n=c.execute('select count(*) from stage_record where batch_id=?',(bid,)).fetchone()[0]
            check(n and n==c.execute('select count(*) from expected_slot where report_id=?',(k,)).fetchone()[0],'slot '+k)
            counts['parsed']+=1
            counts['review']=c.execute('select count(*) from issue where batch_id=? and resolution is null',(bid,)).fetchone()[0]+counts['review']
            check(not counts['review'],'review '+k)
            counts['published']+=1
            if k.startswith('N-'):
                for detail in clean.scale_results(c,bid):
                    check(detail[-1] in ('PASS','ROUNDING_CANDIDATE'),'reconcile '+k)
        checks=list(c.execute('select report_q,return_kind,period_start,period_end,count(*) from performance group by 1,2,3,4'))
        for q,k,a,b,n in checks:
            check(clean.quarter_dates(q,k)==(a,b),'period '+q)
            check(n==6*c.execute('select count(*) from roster where report_q=?',(q,)).fetchone()[0],'performance '+q)
        qs=[x[0] for x in c.execute('select report_q from quarter where is_display=1 order by 1')]
        for q in qs:
            ids=set(x[0] for x in c.execute('select manager_id from roster where report_q=?',(q,)))
            check(ids and ids==set(x[0] for x in c.execute('select manager_id from manager_scale where report_q=?',(q,))),'roster '+q)
            check(c.execute('select count(*) from national_snapshot where report_q=?',(q,)).fetchone()[0]==1,'national '+q)
            check(c.execute('select cast(total_assets_wan as real)>0 from scale_total where report_q=?',(q,)).fetchone()[0],'denominator '+q)
            check(any(x[0]==q and x[1]=='YTD' for x in checks),'missing performance '+q)
            year,quarter=int(q[:4]),int(q[-1])
            prior=q[:4]+'Q'+str(quarter-1) if quarter>1 else str(year-1)+'Q4'
            check(c.execute('select count(*) from scale_total where report_q=?',(prior,)).fetchone()[0]==1,'baseline '+q)
        for k,u in [('assets_wan','万元'),('return_pct','%'),('portfolio_count','个'),('employee_wan','万人'),('accumulated_yi','亿元')]:
            check(set(x[0] for x in c.execute('select distinct unit from field_trace where field_name=?',(k,)))=={u},'unit '+k)
        check(not c.execute('select 1 from field_trace where checked<>1 or evidence_id is null limit 1').fetchone(),'trace')
        return dict(reports=len(reports),quarters=qs,fingerprint=sha(path.read_bytes()),coverage=summary)
def promote(candidate,target):
    """Caller provides a separately reviewed complete SQLite snapshot. Atomic, archive first."""
    report=gate(candidate)
    old=sha(target.read_bytes())
    if old==report['fingerprint']:return 'same'
    snapshots=target.parent/'versions';snapshots.mkdir(exist_ok=True)
    before=snapshots/(old+'.sqlite')
    if not before.exists():shutil.copyfile(target,before)
    check(sha(before.read_bytes())==old,'backup')
    temp=snapshots/(report['fingerprint']+'.pending')
    shutil.copyfile(candidate,temp)
    check(sha(temp.read_bytes())==report['fingerprint'] and sha(target.read_bytes())==old,'stale')
    os.replace(temp,target)
    return 'updated'
def rehearse():
    first=gate(db.DB)
    with closing(db.connect()) as temp,closing(db.connect(db.DB,True)) as live:
        live.backup(temp)
        first['idempotent']=publish.load(temp,publish.fetch_package())
        check(first['idempotent']['added']==0,'duplicate publish')
    return first
def metrics(log):
    out=defaultdict(list);invalid=0
    for line in log.read_text('utf8').splitlines():
        try:
            event=json.loads(line)
            if not isinstance(event,dict) or 'status' not in event:raise ValueError
            t=event.get('trace')
            if t is None and 'elapsed_ms' in event:
                t=dict(route='analysis',at=event.get('at'),elapsed_ms=event['elapsed_ms'],failure=event.get('reason'),events=[event] if event.get('calls') else [])
            if not isinstance(t,dict):raise ValueError
            day=time.strftime('%Y-%m-%d',time.localtime(t['at'])) if t.get('at') else 'undated'
            route=t.get('route','unknown')
            topic='+'.join(sorted(set(t.get('category',[]))))
            out[(day,route,topic)].append((event['status'],t))
        except (ValueError,TypeError,KeyError):invalid+=1
    def times(ms):
        m=sorted(v for v in ms if v is not None)
        return dict(samples=len(m),p50=statistics.median(m) if m else None,p95=m[math.ceil(len(m)*.95)-1] if m else None)
    stats={}
    for key,items in out.items():
        calls=[e for _,t in items for e in t.get('events',[])]
        ok={'ok','ready','skipped','reset'}
        conditions=[t for _,t in items if t.get('condition_count')]
        stats['/'.join(key)]=dict(count=len(items),unsatisfied=sum(s not in ok for s,t in items)/len(items),
            condition_failure_rate=sum(t.get('condition_failure',False) for t in conditions)/len(conditions) if conditions else None,
            states=Counter(s for s,t in items),reasons=Counter(str(t.get('failure') or ','.join(t.get('blocked') or t.get('validation_errors') or []) or s) for s,t in items if s not in ok),
            snapshot_hits=sum(bool(t.get('reused')) for _,t in items),
            rejected_reuse=sum(bool(t.get('reused')) and s not in ok for s,t in items),
            retrieval=sum(bool(t.get('attempted')) for _,t in items),fallback=sum(bool(t.get('degraded')) for _,t in items),
            queries=sum(t.get('main_queries',0) for _,t in items),calls=len(calls),tokens=sum(e.get('tokens') or 0 for e in calls),
            inputs=sum(e.get('input_tokens') or 0 for e in calls),outputs=sum(e.get('output_tokens') or 0 for e in calls),
            model_ms=times(e.get('ms') for e in calls),elapsed_ms=times(t.get('elapsed_ms') for _,t in items),
            sql_ms=times(v for _,t in items for v in t.get('sql_ms',[])))
    return dict(invalid_lines=invalid,stats=stats)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    actions=parser.add_mutually_exclusive_group(required=True)
    actions.add_argument('--rehearse',action='store_true')
    actions.add_argument('--queue')
    actions.add_argument('--metrics',type=Path)
    args=parser.parse_args()
    print(json.dumps(rehearse() if args.rehearse else queue(args.queue) if args.queue else metrics(args.metrics),ensure_ascii=False,indent=1))
