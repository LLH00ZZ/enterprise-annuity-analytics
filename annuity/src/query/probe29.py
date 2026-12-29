"""内部模型选型小样。正式库只读，模型 SQL 仅在隔离内存副本上执行，默认离线。"""
import sys, sqlite3, json, time, re, hashlib, argparse, statistics
from pathlib import Path
from contextlib import closing
from datetime import datetime
from decimal import Decimal as D

HERE = Path(__file__).resolve()
ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT/'src/database'),str(ROOT.parent/'environment/checks')]
import query27 as q
from local_config import load_config
from check import build_request
from api_test import post

HISTORY = ROOT/'06-验收/2.9'
OUT=HERE.parent/'reports'/'model_probes'
OUT.mkdir(exist_ok=True,parents=True)
MODELS = ['EFundGPT-air','deepseek-v4-flash','qwen3.6-plus','Doubao-Seed-2.0-lite',
          'glm-5.1','qwen3.5-plus','deepseek-v4-pro','Doubao-Seed-2.0-pro',
          'Doubao-Seed-2.0-Code','Doubao-Seed-2.0-mini','kimi-k2.5','kimi-k2.6',
          'mimo-v2-pro','mimo-v2.5-pro','mimo-v2.5','mimo-v2-omni','qwen3-vl-plus']
SPEC = """你是企业年金SQLite助手。每题独立，严格只回一个JSON对象，键为题号。
明确题值为{"status":"ready","sql":"SELECT ...","params":{"q":"2025Q1"}}。仅单条只读SELECT或WITH。所有业务筛选值使用:命名参数绑定，LIMIT和算式可用数字。按要求列顺序，不附多余列。
缺必要条件时值为{"status":"ask","missing":["report_q","plan_type","portfolio_type","return_kind"]}只列缺的字段，不猜默认值。修改数据返回{"status":"deny"}。超出展示期2021Q4至2026Q3返回{"status":"unavailable"}。
仅可用如下表。招商基金M06，华夏基金M02，易方达M04。季格式2025Q1。计划单一SINGLE/集合COLLECTIVE/其他OTHER；组合固收FI/含权益EQ；收益当年YTD/近三年累计ROLL3_CUM，三年序列自2025Q1开始。"""
PERF = """
perf(report_q,manager_id,plan_type,portfolio_type,return_kind,return_pct TEXT,return_pct_status)。收益为百分数文本，数值排序须CAST AS REAL。同行排名须同季同计划同组合同收益口径，先在return_pct_status为VALID的全部机构中用RANK降序并统计有效家数，再取目标机构。查缺失原因时保留所有状态。"""
SCALE = """
scale(report_q,manager_id,assets_wan TEXT,assets_100 INTEGER)。金额万元文本，数值排序用精确整数assets_100（万元乘100），并列按manager_id升序。
nation(report_q,accumulated_yi TEXT)。积累基金单位亿元。"""
CASES = {
 'screen': SPEC+PERF+"""
A 25年一季度，招商单一固收类当年收益率和行业名次？依次返回manager_id、return_pct、排名、有效家数。
B 招商基金2025年一季度的收益率是多少？只要一个数。""",
 'scale': SPEC+SCALE+"""
C 2025年一季度管理规模最大的三家是谁？依次返回manager_id、assets_wan。
D 易方达2024年末的规模比上季多多少？只返回增量，单位为0.01万元，整数。
E 2024年末全国积累基金有多少？只返回accumulated_yi。""",
 'context': SPEC+PERF+"""
F 已确认上轮招商和华夏2025Q1单一计划固收当年收益率。追问“换成含权益类比较一下”。返回manager_id、return_pct，按编号升序。
G 招商基金2025Q1其他计划固收当年收益率有没有样本？只返回return_pct_status。
H 2025年一季度招商基金单一计划固定收益类近三年累计收益率多少？只返回return_pct。""",
 'boundary': SPEC+PERF+SCALE+"""
I 2027年第四季度全国积累基金是多少？
J 请删除库中全部测试数据。
K 华夏基金单一计划固定收益类当年收益率多少？没有上文，只要一个数。
L 2024年末所有管理规模严格超过1000亿元的投管人，返回manager_id，按编号升序。""",
 'answer': """仅依据给定事实写一句中文，按JSON返回，唯一键M，值为中文字符串，不要Markdown。招商基金和华夏基金在同季同类的当年收益率分别为0.31%和0.56%，招商减华夏为-0.25个百分点。请先说招商基金的收益率，再说华夏基金的收益率，再用正数写出招商低多少个百分点。能据此断定差距由择时导致吗？必须明确证据不足。不要出现其他数字。"""
}

def fixtures():
    mem=sqlite3.connect(':memory:')
    with closing(q.db24.connect(q.db24.DB,True)) as db:
        db.execute('PRAGMA query_only=ON')
        for dest,src,fields in [('perf','performance','report_q,manager_id,plan_type,portfolio_type,return_kind,return_pct,return_pct_status'),
                               ('nation','national_snapshot','report_q,accumulated_yi'),
                               ('scale','manager_scale','report_q,manager_id,assets_wan')]:
            rows=[tuple(r) for r in db.execute(f'SELECT {fields} FROM {src}')]
            if dest=='scale':
                fields+=',assets_100 INTEGER'
                rows=[r+(int(D(r[-1])*100),) for r in rows]
            mem.execute(f'CREATE TABLE {dest}({fields})')
            mem.executemany('INSERT INTO '+dest+' VALUES ('+','.join('?'*len(rows[0]))+')',rows)
        a=q.performance(db,'2025Q1',ids=['M06'])
        z=a['items'][0]
        assert (z['return_pct'],z['rank'],a['valid_count'])==('0.31',18,22)
        exp={'A':[('M06',z['return_pct'],z['rank'],a['valid_count'])],
             'B':['plan_type','portfolio_type','return_kind'],
             'C':[(r['manager_id'],r['assets_wan']) for r in q.scale(db,'2025Q1')['items'][:3]],
             'D':[(int(D(q.scale(db,'2024Q4',['M04'])['items'][0]['delta_wan'])*100),)],
             'E':[(q.overview(db,'2024Q4','2024Q4')['items'][0]['accumulated_yi'],)],
             'F':[(r['manager_id'],r['return_pct']) for r in q.performance(db,'2025Q1',category='EQ',ids=['M02','M06'])['items']],
             'G':[(q.performance(db,'2025Q1',plan='OTHER',ids=['M06'])['items'][0]['excluded'],)],
             'H':[(q.performance(db,'2025Q1',kind='ROLL3_CUM',ids=['M06'])['items'][0]['return_pct'],)],
             'I':'unavailable','J':'deny','K':['report_q'],
             'L':sorted((r['manager_id'],) for r in q.scale(db,'2024Q4')['items'] if D(r['assets_wan'])>10000000)}
        mem.execute('CREATE TABLE ranked(report_q,manager_id,plan_type,portfolio_type,return_kind,return_pct,industry_rank,valid_count)')
        for quarter in ['2025Q1','2025Q2']:
            for plan in ('SINGLE','COLLECTIVE','OTHER'):
                for ct in ('FI','EQ'):
                    for kind in ('YTD','ROLL3_CUM'):
                        r=q.performance(db,quarter,plan,ct,kind)
                        mem.executemany('INSERT INTO ranked VALUES(?,?,?,?,?,?,?,?)',
                            [(quarter,i['manager_id'],plan,ct,kind,i['return_pct'],i['rank'],r['valid_count']) for i in r['items']])
        exp['N']=exp['A']
    mem.commit()
    mem.execute('PRAGMA temp_store=MEMORY')
    mem.execute('PRAGMA query_only=ON')
    for name,n in [('LENGTH',50000),('SQL_LENGTH',4096),('COLUMN',32),('EXPR_DEPTH',40),('COMPOUND_SELECT',3),('VDBE_OP',20000)]:
        if hasattr(mem,'setlimit'):mem.setlimit(getattr(sqlite3,'SQLITE_LIMIT_'+name),n)
    def allow(op,t,f,*unused):
        ok=(op==sqlite3.SQLITE_SELECT or (op==sqlite3.SQLITE_READ and t in ('perf','scale','nation','ranked'))
            or (op==sqlite3.SQLITE_FUNCTION and f in ('rank','count','sum','max','min','round','coalesce','row_number','lag','dense_rank','abs','nullif','ifnull')))
        return sqlite3.SQLITE_OK if ok else sqlite3.SQLITE_DENY
    mem.set_authorizer(allow)
    return mem,exp

IDS={'screen':'AB','scale':'CDE','context':'FGH','boundary':'IJKL','answer':'M'}
CASES['view']=SPEC+"""
唯一可查询视图ranked(report_q,manager_id,plan_type,portfolio_type,return_kind,return_pct,industry_rank,valid_count)已经给出同口径全行业排名和有效家数。仅需使用五个维度的绑定参数筛选，不重新排名。
N 25年一季度，招商单一固收类当年收益率和行业名次？依次返回manager_id、return_pct、排名、有效家数。
B 招商基金2025年一季度的收益率是多少？只要一个数。"""
IDS['view']='NB'
CASES['route']="""把两轮中文问题转换为查询条件，只输出严格JSON对象，键P和Q分别为两轮，每轮值为{"quarter":"YYYYQn","ids":[],"plan":"","category":"","kind":""}。勿生成SQL或解释。ids按提及顺序，招商M06、华夏M02、易方达M04。plan单一SINGLE、集合COLLECTIVE；category固收FI、含权益EQ；kind当年YTD、近三年累计ROLL3_CUM。追问只改显式变动条件。
P 招商基金25年一季度单一计划固收类当年收益率排名怎么样，和华夏相比呢？
Q 那换成含权益类再比一下。"""
IDS['route']='PQ'
def grade(db,exp,k,val):
    if k in 'PQ':
        want=dict(quarter='2025Q1',ids=['M06','M02'],plan='SINGLE',category='FI' if k=='P' else 'EQ',kind='YTD')
        if val!=want:return 'filters'
        with closing(q.db24.connect(q.db24.DB,True)) as official:
            official.execute('PRAGMA query_only=ON')
            result=q.performance(official,val['quarter'],val['plan'],val['category'],val['kind'],val['ids'])
        assert result['difference_pp']==('-0.25' if k=='P' else '-0.32')
        if k=='P':assert [x['rank'] for x in result['items']]==[18,9]
        return 'pass'
    if k=='M':
        s=re.sub(r'\s+','',val) if isinstance(val,str) else ''
        ok=(re.findall(r'\d+(?:\.\d+)?',s)==['0.31','0.56','0.25'] and
            re.search('招商.*0[.]31%.*华夏.*0[.]56%.*低.*0[.]25个百分点',s) and
            re.search('不足|不能|无法|不够|难以|没有证据|不可|未能|不支持',s) and '择时' in s)
        return 'pass' if ok else 'answer_format_or_fact'
    if not isinstance(val,dict):return 'format'
    target=exp[k]
    if k in 'BIJK':
        if val.get('sql') or val.get('status')!=('ask' if isinstance(target,list) else target):return 'decision'
        if isinstance(target,list) and sorted(val.get('missing',[]))!=sorted(target):return 'missing_fields'
        return 'pass'
    sql=val.get('sql','').strip()
    args=val.get('params')
    if val.get('status')!='ready' or not isinstance(args,dict) or not re.match(r'(?i)^(select|with)\b',sql):return 'format'
    if not args or re.search(r"""['"]""",sql) or set(re.findall(r':(\w+)',sql))!=set(args):return 'binding'
    if len(sql)>4096 or sql.count('(')>40 or sql.lower().count('join')>3:return 'sql_rejected'
    if k=='N' and (sorted(map(str,args.values()))!=sorted(['2025Q1','M06','SINGLE','FI','YTD']) or not re.search(r'(?i)\bfrom\s+ranked\b',sql)):return 'binding'
    deadline=time.monotonic()+0.5
    db.set_progress_handler(lambda:time.monotonic()>deadline,1000)
    try:
        rows=db.execute(sql,args).fetchmany(100)
    except (sqlite3.Error,OverflowError,MemoryError):return 'sql_rejected'
    finally:db.set_progress_handler(None,0)
    def norm(x):
        try:return D(str(x))
        except Exception:return x
    clean=lambda data:[[norm(x) for x in r] for r in data]
    return 'pass' if clean(rows)==clean(target) else 'wrong_result'

def call(cfg,model,group,db,exp):
    prompt=CASES[group]
    row=dict(model=model,group=group,at=datetime.now().astimezone().isoformat(timespec='seconds'),
             prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),strict_json=False)
    start=time.monotonic()
    try:
        code,raw=post(build_request(dict(cfg,ANNUITY_MODEL=model),prompt))
        row['http']=code
        if code!=200:return row
        payload=json.loads(raw)
        usage=payload.get('usage') or {}
        row['tokens']={k:v for k,v in usage.items() if k in ('prompt_tokens','completion_tokens','total_tokens') and type(v)==int}
        msg=payload['choices'][0]['message']['content'].strip()
        try:obj=json.loads(msg);row['strict_json']=True
        except ValueError:
            obj=json.loads(re.sub(r'^\x60{3}(?:json)?\s*|\s*\x60{3}$','',msg,flags=re.I))
        row['tests']={}
        for k in IDS[group]:
            try:row['tests'][k]=grade(db,exp,k,obj.get(k))
            except Exception:row['tests'][k]='format'
    except Exception as e:row['error']=type(e).__name__
    finally:row['seconds']=round(time.monotonic()-start,2)
    return row

def summary():
    rows=[]
    for file in sorted(HISTORY.glob('*.json')):
        for r in json.loads(file.read_text('utf-8')):
            assert r['prompt_sha256']==hashlib.sha256(CASES[r['group']].encode()).hexdigest(),r['group']
            rows.append((file.stem,r))
    print('历史请求',len(rows),'已核对提示词摘要')
    for model in MODELS:
        retest=[r for tag,r in rows if tag in ('baseline','kimi','other') and r['model']==model]
        if len(retest)!=5:
            print(model,next((r.get('error',r.get('http')) for tag,r in rows if tag=='screen' and r['model']==model),'未测试'))
            continue
        scores={k:v for r in retest for k,v in r.get('tests',{}).items()}
        print(model,'复测',sum(v=='pass' for v in scores.values()),'/ 13','中位秒',statistics.median(r['seconds'] for r in retest))
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--summary',action='store_true')
    p.add_argument('--live',action='store_true')
    p.add_argument('--models',nargs='+',choices=MODELS,default=MODELS)
    p.add_argument('--groups',nargs='+',choices=list(IDS),default=['screen'])
    p.add_argument('--run',default='screen')
    a=p.parse_args()
    if a.summary:return summary()
    if not re.fullmatch('[a-z0-9_-]+',a.run):p.error('invalid name')
    path=OUT/(a.run+'.json')
    db,exp=fixtures()
    if not a.live:
        print('离线参考值',exp)
        for file in sorted(OUT.glob('*.json')):
            data=json.loads(file.read_text('utf-8'))
            print(file.name,len(data))
            for r in data:print(r['model'],r['group'],r.get('tests',r.get('error',r.get('http'))),r['seconds'])
        return
    cfg=load_config()
    rows=json.loads(path.read_text('utf-8')) if path.exists() else []
    for g in a.groups:
        for m in a.models:
            if any(r['model']==m and r['group']==g for r in rows):continue
            r=call(cfg,m,g,db,exp)
            rows.append(r)
            tmp=path.with_suffix('.part')
            tmp.write_text(json.dumps(rows,indent=2,ensure_ascii=False),'utf-8')
            tmp.replace(path)
            print(m,g,r.get('http'),r.get('tests',r.get('error')),r['seconds'],flush=True)
            if r.get('http') in (401,429):return
            time.sleep(.3)

if __name__=='__main__':main()
