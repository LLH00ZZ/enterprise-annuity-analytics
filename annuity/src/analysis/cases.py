"""从已发布库取公开字段。模型只见 question 和 data，标准答案留在本机。"""
import sys,os,json,hashlib
from decimal import Decimal as D, ROUND_HALF_UP
from contextlib import closing
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
OUT=HERE/'results'
TEMP=HERE/'.tmp'
for folder in (OUT,TEMP):folder.mkdir(exist_ok=True)
sys.dont_write_bytecode=True
sys.path[:0]=[str(HERE.parent/'database'),str(ROOT.parent/'environment'/'checks')]
import query27 as q
os.environ['TEMP']=os.environ['TMP']=str(TEMP)
DB=q.db24.DB
def dump(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.part')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
    tmp.replace(path)
def read(path):return json.loads(path.read_text(encoding='utf8'))
def sha(x):return hashlib.sha256(x if isinstance(x,bytes) else str(x).encode()).hexdigest()
def compact(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def fmt(x):return format(D(x).quantize(D('0.01'),rounding=ROUND_HALF_UP),'f')
def record(r,key='source'):
    return {k:r[key][k] for k in ('report_id','record_id','version','report_q')}
def build():
    with closing(q.db24.connect(DB,True)) as db:
        db.execute('PRAGMA query_only=ON')
        ns=q.overview(db)['items']
        assert len(ns)==20 and ns[-1]['report_q']=='2026Q3'
        fields=['enterprise_count','employee_wan','accumulated_yi']
        nation={r['report_q']:[r[k] for k in fields] for r in ns}
        scales={t:q.scale(db,t) for t in ('2026Q3','2025Q4')}
        def perf(t,plan='SINGLE',cat='FI'):
            return q.performance(db,t,plan,cat,'YTD')
        a=perf('2025Q1');az=perf('2025Q1','COLLECTIVE')
        def mid(g,m):return next(r for r in g['items'] if r['manager_id']==m)
        def ev(rows):return [record(x) for x in rows]
        def output(keys):return '、'.join(keys)
        tasks={}
        def put(key,topic,question,data,expected,refs,rubric):
            tasks[key]=dict(topic=topic,question=question,data=data,expected=expected,refs=refs,rubric=rubric)
        s=scales['2026Q3']
        m=mid(s,'M06')
        hu,zhao=mid(a,'M02'),mid(a,'M06')
        pairs=[mid(az,'M22'),mid(az,'M09')]
        put('A','三类联合初筛',
        '分别回答三项。全国积累基金环比增减额，招商管理规模环比增减额（均本期减上期），华夏减招商的收益差。values依次放三个有符号数，单位依次是亿元、万元、百分点。'
        'note写一句中文概括前两项变化方向及谁业绩较好，并说明能否由这组数据判断投资能力成因。',
        {'全国积累基金_亿元':{t:nation[t][2] for t in ('2026Q2','2026Q3')},'招商基金规模_万元':{'2026Q2':m['previous_wan'],'2026Q3':m['assets_wan']},
        '2025Q1单一计划固定收益类当年累计收益率_%':{x['name']:x['return_pct'] for x in [hu,zhao]}},
        [fmt(ns[-1]['qoq']['accumulated_yi']['delta']),fmt(m['delta_wan']),fmt(D(hu['return_pct'])-D(zhao['return_pct']))],
        ev(ns[-2:]+[m,hu,zhao])+[record(m,'previous_source')],['行业和招商规模均降','华夏收益较高','无法归因'])
        for group,t in [('B','2026Q3'),('C','2025Q4')]:
            now=next(x for x in ns if x['report_q']==t)
            base=q.prev(t,4);last=q.prev(t)
            growth=[fmt(now['yoy'][k]['pct']) for k in fields]
            label=['企业数','职工数','积累基金']
            fastest=label[max(range(3),key=lambda j:D(growth[j]))]
            points=[v for v in ns if v['report_q']<=t]
            falling=[r['report_q'] for r in points[1:] if D(r['qoq']['accumulated_yi']['delta'])<0]
            put(group+'1','全国基本情况',
            f'分析截至{t}的全国数据。values依次填写本季企业数、职工数、积累基金的同比增幅（%），同比增幅最高的指标名（企业数/职工数/积累基金），本季积累基金环比增减额（亿元），表内环比下降的季度数（首行无基期不计），最近一个环比下降的季度（YYYYQn）。'
            'note说明本季基金同比和环比方向、哪个指标同比增速最快，并判断能否将基金变动直接归因于投资收益。',
            {'列':['季度','企业数_家','职工数_万人','积累基金_亿元'],'季度值':[[r['report_q'],*nation[r['report_q']]] for r in points]},
            [*growth,fastest,fmt(now['qoq']['accumulated_yi']['delta']),len(falling),falling[-1]],ev(points),
            ['基金同比方向','基金环比方向','最快指标','不推断收益成因'])
            s=scales[t]
            rows=sorted(s['items'],key=lambda r:r['manager_id'])
            d=sorted(rows,key=lambda r:-D(r['delta_wan']))
            m=mid(s,'M06')
            cr=fmt(sum(D(x['assets_wan']) for x in s['items'][:3])*100/D(s['total_wan']))
            put(group+'2','投管人规模',
            f'{t}全体投管人。values依次放当季规模前三的机构全名（各占一项）、三家合计占全行业百分比、环比增量最大的机构名、环比减少金额最多的机构名、招商基金当季规模名次、招商基金环比增减额（万元）。机构名称沿用表中原文。'
            'note区分存量第一和增量第一，写明两家机构名称及招商规模方向，并说明规模能否证明投资表现。',
            {'列':['机构',last+'管理规模_万元',t+'管理规模_万元'],'机构值':[[r['name'],r['previous_wan'],r['assets_wan']] for r in rows]},
            [*[r['name'] for r in s['items'][:3]],cr,d[0]['name'],d[-1]['name'],m['rank'],fmt(m['delta_wan'])],ev(rows)+[record(x,'previous_source') for x in rows],
            ['规模第一','增量第一','招商环比方向','不推断业绩'])
            b=perf(t,'SINGLE','EQ')
            p=mid(b,'M06')
            # 复测换比较对象，保留真实零值和无样本陷阱。
            comp=[mid(b,'M02'),p] if group=='B' else [p,mid(b,'M04')]
            diff=fmt(D(comp[0]['return_pct'])-D(comp[1]['return_pct']))
            put(group+'3','投管人业绩',
            f'先看{t}表。values依次放收益率前三机构名称（各一项）、招商基金名次、{comp[0]["name"]}减{comp[1]["name"]}的差值（百分点）、全组有效机构数。再看2025Q1附表，在同一个values末尾追加新华养老是否应参排、银华基金是否应参排（各填“是”或“否”）、银华基金可用收益率（缺失填null）。'
            'note点明当年累计收益领先者、真实零与无样本的排名区别，并说明这些信息能否证明择时能力。',
            {'主表':t+' 单一计划含权益类 当年累计，收益率单位%','列':['机构','收益率','状态'],'机构值':[[r['name'],r['return_pct'],r['excluded'] or 'VALID'] for r in sorted(b['items'],key=lambda r:r['manager_id'])],
            '附表_2025Q1集合计划固收当年累计_%':[[r['name'],r['return_pct'],r['excluded'] or 'VALID'] for r in pairs]},
            [*[r['name'] for r in b['items'][:3]],p['rank'],diff,b['valid_count'],*['是' if r['rank'] else '否' for r in pairs],pairs[1]['return_pct']],ev(b['items']+pairs),
            ['当年累计领先者','真实零可参排','无样本不参排','不推断择时能力'])
    return tasks
def prompt(c):
    return ('你为企业年金数据看板撰写洞察。仅根据输入，不补造原因、预测或外部信息。只输出一个严格JSON对象 {"values":[],"note":""}。'
    'values按指定顺序放数字、文字或null，保持一维，数值不带单位、百分号或千分位，四舍五入保留两位，名次及家数用整数。百分比增幅=（本期/基期-1）×100。'
    'note须为中文，120字以内，不出现数字或英文代号，简述有数据支撑的结论与局限。不要输出推理过程。\n'
    +c['question']+'\n'+compact(c['data']))
if __name__=='__main__':
    cases=build()
    print({k:c['expected'] for k,c in cases.items()})
    dump(OUT/'tasks.json',cases)
