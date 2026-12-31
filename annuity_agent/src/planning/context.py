"""Only committed plans and bounded same-session references can reach the planner."""
import re,time,copy
from .memory import fields
from .contracts import require
from intent import ask,num

def build(mem,text,req,tr):
    anchor=req.get('base_turn_id') or mem.focus
    exact=re.search(r'第\s*([一二三四五六七八九十]|\d+)\s*轮',text)
    if exact:anchor='t'+str(num(exact[1]))
    elif re.search('上上轮|上上次|前两轮',text):
        anchor='t'+str(mem.revision-1)
    elif re.search('最初|一开始',text):anchor=next(iter(mem.plans),None)
    if anchor and anchor not in mem.plans:ask('该轮没有完整的查询结果，请指定有效轮次。',[],{})
    from .recall218 import references,context
    explicit=bool(exact or anchor!=mem.focus or req.get('base_turn_id'))
    ref=references(mem,text,anchor,explicit)
    if ref:
        anchor,item=ref
        tr['scope']=dict(mode='fixed',result_set_id=item['id'],ids=item['ids'],base=anchor)
    history=mem.history(anchor)
    if anchor and not re.search('上上|最初|一开始|以前|之前|第.+轮|早先',text):
        history={anchor:history[anchor]}
    if not explicit and not ref and re.search('之前那|以前那|早先那',text):
        from .memory import fields
        for t in list(mem.plans)[-6:]:
            history[t]=[fields(p) for p in mem.plans[t]['plans']]
    pending=copy.deepcopy(mem.pending or {})
    if pending and pending.get('expires',0)<time.monotonic():
        pending={'blocked':pending.get('blocked',['scope']),'expired':True}
    tr['anchor']=anchor
    ctx=dict(focus=anchor or '',history=history,pending=pending,
        explicit=bool(exact or anchor!=mem.focus or req.get('base_turn_id')),
        last_attempt=mem.last_attempt,revision=mem.revision,arm=mem.memory_options[0])
    ctx['memory']=context(mem,ctx,text)
    tr['memory']=dict(arm=ctx['arm'],window=mem.memory_options[1],chars=len(str(ctx['memory'])))
    return ctx

def model_context(ctx):
    d=ctx['pending']
    state={} if ctx.get('arm') in ('B','D') else {'当前焦点':ctx['focus'],'已确认':ctx['history']}
    return {**state,**ctx.get('memory',{}),'未完成':{k:d[k] for k in
            ('blocked','draft','expired','requests','groups') if k in d},'上次状态':ctx['last_attempt']}
