"""命令行和 HTTP 共用查询服务。模型只接收当前问题和受限的业务上下文。"""
import time,uuid,threading,sqlite3,logging,copy
from contextlib import closing
from catalog29 import *
from build29 import ready
from intent29 import parse,Clarify
from engine29 import compile_sql,route,Rejected,execute,details,verify
from model29 import Gateway,generate,write_answer,PROMPT_VERSION,compact
from decimal import Decimal as D

def base(status,answer,**kw):
    body=dict(status=status,answer=answer,filters={},columns=[],rows=[],sources=[],warnings=[],options=[],chart_type='table',comparisons=[],exclusions={})
    body.update(kw)
    return body
def label(k):
    if k in LABELS:return LABELS[k]
    for a in NAT:
        if k.startswith(a+'_'):
            return (('同比' if 'yoy' in k else '环比')+('增长率' if k.endswith('pct') else '增量'),'%' if k.endswith('pct') else LABELS[a][1])
    return ({'name':'投管人','report_q':'报告季','plan_type':'计划','portfolio_type':'组合','return_kind':'口径','return_pct_status':'状态',
      'period_start':'起始日','period_end':'截止日','asset_label':'披露口径','expected_count':'当季名单'}.get(k,k),'')
def display(x):
    return format(D(str(x)),',f') if x is not None else '—'
def show(r,k):
    x=r.get(k)
    return display(x)+label(k)[1] if x is not None else '暂无有效值'
def cols(p):
    k=p['metric']
    if p['topic']=='overview':
        a=NAT if k=='overview' else [k];fs=a+(['asset_label'] if 'operating_assets_yi' in a else [])
        if p.get('period'):fs+=[f"{n}_{p['period']}_{b}" for n in a for b in ['delta','pct']]
    elif p['topic']=='scale':
        fs=[k,'valid_count'] if k in ('cr5_pct','total_wan') else ['name',k,'assets_wan','rank','valid_count','portfolio_count','previous_wan','delta_wan','qoq_pct','share_pct','share_change_pp']
    else:
        fs=['name','plan_type','portfolio_type','return_kind',k,'return_pct','rank','valid_count','sample_count','sample_assets_wan','peer_median_pct','vs_median_pp','return_pct_status','period_start','period_end']
        if p.get('combined'):fs[1:1]=['period_gain_pct','period_gain_wan']
    return list(dict.fromkeys(['report_q']+fs))
def why(code):return RULES['null'].get(code,'暂无可用数据')
def performance_label(r):
    return ''.join(DIM[k][r[a]] for k,a in [('plan','plan_type'),('category','portfolio_type'),('kind','return_kind')])
def summarize(p,rows,diff):
    k=p['metric'];warnings=[];lines=[]
    a=rows[0];z=rows[-1]
    period=p['end'] if p['start']==p['end'] else p['start']+' 至 '+p['end']
    def one(r):
        name=r.get('name','全国' if p['topic']=='overview' else '行业')
        if p['topic']=='performance':
            lead=name+' '+performance_label(r)
            if r['return_pct_status']!='VALID':
                return lead+' '+why(r['return_pct_status'])+'，不参与业绩排名'
            line=lead+'收益率 '+show(r,'return_pct')
            if r['rank'] is not None:line+=f"，在 {r['valid_count']} 家有效机构中排名第 {r['rank']}"
            if r['sample_count'] is not None:line+='，样本 '+show(r,'sample_count')
            if k in ('peer_median_pct','sample_assets_wan','sample_count') and (k!='sample_count' or r[k] is None):line+='，'+label(k)[0]+' '+show(r,k)
            if k=='peer_median_pct':line+='，相差 '+show(r,'vs_median_pp')
            if p.get('combined'):line+='，规模区间增长 '+show(r,'period_gain_pct')+'，增量 '+show(r,'period_gain_wan')
            return line
        if k=='overview':
            return name+' '+ '，'.join((r['asset_label'] if f=='operating_assets_yi' else label(f)[0])+' '+show(r,f) for f in NAT)
        line=name+' '+(r['asset_label'] if k=='operating_assets_yi' else label(k)[0])+' '+show(r,k)
        if p['topic']=='overview' and p.get('period'):
            key=k+'_'+p['period']+'_'
            if r[key+'reason']:line+='，'+why(r[key+'reason'])
            else:line+='，'+label(key+'delta')[0]+' '+show(r,key+'delta')+'，增长率 '+show(r,key+'pct')
        if p['topic']=='scale' and r.get('rank'):
            line+=f"，规模排名第 {r['rank']} / {r['valid_count']} 家"
            if k in ('qoq_pct','delta_wan'):line+='，上季 '+show(r,'previous_wan')+'，本季 '+show(r,'assets_wan')
            if k=='delta_wan':line+='，环比增长率 '+show(r,'qoq_pct')
        return line
    if p.get('combined'):period=p['end']+'（业绩报告季）'
    if p['start']!=p['end'] and not p.get('combined'):
        lines.append(period+f" 共 {len(rows)} 条，按季度列示")
        if k=='cr5_pct':
            seq=[D(r[k]) for r in rows if r[k] is not None]
            if len(seq)==len(rows):lines.append('各季均严格上升' if all(b>a for a,b in zip(seq,seq[1:])) else '并非每季都上升')
        if len({r.get('manager_id') for r in rows})==1:
            lines+=[a['report_q']+' '+one(a),z['report_q']+' '+one(z)]
    else:
        lines=[period+' '+one(r) for r in rows[:5]]
        if len(rows)>5:lines.append(f'共 {len(rows)} 条，完整明细见表格')
    if p['topic']=='scale' and len(p['ids'])==2 and len(rows)==2 and k in ('assets_wan','assets_yi'):
        d=D(rows[0][k])-D(rows[1][k])
        lines.append(rows[0]['name']+'比'+rows[1]['name']+('多 ' if d>=0 else '少 ')+display(abs(d))+label(k)[1])
    if len(diff)==1:
        x=diff[0]
        if x['difference_pp'] is None:lines.append('存在不可比记录，未计算差值')
        else:
            d=D(x['difference_pp'])
            lines.append(x['first']+'与'+x['second']+'收益率相同' if d==0 else x['first']+'比'+x['second']+('高 ' if d>0 else '低 ')+display(abs(d))+' 个百分点')
    if p.get('explain') and p['topic']=='performance' and len(rows)==1 and a.get('vs_median_pp') is not None and k!='peer_median_pct':
        delta=D(a['vs_median_pp'])
        lines.append('剔除本机构后的同业中位数为 '+show(a,'peer_median_pct')+'，该机构'+('高于' if delta>=0 else '低于')+'中位数 '+display(abs(delta))+' 个百分点')
    if p.get('explain') and p['topic']=='performance':lines.append('当前数据只能说明结果差异，缺少持仓或交易证据，无法据此归因')
    if p['topic']=='overview':
        for r in rows:
            if 'operating_assets_yi' in cols(p) and r.get('operating_assets_yi_'+p.get('period','qoq')+'_reason')=='ASSET_BASIS_CHANGED':
                warnings.append('全国运作资产口径发生变化，跨口径增幅留空。')
        gaps=[s for s in all_quarters(p) if s not in {r['report_q'] for r in rows}]
        if gaps:warnings.append('缺少披露季度，保留空位 '+', '.join(gaps))
    if p['topic']=='performance' and any(r['return_pct_status']!='VALID' for r in rows):
        warnings.append('无样本、横线和未披露均不按零处理。')
    if p.get('combined'):warnings.append('按区间首末季规模变化选取机构，展示末季同口径业绩。')
    return lines,list(dict.fromkeys(warnings))

def all_quarters(p):
    now=p['end'];out=[]
    while now>=p['start']:
        out.append(now);now=q.prev(now)
    return out[::-1]

def sources(p,rows):
    """展示原始字段及派生指标的基期证据，不向前端传路径。"""
    k=p['metric']; wanted={}
    def add(rid,field):wanted[(rid,field)]=None
    with closing(ro(CACHE)) as db:
        for r in rows:
            season=r['report_q'];rid=r['record_id']
            if p['topic']=='overview':
                for f in NAT if k=='overview' else [k]:
                    add(rid,f)
                    if p.get('period'):
                        date=q.prev(season,4 if p['period']=='yoy' else 1)
                        for x in db.execute("SELECT record_id FROM v_data_source WHERE report_id=? AND field_name=?",('N-'+date,f)):
                            add(x[0],f)
            elif p['topic']=='scale':
                if k in ('cr5_pct','total_wan'):
                    for x in db.execute('SELECT record_id FROM v_manager_scale WHERE report_q=?',(season,)):add(x[0],'assets_wan')
                else:
                    add(rid,'assets_wan')
                    if k in ('portfolio_count','mean_wan'):add(rid,'portfolio_count')
                    if k in ('qoq_pct','delta_wan','share_change_pp','yoy_wan','yoy_pct'):
                        prev=q.prev(season,4 if 'yoy' in k else 1)
                        for x in db.execute("SELECT record_id FROM v_data_source WHERE report_id=? AND field_name='assets_wan' AND record_id IN (SELECT record_id FROM v_manager_scale WHERE manager_id=?)",('N-'+prev,r['manager_id'])):add(x[0],'assets_wan')
                        if prev<p['start']:
                            with closing(ro()) as official:
                                for x in official.execute('SELECT record_id FROM manager_scale WHERE report_q=? AND manager_id=?',(prev,r['manager_id'])):add(x[0],'assets_wan')
            else:
                add(rid,'return_pct')
                if k in ('sample_count','sample_assets_wan'):add(rid,k)
                for x in r.get('basis_records',[]):add(x,'assets_wan')
        result=[]
        for rid,f in wanted:
            for row in db.execute('SELECT * FROM v_data_source WHERE record_id=? AND field_name=?',(rid,f)):
                item=dict(row);item['url']=f"/api/source/{rid}/{f}"+(f"#page={row['page']}" if row['page'] else '')
                result.append(item)
    return result

def status_events(events):
    return [dict(e) for e in events]
class Service:
    def __init__(self,live=True,gateway=Gateway,ttl=1800):
        self.meta=ready()
        self.aliases=read(KNOW/'aliases.json')
        self.live=live;self.factory=gateway;self.sessions={};self.ttl=ttl
        self.guard=threading.RLock();self.locks=[threading.Lock() for _ in range(64)]
        self.dbstate=self.signature()
    def signature(self):
        return tuple((p.stat().st_size,p.stat().st_mtime_ns) for p in (DB,CACHE))
    def ask(self,text,sid='cli',debug=False):
        with self.locks[hash(sid)%len(self.locks)]:
            return self._ask(text,sid,debug)
    def _ask(self,text,sid,debug):
        t=time.monotonic();rid=uuid.uuid4().hex
        gateway=self.factory();audit=dict(id=rid,prompt_version=PROMPT_VERSION,model=MODEL if self.live else 'offline')
        with self.guard:
            if self.dbstate!=self.signature():
                self.meta=ready();self.aliases=read(KNOW/'aliases.json');self.sessions.clear();self.dbstate=self.signature()
            self.sessions={s:v for s,v in self.sessions.items() if v['until']>t}
            if len(self.sessions)>=500 and sid not in self.sessions:self.sessions.pop(next(iter(self.sessions)))
            session=self.sessions.get(sid,{})
        audit['version']=self.meta['version']
        stmt=None;params={}
        try:
            if isinstance(text,str) and text.strip() in ('重置','重新开始','清空会话','清除会话','新会话','reset','RESET'):
                self.sessions.pop(sid,None);raise Clarify('reset','已清除本次会话。')
            p=parse(text,self.meta,self.aliases,session.get('last'),session.get('pending'),session.get('prior'))
            stmt,params,*_=compile_sql(p)
            audit['route']=route(p)
            if self.live and not p.get('trace'):
                stmt,params,audit['path']=generate(gateway,text,p,session.get('last'),self.meta)
            else:audit['path']='source' if p.get('trace') else 'offline'
            try:
                records=execute(stmt,params,p)
                audit['executed']=True
                rows,excluded=details(p,records)
            except (Rejected,sqlite3.Error):
                if audit['path']!='model_sql':raise
                stmt,params,*_=compile_sql(p)
                audit['path']='fallback'
                records=execute(stmt,params,p)
                audit['executed']=True
                rows,excluded=details(p,records)
            comparisons=verify(p,rows)
            proof=sources(p,rows)
            lines,warnings=summarize(p,rows,comparisons)
            if audit['path']=='fallback':warnings.append('模型未返回合规方案，已按明确条件使用本地查询。')
            if p.get('trace'):
                lines=[f"已找到 {len(proof)} 项原始字段证据，请打开来源查看报告及原文"] if proof else ['暂未找到字段证据']
            if self.live and not p.get('trace') and (comparisons or p.get('explain')) and len(lines)<=6 and audit['path']!='fallback':
                answer,accepted=write_answer(gateway,lines)
                audit['answer']='model' if accepted else 'template'
                if not accepted:warnings.append('解读未通过核验，使用已验证的事实模板。')
            else:
                answer='。'.join(lines)+'。';audit['answer']='template'
            if self.dbstate!=self.signature():raise Rejected('version')
            audit['sql_checked']=True
            columns=[dict(key=k,label=label(k)[0],unit=label(k)[1]) for k in cols(p)]
            status='ok'
            if p['topic']=='performance' and all(r['return_pct_status']!='VALID' for r in rows):status='no_data'
            result=base(status,answer,filters=p,rows=rows,columns=columns,sources=proof,warnings=warnings,comparisons=comparisons,exclusions=excluded,
                        chart_type=p['chart'],quarters=all_quarters(p),method=FORMULAS.get(p['metric'],'原表披露'),
                        scope=FORMULAS['rank'] if p['topic']!='overview' else '全国汇总')
            prior=list(dict.fromkeys((session.get('last') or {}).get('ids',[])+p['ids']))[-2:]
            self.sessions[sid]={'until':time.monotonic()+self.ttl,'last':{k:v for k,v in p.items() if k!='trace'},'prior':prior,
                                'source_refs':[x['record_id'] for x in proof],'version':self.meta['version']}
        except Clarify as e:
            if e.status=='need_clarification':
                self.sessions[sid]=dict(session,pending=e.pending,until=time.monotonic()+self.ttl)
            result=base(e.status,e.msg,options=e.options,filters=e.pending or {})
        except Exception as e:
            audit['exception']=type(e).__name__
            result=base('error','本次查询未通过核对，未返回未核实的数据。请重试或缩小查询范围。')
        audit.update(status=result['status'],seconds=round(time.monotonic()-t,4),events=status_events(gateway.events))
        with self.guard:
            with (OUT/'requests.jsonl').open('a',encoding='utf8') as f:f.write(compact(audit)+'\n')
        result.update(request_id=rid,data_version=self.meta['version'])
        if debug:result.update(audit=audit,sql=stmt,params=params)
        return result
