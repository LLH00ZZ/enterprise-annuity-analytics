"""Additional shared SVG/PPT plots. All coordinates use the bound result, never model output."""
from decimal import Decimal as D
from statistics import median
from .draw import COLORS, FAINT, GREY, INK, NEG, fmt

TEAL = COLORS[0]
BLUE = COLORS[2]
PALE = '#f4f7f9'


def rank_points(spec):
    """One global stable sort before pagination. Ties retain the original order."""
    direction = 1 if spec['rank'] else -1
    def key(t):
        value = t['value']
        return (value is None, 0 if value is None else direction * D(str(value)))
    return sorted(spec['points'], key=key)


def dot_points(spec):
    order = {name: i for i, name in enumerate(spec['names'])}
    return sorted(spec['points'], key=lambda t: (t['q'], order[t['name']]))


def _continuous(points, periods):
    # Respect all time breaks from binding.make, including missing rows,
    # changes of accounting basis and resets of year-to-date returns.
    if any(t is None or t['value'] is None for t in points):
        return False
    def index(q):
        return int(q[:4]) * 4 + int(q[-1])
    return all(not t['start'] and index(t['q']) == index(q) + 1
               for t, q in zip(points[1:], periods))


def draw_variant(c, kind, compare, txt, line, box, dot, hint):
    """Cleveland dots, ordered lollipops, paired endpoints or a cross-sectional range."""
    points, names, qs = c['points'], c['names'], c['periods']
    unit = c['unit']
    digits = 4 if c['field'] in ('share_pct', 'share_change_pp', 'period_share_pp') else 2
    def number(v):
        return fmt(v, digits)

    def cell(x, y, label, color=INK, tip='', width=122):
        # Reserve a bounded width even for amounts in ten-thousands and unreported values.
        em = sum(.66 if ch.isascii() else 1.04 for ch in label)
        txt(x, y + 5, label, min(15, int(width / max(em, 1))), color, 'end', tip)

    def ruler(values, left, right, n, stride, zero=False):
        # Exclude missing data; use one horizontal axis for the entire result.
        first = 147
        if n == 1:
            first, stride = 165, 70
        last = first + (n - 1) * stride
        for i in range(1, n, 2):
            box(14, first + i * stride - stride / 2, 832, stride, PALE)
        for i in range(n):
            y = first + i * stride
            line(left, y, right, y)
        if not values:
            txt((left + right) / 2, 119, '无有效数值', 14, GREY, 'middle')
            return lambda v: left, first, stride, last + stride // 2 + 14
        lo, hi = min(values), max(values)
        if zero or lo == hi:
            lo, hi = min(lo, D(0)), max(hi, D(0))
        def pos(v):
            return (left + right) / 2 if hi == lo else left + (right - left) * float((D(str(v)) - lo) / (hi - lo))
        for v in sorted({lo, hi}):
            x = pos(v)
            align = 'middle' if hi == lo else 'start' if v == lo else 'end'
            txt(x, 119, number(v), 13, GREY, align)
            line(x, 126, x, last + stride / 2, GREY if not v else FAINT)
        if lo < 0 < hi:
            x = pos(0)
            line(x, 126, x, last + stride / 2, GREY, 1.4)
            if min(x - left, right - x) > 112:
                txt(x, 119, '0', 13, GREY, 'middle')
        return pos, first, stride, last + stride // 2 + 14

    def marker(x, y, color, tip, hollow=False):
        if hollow:
            dot(x, y, color, tip, 7.5)
            dot(x, y, 'white', tip, 5)
        else:
            dot(x, y, color, tip, 4.5)

    def legend(first, second):
        marker(612, 114, BLUE, first, True)
        txt(706, 119, first, 14, BLUE, 'end')
        marker(762, 114, TEAL, second)
        txt(840, 119, second, 14, TEAL, 'end')

    if kind in ('dot', 'rankbar'):
        ranked = kind == 'rankbar'
        rows = rank_points(c) if ranked else dot_points(c)
        values = [D(str(t['value'])) for t in rows if t['value'] is not None]
        if compare:
            values.extend(D(str(t['peer'])) for t in rows if t['peer'] is not None)
            legend('同业中位数', '本机构')
        else:
            txt(840, 119, '数值', 14, TEAL, 'end')
        if ranked:
            heading = '按名次从小到大排列' if c['rank'] else '按数值从高到低排列'
        else:
            heading = '按季度和机构对照' if len(qs) > 1 else '单季数值对照'
        if c['rank']:
            heading += '，名次越小越靠前'
        txt(20, 91, heading, 15, INK)
        multi = len(qs) > 1
        left, right = 212 if multi else 157, 574 if compare else 695
        pos, first, stride, height = ruler(values, left, right, len(rows), 39 if compare else 34, zero=ranked)
        for i, t in enumerate(rows):
            y = first + i * stride
            label = (t['q'] + '    ' if multi else '') + t['name']
            tip = hint(t)
            txt(20, y + 5, label, 14, INK, 'start', tip)
            if compare:
                v = t['peer']
                other = '同业中位数 · ' + t['q'] + ' · ' + (number(v) + unit if v is not None else '未披露')
                if v is not None:
                    marker(pos(v), y - 7, BLUE, other, True)
                cell(706, y, number(v), BLUE, other)
            v = t['value']
            if v is None:
                cell(840, y, t['missing'] or '缺失', GREY, tip)
                continue
            color = NEG if D(str(v)) < 0 and not compare else TEAL
            if ranked and D(str(v)) != 0:
                line(pos(0), y, pos(v), y, color, 3)
            marker(pos(v), y + (7 if compare else 0), color, tip)
            cell(840, y, number(v), color, tip)
        return height

    if kind == 'slope':
        by = {(t['name'], t['q']): t for t in points}
        rows = []
        for name in names:
            sequence = [by.get((name, q)) for q in qs]
            rows.append((name, sequence[0], sequence[-1], _continuous(sequence, qs), False))
            if compare:
                linked = rows[-1][3] and all(t.get('peer') is not None for t in sequence)
                rows.append(('同业中位数', sequence[0], sequence[-1], linked, True))
        endpoints = []
        for _, start, end, _, is_peer in rows:
            field = 'peer' if is_peer else 'value'
            endpoints.extend(D(str(t[field])) for t in (start, end) if t and t[field] is not None)
        label = '首尾对照'
        if any(not row[3] for row in rows):
            label += '，缺值、口径变化或累计期重置时不连线'
        elif c['rank']:
            label += '，名次越小越靠前'
        txt(20, 91, label, 15, INK)
        legend(qs[0], qs[-1])
        pos, first, stride, height = ruler(endpoints, 155, 574, len(rows), 46)
        for i, (name, start, end, linked, is_peer) in enumerate(rows):
            y = first + i * stride
            txt(20, y + 5, name, 15, INK)
            field = 'peer' if is_peer else 'value'
            if linked:
                line(pos(start[field]), y, pos(end[field]), y, '#7796ab', 3)
            for t, q, x, color, hollow in [(start, qs[0], 706, BLUE, True), (end, qs[-1], 840, TEAL, False)]:
                v = t[field] if t else None
                if v is None:
                    cell(x, y, t['missing'] if t and not is_peer else '—', GREY)
                    continue
                tip = name + ' · ' + q + ' · ' + number(v) + unit if is_peer else hint(t)
                marker(pos(v), y, color, tip, hollow)
                cell(x, y, number(v), color, tip)
        return height

    # Each range describes only the selected institutions for one quarter.
    # Compute the median of the unrounded original values, not the displayed labels.
    samples = {q: [] for q in qs}
    for t in points:
        if t['value'] is not None:
            samples[t['q']].append(D(str(t['value'])))
    txt(20, 91, '所选机构的分布区间，圆点表示中位数，缺失值不参与计算', 15, INK)
    txt(20, 119, '报告季', 14)
    txt(146, 119, '有效家数', 14, GREY, 'end')
    for x, label in [(584, '最小值'), (712, '中位数'), (840, '最大值')]:
        txt(x, 119, label, 14, TEAL if x == 712 else GREY, 'end')
    values = [v for nums in samples.values() for v in nums]
    pos, first, stride, height = ruler(values, 169, 451, len(qs), 37)
    for i, q in enumerate(qs):
        y = first + i * stride
        data = samples[q]
        txt(20, y + 5, q, 15, INK)
        txt(146, y + 5, f'{len(data)} / {len(names)}', 14, GREY, 'end')
        if not data:
            txt(840, y + 5, '无有效数值', 14, GREY, 'end')
            continue
        low, mid, high = min(data), median(data), max(data)
        # The midpoint of two disclosed readings may need one more decimal place.
        mid_text = fmt(mid, digits + 1)
        tip = q + ' · ' + str(len(data)) + ' 家有效 · 中位数 ' + mid_text + unit
        if low != high:
            line(pos(low), y, pos(high), y, '#8dbbc1', 5)
            for v in (low, high):
                line(pos(v), y - 6, pos(v), y + 6, TEAL, 2)
        dot(pos(mid), y, TEAL, tip, 5.5)
        for x, v in [(584, low), (712, mid), (840, high)]:
            cell(x, y, mid_text if x == 712 else number(v), TEAL if x == 712 else INK, tip, 119)
    return height
