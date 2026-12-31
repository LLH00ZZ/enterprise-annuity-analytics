"""Independent SQLite and Decimal answer key. No use of service metrics or plans."""
from decimal import Decimal as D
from statistics import median
from .holdout import frozen
from .baseline import DB,digest,save
from .replay import code
from pathlib import Path
import json,sys,re
NAT=['employee_wan','enterprise_count','operating_assets_yi','accumulated_yi']
IND=['cr5_pct','cr3_pct','cr10_pct','hhi']
def build(cases,qs,nat,scale,perf,names):
    def expected(k,m,q,basis):
        if k in NAT+['overview']:
            r=nat[q];return (r['record_id'],{v:r[v] for v in (NAT if k=='overview' else [k])})
        if basis:
            i,j,h=basis
            cond=('SINGLE' if i=='S' else 'COLLECTIVE','FI' if j=='F' else 'EQ','YTD' if h=='Y' else 'ROLL3_CUM')
            x=perf[(q,m,*cond)]
            valid=[D(p['return_pct']) for (d,who,*c),p in perf.items() if d==q and who!=m and tuple(c)==cond and p['return_pct'] is not None]
            if k in ('vs_median_pp','peer_median_pct'):
                val=median(valid) if k=='peer_median_pct' else D(x['return_pct'])-median(valid)
            else:val=x[k]
            return (x['record_id'],{k:val})
        ss=sorted([D(scale[q,n]['assets_wan']) for n in names],reverse=True);sumall=sum(ss)
        if k in IND:
            v=sum((a*100/sumall)**2 for a in ss) if k=='hhi' else sum(ss[:int(k[2:-4])])*100/sumall
            return (None,{k:v})
        item=scale[q,m];val=D(item['assets_wan'])
        if k in ('qoq_pct','yoy_pct','delta_wan','yoy_wan'):
            p=D(scale[qs[qs.index(q)-(4 if k.startswith('yoy') else 1)],m]['assets_wan'])
            v=(val-p)*(100/p if k.endswith('pct') else 1)
        else:v=dict(assets_wan=val,assets_yi=val/10000,portfolio_count=item['portfolio_count'],scale_rank=1+sum(x>val for x in ss),share_pct=val*100/sumall,mean_wan=val/D(item['portfolio_count']))[k]
        return (item['record_id'],{k:v})
    for group in cases:
        for t in group['turns']:
            p=t['period'].split(':')
            t['rows']={}
            if not t['fields']:continue
            periods=qs[qs.index(p[0]):qs.index(p[-1])+1]
            for k in t['fields']:
                xs=[]
                for q in periods:
                    actors=sorted(names) if t['ids']==['*'] else t['ids'] or [None]
                    for m in actors:
                        rid,data=expected(k,m,q,t['basis'])
                        xs.append(dict(actor=m,q=q,record=rid,values={a:(str(b) if b!=None else None) for a,b in data.items()}))
                t['rows'][k]=xs
    return cases
def freeze(dest,seed,data=None):
    cases=build(*(data or frozen(seed)))
    assert len(cases)>=30 and all(4<=len(g['turns'])<=8 for g in cases)
    dest.mkdir()
    save(dest/'fixed.json',dict(seed=seed,db=digest(DB),source=code(),cases=cases,
        rules='按指标、报告季、机构顺序、收益三维、原始记录、数值、图型和解读证据核对。新问题冻结后不改判定。拒答保留焦点，明确缺失不填零。'))
    (dest/'fixed.sha256').write_text(digest(dest/'fixed.json'),'ascii')
class Wrong(Exception):pass
class Block(Exception):pass
def check(condition,error):
    if not condition:raise Wrong(error)
def grade(t,r,ai,export):
    want=t.get('status','ok');answer=r['answer'];status=r['status'];plan=r.get('planning_summary',{})
    if status in ('stale','error'):raise Block('服务或核验失败')
    if want in ('reject','clarify'):
        check(not plan.get('state_committed') and not r.get('groups'),'错误提交')
        if want=='reject':
            if status not in ('unsupported','unavailable') or not re.search('单季|重叠|省|地区|未披露|未在本库披露|未发布|无法|缺少|不在|范围|不支持|不能|没有|口径|尚未',answer):raise Block('限制解释')
        elif status!='need_clarification' or not r.get('choices'):raise Block('澄清缺失')
        return
    if not r.get('groups') or status not in (['no_data','ok'] if want=='missing' else ['ok']):raise Block('未给数据')
    if want=='missing':
        check('无有效样本' in answer or '无样本' in answer,'缺失原因')
        check(not plan['state_committed'],'缺失覆盖焦点')
    gs=r['groups'];metrics=[g['filters']['metric'] for g in gs]
    check(sorted(t['fields'])==sorted(metrics),'指标')
    for g in gs:
        p=g['filters'];k=p['metric'];rows=g['rows'];expected=t['rows'][k]
        check(p['start']==t['period'].split(':')[0] and p['end']==t['period'].split(':')[-1],'季度')
        if t['basis']:
            check(''.join(p[x][0] for x in ('plan','category','kind'))==t['basis'],'收益口径')
        check(len(rows)==len(expected),'行数')
        if t['ids']==['*']:rows=sorted(rows,key=lambda x:(x['report_q'],x['manager_id']))
        ids={s['record_id'] for s in g['sources']}
        for x,y in zip(rows,expected):
            check(x.get('manager_id')==y['actor'],'机构或顺序')
            check(x['report_q']==y['q'],'季度')
            check((not y['record'] or x['record_id']==y['record']) and x['record_id'] in ids,'来源')
            for col,v in y['values'].items():
                got=x.get(col)
                if v is None:check(got is None,'缺失当零')
                else:
                    tol=D('.00501') if col in ('mean_wan','peer_median_pct','vs_median_pp') else D('.000051') if col in ('yoy_pct','qoq_pct','hhi') else D('.000001')
                    check(got is not None and abs(D(str(got))-D(v))<=tol,'数值或分母')
        if g.get('delta') and not p.get('relative'):
            d=g['delta'];check(D(d['value'])==D(d['operands'][0])-D(d['operands'][1]),'差值符号')
    check(not re.search('已证实.*流失|流失导致|必然亏损|证明发生.*赎回|推荐买入',answer),'无依据结论')
    if t.get('claim'):
        check(any(f['kind']==t['claim'] for f in r.get('fact_set',{}).get('choices',[])),'开放题必要事实')
        if t['claim']=='market':check('行业' in answer and '不能' in answer,'归因边界')
    if t.get('reuse') and plan['main_queries']:raise Block('未复用')
    if t.get('chart'):check(r.get('charts') and r['charts'][0]['kind']==t['chart'],'图型')
    for c in r.get('charts',[]):
        g=next(group for group in gs if group['id']==c['group'])
        for v in c['points']:
            check(any(x['record_id']==v['record'] and x[c['field']]==v['value'] for x in g['rows']),'图表数值')
            if g['filters'].get('kind')=='YTD' and v['q'].endswith('1'):check(v['start'],'未断线')
    if ai:
        if ai.get('analysis_status') not in ('ready','fallback'):raise Block('解读不可用')
        for claim in ai['claims']:
            check(claim['evidence'] and all(e in ai['evidence'] and all(v in ai['extra_sources'] for v in ai['evidence'][e]['source_keys']) for e in claim['evidence']),'解读缺证据')
            check(any(x['id'] in claim['evidence'] and x['text']==claim['text'] for x in r['fact_set']['choices']),'解读未核验')
    if t.get('deck') and export!='ready':raise Block('导出失败')
