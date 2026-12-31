"""Quarterly paths from verified result rows. Never compound overlapping YTD windows."""
from collections import defaultdict
from decimal import Decimal as D
from planning import adapter as ad
from planning.contracts import require
from metrics.catalog import label

RETURN_METHOD = ('逐季读取同一计划、组合类别和收益期间的披露值。排名为 1 加严格高于该机构的有效机构数，'
                 '同值同名次，分母仅计有效机构。名次提升等于起始名次减结束名次。'
                 '同业中位数剔除自身。不同披露期的累计值不连乘。')
MISSING = {'NO_SAMPLE': '无样本', 'NOT_DISCLOSED': '未披露', 'DASH': '原表横线'}
SCALE = {'assets_wan', 'assets_yi', 'share_pct', 'portfolio_count', 'scale_rank', 'rank'}


def show(v):
    return f'{D(str(v)):,.2f}'


def _rank(r):
    if r.get('rank') is None:
        return '无可比排名'
    return f"{r['rank']}/{r['valid_count']}"


def _point(r):
    if r.get('return_pct') is None:
        return r['report_q'] + ' ' + MISSING.get(r.get('return_pct_status'), '无有效值')
    return f"{r['report_q']} {show(r['return_pct'])}%（{_rank(r)}）"


def _movement(series):
    if len(series) < 2 or any(x.get('rank') is None for x in series):
        return ''
    ranks = [int(r['rank']) for r in series]
    delta = ranks[0] - ranks[-1]
    if len(set(ranks)) == 1:
        return f'各季均列第 {ranks[0]} 名'
    if ranks[-1] == ranks[-2] == 1:
        n = 0
        for rank in reversed(ranks):
            if rank != 1:
                break
            n += 1
        return f'最近 {n} 个报告季均列第一'
    if delta == 0:
        return '期末名次与期初相同，期间有波动'
    result = ('上升' if delta > 0 else '下降') + f' {abs(delta)} 位'
    if len(ranks) > 2 and min(ranks[1:-1]) < min(ranks[0], ranks[-1]):
        best = series[ranks.index(min(ranks))]
        return f"期间最高为 {best['report_q']} 第 {best['rank']} 名，期末较期初{result}"
    return '期末排名较期初' + result


def _comparison(last, peers):
    """Use an industry leader only for a complete, same-quarter cohort."""
    valid = [r for r in peers if r.get('return_pct') is not None]
    if last.get('return_pct') is None or not valid:
        return ''
    if len(valid) == last['valid_count'] and len(valid) > 1:
        leaders = [r for r in valid if r.get('rank') == 1]
        if leaders and last['rank'] != 1:
            gap = D(leaders[0]['return_pct']) - D(last['return_pct'])
            others = f"等 {len(leaders)} 家" if len(leaders) > 1 else ''
            return f"期末落后首位的{leaders[0]['name']}{others} {show(gap)} 个百分点"
        if len(leaders) > 1:
            return f"期末与另外 {len(leaders)-1} 家并列第一"
        if leaders:
            second = max(D(r['return_pct']) for r in valid if r['rank'] != 1)
            return f"期末领先第二名 {show(D(last['return_pct'])-second)} 个百分点"
    if last.get('peer_median_pct') is not None:
        return f"期末剔除自身的同业中位数为 {show(last['peer_median_pct'])}%"
    return ''


def _leaders(by_quarter):
    parts = []
    for q, rows in sorted(by_quarter.items()):
        valid = [r for r in rows if r.get('return_pct') is not None]
        if not valid:
            parts.append(q + ' 无有效值')
            continue
        high = max(D(r['return_pct']) for r in valid)
        names = [r['name'] for r in valid if D(r['return_pct']) == high]
        winner = '、'.join(names[:2])
        if len(names) > 2:
            winner += f'等 {len(names)} 家'
        parts.append(f"{q} {winner} {show(high)}%" + ('（并列）' if len(names) > 1 else ''))
    return '各季本次结果中收益率最高的机构为' + '，'.join(parts) + '。'


def returns(g, focus):
    p = g['filters']
    rows = g['rows']
    title = ad.base_service.performance_label(rows[0]) + '收益率'
    by_quarter = defaultdict(list)
    by_manager = defaultdict(list)
    for r in rows:
        by_quarter[r['report_q']].append(r)
        by_manager[r['manager_id']].append(r)
    if not focus and not p['ids']:
        return title + '。' + _leaders(by_quarter), 'industry'
    selected = focus or p['ids']
    pieces = []
    available = False
    for mid in selected:
        seq = sorted(by_manager[mid], key=lambda r:r['report_q'])
        if not seq:
            continue
        require(len({x['report_q'] for x in seq}) == len(seq), 'duplicate_quarter')
        name = seq[-1]['name']
        if not any(x.get('return_pct') is not None for x in seq):
            pieces.append(f'{name}在所选报告季均无有效值，不参与排名。')
            continue
        available = True
        parts = [name + ' ' + '，'.join(_point(x) for x in seq), _movement(seq)]
        if len(selected) == 1:
            last = seq[-1]
            parts.append(_comparison(last, by_quarter[last['report_q']]))
        pieces.append('。'.join(x for x in parts if x) + '。')
    if not pieces:
        return None
    if not available and focus:
        pieces.append(_leaders(by_quarter))
    return title + '，' + ''.join(pieces), ('focus' if focus else 'path') if available else 'missing_focus'


def scale(g, focus):
    """A scale rank is only meaningful for assets or share, never portfolio count."""
    key = g['filters']['metric']
    title, unit = label(key)
    lines = []
    for mid in focus:
        seq = sorted([r for r in g['rows'] if r['manager_id'] == mid], key=lambda r:r['report_q'])
        if not seq:
            continue
        points = []
        for r in seq:
            value = r.get(key)
            if value is None:
                item = '无有效值'
            elif key in ('rank', 'scale_rank'):
                item = _rank(r)
            elif key == 'portfolio_count':
                item = f'{value} 个'
            else:
                number = f'{D(value):.4f}' if key == 'share_pct' else show(value)
                item = f'{number} {unit}（规模排名 {_rank(r)}）'
            points.append(r['report_q'] + ' ' + item)
        lines.append(seq[-1]['name'] + title + '，' + '，'.join(points) + '。')
    return ''.join(lines)


def build(g, focus):
    """Construct one auditable trajectory per basis. Respect ordinary pairwise differences."""
    p = g['filters']
    k = p['metric']
    if focus and k in SCALE:
        text = scale(g, focus)
        if text:
            return text, 'focus', g['method']
    if k not in ('return_pct', 'performance_rank') or p.get('negative') or p.get('limit') or 'cut' in p:
        return
    if not focus and (p['start'] == p['end'] or g.get('delta') or len(p['ids']) > 2):
        return
    result = returns(g, focus)
    if result:
        text, kind = result
        return text, kind, RETURN_METHOD + (' 领先差额为同季度两家披露收益率之差，单位为百分点。' if focus else '')
