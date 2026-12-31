'use strict';
const $=id=>document.getElementById(id),uid=()=>crypto.randomUUID().replaceAll('-','');
const el=(tag,text,parent)=>{const n=document.createElement(tag);n.textContent=text??'';parent?.append(n);return n};
const btn=(text,parent,fn)=>{const b=el('button',text,parent);b.type='button';b.onclick=fn;return b};
const opt=(p,v,t)=>p.add(new Option(t,v));
let base218=null,picked218=null,saved218=null,deckDraft218=null;
let sid=uid(),rev=0,cat,current,historyRows=[],busy=false,active='图表',focus='',epoch=0;
async function api(path,data,method){
 const r=await fetch('/api/'+path,{method:method||(data?'POST':'GET'),headers:{'Content-Type':'application/json'},body:data?JSON.stringify(data):undefined});
 const v=await r.json().catch(()=>({}));
 if(!r.ok)throw Error(v.answer||v.message||({409:'会话已变化，请重新查询。',410:'这份结果已过期，请重新取数。'}[r.status]||'服务暂时不可用，请重试。'));return v;
}
function mode(panel){$('panel').hidden=!panel;$('chat').hidden=panel;$('nl').classList.toggle('active',!panel);$('structured').classList.toggle('active',panel)}
$('nl').onclick=()=>mode(false);$('structured').onclick=()=>mode(true);
function check(parent,value,text,on,title){
 const label=el('label','',parent),input=el('input','',label);label.title=title||text;input.type='checkbox';input.value=value;input.checked=on;input.onchange=sync;label.append(text);
}
const selected=id=>Array.from($(id).querySelectorAll('input:checked'),n=>n.value);
function sync(){
 const ids=selected('names'),metrics=selected('metrics');
 $('caption').textContent='投管人　'+(ids.length?ids.map(x=>cat.managers[x]).join('、'):'全部 '+Object.keys(cat.managers).length+' 家');
 $('basis').hidden=!metrics.some(m=>cat.metrics[m].basis);
 const precise=metrics.some(k=>cat.metrics[k].basis&&k!=='return_pct');
 for(const n of $('basis').querySelectorAll('select')){
   n.required=precise;n.options[0].textContent=precise?'请选择':'全部可用口径';
 }
 $('count').textContent='已选 '+metrics.length+' / '+cat.limit+' 项 · 直接读取数据库';
 $('plot').disabled=busy||!metrics.length||metrics.length>cat.limit;
}
function filters(){
 const t=$('topic').value,man=t==='manager';
 $('actors').hidden=$('money').hidden=!man;$('metrics').replaceChildren();
 const first=man?[$('unit').value,'portfolio_count','share_pct','return_pct']:t==='nation'?['accumulated_yi','employee_wan','enterprise_count']:['cr3_pct','cr5_pct','cr10_pct'];
 for(const k of new Set([...first,...Object.keys(cat.metrics)])){
  const x=cat.metrics[k];
  if((x.grain==='manager'?'manager':x.topic==='overview'?'nation':'industry')!==t||k==='overview'||['assets_yi','assets_wan'].includes(k)&&k!==$('unit').value)continue;
  check($('metrics'),k,x.label+(x.unit?' ('+x.unit+')':''),first.slice(0,man?2:3).includes(k),x.formula);
 }
 sync();
}
async function init(){
 cat=await api('series/catalog');
 $('pick').hidden=cat.selection===false;$('preserve').hidden=$('browse').hidden=cat.sessions===false;
 const qs=cat.quarters;
 $('info').textContent=qs[0]+' — '+qs.at(-1)+'　 /　'+Object.keys(cat.managers).length+' 家投管人　 /　'+(cat.live?'在线问数':'本地模式');
 for(const q of qs)for(const k of ['start','end'])opt($(k),q,q);
 function range(q){$('start').value=q;$('end').value=qs.at(-1)}
 range(qs.at(-4));
 for(const [t,q] of [['最新一季',qs.at(-1)],['近 4 季',qs.at(-4)],['25Q1 以来','2025Q1'],['全部可用季度',qs[0]]])btn(t,$('quick'),()=>range(q));
 for(const [k,n] of Object.entries(cat.managers))check($('names'),k,n,false);
 $('all').onclick=()=>{for(const i of $('names').querySelectorAll('input'))i.checked=false;sync()};
 for(const [k,d] of Object.entries(cat.dimensions)){
  const l=el('label',({plan:'计划类型',category:'组合类型',kind:'收益期间'})[k],$('basis')),n=el('select','',l);n.id=k;opt(n,'','请选择');
  for(const [v,t] of Object.entries(d))opt(n,v,t);
 }
 $('topic').onchange=filters;$('unit').onchange=()=>{const old=selected('metrics');filters();for(const i of $('metrics').querySelectorAll('input'))i.checked=old.includes(i.value)||i.value===$('unit').value&&old.some(k=>k==='assets_yi'||k==='assets_wan');sync()};
 filters();if(!cat.live)mode(true);
 for(const s of ['2025Q1，招商基金的收益率怎么样？','最近企业年金市场怎么样？','25Q1以来招商基金的年金业务做得怎么样？','易方达和招商基金2026Q3单一固收当年累计收益率相差多少？'])btn(s,$('examples'),()=>{mode(false);$('q').value=s;$('q').focus()});
}
$('panel').onsubmit=e=>{
 e.preventDefault();if($('start').value>$('end').value){$('msg').textContent='起始季度不能晚于结束季度，请调整日期。';$('start').focus();return}
 const series=selected('metrics').map(metric=>({metric,...(cat.metrics[metric].basis?Object.fromEntries(Object.keys(cat.dimensions).map(k=>[k,$(k).value])):{})}));
 const data={series,manager_ids:$('actors').hidden?[]:selected('names'),period:{start:$('start').value,end:$('end').value},view:$('view').value};
 if($('rules218').children.length)data.thresholds=Array.from($('rules218').children,row=>Object.fromEntries([...row.querySelectorAll('select,input')].map(x=>[x.name,x.value.trim()])));
 send('直接取数 · '+series.map(x=>cat.metrics[x.metric].label).join('、'),'series',data);
};
$('q').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('chat').requestSubmit()}};
$('chat').onsubmit=e=>{e.preventDefault();let q=$('q').value.trim();if(q)send(q)};
async function send(question,path='ask',params={question}){
 if(busy||!cat)return;
 busy=true;$('reset').disabled=$('ask').disabled=true;sync();$('msg').textContent=path==='series'?'正在取数…':'正在理解问题并核对数据…';
 try{
  if(base218&&path==='ask'&&!params.choice_id&&!['清空会话','重置'].includes(question))params.base_turn_id=base218;
  const r=await api(path,{session_id:sid,expected_revision:rev,client_request_id:uid(),...params});
  $('msg').textContent='';if(!r.revision)throw Error(r.answer);
  rev=r.revision;r.question=question;if(path==='ask')$('q').value='';
  if(r.status==='reset'){clearView();return}
  base218=null;picked218=null;deckDraft218=null;$('choices218').replaceChildren();
  if(r.superseded){const old=historyRows.find(h=>h.turn_id===r.superseded);if(old)old.retired=true}
  historyRows.push(r);opt($('history'),historyRows.length-1,'第 '+rev+' 轮 · '+question);
  if(r.planning_summary?.state_committed){focus=r.turn_id;$('anchor').textContent='接着第 '+focus.slice(1)+' 轮提问'}
  show(r);if(r.analysis?.trigger==='auto')analyze(r,'auto');
  if(typeof updateDeck==='function')updateDeck(r.materials);
 }catch(e){$('msg').textContent=e.message}finally{busy=false;$('reset').disabled=$('ask').disabled=false;sync()}
}
function clearView(){
 base218=null;picked218=null;saved218=null;deckDraft218=null;pendingPlots.clear();plotsChanged=false;
 $('choices218').replaceChildren();job=null;updateDeck(null);
 sid=uid();rev=0;historyRows=[];current=null;focus='';epoch++;$('answer').hidden=true;$('history').replaceChildren();$('starter').hidden=false;$('anchor').textContent='Enter 发送，Shift + Enter 换行';$('deck').replaceChildren();$('export').disabled=true;$('q').value='';
}
$('reset').onclick=()=>send('清空会话');
$('history').onchange=()=>show(historyRows[$('history').value]);
function show(r){
 current=r;$('history').value=historyRows.indexOf(r);$('starter').hidden=true;$('answer').hidden=false;
 if(window.resume218)window.resume218(r);
 $('title').textContent=r.question;$('summary').textContent=[r.answer,r.preview?.summary&&'已核验的部分结果\n'+r.preview.summary].filter(Boolean).join('\n');
 const plan=r.groups?.[0]?.filters;
 const span=plan&&[...new Set([plan.start,plan.end])].join(' 至 ');
 const tasks=(r.planning_summary?.tasks||[]).map(s=>s.replace(/M[0-9]{2}/g,id=>cat.managers[id]||id));
 $('scope').textContent=['第 '+r.turn_id.slice(1)+' 轮',...(r.manual_analysis&&plan?[span,plan.ids.map(id=>cat.managers[id]).join('、')]:tasks)].filter(Boolean).join('　/　');
 $('focus-returns')?.remove();
 if(r.return_overview){
   const grid=r.return_overview,names=[...new Set(grid.items.map(x=>x.name))];
   const period=[...new Set([grid.start,grid.end])].join(' 至 ');
   $('scope').textContent=['第 '+r.turn_id.slice(1)+' 轮',period,names.length>3?names.length+' 家投管人':names.join('、')].join('　/　');
   if(r.focus_ids?.length){
     const focusBox=el('section','');focusBox.id='focus-returns';$('warnings').before(focusBox);
     const selectedNames=window.renderReturnFocus(r,focusBox,{labels:cat.dimensions,source:showEvidence});
     if(selectedNames.length)$('scope').append('　/　重点关注 '+selectedNames.join('、'));
     else focusBox.remove();
   }
   const others=r.groups.filter(g=>g.filters.metric!=='return_pct');
   const desc=others.length?'　另有'+others.map(g=>g.title).join('、')+'，见下方明细。':'';
   $('summary').textContent=(others.length?others.map(g=>g.answer).join('\n')+'\n':'')+'共 '+grid.valid+' 项有效收益率'+(grid.missing?'，'+grid.missing+' 项无有效数据':'')+'。同类排名只计入有有效收益率的投管人。'+desc;
 }else if(r.manual_analysis&&r.charts?.length&&!r.partial&&r.charts.every(c=>c.names.length===1)){
   $('summary').textContent=r.charts.map(c=>{
     const f=t=>t.missing||Number(t.value).toLocaleString('zh-CN',{maximumFractionDigits:6})+c.unit;
     return [c.title,c.basis,[f(c.points[0]),...(c.points.length>1?[f(c.points.at(-1))]:[])].join(' → ')].filter(Boolean).join('　');
   }).join('\n');
 }
 $('warnings').textContent=(r.warnings||[]).join('\n');$('options').replaceChildren();
 if(r===historyRows.at(-1))for(const [choice_id,t] of Object.entries(r.choices||{}))btn(t,$('options'),()=>send(t,'ask',{choice_id,clarification_id:r.clarification_id,base_turn_id:r.base_turn_id}));
 insight(r);$('body').hidden=!r.groups?.length;if($('body').hidden)return;
 $('group').replaceChildren();opt($('group'),'','全部指标');
 r.groups.forEach(g=>opt($('group'),g.id,r.return_overview?g.title:g.title+' '+(r.charts?.find(x=>x.group===g.id)?.basis||'')));
 $('group').hidden=r.groups.length===1;$('group').onchange=draw;
 $('tabs').replaceChildren();active=!r.charts?.length||r.table_only?'明细':r.understanding.route==='source'?'来源':'图表';
 const tabs=['图表','明细','来源'];
 if(!r.return_overview&&chartViews.columns(r).length>1)tabs.splice(1,0,'指标对照');
 if(r.relation_chart)tabs.splice(2,0,'关联散点图');
 if(r.return_overview){
   tabs.unshift('收益总览');
   const columns=r.requested_view==='bar'&&r.charts?.some(c=>c.kinds.includes('horizontal'));
   active=!r.table_only&&r.requested_view&&(columns||!['auto','line','heat','bar','facets'].includes(r.requested_view))&&r.charts?.length?'图表':'收益总览';
 }
 for(const k of tabs)btn(k,$('tabs'),()=>{active=k;draw()}).disabled=k==='图表'&&!r.charts?.length;
 draw();
}
async function analyze(r,trigger){
 r.wait=true;insight(r);
 try{r.ai=await api('insight',{session_id:sid,request_id:r.request_id,data_version:r.data_version,trigger})}catch(e){r.ai=null}
 r.wait=false;insight(r);
}
function insight(r){
 if(r!==current)return;
 let box=$('analysis');box.replaceChildren();if(!r.analysis?.eligible)return;
 if(r.return_overview){
   const detail=el('details','',box);detail.className='insight-fold';
   el('summary',r.wait?'正在核对分析依据…':'查看同业对比与分析依据',detail);
   if(r.wait)return;
   box=detail;
 }
 if(r.wait){box.textContent='正在核对分析依据…';return}
 if(r.ai?.claims?.length){
  el('strong',r.ai.origin==='local'?'核验摘要':'AI 解读',box);
  for(const c of r.ai.claims){
   const p=el('p',c.text+' ',box);
   const proof=c.evidence.map(e=>r.ai.evidence[e]);
   const calc=proof.some(ref=>ref.calculation);
   btn(calc?'计算依据':'依据',p,()=>{
    active='来源';$('group').value='';draw();
    const refs=proof.flatMap(ref=>ref.source_keys.flatMap(x=>r.ai.extra_sources[x]));
    sources(refs,true);
    const info=el('p',proof.map(ref=>ref.formula).filter(Boolean).join('\n'),$('content'));
    info.className='proof-formula';$('content').prepend(info);
    $('body').scrollIntoView();
   });
  }
  el('div',(r.ai.limitations||[]).join(' '),box).className='sub';
 }else if(r===historyRows.at(-1))btn(r.ai===null?'解读未完成，点击重试':'AI 解读',box,()=>analyze(r,'manual'));
}
function sources(rows,clear=false){
 const root=$('content');if(clear)root.replaceChildren();const area=el('div','',root);area.className='scroll';
 for(const x of rows){
  const a=el('a',[x.report_id,x.page&&'第'+x.page+'页',x.table_no&&'表'+x.table_no,x.row_no&&'行'+x.row_no,x.col_no&&'列'+x.col_no,x.field_name,(x.raw_text??'空白')+(x.unit_raw||''),'↗'].filter(Boolean).join('　'),area);
  if(x.url?.startsWith('/api/source/')){a.href=x.url;a.target='_blank';a.rel='noopener'}
 }
}
function showEvidence(cell){
 active='来源';$('group').value=cell.group;draw(cell);$('content').querySelector('a,button')?.focus();
}
function draw(cell){
 epoch++;const root=$('content');root.replaceChildren();for(const b of $('tabs').children)b.classList.toggle('active',b.textContent===active);
 $('group').hidden=['收益总览','指标对照','关联散点图'].includes(active)||current.groups.length===1;
 if(active==='收益总览')return chartViews.overview(current,root,returnsView,showEvidence);
 if(active==='指标对照')return chartViews.compare(current,root,showEvidence);
 if(active==='关联散点图')return figure(current.relation_chart,epoch);
 const matches=g=>!$('group').value||$('group').value===g;
 if(active==='图表'){for(const c of current.charts)if(matches(c.group))figure(c,epoch);return}
 for(const g of current.groups.filter(g=>matches(g.id))){
  el('h3',g.title,root);
  if(active==='来源'){
   el('p',[g.method,g.scope].filter(Boolean).join('\n'),root);
   if(cell?.record_id!=null&&window.proof218&&window.proof218(cell,g,root))continue;
   const matchesCell=cell?.record_id!=null?g.sources.filter(s=>s.record_id===cell.record_id&&s.field_name===(cell.field||'return_pct')):[];
   if(matchesCell.length){
     sources(matchesCell);
     btn('查看本组全部来源',root,()=>draw());
   }else sources(g.sources);
   continue
  }
  const wrap=el('div','',root);wrap.className='scroll';const table=el('table','',wrap),tr=el('tr','',table);
  if(current.selection)el('th','筛选后序号',tr);
  for(const c of g.columns)el('th',c.label+(c.unit?' ('+c.unit+')':''),tr);
  for(const row of g.rows){
   const line=el('tr','',table);
   if(current.selection)el('td',String(table.rows.length-1),line);
   for(const c of g.columns)el('td',row[c.key]??current.charts?.find(v=>v.group===g.id&&v.field===c.key)?.points.find(t=>t.record===row.record_id)?.missing??'—',line)
  }
  if(!g.rows.length)el('p',g.answer,root);
 }
}
// One common row for each institution, quarter, plan and category. Periods never share a scale.
function returnsView(r,root){
 const data=r.return_overview, labels=cat.dimensions;
 const kinds=['YTD','ROLL3_CUM'].filter(k=>data.items.some(x=>x.kind===k));
 const order=new Map(),quarters=new Set(),names=new Set();
 for(const x of data.items){
   const key=[x.report_q,x.manager_id,x.plan,x.category].join('.');
   if(!order.has(key))order.set(key,{...x,cells:{}});
   order.get(key).cells[x.kind]=x;
   quarters.add(x.report_q);names.add(x.manager_id);
 }
 const rows=Array.from(order.values());
 const highlights=new Set(r.focus_ids||[]);
 const actors=[...highlights,...Array.from(names).filter(id=>!highlights.has(id))],seq=['SINGLE','COLLECTIVE','OTHER'],classes=['FI','EQ'];
 rows.sort((a,b)=>b.report_q.localeCompare(a.report_q)||actors.indexOf(a.manager_id)-actors.indexOf(b.manager_id)
   ||seq.indexOf(a.plan)-seq.indexOf(b.plan)||classes.indexOf(a.category)-classes.indexOf(b.category));
 const single=names.size===1&&quarters.size===1;
 const ranges={};
 for(const kind of kinds){
   const numbers=data.items.filter(x=>x.kind===kind&&x.status==='VALID').map(x=>Number(x.value));
   const low=Math.min(0,...numbers),high=Math.max(0,...numbers),span=high-low||1;
   ranges[kind]={span,base:-low/span*100};
 }
 if(!single){
   const toolbar=el('div','',root);toolbar.className='flex returns-tools';
   el('span',highlights.size?'按报告季从近到远排列，关注机构在每季置顶。名次见“同类排名”列。':'按报告季度从近到远排列，可向下滚动查看。',toolbar).className='sub';
 }
 const box=el('div','',root);box.className='scroll returns-scroll';
 const table=el('table','',box);table.className='return-grid';table.setAttribute('aria-label','按计划、组合与收益期间列示的收益率和同类排名');
 const head=el('tr','',el('thead','',table));
 if(quarters.size>1)el('th','报告季',head);
 if(names.size>1)el('th','投管人',head);
 for(const label of ['计划','组合'])el('th',label,head).className='left';
 for(const k of kinds){
   const cell=el('th',labels.kind[k]+'收益率',head);cell.className='left';
   if(quarters.size===1){
     const x=data.items.find(x=>x.kind===k&&x.start&&x.end);
     if(x)el('small',x.start+' 至 '+x.end,cell);
   }
   el('th','同类排名',head);
 }
 const body=el('tbody','',table);
 let last='';
 for(const row of rows){
   const line=el('tr','',body),key=row.report_q+row.manager_id+row.plan;
   if(last&&key!==last)line.className='divider';
   if(highlights.has(row.manager_id))line.classList.add('return-focus-row');
   last=key;
   const label=[row.name,row.report_q,labels.plan[row.plan],labels.category[row.category]].join(' · ');
   if(quarters.size>1)el('td',row.report_q,line);
   if(names.size>1)el('td',row.name,line);
   el('td',labels.plan[row.plan],line).className='left plan-cell';
   el('td',labels.category[row.category],line).className='left';
   const locator=el('span',label,line.firstElementChild);locator.className='return-coordinate';
   for(const k of kinds){
     const x=row.cells[k],td=el('td','',line),rank=el('td','',line);
     td.className='returns-value';rank.className='place';
     if(!x||x.status!=='VALID'){
       if(x)btn(x.missing||'未披露',td,()=>showEvidence(x));else td.textContent='未披露';
       td.classList.add('unavailable');rank.textContent='—';continue;
     }
     const val=Number(x.value),num=val.toFixed(2)+'%';
     const band=el('div','',td);band.className='returns-band';
     if(!r.table_only){
       const {base,span}=ranges[k],rail=el('div','',band);rail.className='rail';
       const bar=el('span','',rail);bar.className=val<0?'neg':k==='YTD'?'ytd':'rolling';
       bar.style.left=Math.min(base,base+100*val/span)+'%';bar.style.width=Math.abs(val)*100/span+'%';
       const axis=el('i','',rail);axis.style.left=base+'%';
       rail.setAttribute('role','img');rail.setAttribute('aria-label',labels.kind[k]+'收益率 '+num);
     }
     const v=btn(num,band,()=>showEvidence(x));v.className='return-point';
     v.title=[x.name,labels.plan[x.plan],labels.category[x.category],labels.kind[k],x.start+' 至 '+x.end,
        x.sample_count!=null?'样本 '+x.sample_count+' 个':'','点击查看原始披露'].filter(Boolean).join(' · ');
     rank.textContent=x.rank==null?'—':x.rank+' / '+x.valid_count;
   }
 }
 const tips=[];
 if(kinds.length>1)tips.push('两列的收益期间不同，条长按列独立缩放。');
 if(data.missing)tips.push('无样本和原表横线均不算作 0%。');
 tips.push('点击数值可查看来源。');
 el('p',tips.join(''),root).className='sub returns-note';
 const second=r.groups.filter(g=>g.filters.metric!=='return_pct');
 if(second.length){
   const more=el('details','',root);el('summary','同时查询的其他指标',more);
   for(const g of second)el('p',g.answer,more)
 }
 if(cat.live&&r===historyRows.at(-1)&&r.planning_summary?.state_committed){
   const next=el('div','',root);next.className='tools follow-ups';el('span','继续看',next).className='sub';
   const suggest=(text,question)=>btn(text,next,()=>{mode(false);send(question)});
   if(!data.scope[0])suggest('单一计划','只看单一计划。');
   if(!data.scope[1])suggest('固定收益类','只看固定收益类。');
   if(kinds.length>1)suggest('当年累计','只看当年累计收益率。');
   if(data.scope.some(Boolean))suggest('全部口径','恢复全部收益率口径。');
 }
}
// Reopening a tab while its plot is being saved must not write the old kind back.
const pendingPlots=new Map();
let plotsChanged=false;
function requestPlot(c,kind,peer){
 if(pendingPlots.has(c))return pendingPlots.get(c);
 const session=sid;
 const request=api('plots',{session_id:session,result_id:c.result,id:c.id,kind,peer}).then(pic=>{
   if(session!==sid)return pic;
   c.kind=kind;c.peer_visible=peer;
   if(pic.material_changed){plotsChanged=true;picked218=null}
   return pic;
 }).finally(()=>{
   if(session!==sid)return;
   pendingPlots.delete(c);
   if(!pendingPlots.size&&plotsChanged){
     plotsChanged=false;
     if(!job)$('deck').textContent=deckDraft218?'图表已更新，请在「会话与报告材料」中重新确认。':'';
     deckDraft218?.refresh('图表已更新，请重新确认材料与顺序。');
   }
   updateDeck(material);
 });
 pendingPlots.set(c,request);updateDeck(material);
 return request;
}
function figure(c,idx){
 const box=el('div','',$('content'));box.className='figure';const tools=el('div','',box);tools.className='tools';
 const list=el('select','',tools);list.ariaLabel=c.title+'图型';for(const k of c.kinds)opt(list,k,chartViews.typeName(c,k));list.value=c.kind;
 let peerSwitch;
 if(c.names.length===1&&c.points.some(t=>t.peer!=null)){
  const l=el('label','',tools),p=el('input','',l);p.type='checkbox';p.checked=c.peer_visible!==false;l.append('同业中位数');peerSwitch=l;p.onchange=render;
 }
 const update=chartViews.controls(box,c,list,peerSwitch);
 const save=btn('下载图片',tools,()=>chartViews.download(canvas.querySelector('svg'),[c.title,c.basis,c.periods[0],chartViews.typeName(c,c.kind)].filter(Boolean).join('-')));
 save.className='viz-download';
 const canvas=el('div','',box);canvas.className='canvas';let seq=0;
 async function render(){
  const n=++seq;list.disabled=save.disabled=true;list.setAttribute('aria-busy','true');update(true);
  try{
   const pic=await requestPlot(c,list.value,peerSwitch?peerSwitch.firstChild.checked:c.peer_visible!==false);
   if(idx!==epoch||seq!==n)return;
   list.value=c.kind;canvas.replaceChildren();canvas.scrollTo(0,0);
   const make=(k,attrs,parent)=>{const x=document.createElementNS('http://www.w3.org/2000/svg',k);for(const [a,v] of Object.entries(attrs))x.setAttribute(a,v);parent.append(x);return x};
   const svg=make('svg',{viewBox:'0 0 '+pic.width+' '+pic.height,'font-family':'Microsoft YaHei, sans-serif',role:'img','aria-label':c.title},canvas);
   const columns=c.kind==='bar'&&c.kinds.includes('horizontal');
   const marks=new Map();
   if(columns){
     svg.classList.add('columns');svg.setAttribute('role','group');
     svg.setAttribute('aria-label',[c.title,c.periods[0],c.basis,c.unit].filter(Boolean).join(' · '));
     svg.style.minWidth=Math.max(c.points.length>=20?880:500,Math.round(pic.width*.8))+'px';
   }else{
     svg.classList.add(pic.width>960?'wide':'regular');
     if(pic.width>960)svg.style.width=pic.width+'px';
   }
   make('rect',{width:pic.width,height:pic.height,fill:'white'},svg);
   for(const [t,a,b,d,e,f,g,h] of pic.items){
    const attrs={line:{x1:a,y1:b,x2:d,y2:e,stroke:f,'stroke-width':g},rect:{x:a,y:b,width:d,height:e,fill:f},circle:{cx:a,cy:b,r:d,fill:e},text:{x:a,y:b,'font-size':e,fill:f,'text-anchor':g}};
    const obj=make(t,attrs[t],svg);if(t==='text')obj.textContent=d;
    const tip=({rect:g,circle:f,text:h})[t];if(tip){
      make('title',{},obj).textContent=tip;
      const points=c.points.filter(p=>columns?tip.startsWith(p.name+' · '+p.q):tip.includes(p.q)&&tip.includes(p.name));
      if(points.length===1){const point=points[0];obj.style.cursor='pointer';obj.setAttribute('aria-label',tip);
       if(columns){
         obj.dataset.actor=point.actor;
         // One keyboard stop per manager, even if the value and name are clickable as well.
         if(!marks.has(point.actor)){
            marks.set(point.actor,obj);obj.setAttribute('role','button');obj.setAttribute('tabindex','0');
         }
       }else obj.setAttribute('tabindex','0');
       obj.onclick=()=>showEvidence({group:c.group,field:c.field,record_id:point.record,xgroup:c.xgroup,xrecord:point.xrecord});
       obj.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();obj.onclick()}};
      }
    }
   }
   save.disabled=false;
   if(canvas.scrollWidth>canvas.clientWidth){
     const mark=c.focus_ids?.map(id=>marks.get(id)).find(Boolean);
     if(mark){
       const bar=mark.getBoundingClientRect();
       canvas.scrollLeft=bar.left-canvas.getBoundingClientRect().left+(bar.width-canvas.clientWidth)/2;
     }
     const hint=el('span','左右滑动查看完整图表。',canvas);hint.className='sr';
   }
  }catch(e){if(idx===epoch&&seq===n){list.value=c.kind;canvas.textContent=e.message+' 请查看明细。'}}
  finally{if(idx===epoch&&seq===n){
   if(peerSwitch)peerSwitch.firstChild.checked=c.peer_visible!==false;
   list.disabled=false;list.removeAttribute('aria-busy');update(false);
  }}
 }
 list.onchange=render;render();
}
let job=null,material=null;
function updateDeck(m){
 material=m;const waiting=!!pendingPlots.size,unconfirmed=deckDraft218&&!picked218?.allowed;
 $('pick').disabled=waiting||!!job;
 $('export').disabled=!m?.count||!!job||waiting||!!unconfirmed;
 $('export').textContent=waiting?'正在同步图表…':unconfirmed?'请确认 PPT 材料':'生成分析 PPT'+(m?.count?' · '+(picked218?.turns?.length||m.count)+' 轮':'');
 $('export').title=waiting?'图表同步后即可导出':unconfirmed?'请在「会话与报告材料」中确认材料与顺序':m?.count?'纳入 '+(picked218?.turns||m.turns).join('、')+'，略过或合并 '+Object.keys(m.skipped).length+' 轮':'先完成一轮有效查询';
}
$('export').onclick=async()=>{
 if($('export').disabled||!material?.count||job)return;
 const session=sid,revision=rev,token=uid(),box=$('deck');
 job=token;updateDeck(material);box.textContent='正在冻结本次材料…';
 try{
  const selection=picked218?{turns:picked218.turns,content_id:picked218.content_id}:{};
  let j=await api('decks',{session_id:session,expected_revision:revision,client_request_id:token,...selection});
  const path='decks/'+j.job_id,scope='?session_id='+session;
  while(session===sid&&job===token&&!['failed','ready','cancelled','expired'].includes(j.status)){
    box.textContent=({queued:'排队中',preparing:'正在整理材料',rendering:'正在生成幻灯片',checking:'正在逐页检查'})[j.status]+' · '+j.summary.count+' 轮';
    btn('取消',box,async()=>{if(job===token){job=null;box.textContent='已取消';updateDeck(material);await api(path+scope,null,'DELETE').catch(()=>{})}});
    await new Promise(done=>setTimeout(done,500));if(job!==token||session!==sid)return;j=await api(path+scope);
  }
  if(job!==token||session!==sid)return;
  if(j.status!=='ready')throw Error(j.message||'任务已结束，请重试。');
  box.textContent=(j.template?'模板版 · ':'')+j.summary.count+' 轮 / '+j.pages+' 页';
  const a=el('a','重新下载',box);a.href='/api/'+path+'/download'+scope;a.download='企业年金分析.pptx';a.click();
 }catch(e){if(job===token&&session===sid)box.textContent=e.message}
 finally{if(job===token){job=null;updateDeck(material)}}
};
init().catch(e=>$('msg').textContent=e.message);
