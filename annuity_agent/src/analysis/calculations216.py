"""Whitelisted insight calculations. Inputs reference a fixed release, never model numbers."""
from contextlib import closing
from decimal import Decimal as D
from collections import defaultdict
import sqlite3

from metrics.catalog import label
from metrics.projection import load
from planning import adapter as ad
from planning.contracts import require, Invalid

NATIONAL = set(ad.cat.NAT)
AMOUNTS = {'assets_yi', 'assets_wan'}
SCALE = AMOUNTS | {'portfolio_count', 'share_pct', 'scale_rank', 'rank', 'total_wan'}
RANK = {'scale_rank', 'rank'}


def number(v, places=2):
    """Use more decimals for a small nonzero change; never print minus zero."""
    d = D(v)
    require(d.is_finite(), 'invalid_number')
    while d and not round(d, places) and places < 10:
        places += 1
    return format(d, f',.{places}f')


def growth(old, new):
    return (new-old)*100/old if old > 0 else None


def movement(delta, unit, prec=2, up='增加', down='减少'):
    if not delta:
        return '持平'
    return f'{up if delta > 0 else down} {number(abs(delta),prec)} {unit}'


def relation(start, end):
    if start == ad.cat.q.prev(end, 1):
        return '环比'
    if start == ad.cat.q.prev(end, 4):
        return '同比'
    return '区间'


def evaluate(spec):
    """Execute a closed operation against frozen operands, preserving full precision."""
    op = spec['op']
    require(op in ('change', 'market_gap', 'share', 'rank'), 'unknown_operation')
    now = spec['current']
    k = spec['metric']
    name = spec['name']
    title, unit = label(k)
    if k in RANK:
        title = '规模排名'
    places = 0 if k in RANK | {'enterprise_count','portfolio_count'} else 4 if k == 'share_pct' else 2
    current = D(now['value'])
    suffix = unit if unit=='%' else ' '+unit
    text = f"{now['q']} {name}{title}为 {number(current,places)}{suffix}"
    if op=='rank':
        text = f"{now['q']} {name}管理规模排名第 {number(current,0)} 名"
    terms = []
    results = []
    for base in spec['bases']:
        before = D(base['value'])
        pair = f"{base['q']} 至 {now['q']}"
        mode = relation(base['q'], now['q'])
        require(base['q'] < now['q'], 'wrong_period_order')
        diff = current-before
        pct = growth(before, current)
        result = dict(start=base['q'], end=now['q'], period=mode)
        old = number(before, places)
        new = number(current, places)
        if op == 'market_gap':
            sector = growth(D(base['total']), D(now['total']))
            require(pct is not None and sector is not None, 'missing_denominator')
            gap = pct-sector
            result.update(rate=str(pct), industry_rate=str(sector), gap_pp=str(gap))
            detail = '与市场持平' if not gap else ('高于' if gap > 0 else '低于')+'市场 '+number(abs(gap))+' 个百分点'
            text = f"{pair}，全市场管理规模增幅为 {number(sector)}%，{name}增幅{detail}"
            formula = '机构与市场分别按（期末规模 ÷ 期初规模 − 1）× 100% 计算。机构增幅减去市场增幅，差值用百分点表示。市场为两季各自在册投管人规模之和。'
            terms.append(f"{pair}，{name}从 {base['value']} {unit}变为 {now['value']} {unit}，全市场从 {base['total']} 万元变为 {now['total']} 万元。")
        elif op == 'rank':
            from comparison218 import difference
            gain=difference('scale_rank',current,before)
            result['gain'] = str(gain)
            text += (f"，与 {base['q']} 持平" if not diff else f"，较 {base['q']} "+movement(gain,'名',0,'上升','下降'))
            formula = '规模排名为当季管理规模更大的机构数加一。基期名次减本期名次，正值表示提升。'
        elif op == 'share':
            result['delta_pp'] = str(diff)
            text += (f"，与 {base['q']} 持平" if not diff else
                     f"，较 {base['q']} 的 {old}% "+movement(diff,'个百分点',6,'上升','下降'))
            formula = '份额为本机构规模占当季全体投管人规模之比。用未舍入的本期份额减基期份额，单位为百分点。'
            terms.append(f"{pair}，行业分母分别为 {base['total']}、{now['total']} 万元。")
        else:
            result.update(delta=str(diff), rate=str(pct) if pct is not None else None)
            if spec['interval']:
                text = f"{pair}，{name}{title}从 {old} {unit}变为 {new} {unit}"
            text += '，'+('' if spec['interval'] else f"较 {base['q']} ")+movement(diff,unit,places)
            if pct is not None:
                text += f"，{mode}"+('增长' if pct>0 else '下降' if pct<0 else '增幅为')+f" {number(abs(pct))}%"
            else:
                text += '，基期为零，未计算增幅'
            formula = '增量 = 本期值 − 基期值。增幅 = 增量 ÷ 基期值 × 100%，仅在基期为正时计算。'
            if k == 'assets_yi':
                formula += '原始规模以万元计，除以 10,000 换算为亿元。'
            terms.append(f"{pair}，{mode}基期值 {base['value']} {unit}，本期值 {now['value']} {unit}。")
        results.append(result)
    require(results, 'missing_baseline')
    return text+'。', formula+''.join(terms), results


def _source_rows(db, required, field):
    ids = sorted(required)
    if not ids:
        return []
    # The only interpolated SQL is a list of parameter markers.
    q = 'SELECT * FROM v_data_source WHERE field_name=? AND record_id IN ('+','.join('?' for _ in ids)+')'
    out = []
    for raw in db.execute(q,[field,*ids]):
        x = dict(raw)
        rid = x['record_id']
        require(x['value_status']=='VALID' and x['report_id']=='N-'+required[rid], 'unverified_input')
        x['url'] = f"/api/source/{rid}/{field}"+(f"#page={x['page']}" if x.get('page') else '')
        out.append(x)
    require({s['record_id'] for s in out} == set(ids), 'missing_proof')
    return out


def _national(k, row, quarter, interval, official):
    x = official.execute('select * from national_snapshot where report_q=?',(quarter,)).fetchone()
    if x is None or x[k] is None or x[k+'_status']!='VALID':
        return
    if quarter != row['report_q']:
        token = 'yoy' if relation(quarter,row['report_q'])=='同比' else 'qoq'
        if (not interval or relation(quarter,row['report_q'])!='区间') and row.get(k+'_'+token+'_reason'):
            return
    return dict(q=quarter, value=str(x[k]), record=x['record_id']), {x['record_id']:quarter}


def _scale(k, row, quarter, markets, sector):
    table = markets.get(quarter)
    if not table:
        return
    x = table['rows'].get(row.get('manager_id'))
    if not x and k != 'total_wan':
        return
    total = D(table['total'])
    if k=='total_wan':
        v = total
    elif k=='portfolio_count':
        if x[k] is None:
            return
        v = D(x[k])
    elif k in RANK:
        v = D(x['rank'])
    elif k=='share_pct':
        v = D(x['assets_wan'])*100/total
    else:
        v = D(x['assets_wan'])/(10000 if k=='assets_yi' else 1)
    point = dict(q=quarter, value=str(v), record=x['record_id'] if x else None)
    if sector or k in RANK | {'share_pct','total_wan'}:
        point['total'] = str(total)
        return point, {r['record_id']:quarter for r in table['rows'].values()}
    return point, {x['record_id']:quarter}


def _prepare(g, k, rr, version, db, official, sector=False):
    start, end = g['filters']['start'], g['filters']['end']
    interval = start != end
    if rr[-1]['report_q']!=end or rr[0]['report_q']!=start:
        return
    a, b = rr[0], rr[-1]
    if b.get(k) is None or a.get(k) is None:
        return
    if k=='operating_assets_yi' and len({r.get('asset_label') for r in rr})>1:
        return
    if k in NATIONAL:
        select = lambda q: _national(k,b,q,interval,official)
    else:
        markets = load(version)
        select = lambda q: _scale(k,b,q,markets,sector)
    cur = select(end)
    if not cur:
        return
    now, required = cur
    def matches(row, point):
        if k!='total_wan':
            require(point['record']==row['record_id'], 'mismatched_record')
        tolerance = D('.00000051') if k=='share_pct' else D(0)
        require(abs(D(point['value'])-D(row[k]))<=tolerance,'mismatched_operand')
    matches(b,now)
    periods = [start] if interval else [ad.cat.q.prev(end,1),ad.cat.q.prev(end,4)]
    if sector:
        periods = periods[:1]
    if not interval and g['filters'].get('period') in ('qoq','yoy') and not g['filters'].get('second_period'):
        periods = [ad.cat.q.prev(end,4 if g['filters']['period']=='yoy' else 1)]
    bases = []
    for q in periods:
        base = select(q)
        if not base:
            continue
        point, sources = base
        if interval:
            matches(a,point)
        if sector and D(point['value'])<=0:
            continue
        required.update(sources)
        bases.append(point)
    if not bases:
        return
    op = 'market_gap' if sector else 'share' if k=='share_pct' else 'rank' if k in RANK else 'change'
    name = '' if k=='total_wan' else b.get('name') or '全国'
    spec = dict(op=op, metric=k, name=name, current=now, bases=bases, interval=interval)
    field = k if k in NATIONAL or k=='portfolio_count' else 'assets_wan'
    refs = _source_rows(db,required,field)
    text, formula, results = evaluate(spec)
    return dict(spec=spec,text=text,formula=formula,results=results,refs=refs)


def candidates(g, version, allow_market=True):
    """Construct only same-subject, same-metric comparisons with field-level references."""
    k = g['filters']['metric']
    if k not in NATIONAL | SCALE or g['status']!='ok' or not g['rows']:
        return [], []
    if k in SCALE and k!='total_wan' and not 1<=len(g['filters'].get('ids',()))<=2:
        return [], []
    groups = defaultdict(list)
    for row in g['rows']:
        groups[row.get('manager_id')].append(row)
    if len(groups)>2:
        return [], []
    facts, notes = [], []
    if k=='operating_assets_yi' and (len({r.get('asset_label') for r in g['rows']})>1 or
            any('ASSET_BASIS_CHANGED' in str(v) for v in g['rows'][-1].values())):
        notes.append('运作资产的统计口径有调整，已跳过口径不同的基期。')
    with closing(ad.cat.ro(ad.cat.CACHE)) as db, closing(ad.cat.ro()) as official:
        for rr in groups.values():
            modes = (False,True) if allow_market and len(groups)==1 and k in AMOUNTS else (False,)
            for sector in modes:
                try:
                    candidate = _prepare(g,k,rr,version,db,official,sector)
                    if candidate:
                        facts.append(candidate)
                except (Invalid, ArithmeticError, sqlite3.Error, ValueError, KeyError):
                    notes.append('本项基期数据或来源未通过核验，未展示推算结果。')
    return facts, notes
