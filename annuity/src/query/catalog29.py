"""版本化查询投影。只读使用目标二 2.7 接口，不调用数据生产入口。"""
import os, sys, sqlite3, hashlib, json, threading
from pathlib import Path
from decimal import Decimal as D
from contextlib import closing
from itertools import product

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
KNOW=HERE/'knowledge'
OUT=HERE/'reports'
TMP=HERE/'.tmp'
for d in (KNOW,OUT,TMP): d.mkdir(exist_ok=True)
sys.path[:0]=[str(HERE/'.deps'),str(HERE.parent/'database')]
import query27 as q
os.environ['TEMP']=os.environ['TMP']=str(TMP)
DB=ROOT/'storage/annuity.sqlite'
CACHE=KNOW/'business.sqlite'
MODEL='deepseek-v4-flash'
DIM={'plan':{'SINGLE':'单一计划','COLLECTIVE':'集合计划','OTHER':'其他计划'},
     'category':{'FI':'固定收益类','EQ':'含权益类'},'kind':{'YTD':'当年累计','ROLL3_CUM':'近三年累计'}}
NAT=['enterprise_count','employee_wan','accumulated_yi','operating_assets_yi']
LABELS={
 'enterprise_count':('建立企业数','个'),'employee_wan':('参加职工数','万人'),
 'accumulated_yi':('积累基金','亿元'),'operating_assets_yi':('运作资产','亿元'),
 'assets_wan':('管理规模','万元'),'portfolio_count':('全部组合数','个'),
 'delta_wan':('规模环比增量','万元'),'qoq_pct':('规模环比增长率','%'),
 'yoy_pct':('规模同比增长率','%'),'yoy_wan':('规模同比增量','万元'),
 'share_pct':('市场份额','%'),'share_change_pp':('份额环比变化','个百分点'),
 'cr5_pct':('行业集中度 CR5','%'),'rank':('行业排名','名'),'mean_wan':('平均组合规模','万元'),
 'return_pct':('收益率','%'),'sample_count':('样本组合数','个'),'sample_assets_wan':('样本资产','万元'),
 'peer_median_pct':('同业中位数','%'),'vs_median_pp':('相对同业中位数','个百分点'),
 'difference_pp':('收益差','个百分点'),'valid_count':('有效机构数','家'),
 'previous_wan':('上季管理规模','万元'),'assets_100':('管理规模定点值','0.01万元'),
 'return_scaled':('收益率定点值','0.0001%'),'assets_yi':('管理规模','亿元'),
 'total_wan':('行业管理规模','万元'),'period_gain_pct':('区间增长率','%'),'period_gain_wan':('区间增量','万元')}
FORMULAS={'assets_wan':'全部组合资产金额','share_pct':'机构规模 / 当季全体规模 * 100',
 'delta_wan':'当季规模 - 上一自然季规模','qoq_pct':'环比增量 / 上季规模 * 100',
 'difference_pp':'同口径首家收益率减第二家','rank':'1 + 严格大于目标的同口径机构数',
 'cr5_pct':'规模前五家合计 / 完整行业规模 * 100','peer_median_pct':'排除本机构后有效收益率的中位数',
 'share_change_pp':'当季份额减上季份额','assets_yi':'原始万元 / 10000',
 'return_pct':'按实际期间读取披露的加权收益率，百分数原值','vs_median_pp':'自身收益率减同业中位数',
 'yoy_pct':'同比增量 / 上年同季规模 * 100','yoy_wan':'本季规模 - 上年同季规模',
 'mean_wan':'规模 / 全部组合数','period_gain_pct':'区间增量 / 区间首季 * 100','period_gain_wan':'区间末季减首季'}
RULES={'null':{'NO_SAMPLE':'无有效样本','DASH':'原表横线','NOT_DISCLOSED':'未披露','UNKNOWN_BASIS':'口径不明',
 'MISSING_VALUE':'缺少记录','MISSING_PERIOD_OR_VALUE':'缺少基期或数值','NONPOSITIVE_BASE':'基数非正',
 'ASSET_BASIS_CHANGED':'统计口径变化，不计算跨口径增幅'},
 'compare':['period_start','period_end','return_kind','plan_type','portfolio_type','basis_id','method',
 'sample_rule_id','weight_dates','passive_included','eligibility_date'],
 'rules':['仅有效值参与比较，保留真实零值','排名先确定同组全集，再筛机构','金额以万元计，亿元乘10000后比较',
 '2025Q1起机构YTD取官网，滚动三年累计不能替代当年收益','区分样本和全部组合，收益差用百分点',
 '不同资产口径不算增幅，增长率要求正基期','不得凭结果归因或预测未来']}
VIEWS={'v_industry_overview':('nation','全国每季'),
 'v_manager_scale':('scale','当季每家规模'),'v_manager_scale_rank':('scale','当季每家规模及全行业排名'),
 'v_manager_performance':('perf','每季每家每类每口径业绩'),'v_manager_performance_rank':('perf','同期间计划组合收益口径的每家排名'),
 'v_manager_info':('names','按机构与别名有效期'),'v_data_source':('proof','发布记录逐字段证据')}
def dump(path,obj):
    tmp=path.with_suffix(path.suffix+'.part')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
    tmp.replace(path)
def read(path):return json.loads(path.read_text(encoding='utf8'))
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def ro(path=DB):
    db=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=3)
    db.row_factory=sqlite3.Row
    db.execute('PRAGMA temp_store=MEMORY')
    db.execute('PRAGMA query_only=ON')
    return db
def fixed(value,scale):
    if value is None:return None
    n=D(value)*scale
    if int(n)!=n:raise ValueError('数值精度超出查询投影')
    return int(n)

def collect(db):
    quarters=[x[0] for x in db.execute('select report_q from quarter where is_display=1 order by 1')]
    kinds={k:[x[0] for x in db.execute('select distinct report_q from performance where return_kind=? order by 1',(k,)) if x[0] in quarters] for k in DIM['kind']}
    names=q.select(db,'select manager_id,short_name,full_name,alias_raw,valid_from,valid_to from manager_alias join manager using(manager_id)')
    aliases=list(names)
    for n in names:
        for suffix in ('基金','养老','养老金','证券','资产','公司'):
            if n['alias_raw'].endswith(suffix) and n['alias_raw']==n['short_name']:
                short=n['short_name'][:-len(suffix)]
                if len(short)>=2 and short!='建信养': aliases.append(dict(n,alias_raw=short))
    proof=q.select(db,"""SELECT record_id,report_id,field_name,version,page,table_no,row_no,col_no,
       raw_text,unit_raw,value_status,dom_path,xml_path FROM field_trace WHERE status='ACTIVE'""")
    nation=[]
    for x in q.overview(db,quarters[0],quarters[-1])['items']:
        if 'source' not in x:continue
        n=dict(report_q=x['report_q'],record_id=x['source']['record_id'],asset_label=x['asset_label'])
        for key in NAT:
            n[key]=x[key]
            for k in ('yoy','qoq'):
                for t in ('delta','pct','reason'):n[key+'_'+k+'_'+t]=x[k][key][t]
        nation.append(n)
    scales=[];perf=[];rosters={}
    for quarter in quarters:
        rosters[quarter]=q.roster(db,quarter)
        s=q.scale(db,quarter)
        for x in s['items']:
            if not x.get('source'):continue
            row={k:x.get(k) for k in ('manager_id','name','assets_wan','portfolio_count','previous_wan','delta_wan','qoq_pct',
                                     'share_pct','share_change_pp','mean_wan','rank','reason','assets_yi')}
            scales.append(dict(row,record_id=x['source']['record_id'],report_q=quarter,
                assets_100=fixed(x['assets_wan'],100),delta_100=fixed(x['delta_wan'],100),total_wan=s['total_wan'],
                yoy_pct=x['yoy']['pct'],yoy_wan=x['yoy']['delta'],cr5_pct=s['cr5_pct'],valid_count=s['universe']))
        for plan,cat,kind in product(*DIM.values()):
            if quarter not in kinds[kind]:continue
            p=q.performance(db,quarter,plan,cat,kind)
            for x in p['items']:
                if not x['source']:continue
                row={k:x.get(k) for k in ('manager_id','name','return_pct','rank','sample_count','sample_assets_wan',
                  'peer_median_pct','vs_median_pp','basis_id','sample_rule_id','method','weight_dates')}
                perf.append(dict(row,record_id=x['source']['record_id'],report_q=quarter,plan_type=plan,portfolio_type=cat,
                    period_start=p['period_start'],period_end=p['period_end'],return_kind=kind,
                    return_scaled=fixed(x['return_pct'],10000),return_pct_status=x['excluded'] or 'VALID',
                    valid_count=p['valid_count'],expected_count=p['expected_count']))
    return dict(nation=nation,scale=scales,perf=perf,names=aliases,proof=proof),dict(quarters=quarters,kinds=kinds,rosters=rosters)

def build():
    ver=version()
    with closing(ro()) as db:
        db.execute('BEGIN')
        data,meta=collect(db)
    path=TMP/'business.build'
    if path.exists():path.unlink()
    schema={}
    with closing(sqlite3.connect(path)) as conn:
        for key,rows in data.items():
            cols=list(rows[0])
            decl={k:'INTEGER' if any(isinstance(x[k],int) for x in rows) else 'TEXT' for k in cols}
            conn.execute('CREATE TABLE _'+key+'('+','.join(k+' '+v for k,v in decl.items())+')')
            conn.executemany('INSERT INTO _'+key+' VALUES ('+','.join(':'+k for k in cols)+')',rows)
        for table,index in [('scale','report_q,manager_id'),('perf','report_q,plan_type,portfolio_type,return_kind,manager_id'),
                            ('proof','record_id,field_name'),('nation','report_q')]:
            conn.execute(f'CREATE INDEX i_{table} ON _{table} ({index})')
        for v,(k,grain) in VIEWS.items():
            fields=[c for c in data[k][0] if c!='rank' or v.endswith('_rank')]
            conn.execute(f'CREATE VIEW {v} AS SELECT '+','.join(fields)+' FROM _'+k)
            cols={r[1]:{'type':r[2],'label':LABELS.get(r[1],(r[1],''))[0],'unit':LABELS.get(r[1],('',''))[1]} for r in conn.execute(f'pragma table_info({v})')}
            schema[v]={'grain':grain,'columns':cols,'count':len(data[k])}
        conn.commit()
        assert conn.execute('pragma integrity_check').fetchone()[0]=='ok'
    if ver!=version():raise RuntimeError('生成期间发布版本变化，请重试')
    path.replace(CACHE)
    for name,obj in [('schema.json',schema),('metrics.json',{k:dict(label=a,unit=b,formula=FORMULAS.get(k,'披露字段或已审核业务函数')) for k,(a,b) in LABELS.items()}),
                 ('aliases.json',data['names']),('dimension_mapping.json',DIM),('business_rules.yaml',RULES)]:
        dump(KNOW/name,obj)
    meta.update(version=ver,cache_sha=digest(CACHE),source_sha=digest(DB))
    dump(KNOW/'manifest.json',meta)
    return meta

def version():
    paths=[DB,Path(__file__),Path(q.__file__),Path(q.c.__file__)]
    return hashlib.sha256(''.join(map(digest,paths)).encode()).hexdigest()[:20]

_lock=threading.RLock()
def ensure():
    with _lock:
        try:
            m=read(KNOW/'manifest.json')
            if m['version']==version() and digest(CACHE)==m['cache_sha'] and all((KNOW/f).is_file() for f in ('schema.json','aliases.json','metrics.json','dimension_mapping.json','business_rules.yaml')):
                return m
        except (KeyError,OSError,ValueError):pass
        return build()
if __name__=='__main__':
    print('发布版本',build()['version'])
    print({k:v['count'] for k,v in read(KNOW/'schema.json').items()})
