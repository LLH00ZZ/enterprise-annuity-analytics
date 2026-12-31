"""Focus is a projection of verified market results, never an extra SQL filter."""
from .contracts import require


def prepare(groups, tr):
    ids = tr.get('focus_ids')
    if not ids or tr.get('reference'):
        return []
    subjects = [g for g in groups if g['filters']['topic'] in ('scale', 'performance')
                and any(row.get('manager_id') for row in g['rows'])]
    require(subjects and len(set(ids)) == len(ids), 'focus_scope')
    for g in subjects:
        p = g['filters']
        require(not p['ids'] and not p.get('limit') and not p.get('negative'), 'focus_filter')
        present = {row['manager_id'] for row in g['rows']}
        require(set(ids) <= present, 'focus_missing')
    # One fully specified basis normally skips the grid. A market request with a
    # named focus still needs the same per-quarter drill-down and missing markers.
    perf = [g['filters'] for g in subjects if g['filters']['metric'] == 'return_pct']
    if len(perf) == 1 and not tr.get('overview_spec'):
        p = perf[0]
        tr['overview_spec'] = dict(groups=1, scope=[p[k] for k in ('plan', 'category', 'kind')],
                                   start=p['start'], end=p['end'], notes=[])
    return list(ids)


def attach(r, ids):
    if not ids or r.get('partial') or r['status'] != 'ok':
        return
    names = {x['manager_id']: x['name'] for g in r['groups'] for x in g['rows'] if x.get('manager_id')}
    r['focus_ids'] = ids
    r['answer'] = f"共 {len(names)} 家投管人，重点关注{'、'.join(names[m] for m in ids)}。\n" + r['answer']
