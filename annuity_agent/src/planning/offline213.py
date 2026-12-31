"""Explicit offline limits and passive comparison. No shadow SQL, model or writes."""
from .reducer import temporal
from intent import hit,ask
def limited(s,mem):
    if mem.focus and not hit(s,'20[0-9]{2}') and not hit(s,'^(来源|出处|换成亿元|画柱状图|用表格)'):
        ask('离线模式请写出完整机构、期间和指标。',[],{})
def compare(s,mem,svc,tasks):
    from .validator import evidence
    ids=__import__('intent').identify(s,svc.aliases,[])
    return dict(time=temporal(s),metrics=evidence(s)[0],mentions=ids,
        bound=[t['plan']['metric'] for t in tasks] if type(tasks)==list else [],
        kind='offline_evidence_only')
