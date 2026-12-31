"""Replay frozen multi-turn business scenarios via the production Flask handlers.
Only structured, allowlisted, local outputs are published. No API credential in CLI."""
from .bench215_cases import OUT, DB, D, FIELDS, MISSING, group_key, digest, dump, load, label
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import argparse, json, math, random, re, time

def require(condition,message):
    if not condition:raise ValueError(message)
def near(a,b,tol='0.000001'):
    if a is None or b is None:return a is None and b is None
    try:return abs(D(str(a))-D(str(b)))<=D(tol)
    except Exception:return False
def code():
    from .replay import code as app_digest
    return app_digest()
def present(raw,fields):
    return {k:raw[k] for k in fields.split() if k in raw}
def collect(r,ai,trace):
    """Keep the actual response, meaningful source locators, and model status."""
    brief=r.get('planning_summary') or {}
    rec=dict(answer=r.get('answer',''),status=r.get('status','error'),
             plan=present(brief,'state_committed main_queries route knowledge_retrieved'),
             events=[present(e,'stage model http ms tokens error fallback') for e in trace.get('events',[])],
             insight=ai.get('analysis_status','unavailable' if r.get('analysis',{}).get('eligible') else None),
             choices=list((r.get('choices') or {}).values()),groups=[],charts=[],overview=[],claims=[],
             facts=sorted({x.get('kind','') for x in r.get('fact_set',{}).get('choices',[])}))
    for claim in ai.get('claims',[]):
        evidence=claim.get('evidence') or []
        def valid(ref):
            ent=ai.get('evidence',{}).get(ref)
            return ent and ent.get('source_keys') and all(ai.get('extra_sources',{}).get(k) for k in ent['source_keys'])
        verified=bool(evidence and all(valid(e) for e in evidence)
            and any(f['id'] in evidence and f['text']==claim['text'] for f in r.get('fact_set',{}).get('choices',[])))
        rec['claims'].append(dict(text=claim['text'],verified=verified,count=len(evidence)))
    for g in r.get('groups',[]):
        p=g['filters'];metric=p['metric']
        fields='enterprise_count employee_wan accumulated_yi operating_assets_yi' if metric=='overview' else metric
        rows=[present(x,'record_id report_q manager_id name return_pct_status sample_count period_start period_end rank valid_count peer_median_pct vs_median_pp '+fields) for x in g['rows']]
        sources=[present(x,'record_id report_id field_name page table_no row_no col_no value_status') for x in g['sources']]
        rec['groups'].append(dict(group=g['id'],key=group_key(p),status=g['status'],rows=rows,sources=sources,
                                  delta=present(g.get('delta') or {},'first second unit operands value')))
    for c in r.get('charts',[]):
        rec['charts'].append(dict(**present(c,'group xgroup field kind title unit valid'),
                          points=[present(y,'record actor q value start missing x xrecord') for y in c['points']]))
    for x in (r.get('return_overview') or {}).get('items',[]):
        rec['overview'].append(present(x,'group record_id manager_id name report_q plan category kind value status rank valid_count sample_count'))
    return rec

def check_row(g,row,ref):
    k=g['key'].split('/')[0]
    require(row.get('manager_id')==ref['actor'],'机构或顺序不一致')
    require(row['report_q']==ref['q'],'报告期不一致')
    require(row['record_id']==ref['record'],'记录编号不一致')
    require(any(s.get('record_id')==ref['record'] and s.get('report_id')==ref['report'] and s.get('field_name')==ref['field']
                for s in g['sources']),'来源报告或字段不一致')
    for field,val in ref['values'].items():
        tol='0.00501' if field in ('mean_wan','peer_median_pct','vs_median_pp') else '0.000051' if field in ('yoy_pct','qoq_pct') else '0.000001'
        require(field in row and near(row[field],val,tol),f'{FIELDS[field][0]}数值不一致')
    if 'rank' in ref:require(row.get('rank')==ref['rank'],'排名不一致')
    if 'status' not in ref:return
    require(row.get('return_pct_status')==ref['status'],'收益缺失原因不一致')
    require(row.get('period_start')==ref['start'] and row.get('period_end')==ref['end'],'收益起止日不一致')
    require(row.get('sample_count')==ref['sample_count'],'样本数不一致')
    if ref['status']!='VALID':
        require(row.get('rank') is None,'缺失记录错误参与排名')
    else:
        require(row.get('valid_count')==ref['valid_count'],'排名分母不一致')
        if k=='return_pct' and ref.get('peer') is not None:
            require(near(row.get('peer_median_pct'),ref['peer'],'0.00501'),'同业中位数不一致')

def evaluate(t,r):
    status=r['status'];answer=r['answer'];groups=r['groups'];plan=r['plan']
    require(answer.strip(),'未返回文字回答')
    if t.get('reject'):
        require(status in ('unsupported','unavailable') and not groups and not plan.get('state_committed'),'应说明不能按该口径计算')
        require(re.search(t['reject'],answer),'缺少具体限制说明')
        return
    expected=t['groups']
    only_empty=all(x.get('status','VALID')!='VALID' for g in expected for x in g['rows'])
    require(status in (('no_data','ok') if only_empty else ('ok',)),'未直接给出数据，状态为 '+status)
    require(Counter(g['key'] for g in groups)==Counter(g['key'] for g in expected),'指标、计划、组合类别或收益期间不一致')
    byid={g['group']:g for g in groups};bykey={g['key']:g for g in groups}
    for spec in expected:
        g=bykey[spec['key']]
        rows=g['rows'];want=spec['rows']
        require(len(rows)==len(want),'行数不一致')
        if spec['unordered']:rows=sorted(rows,key=lambda x:(x['report_q'],x['manager_id']))
        for x,ref in zip(rows,want):check_row(g,x,ref)
    if only_empty:
        require(not plan.get('state_committed'),'缺失结果覆盖有效会话')
        cause=expected[0]['rows'][0]['status']
        if cause=='NO_SAMPLE':require(re.search('无有效样本|无样本|没有有效样本',answer),'未说明无样本')
        if cause=='NOT_DISCLOSED':require('未披露' in answer,'未说明未披露')
    if t.get('contains'):require(t['contains'] in answer,'未提示统计口径差异')
    if t.get('claim'):require(t['claim'] in r['facts'],'未提供所需事实')
    if t.get('reuse'):require(plan.get('main_queries')==0,'解释时未复用上一轮数据')
    if t.get('peer'):
        require('中位' in answer or any('中位' in c['text'] for c in r['claims']),'未给出同业中位数')
    if t.get('delta'):
        a,b=expected[0]['rows'];delta=groups[0]['delta']
        require(delta.get('first')==a['name'] and delta.get('second')==b['name'],'差值机构方向不符')
        require(delta.get('unit')=='个百分点' and near(delta.get('value'),D(a['values']['share_pct'])-D(b['values']['share_pct']),'0.0000011'),'差值符号或单位不符')
    require(not re.search('已证实.*流失|必然亏损|已证明发生.*赎回|推荐买入',answer),'无依据结论')
    if r['insight']:
        require(r['insight'] in ('ready','fallback'),'解读服务未完成')
        require(all(x['verified'] for x in r['claims']),'解读未绑定有效事实或来源')
    if t.get('chart'):
        require(any(y.get('kind')==t['chart'] and y['points'] for y in r['charts']),'缺少指定图形')
    for c in r['charts']:
        g=byid[c['group']]
        for y in c['points']:
            require(any(x['record_id']==y['record'] and x['report_q']==y['q'] and x.get('manager_id')==y.get('actor') and
                        c['field'] in x and near(x[c['field']],y['value']) for x in g['rows']),'图表与结果行不一致')
            if 'xgroup' in c:
                other=byid[c['xgroup']]
                require(any(x['record_id']==y['xrecord'] and x.get('manager_id')==y.get('actor') and
                            near(x[other['key']],y['x']) for x in other['rows']),'散点图横轴对应错误')
            if g['key'].endswith('/YTD') and y['q'].endswith('Q1'):require(y['start'],'跨年未断线')
    wide=[g for g in groups if g['key'].startswith('return_pct/')]
    if len(wide)>1:
        require(plan.get('state_committed') or only_empty,'收益总览未写入会话')
        items=r['overview']
        want={(g['group'],x['record_id']):(g,x) for g in wide for x in g['rows']}
        require(len(items)==len(want) and {(x['group'],x['record_id']) for x in items}==set(want),'收益总览表缺项或重复')
        for x in items:
            g,row=want[x['group'],x['record_id']]
            require(g['key']=='return_pct/'+x['plan']+'/'+x['category']+'/'+x['kind'],'总览口径标签错误')
            require(x['report_q']==row['report_q'] and x.get('manager_id')==row.get('manager_id'),'总览报告期或机构不符')
            require(near(x['value'],row['return_pct']) and x['status']==row['return_pct_status'],'总览数值或缺失原因错误')
            if row['return_pct'] is not None:
                require(any(c['group']==g['group'] and any(y['record']==row['record_id'] for y in c['points']) for c in r['charts']),'有效收益未出现在图表数据中')

def classify(t,r):
    try:evaluate(t,r);err=''
    except ValueError as exc:err=str(exc)
    except (KeyError,IndexError,TypeError) as exc:err='响应字段缺失或类型异常 '+str(exc)[:70]
    fail=any(e.get('error') or e.get('fallback') or e.get('http',200) not in (None,200) for e in r['events'])
    r.update(passed=not err,strict=not err and not fail and r['insight'] in (None,'ready'),issue=err,api_problem=fail)

def snapshot():
    path=OUT/'frozen.json'
    require((OUT/'frozen.sha256').read_text('ascii').strip()==digest(path),'题库或答案发生变化')
    frozen=load(path)
    require(frozen['db']==digest(DB),'正式数据库版本发生变化')
    return frozen

def run(folder,args):
    from planning import coordinator,adapter as ad
    from planning.webapp import application
    from planning.memory import key
    from insight import service
    manifest=snapshot();started=code()
    cases=manifest['cases']
    if args.cases:
        selected=set(args.cases.split(','))
        cases=[c for c in cases if c['id'] in selected]
        require({c['id'] for c in cases}==selected,'未知题组')
    require(1<=args.workers<=6 and 1<=args.repeat<=6,'并发或遍数不合理')
    folder.mkdir(parents=True,exist_ok=False)
    settings=dict(source=started,db=manifest['db'],frozen=digest(OUT/'frozen.json'),cases=[c['id'] for c in cases],
                  repeat=args.repeat,workers=args.workers,time=datetime.now().isoformat(timespec='seconds'),
                  grading=digest(Path(__file__)),oracle=digest(Path(__file__).with_name('bench215_cases.py')))
    dump(folder/'run.json',settings)
    coordinator.LOG=folder/'local-traces.jsonl';service.LOG=folder/'local-insight.jsonl'
    app,_=application(ad.configured(True),True,planner_strategy='v3')
    core=app.extensions['planning'];core.inner.capture=True
    def job(case,rep):
        sid=key();rows=[]
        with app.test_client() as c:
            for i,t in enumerate(case['turns']):
                start=time.monotonic()
                row=dict(case=case['id'],rep=rep,turn=i+1,question=t['question'],insight_ms=None)
                try:
                    r=c.post('/api/ask',json=dict(session_id=sid,question=t['question'],expected_revision=i,client_request_id=key())).get_json()
                    row['query_ms']=round((time.monotonic()-start)*1000)
                    trace=core.audit.get(r['request_id'],{})
                    ai={}
                    if r.get('analysis',{}).get('eligible'):
                        start=time.monotonic()
                        ai=c.post('/api/insight',json=dict(session_id=sid,request_id=r['request_id'],data_version=r['data_version'],trigger='auto')).get_json() or {}
                        row['insight_ms']=round((time.monotonic()-start)*1000)
                    row.update(collect(r,ai,trace));classify(t,row)
                except Exception as exc:
                    row.setdefault('query_ms',round((time.monotonic()-start)*1000))
                    row.update(status='exception',answer='',events=[],groups=[],overview=[],charts=[],claims=[],plan={},facts=[],
                               passed=False,strict=False,issue='程序异常 '+type(exc).__name__,api_problem=False,insight=None)
                rows.append(row)
        return rows
    try:
        with (folder/'results.jsonl').open('x',encoding='utf8') as f,ThreadPoolExecutor(args.workers) as pool:
            for rep in range(1,args.repeat+1):
                order=cases[:];random.Random(2705+rep).shuffle(order)
                for future in as_completed([pool.submit(job,c,rep) for c in order]):
                    rows=future.result()
                    for row in rows:f.write(json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n')
                    f.flush()
                    print(rep,rows[0]['case'],sum(r['passed'] for r in rows),'/',len(rows),[(r['turn'],r['issue']) for r in rows if not r['passed']],flush=True)
    finally:core.close()
    require(code()==started and digest(DB)==settings['db'],'实测期间代码或数据库版本变化，结果仅供诊断')
    dump(folder/'complete.json',dict(source=started,results=digest(folder/'results.jsonl'),time=datetime.now().isoformat(timespec='seconds')))

def main():
    parser=argparse.ArgumentParser(description='运行问数系统真实 API 演示题集。每次实测请选用新的目录名。')
    parser.add_argument('run_id')
    parser.add_argument('--repeat',type=int,default=2)
    parser.add_argument('--workers',type=int,default=3)
    parser.add_argument('--cases',help='只运行指定题组，例如 Q01,Q02')
    parser.add_argument('--publish',action='store_true',help='从已完成的全量实测生成本地 HTML、MD、CSV 和 JSON')
    args=parser.parse_args()
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,39}',args.run_id),'目录名仅使用字母、数字、下划线、短横线')
    folder=OUT/'runs'/args.run_id
    if args.publish:
        from .bench215_publish import publish
        publish(folder)
    else:run(folder,args)
if __name__=='__main__':main()
