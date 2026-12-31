"""Session-local, versioned dialogue record. Excerpts are data, never authorizations."""
from collections import OrderedDict
import os,re,copy
from .contracts import pack,require
from intent import ask,num

def settings(cfg):
    arm=cfg.get('memory_arm',os.getenv('ANNUITY_MEMORY','E'))
    n=int(cfg.get('recent_n',os.getenv('ANNUITY_RECENT','3')))
    require(arm in ('A','B','C','D','E','E-index','E-summary') and 1<=n<=8,'memory_config')
    return arm,n

def sets(r):
    result=[]
    for g in r.get('groups',[]):
        f=g['filters'];rows=g['rows']
        ids=list(dict.fromkeys(x['manager_id'] for x in rows if x.get('manager_id')))
        result.append(dict(id=r['turn_id']+'.'+g['id'],result=r.get('result_id'),metric=f['metric'],ids=ids,
            start=f['start'],end=f['end'],unit=g.get('unit') or next((c['unit'] for c in g['columns'] if c['key']==f['metric']),''),
            count=len(rows),records=[x['record_id'] for x in rows],
            sources=list(dict.fromkeys((s['record_id'],s['field_name']) for s in g['sources'])),
            sort={k:f[k] for k in ('limit','asc','include_ties') if k in f},scope=r.get('selection'),
            facts=[x['id'] for x in r.get('fact_set',{}).get('choices',[]) if g['id'] in x['groups']]))
    return result

def retired(s,t):
    for name in ('plans','summary','snapshots','insights','abstracts'):
        getattr(s,name).pop(t,None)
    if t in s.dialogue:
        s.dialogue[t]=dict(s.dialogue[t],state='superseded',sets=[],insight=[])
        getattr(s,'plots',{}).pop(s.dialogue[t]['request'],None)

def record(s,r,original,text,base,committed,cfg):
    tid=r['turn_id'];u=r['understanding']
    if not original:original=text
    if not text or r.get('status')=='denied':original='[未保留原文]'
    anchor=u.get('anchor') or base
    if committed and (u.get('undo') or re.search('说错|弄错|口误|打错|写错|纠正|更正|我错了|不是.+(?:而是|是)|搞错',text)):
        old=base if u.get('undo') else anchor
        if old and old!=tid:retired(s,old)
        r['superseded']=old
    entry=dict(turn=tid,base=anchor,question=original,rewrite=u.get('rewrite'),answer=r['answer'],
               request=r['request_id'],revision=s.revision,version=r['data_version'],status=r['status'],
               state='confirmed' if committed else 'unconfirmed',action=u.get('route'),insight=[],
               names={x['manager_id']:x['name'] for g in r.get('groups',[]) for x in g['rows'] if x.get('manager_id') and x.get('name')},
               changes=u.get('changes') or [],view=[g['kind'] for g in r.get('charts',[])],
               sets=sets(r) if committed else [])
    if committed and r.get('focus_ids'):entry['focus_ids']=list(r['focus_ids'])
    s.dialogue[tid]=entry
    while len(s.dialogue)>100:
        old=next(k for k in s.dialogue if k!=s.focus)
        del s.dialogue[old]
        retired(s,old)
    # No generative summary or numerical claims. Every reference is resolvable.
    if os.getenv('ANNUITY_SUMMARY','1')!='0':
        try:
            for t,row in list(s.dialogue.items())[:-1]:
                if t not in s.abstracts and row['state']=='confirmed':
                    s.abstracts[t]=dict(turn=t,version=row['version'],topics=list(dict.fromkeys(x['metric'] for x in row['sets'])),
                        refs=[x['id'] for x in row['sets']],periods=sorted({x['end'] for x in row['sets']}),
                        actors=list(dict.fromkeys(i for x in row['sets'] for i in x['ids'])),
                        preferences=re.findall('只看表格|不要分析|不要解读|用万元|用亿元',row['question']),
                        correction=bool(re.search('更正|纠正|错了',row['question'])))
        except (ValueError,TypeError,KeyError):r['warnings'].append('历史摘要暂不可用，可按轮次引用。')

def references(mem,s,anchor,explicit):
    if re.search('每季度|每季各|全行业|全市场|整个市场|重新排|各季的前',s):return
    m=re.search(r'(?:这|那|上述|刚才的|前面(?:的|那)?|最初的?)([一二三四五六七八九十两\d]+)家',s)
    if not m and not re.search('名单不变|原名单|这些机构|这批|这几家|那批|那组|那几家|其中|它们|上述机构|里面|这组|前面那|原来那|这一批|这几个|刚才的名单|它(?!们)',s):return
    n=num(m[1].replace('两','二')) if m else None
    remote=bool(re.search('之前|早先|上次研究|以前',s) and re.search('那批|那几家|那组|名单',s))
    # The active market and its highlighted subset are competing referents.
    # Keep both available to the model instead of fixing the entire row set.
    if not remote and mem.plans.get(anchor,{}).get('focus_ids'):
        return
    candidates={}
    for t,row in reversed(mem.dialogue.items()):
        if t not in mem.plans or row['state']!='confirmed' or (explicit and t!=anchor):continue
        if not (n or remote) and t!=anchor:continue
        for x in row['sets']:
            if x['ids'] and (not n or n==len(x['ids'])):
                candidates.setdefault(tuple(sorted(x['ids'])),(t,x))
    if n and not candidates:ask('未找到对应人数的有效名单，请指定查询轮次或重新选择机构。',[],{'blocked':['reference']})
    if remote and not candidates:ask('没有可用的历史机构名单，请指定机构。',[],{'blocked':['reference']})
    if len(candidates)>1 and (n or remote):
        # Labels never supply an institution or query condition.
        labels=[]
        for t,x in candidates.values():
            names=mem.dialogue[t].get('names',{})
            actors='、'.join(names.get(i,i) for i in x['ids'][:5])
            labels.append('第'+t[1:]+'轮（'+x['end']+'，'+actors+('等' if len(x['ids'])>5 else '')+'）')
        ask('有多份符合条件的名单，请指定轮次。',labels[:5],{'blocked':['reference']})
    if len(candidates)==1:return next(iter(candidates.values()))

def context(mem,ctx,s):
    arm,n=mem.memory_options
    entries=[x for x in mem.dialogue.values() if x['state']!='superseded']
    def qa(row,full):
        a=row['answer']
        if not full and len(a)>220:a=a[:180]+'…详见'+row['turn']
        return [row['turn'],row['state'],row['question'],a,row['insight'] if full else row['insight'][:1]]
    data={}
    if arm=='A':return data
    if arm=='B':
        data['原始历史']=[qa(row,True) for row in entries]
        if len(pack(data))>48000:ask('历史原文已超出输入预算，请新开会话。',[],{})
        return data
    if arm!='D':data['近期问答']=[qa(row,False) for row in entries[-n:]]
    focus=mem.plans.get(ctx['focus'],{}).get('focus_ids')
    if focus:data['上轮仅重点关注且保留同业明细']=focus
    if arm in ('D','E','E-index') and os.getenv('ANNUITY_SUMMARY','1')!='0':
        old=entries[:-n] if arm!='D' else entries
        summaries=[mem.abstracts[x['turn']] for x in old if x['turn'] in mem.abstracts]
        topics={p['metric'] for p in ctx['history'].get(ctx['focus'],[])}
        data['历史摘要']=[{k:v for k,v in x.items() if k!='version'} for x in summaries if
            arm=='D' or x['turn']==ctx['focus'] or topics.intersection(x['topics']) or x['correction']][-6:]
        if arm=='D' and entries:
            x=entries[-1]
            data['主题']=[(y['metric'],y['end'],y['ids']) for y in x['sets']][:3]
    if arm in ('E','E-summary'):
        turns=list(dict.fromkeys([ctx['focus'],*[x['turn'] for x in reversed(entries[-n:])]]))
        data['结果索引']=[{k:x[k] for k in ('id','metric','ids','end','count')} for t in turns for x in mem.dialogue.get(t,{}).get('sets',[])][:6]
    for k in ('历史摘要','近期问答','结果索引'):
        while len(pack(data))>2600 and len(data.get(k,[]))>1:data[k].pop(-1 if k=='结果索引' else 0)
    return data
