const css=document.createElement('link');
css.rel='stylesheet';
css.href='/analysis-ui/insight.css';
document.head.append(css);
let automatic=true;

function node(parent,tag,text,cls){
 const el=document.createElement(tag);
 if(text)el.textContent=text;
 if(cls)el.className=cls;
 parent.append(el);
 return el;
}

function citations(parent,claim,result){
 const proof=node(parent,'details');
 node(proof,'summary','查看依据');
 for(const id of claim.evidence){
  const e=result.evidence[id];
  node(proof,'p',e.formula);
  const list=node(proof,'div','','sources32');
  for(const key of e.source_keys){
   for(const src of result.extra_sources[key]){
    const loc=[src.page&&'第'+src.page+'页',src.table_no&&'表'+src.table_no,src.row_no&&'行'+src.row_no,src.col_no&&'列'+src.col_no].filter(Boolean);
    const link=node(list,'a',[src.name,src.report_id,...loc,(src.raw_text??'空白')+(src.unit_raw||'')].filter(Boolean).join(' · ')+' ↗');
    link.href=src.url;link.target='_blank';link.rel='noopener';
   }
  }
 }
}

export function show(r,signal,current){
 const card=document.createElement('section');
 card.id='insight32';
 card.setAttribute('aria-label','数据解读');
 document.getElementById('facts').before(card);
 const a=r.analysis;
 if(!a.eligible){node(card,'span',a.message);return}
 const head=node(card,'div','','head32');
 const title=node(head,'strong','数据解读');
 if(a.trigger==='auto'){
  const label=node(head,'label');
  const check=node(label,'input');check.type='checkbox';check.checked=automatic;
  label.append('自动解读后续查询');
  check.onchange=()=>{automatic=check.checked};
 }
 node(card,'div',a.scope_label,'scope32');
 const body=node(card,'div');body.setAttribute('aria-live','polite');
 let tries=0;
 function button(text){
  const btn=node(body,'button',text);
  btn.type='button';btn.onclick=()=>run('manual');
 }
 function failure(){
  title.textContent='数据摘要';
  node(body,'p','AI 解读暂不可用，原查询结果和来源仍可查看。','note32');
  if(tries<2)button('重试解读');
 }
 async function run(trigger){
  tries++;body.replaceChildren();title.textContent='分析中';
  node(body,'span','正在核对同组数据并生成解读，可继续提问…','loading32');
  try{
   const {session_id,request_id,data_version}=r;
   const res=await fetch('/api/insight',{method:'POST',signal,headers:{'Content-Type':'application/json'},body:JSON.stringify({session_id,request_id,data_version,trigger})});
   const d=await res.json();
   if(!current()||signal.aborted)return;
   body.replaceChildren();
   if([404,409].includes(res.status)||d.request_id!==request_id||d.data_version!==data_version){
    title.textContent='解读已过期';node(body,'span','请重新查询获取最新结果。');return;
   }
   if(d.analysis_status==='skipped'){title.textContent='口径提示';node(body,'p',d.message);return}
   title.textContent=d.analysis_status==='ready'?'AI 解读':'数据摘要';
   for(const c of d.claims||[]){
    const line=node(body,'div','','claim32');
    node(line,'span',c.text);citations(line,c,d);
   }
   for(const txt of d.limitations||[])node(body,'p',txt,'note32');
   if(d.analysis_status!=='ready')failure()
  }catch{
   if(!current()||signal.aborted)return;
   body.replaceChildren();failure()
  }
 }
 if(a.trigger==='auto'&&automatic)run('auto');else button('生成 AI 解读')
}
