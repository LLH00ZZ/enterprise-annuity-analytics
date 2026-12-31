'use strict';
const $=id=>document.getElementById(id);
const el=(tag,text,parent,cls)=>{const e=document.createElement(tag);if(text!=null)e.textContent=text;if(cls)e.className=cls;parent.appendChild(e);return e};
const option=(id,v,l)=>$(id).add(new Option(l,v));
let meta,session=crypto.randomUUID(),busy=false,shown=null,turn=0,reading;
function clearInsight(){
 turn++;reading?.abort();reading=null;$('insight')?.remove()
}
async function analyze(r){
 if(!r.analysis)return;
 const version=turn;
 try{
  const ui=await import('/analysis-ui/insight.js');
  if(version!==turn)return;
  reading=new AbortController();
  ui.show(r,reading.signal,()=>version===turn&&session===r.session_id)
 }catch{if(version===turn)$('feedback').textContent='分析组件暂不可用，已保留查询结果。'}
}
let revision=0,selected=null,posting=null;
const examples=[
 ['规模与业绩综合对比','招商和华夏2025年的Q3，管理规模和单一固收当年累计收益率各差多少，综合看哪家领先？'],
 ['口语问数','招商和华夏2025Q3年金盘子谁更大？'],
 ['两家机构业绩对比','2025年一季度招商基金和华夏基金单一计划固收类当年收益率对比'],
 ['规模前五','最新一期管理规模排名前五的投管人'],
 ['五年积累基金趋势','最近五年全国积累基金走势'],
 ['查收益率口径','2025年一季度招商基金收益率是多少？']];
const colors=['#286662','#aa682d','#516698','#a7445d','#697c37','#734a89'];
function choices(outer,pairs){
 outer.replaceChildren();
 for(const [name,question] of pairs){const b=el('button',name,outer);b.onclick=()=>send(question)}
}
function getText(v){
 if(v===null||v===undefined)return '—';
 for(const d of Object.values(meta.dimensions))if(d[v])return d[v];
 if(v==='VALID')return '有效';if(meta.reasons[v])return meta.reasons[v];
 if(/^-?\d+(\.\d+)?$/.test(String(v))){
 const str=String(v),parts=str.split('.');
 return Number(parts[0]).toLocaleString('zh-CN')+(parts[1]?'.'+parts[1]:'')}
 return String(v)
}
function svgEl(parent,tag,attrs,text){
 const e=document.createElementNS('http://www.w3.org/2000/svg',tag);
 Object.entries(attrs).forEach(([k,v])=>e.setAttribute(k,v));if(text!==undefined)e.textContent=text;parent.appendChild(e);return e
}
function line(container,rows,key,seasons){
 const names=[...new Set(rows.map(x=>x.name||'全国'))];
 if(names.length>6||seasons.length<2||new Set(rows.map(r=>r.report_q+'|'+r.name)).size!==rows.length)return false;
 const vals=rows.filter(x=>x[key]!=null).map(x=>Number(x[key]));if(!vals.length)return false;
 const lo=Math.min(...vals),hi=Math.max(...vals),pad=(hi-lo)*.08||1;
 const small=window.innerWidth<=650,left=small?85:115,right=small?380:825;
 const X=i=>left+(right-left)*i/(seasons.length-1),Y=n=>240-210*(n-lo+pad)/(hi-lo+2*pad);
 const svg=svgEl(container,'svg',{class:'plot',viewBox:small?'0 0 410 280':'0 0 890 280',role:'img','aria-label':'各季指标趋势'});
 for(let k=0;k<=4;k++){let n=lo-pad+(hi-lo+2*pad)*k/4;
 svgEl(svg,'line',{x1:left,x2:right,y1:Y(n),y2:Y(n),stroke:'#dce3df'});
 svgEl(svg,'text',{x:left-8,y:Y(n)+4,'text-anchor':'end',fill:'#52706c','font-size':12},n.toLocaleString('zh-CN',{maximumFractionDigits:3}))}
 seasons.forEach((s,i)=>{if(i===seasons.length-1||i%Math.ceil(seasons.length/(small?4:8))===0&&i<seasons.length-2)svgEl(svg,'text',{x:X(i),y:264,'text-anchor':'middle',fill:'#52706c','font-size':12},s)});
 const legend=el('div',null,container,'legend');
 names.forEach((n,j)=>{
  const color=colors[j],b=el('b',n,legend);b.style.color=color;
  let prev;
  seasons.forEach((s,i)=>{
   const row=rows.find(r=>(r.name||'全国')===n&&r.report_q===s);
   if(!row||row[key]==null){prev=null;return}
   const cur=[X(i),Y(Number(row[key]))];
   if(prev&&!(key==='operating_assets_yi'&&s==='2022Q4')&&!(key==='return_pct'&&row.return_kind==='YTD'&&s.endsWith('Q1')))
       svgEl(svg,'line',{x1:prev[0],y1:prev[1],x2:cur[0],y2:cur[1],stroke:color,'stroke-width':2.5});
   const dot=svgEl(svg,'circle',{cx:cur[0],cy:cur[1],r:4,fill:color});
   svgEl(dot,'title',{},s+' '+n+' '+getText(row[key]));prev=cur
  })
 });
 if(key==='return_pct'&&rows.some(r=>r.return_kind==='YTD'))el('p','当年累计收益率在每年年初重新起算，跨年断开显示。',container,'caption');
 return true
}
function draw(r){
 const box=$('chart');box.replaceChildren();
 let key=r.filters.metric==='overview'?'accumulated_yi':r.filters.metric;
 const col=r.columns.find(x=>x.key===key);
 if(!col||!r.rows.some(x=>x[key]!=null))return false;
 el('div',col.label+'（'+col.unit+'）',box,'caption');
 if(r.chart_type==='line'&&!r.filters.combined)return line(box,r.rows,key,r.quarters);
 if(r.rows.length>50||r.rows.length===1||r.rows.some(x=>x.plan_type&&(x.plan_type!==r.rows[0].plan_type||x.portfolio_type!==r.rows[0].portfolio_type||x.return_kind!==r.rows[0].return_kind)))return false;
 const vals=r.rows.filter(x=>x[key]!=null).map(x=>Number(x[key])),min=Math.min(0,...vals),max=Math.max(0,...vals),scale=100/(max-min||1);
 for(const x of r.rows){
   const item=el('div',null,box,'barrow');el('span',x.name||x.report_q,item);
   if(x[key]==null){el('span','',item);el('b',getText(x.return_pct_status),item);continue}
   const track=el('div',null,item,'track');const v=Number(x[key]),bar=el('div',null,track,'bar');
   bar.style.left=(Math.min(0,v)-min)*scale+'%';bar.style.width=Math.abs(v)*scale+'%';
   if(v<0)bar.style.background='#a35745';
   el('b',getText(x[key]),item)
 }
 return true
}
function switchTab(graph){$('chart').hidden=!graph;$('grid').hidden=graph;$('graph').classList.toggle('active',graph);$('table').classList.toggle('active',!graph)}
function render(q,r){
 $('welcome').hidden=true;$('result').hidden=false;$('asked').textContent=q;
 $('count').textContent=r.rows.length?r.rows.length+' 条数据':'';
 $('answer').textContent=r.answer;$('warnings').textContent=r.warnings.join(' ');
 const u=r.understanding||{};
 const trace=[u.owner==='model'?'模型参与规划':'本地判断',u.attempted?'已调用指标检索':'未调用语义检索',u.reused?.length?'复用已核验结果':null,u.overlap?'并行查询':null,(u.main_queries||0)+' 次主查'];
 const ref=u.resolved_reference;
 if(ref)trace.splice(1,0,(ref.owner==='model'?'模型识别':'本地解析')+'“'+ref.text+'”指'+(meta.managers[ref.manager_id]||ref.manager_id)+'（第'+ref.turn.slice(1)+'轮）');
 const state=r.planning_summary;
 if(state){
   if(state.base_turn)trace.push('引用 '+state.base_turn);
   if(state.retained.length)trace.push('保留 '+state.retained.join('、'));
   if(state.added.length)trace.push('本轮 '+state.added.join('、'));
   if(state.removed.length)trace.push('移出 '+state.removed.join('、'));
   if(state.pending_fields.length)trace.push('尚未确认，保留上次结果');
 }
 $('steps').textContent=trace.filter(Boolean).join('　·　');
 if(u.rewrite?.length){
   const details=el('details',null,$('steps'));
   el('summary','查看本轮查询条件',details);
   for(const t of u.rewrite)el('div',t.replace(/M[0-9][0-9]/g,k=>meta.managers[k]||k),details);
 }
 $('groupnav').replaceChildren();
 if(r.manager_overview){
   const overview=el('button','综合概况',$('groupnav'),'active');
   overview.onclick=()=>{selected=r;showFacts(r);for(const x of $('groupnav').children)x.classList.toggle('active',x===overview)};
 }
 if(r.groups?.length>1){
   r.groups.forEach((g,i)=>{
     const b=el('button',(i+1)+'　'+g.title+' '+g.filters.end,$('groupnav'));
     b.disabled=!g.rows.length;
     b.onclick=()=>{selected=g;showFacts(g);for(const x of $('groupnav').children)x.classList.toggle('active',x===b)};
     if(!r.manager_overview&&g.id===r.id)b.className='active'
   })
 }
 selected=r.manager_overview?r:(r.groups?.find(g=>g.id===r.id)||r);
 $('options').replaceChildren();
 if(state?.pending_fields.length)el('button','放弃本次修改',$('options')).onclick=()=>send('放弃本次修改');
 for(const label of r.options){
   const id=Object.keys(r.choices||{}).find(k=>r.choices[k]===label);
   el('button',label,$('options')).onclick=()=>send(label,{choice_id:id,clarification_id:r.clarification_id,base_turn_id:r.base_turn_id});
 }
 showFacts(selected)
}
function showFacts(r){
 $('count').textContent=r.rows.length?r.rows.length+' 条数据':'';
 if(!r.rows.length)$('feedback').textContent=r.answer;
 $('facts').hidden=!r.rows.length;
 if(!r.rows.length)return;
 const grid=$('grid');grid.replaceChildren();
 const tbl=el('table',null,grid),head=el('tr',null,el('thead',null,tbl));
 r.columns.forEach(c=>el('th',c.label+(c.unit?'（'+c.unit+'）':''),head));
 const body=el('tbody',null,tbl);
 for(const row of r.rows){const tr=el('tr',null,body);r.columns.forEach(c=>el('td',getText(row[c.key]),tr))}
 const chart=draw(r);$('graph').hidden=!chart;switchTab(chart&&!r.manager_overview);
 $('proof').open=!!r.filters.trace;
 $('sourcecount').textContent='计算依据与原始报告（'+r.sources.length+'）';
 const why=Object.entries(r.exclusions).map(([key,v])=>key+' 排除 '+Object.entries(v).map(([n,d])=>n+' · '+getText(d)).join('、'));
 $('method').textContent=[r.method,r.scope,...why].join('\n');
 $('sources').replaceChildren();
 for(const x of r.sources){
 const spot=[x.page&&'第'+x.page+'页',x.table_no&&'表'+x.table_no,x.row_no&&'行'+x.row_no,x.col_no&&'列'+x.col_no].filter(Boolean).join(' ');
 const label=r.columns.find(c=>c.key===x.field_name)?.label||x.field_name;
 const a=el('a',x.report_id+' · v'+x.version+'　'+spot+'　'+label+'　'+(x.raw_text||'空白')+(x.unit_raw||'')+'　↗',$('sources'));
 a.href=x.url;a.target='_blank';a.rel='noopener'
 }
}
async function send(q,selection){
 if(busy||!q.trim())return;
 clearInsight();
 const sid=session;posting=new AbortController();busy=true;$('feedback').textContent='正在核对查询条件与披露数据…';
 document.querySelectorAll('button').forEach(b=>b.disabled=b.id!=='reset');
 try{
 const res=await fetch('/api/ask',{signal:posting.signal,method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...(selection||{question:q}),session_id:session,client_request_id:crypto.randomUUID(),expected_revision:revision})});
 if(sid!==session)return;
 if(res.status===409){$('feedback').textContent='对话已过期，请开始新对话。';return} if(!res.ok)throw Error();
 const r=await res.json();if(sid!==session)return;revision=r.revision??revision;
 if(shown){const d=el('div',null,$('history'));el('strong',(r.planning_summary?.pending_fields.length&&shown.r.planning_summary?.state_committed?'上次已确认结果 · ':'')+shown.q,d);el('p',shown.r.answer,d);$('historybox').hidden=false}
 shown={q,r};render(q,r);$('feedback').textContent='';$('question').value='';$('question').placeholder='继续追问，或点击「新对话」开始其他查询';
 $('result').scrollIntoView({block:'nearest'});analyze(r)
 }catch{if(sid!==session)return;$('feedback').textContent='查询服务暂时不可用，请重试。'}
 finally{if(sid!==session)return;busy=false;document.querySelectorAll('button').forEach(b=>b.disabled=false)}
}
function toggle(){
 for(const id of ['plan','cat','kind'])$(id).parentElement.hidden=$('topic').value!=='performance';
 $('manager').parentElement.hidden=$('topic').value==='overview'
}
async function start(){
 meta=await (await fetch('/api/meta')).json();
 $('range').textContent=meta.quarters[0]+' — '+meta.quarters.at(-1)+'　·　'+Object.keys(meta.managers).length+' 家投管人';
 $('mode').textContent=meta.live?'智能查询':'本地查询';
 choices($('examples'),examples);
 const directory=await (await fetch('/api/managers')).json();
 $('roster').querySelector('summary').textContent='查看 '+directory.managers.length+' 家投管人及可用简称';
 for(const x of directory.managers){
    const row=el('div',null,$('names'));
    el('strong',x.id+'　'+x.name,row);el('div',x.full,row);
    el('small',x.aliases.filter(a=>![x.name,x.full].includes(a.name)).map(a=>a.name+'（'+a.start+' 至 '+a.end+'）').join('，'),row)
 }
 for(const x of [...meta.quarters].reverse())option('season',x,x);
 for(const [v,l] of Object.entries(meta.managers))option('manager',v,l);
 $('manager').value='M06';
 for(const [id,key] of [['plan','plan'],['cat','category'],['kind','kind']]){
 for(const [v,l] of Object.entries(meta.dimensions[key]))option(id,v,l)}
 $('plan').value='SINGLE';$('cat').value='FI';$('kind').value='YTD';
 $('ask').onsubmit=e=>{e.preventDefault();send($('question').value)};
 $('question').onkeydown=e=>{if(!e.isComposing&&e.key==='Enter'&&!e.shiftKey){e.preventDefault();$('ask').requestSubmit()}};
 $('topic').onchange=toggle;toggle();
 $('filters').onsubmit=e=>{
 e.preventDefault();const get=id=>$(id).selectedOptions[0].textContent;
 const topic=$('topic').value;
 send(get('season')+(topic==='overview'?'全国积累基金':get('manager')+(topic==='scale'?'管理规模':get('plan')+get('cat')+get('kind')+'收益率')))
 };
 $('graph').onclick=()=>switchTab(true);$('table').onclick=()=>switchTab(false);
 $('reset').onclick=()=>{posting?.abort();busy=false;document.querySelectorAll('button').forEach(b=>b.disabled=false);clearInsight();revision=0;selected=null;session=crypto.randomUUID();shown=null;$('result').hidden=true;$('historybox').hidden=true;$('history').replaceChildren();$('welcome').hidden=false;$('question').value='';$('question').focus();$('feedback').textContent='已开始新对话。'};
}
window.addEventListener('resize',()=>{if(shown&&shown.r.rows.length)draw(selected||shown.r)});
start().catch(()=>{$('feedback').textContent='无法载入数据范围，请刷新页面。'})
