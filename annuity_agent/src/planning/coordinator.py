"""One user request, one guarded commit, one analysis handle."""
import re,time,copy,json,threading
from . import adapter as ad,HERE
from .contracts import CFG,Budget,Invalid,require,pack
from .memory import SessionStore,key,digest,fields
from .planner import plan,sanitize,display_projection
from .executor import execute
from .aggregate import ParentAnalysis
from .schema213 import MANAGER_OVERVIEW
from intent import Clarify
S=ad.srv
LOG=HERE.parent.parent/'acceptance'/'decisions.jsonl'
def choices(options):
    def ident(i,v):
        return {'比较市场份额':'share_pct','市场份额':'share_pct','相对差距':'relative','各自增长率':'growth'}.get(v,'option_'+str(i))
    return {ident(i,v):v for i,v in enumerate(options)}
def manager_summary(r,groups):
    """Build the combined table only from matching, verified manager records."""
    p=r['filters']
    if (r['partial'] or p['start']!=p['end'] or p['ids'] or len(groups)!=3
            or {g['filters']['metric'] for g in groups}!=set(MANAGER_OVERVIEW)
            or any(g['filters'].get('limit') for g in groups)):return
    rows=r['rows']
    for g in groups:
        k=g['filters']['metric']
        indexed={x['manager_id']:(x['record_id'],x[k]) for x in g['rows']}
        require(all(indexed.get(x['manager_id'])==(x['record_id'],x[k]) for x in rows),'manager_alignment')
    by_key={c['key']:c for c in r['columns']}
    r['columns']=[by_key[k].copy() for k in ('report_q','name','rank',*MANAGER_OVERVIEW)]
    for c in r['columns']:
        if c['key']=='rank':c['label']='规模排名'
        if c['key']=='portfolio_count':c['label']='组合数量'
    r['manager_overview']=True
    r['answer']=f"{p['end']} 共 {len(rows)} 家投管人。下表列出规模排名、管理规模、市场份额和组合数量。市场份额按当季投管人管理规模合计计算。"
    r['method']='管理规模由万元换算为亿元。市场份额为各家管理规模占当期全部投管人管理规模合计的比例。组合数量取自披露原表。'

def response(groups,tr):
    good=[g for g in groups if g['status']=='ok']
    main=(good or groups)[0]
    r=copy.deepcopy(main)
    r['groups']=groups
    r['coverage']={'expected':sum(max(len(x['filters']['ids']),len(x['rows']),1) for x in groups),
        'valid':sum(g['valid'] for g in groups),'failed':[g['id'] for g in groups if g['status']=='error'],
        'missing':[g['id'] for g in groups if g['valid']<len(g['rows']) or g['status']=='no_data']}
    r['partial']=bool(good and (len(good)!=len(groups) or r['coverage']['missing']))
    if r['partial']:r['warnings'].append('部分任务缺失或未完成，未将缺失当成零。')
    if len(groups)>1:
        r['answer']='\n'.join(f"{g['title']}　{g['answer']}" for i,g in enumerate(groups))
        if tr.get('same_actor') and len(good)==2:
            from decimal import Decimal
            from metrics.catalog import CATALOG
            k=groups[0]['filters']['metric']
            a,b=[g['rows'][0][k] for g in groups]
            if a!=None and b!=None:
                u=CATALOG[k]['unit']
                r['answer']+='\n本期减上年同期为 '+format(Decimal(str(a))-Decimal(str(b)),',f')+('个百分点' if u=='%' else u)+'。'
        elif tr.get('different_periods'):r['answer']+=' 两家报告期间不同，不能据此判断同期领先方。'
        r['sources']=list({(x['record_id'],x['field_name']):x for g in groups for x in g['sources']}.values())
        if not good and any(x['status']=='error' for x in groups):r['status']='error'
        if all(len(g['rows'])==len(main['rows']) and g['filters']['topic']==main['filters']['topic'] and g['filters']['ids']==main['filters']['ids'] and g['filters']['end']==main['filters']['end'] for g in groups):
            r['filters']['metrics']=tr.get('labels') or [g['filters']['metric'] for g in groups]
            r['columns']=list({x['key']:x for g in groups for x in g['columns']}.values())
            manager_summary(r,groups)
    if tr.get('reference'):
        r['reference']=True;r['filters']['trace']=True
        if tr.get('claim_sources'):r['sources']=tr.pop('claim_sources')
        r['answer']=tr.get('claim',r['answer'])+' '+r['method']+f"。已定位 {len(r['sources'])} 条字段证据。"
    return r
class Coordinator:
    def __init__(self,inner,insight=True,**settings):
        self.inner=inner
        self.cfg={**CFG,**settings}
        self.meta=inner.meta;self.live=inner.live
        self.store=SessionStore(self.cfg)
        self.analysis=ParentAnalysis(self) if insight and self.live else None
        self.dbstate=inner.dbstate
        self.signature=inner.signature
        self.audit={};self.audit_lock=threading.Lock()
    def close(self):
        if self.analysis:self.analysis.close()
        if hasattr(self,'decks'):self.decks.close()
    def ask(self,text,sid='cli',debug=False,**req):
        try:return self.handle(text,sid,debug,req)
        except Invalid as e:
            return S.base('stale' if str(e)=='stale' else 'error','会话或选项已失效，请刷新后重新查询。',request_id=key(),data_version=self.meta['version'])
    def handle(self,text,sid,debug,req):
        original=text
        version=self.signature()
        if version!=self.dbstate:
            with self.store.guard:self.store.sessions.clear()
            return S.base('error','业务数据版本已变更，请核验发布文件后重启。')
        reset=text.strip().upper() in ('清空会话','清除会话','重置','RESET','重新开始','新会话')
        ticket,reply=self.store.begin(sid,version,dict(req,question=text),reset)
        if reply:return reply
        session,rev=ticket
        with self.store.guard:
            require(session.revision==rev and self.store.sessions.get(sid) is session,'stale')
            mem=copy.copy(session)
            from .recall218 import settings
            mem.memory_options=settings(self.cfg)
            mem.dialogue=session.dialogue.copy()
            mem.abstracts=session.abstracts.copy()
            mem.plans=session.plans.copy();mem.snapshots=session.snapshots.copy();mem.insights=session.insights.copy()
        turn='t'+str(rev+1);rid=key()
        strategy=self.cfg.get('planner_strategy','legacy')
        panel=req.get('_series')
        use_v3=strategy=='v3' and (self.live or bool(panel))
        use_v2=(strategy=='unified' and self.live) or use_v3
        if 'choice_id' in req or 'clarification_id' in req:
            c=mem.pending or {}
            require(req.get('clarification_id')==c.get('id') and req.get('choice_id') in c.get('choices',{}),'stale')
            if use_v2:
                from .state_transition import selection
                text=selection(mem,req)
                if use_v3 and 'reference' in c.get('blocked',[]) and c.get('requests') and re.fullmatch(r'第[0-9]+轮（.+）',text):
                    text=text.split('（')[0]+'，'+c['requests'][-1]
                    mem.pending=None
            else:text=c['choices'][req['choice_id']]
        tr=dict(route='query',owner='program',main_queries=0,fields=[],batches=[],attempted=False)
        budget=Budget(self.cfg)
        budget.table_only=bool(re.search('只列数据|只看表|仅列数据|不要分析|不用解读|只要表格',text))
        pending=None;safe='';tasks=[]
        try:
            if reset:raise Clarify('reset','已清除本次会话。')
            display=display_projection(text,mem)
            if use_v3 and mem.focus and re.search('删除|删掉',text):
                from .evidence214 import entities
                clause=re.search(r'(?:删除|删掉)([\u4e00-\u9fa5]{2,16})[。！？?]?$',text.strip())
                if clause:
                    _,parts=entities(clause[1],self.inner)
                    if len(parts)==1 and parts[0][:2]==(0,len(clause[1])) and parts[0][2] in mem.plans[mem.focus]['plans'][0]['ids']:
                        display=text[:clause.start()]+'去掉'+clause[1]
            if display!=text:tr['projection']=True
            if use_v3:
                from metrics.intent import guard
                reason=guard(display)
                if reason:raise Clarify('unsupported',reason)
                if '年化' in display:
                    display=display.replace('年化','年几何折算')
            safe=sanitize(display,semantic=use_v2)
            if use_v3:safe=safe.replace('年几何折算','年化')
            tr.update(strategy=strategy,revision=rev)
            if use_v3:
                from .strategy214 import plan_v3
                if panel:
                    from charts.direct import compile_series
                    tasks=compile_series(panel,mem,self.inner,tr)
                    budget.table_only=panel['view']=='table'
                else:tasks=plan_v3(safe,mem,self.inner,budget,tr,req)
            elif use_v2:
                from .unified_planner import plan_v2
                tasks=plan_v2(safe,mem,self.inner,budget,tr,req)
            else:
                if strategy=='unified':
                    from .offline213 import limited
                    limited(safe,mem)
                tasks=plan(safe,mem,self.inner,budget,tr,req)
                if strategy=='compare':
                    from .offline213 import compare
                    tr['comparison']=compare(safe,mem,self.inner,tasks)
            if isinstance(tasks,str):
                r=S.base('ok',tasks);tasks=[]
            else:
                if use_v3 and tr.get('overview_spec'):
                    # Only a server-enumerated grid may add cells. Never modify global budgets.
                    extra=tr['overview_spec']['groups']-1
                    budget.cfg=dict(self.cfg,task_limit=self.cfg['task_limit']+extra,batch_limit=self.cfg['batch_limit']+extra)
                    # Each enumerated cell has at most one row per manager and quarter.
                    cell_rows=sum(len(self.meta['rosters'][q]) for q in self.meta['quarters'])
                    budget.cfg['row_limit']+=extra*cell_rows
                require(len(tasks)<=budget.cfg['task_limit'],'task_limit')
                if len(tasks)>1 and not tr.get('reference') and (not use_v3 or tr['route']=='query'):tr['route']='multi_task'
                if use_v3:
                    from .receipt214 import forecast
                    tr['estimated_rows']=forecast(tasks,self.meta,budget)
                    budget.compiled_only=True
                snap=mem.read(tr['anchor'])
                if use_v3 and mem.pending and not tr.get('fresh'):
                    previewed=mem.pending.get('preview',{})
                    if (previewed.get('version')==self.meta['version'] and mem.pending['expires']>time.monotonic()
                            and previewed['hash']==digest(previewed['groups'])):snap=previewed['groups']+(snap or [])
                groups=execute(tasks,self.inner,budget,snap,version,tr)
                if tr['reused'] and not panel and not tr.get('undo') and not tr['main_queries'] and tr['route']=='query' and not (use_v3 and tr.get('changes')):tr['route']='reuse'
                if use_v3:
                    from .receipt214 import check_delivery
                    check_delivery(tasks,groups,tr,self.meta)
                    from .selection218 import verify
                    verify(groups,tr,self.meta['version'])
                elif use_v2:
                    from .compiler import receipt
                    receipt(tasks,groups,tr)
                if use_v3:
                    from . import delivery219
                    focus_ids=delivery219.prepare(groups,tr)
                r=response(groups,tr)
                if use_v3 and tr.get('overview_spec'):
                    if tr.get('reference'):
                        from .overview215 import describe
                        for g in groups:g['title']=describe(g)+'收益率'
                        if not r['coverage']['failed']:
                            r['partial']=False
                            r['warnings']=[]
                            r['answer']=f"本轮定位了 {len(groups)} 个收益口径的原始出处，可点击报告链接核对。"
                    else:
                        from .overview215 import attach
                        attach(r,groups,tr)
                        if tr.get('profile') and r.get('return_overview'):
                            grid=r['return_overview']
                            r['answer']=f"按 {grid['start']} 至 {grid['end']} 的规模、份额、全部组合数和分类收益率展示。不同计划和收益期间不合并。\n"+r['answer']
                            r['warnings'].append('各类收益不能合成单一机构收益率。规模变化不能直接推断缴费或投资收益。')
                if use_v3:
                    delivery219.attach(r,focus_ids)
                if use_v3 and not tr.get('reference') and r['status']=='ok' and not r.get('partial'):
                    from narrative214 import evidence
                    try:
                        book=evidence(groups,self.meta['version'],tr.get('open_analysis','compare'),
                                      proactive=not budget.table_only,focus_ids=r.get('focus_ids',[]))
                        r['fact_set']=book
                        if r.get('focus_ids') and not budget.table_only:
                            from narrative214 import highlights
                            r['answer']+='\n'+'\n'.join(highlights(book['choices']))
                        if not budget.table_only and not tr.get('open_analysis') and re.search('对比|比较|相比|环比|增速',safe):
                            market=[x['text'] for x in book['choices'] if x['kind']=='market']
                            if market:r['answer']+='\n'+'\n'.join(market)
                        if tr.get('open_analysis') and not r.get('return_overview') and not r.get('focus_ids'):
                            if tr.get('explain_previous') and any(x['kind']=='market' for x in book['choices']):
                                r['answer']='\n'.join(x['text'] for x in book['choices'] if x['kind']=='market')
                            else:r['answer']='\n'.join(x['text'] for x in book['choices'][:4])
                            if book['limitations']:r['answer']+='\n'+book['limitations'][0]
                    except Exception as err:
                        tr['fact_error']=type(err).__name__
                        r['warnings'].append('摘要未完成核验，保留查询表及来源。')
                if use_v3 and r['status']=='ok' and groups:
                    g=groups[0];p=g['filters'];rr=g['rows']
                    if p.get('kind')=='ROLL3_CUM' and rr and not r.get('return_overview'):
                        row=rr[-1]
                        r['answer']+='\n'+row['report_q']+' 近三年累计期间为 '+str(row['period_start'])+' 至 '+str(row['period_end'])+'。'
                    if re.search('连续|一直|逐季|每季',safe):
                        if p['metric'] in ('assets_yi','assets_wan','share_pct','portfolio_count') and len(p['ids'])==1 and len(rr)>1:
                            from narrative214 import trend
                            from decimal import Decimal
                            r['answer']='逐季核对结果为'+trend([Decimal(str(t[p['metric']])) if t.get(p['metric'])!=None else None for t in rr])+'。\n'+r['answer']
                if tr.get('national_origin') and r['status']=='ok':
                    label=ad.cat.LABELS[tr['national_origin']][0]
                    r['answer']=f'全国{label}未按投管人拆分。以下展示投管人管理规模，统计口径不同。\n'+r['answer']
                if tr.get('plan_failure'):r['warnings'].append('意图模型未返回有效提议，本轮使用已核验的本地条件。')
                if tr.get('degraded'):r['warnings'].append('语义检索不可用，本轮使用本地词项。')
        except Clarify as e:
            tr['route']='clarify' if e.status=='need_clarification' else e.status
            filters={k:v for k,v in (e.pending or {}).items() if k not in ('raw','slot')}
            r=S.base(e.status,e.msg,options=e.options,filters=filters)
            if e.status=='need_clarification':
                pending=dict(e.pending or {},id=key(),choices=choices(e.options))
                r.update(clarification_id=pending['id'],choices=pending['choices'])
        except (Invalid,TimeoutError) as e:
            tr['failure']=str(e)
            if str(e) in ('row_limit','task_limit','batch_limit','dependency'):
                r=S.base('unsupported','任务过多或依赖过深，请缩小范围，整轮最多 500 行。')
            else:r=S.base('error','本轮核验失败，请检查条件或重试。')
        except Exception as err:
            tr['failure']=type(err).__name__
            if debug:raise
            r=S.base('error','本轮查询未通过核验，未展示未经确认的数据。')
        if use_v2:
            from .state_transition import draft
            known_gap=bool(r.get('groups') and all(g['filters']['metric'] in ('sample_count','sample_assets_wan') and
                g['status']=='no_data' and g['sources'] and g['rows'] and all(x.get('return_pct_status')=='VALID' for x in g['rows']) for g in r['groups']))
            if known_gap:
                r['answer']='该报告期已披露收益率，但没有对应的样本数量或规模字段，无法提供该指标。'
                r['_known_gap']=True
            failed=not known_gap and r['status'] in ('error','need_clarification','no_data') or r.get('partial')
            if failed and safe:
                blocked=(pending or {}).get('blocked',['group' if r.get('partial') else 'scope'])
                pending=draft(mem,tr,safe,blocked,(pending or {}).get('choices'))
                if r['status']=='need_clarification':
                    r.update(clarification_id=pending['id'],choices=pending['choices'])
                    if use_v3 and tr.get('preview'):
                        try:
                            from .preview214 import preview
                            pending['preview']=r['preview']=preview(safe,tr,self.inner,budget,version)
                        except Exception as err:tr['preview_failure']=type(err).__name__
                    if pending['attempts']>=2:r['answer']+=' 可以重新描述，或选择放弃本次修改。'
            r.update(_unified=True,_display=tr['route'] in ('source','visualize','knowledge','reuse','explain') and
                     ((tr.get('proposal') or {}).get('route')!='query' or bool(tr.get('explain_previous')) or bool(tr.get('subset_display'))),_cancel=tr['route']=='cancel')
            if r.get('partial'):r['answer']='仅部分结果可用，未完成的任务不参与比较。'+r['answer']
        if use_v3 and r.get('groups'):
            from .selection218 import describe
            describe(r,tr)
            r.update(result_id=rid,manual_analysis=bool(panel),charts=[])
            try:
                from charts.binding import bind,paired
                r['charts']=bind(r['groups'],rid,safe,panel,tr,budget.events)
                r['requested_view']=tr.get('requested_view','auto')
                # Optional display-only scatter, separate from the default report and evidence.
                if len(r['charts'])==2 and not r.get('return_overview'):
                    pair=paired(*r['charts'])
                    if pair:r['relation_chart']=pair
            except Exception as err:
                tr['chart_failure']=type(err).__name__
                r['warnings'].append('图表不可用，已保留数据表和来源。')
        tr['events']=budget.events
        tr['elapsed_ms']=round((time.monotonic()-budget.start)*1000)
        tr['rows_read']=budget.rows
        tr['action']=tr.get('action') or (tr.get('proposal') or {}).get('action') or 'parse'
        tr['tasks']=[{k:v for k,v in t.items() if k!='plan'} for t in tasks] if isinstance(tasks,list) else []
        r.update(request_id=rid,turn_id=turn,data_version=self.meta['version'],table_only=budget.table_only,
                 understanding={k:tr.get(k) for k in ('anchor','scope','changes','undo','owner','action','route','rewrite','fields','selected','attempted','main_queries','overlap','reused','resolved_reference')})
        if use_v3 and tr.get('contract'):r['task_plan']=tr['contract']
        if debug:r['trace']=tr
        with self.store.guard:
            require(self.signature()==version,'version')
            require(self.store.sessions.get(sid) is session and rev==session.revision and session.until>time.monotonic(),'stale')
            if self.analysis and not use_v2:self.analysis.publish_result(safe,sid,r)
            self.store.finish(sid,ticket,r,safe,pending,dict(req,question=original))
            if use_v2:
                committed=session.last_attempt['committed']
                if use_v3:
                    entry=session.dialogue.get(turn,{})
                    r['result_sets']=[{k:x[k] for k in ('id','metric','ids','start','end','count','unit')} for x in entry.get('sets',[])]
                    r['conditions']=[dict(c,status='已执行' if committed else '待确认' if pending else '无法支持') for c in tr.get('conditions',[])]
                tr['commit']=dict(revision=session.revision,focus=session.focus,committed=committed)
                for flag in ('_display','_cancel','_unified','_known_gap'):r.pop(flag,None)
                before=mem.plans.get(tr.get('anchor'),{}).get('plans',[])
                old=before[0]['ids'] if before else []
                groups=r.get('groups',[])
                current=groups[0]['filters']['ids'] if groups else old
                names=self.meta['rosters'][self.meta['quarters'][-1]]
                r['planning_summary']=dict(base_turn=tr.get('anchor'),state_committed=committed,
                    retained=[names.get(i,i) for i in old if i in current],
                    removed=[names.get(i,i) for i in old if i not in current],
                    added=[names.get(i,i) for i in current if i not in old],
                    period=groups[0]['filters']['end'] if groups else None,
                    tasks=tr.get('rewrite',[]) if groups else [],knowledge_retrieved=bool(tr['attempted']),
                    pending_fields=(session.pending or {}).get('blocked',[]))
                if use_v3:
                    if tr.get('population_decision'):
                        r['planning_summary']['population_decision']=tr['population_decision']
                    if tr.get('context_action'):r['planning_summary']['context_action']=tr['context_action']
                    r['planning_summary'].update(changes=[{k:v for k,v in op.items() if k!='quote'} for op in tr.get('changes',[])],
                        route=tr['route'],reused=tr.get('reused',[]),main_queries=tr.get('main_queries',0))
                    if r.get('focus_ids'):r['planning_summary']['focus_ids']=list(r['focus_ids'])
                if use_v3 and r.get('charts'):
                    if not hasattr(session,'plots'):session.plots={}
                    session.plots[rid]=copy.deepcopy(r['charts']+([r['relation_chart']] if r.get('relation_chart') else []))
                    if len(session.plots)>8:session.plots.pop(next(iter(session.plots)))
                    if tr.get('incompatible'):r['warnings'].append('散点图需要同期可比的两组指标，已按组展示。')
                if use_v3:
                    from materials import Journal
                    try:
                        if not hasattr(session,'materials'):session.materials=Journal(r['data_version'])
                        session.materials.capture(r,safe,tr,committed)
                        r['materials']=session.materials.summary()
                    except Exception as err:
                        tr['material_failure']=type(err).__name__
                        r['warnings'].append('本轮无法加入导出，查询结果仍可查看。')
                if self.analysis and (committed or reset or tr.get('explain_previous') and r.get('fact_set')):
                    try:self.analysis.publish_result(safe,sid,r)
                    except Exception:r['warnings'].append('解读暂时不可用，查询结果已保留。')
                token=req.get('client_request_id')
                if token:session.replies[token]=(digest(dict(req,question=original)),copy.deepcopy(r))
        with self.audit_lock:
            if self.inner.capture or debug:
                self.audit[rid]=tr
                if len(self.audit)>500:self.audit.pop(next(iter(self.audit)))
            log=copy.deepcopy(tr)
            if use_v3 and not debug and not self.inner.capture:
                log={k:log[k] for k in ('route','action','main_queries','attempted','reused','events','elapsed_ms','memory','failure','validation_errors','rows_read','cache_coverage','degraded','chart_failure','fact_error','material_failure','commit') if k in log}
                log['category']=[g['filters']['topic'] for g in r.get('groups',[])]
            if use_v3:
                log.update(at=int(time.time()),blocked=(pending or {}).get('blocked',[]),
                    condition_count=len(tr.get('conditions',[])),condition_failure=bool(tr.get('conditions') and r['status']!='ok'),
                    sql_ms=[round((b['sql_end']-b['sql_start'])/1000000,3) for b in tr.get('batches',[]) if b.get('sql_end') and b.get('sql_start')])
            if log.get('proposal'):log['proposal'].pop('query',None)
            if log.get('suggestion'):
                for item in log['suggestion']['retrieval']:item.pop('query',None)
            log.pop('claim',None)
            for proposal in log.get('proposals',[])+[log.get('proposal') or {}]:proposal.pop('quote',None)
            log.pop('draft',None)
            log.pop('verified_v3',None)
            for change in log.get('changes',[]):change.pop('quote',None)
            try:
                with LOG.open('a',encoding='utf8') as f:f.write(pack(dict(request=rid,version=r['data_version'],status=r['status'],trace=log))+'\n')
            except OSError:pass
        return r
