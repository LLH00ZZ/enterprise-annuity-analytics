/* Verified return cells only. Keep each time basis on its own axes and scale. */
(function(){
'use strict';
const choices=new WeakMap();
const ink='#172f42',dim='#506475',grid='#dbe4e8',soft='#f2f5f7';
const colors={FI:'#167574',EQ:'#5578af'};
const unique=values=>Array.from(new Set(values));
const valid=x=>x?.status==='VALID' && x.value!=null && x.value!=='' && Number.isFinite(Number(x.value));
const display=x=>valid(x)?Number(x.value).toFixed(2)+'%':(x?.missing||'未披露');
const seq=q=>Number(q.slice(0,4))*4+Number(q.at(-1));
function bucket(rows,field){
  const out=new Map();
  for(const x of rows){
    const id=field(x);
    if(!out.has(id))out.set(id,[]);
    out.get(id).push(x);
  }
  return Array.from(out.values());
}
function elem(parent,tag,attributes={},value){
  const node=document.createElementNS('http://www.w3.org/2000/svg',tag);
  for(const [k,v] of Object.entries(attributes))node.setAttribute(k,v);
  if(value!=null)node.textContent=value;
  parent.append(node);
  return node;
}
function rectangle(parent,x,y,width,height,fill,rx=0){
  return elem(parent,'rect',{x,y,width,height,fill,rx});
}
function line(parent,x1,y1,x2,y2,stroke=grid,width=1){
  return elem(parent,'line',{x1,y1,x2,y2,stroke,'stroke-width':width});
}
function text(parent,x,y,value,anchor='start',color=ink,size=14,weight=400){
  return elem(parent,'text',{x,y,fill:color,'text-anchor':anchor,'font-size':size,'font-weight':weight},value);
}
function clickable(parent,x,api){
  const g=elem(parent,'g');
  if(!x)return g;
  const l=api.labels;
  const hint=[x.name,x.report_q,l.plan[x.plan],l.category[x.category],l.kind[x.kind],display(x)];
  if(x.start&&x.end)hint.push(x.start+' 至 '+x.end);
  if(x.rank!=null)hint.push('同类排名 '+x.rank+' / '+x.valid_count);
  if(x.sample_count!=null)hint.push('样本 '+x.sample_count+' 个');
  hint.push('查看原始披露');
  const caption=hint.join(' · ');
  elem(g,'title',{},caption);
  g.setAttribute('aria-label',caption);
  g.setAttribute('tabindex','0');
  g.setAttribute('role','button');
  g.style.cursor='pointer';
  g.addEventListener('click',()=>api.source(x));
  g.addEventListener('keydown',e=>{
    if(e.key==='Enter'||e.key===' '){e.preventDefault();api.source(x)}
  });
  return g;
}
// A shared scale for the current return period. The bar chart always includes zero.
function scale(rows){
  const values=rows.filter(valid).map(x=>Number(x.value));
  const lo=Math.min(0,...values),hi=Math.max(0,...values);
  const step0=(hi-lo||1)/4,unit=10**Math.floor(Math.log10(step0));
  const step=Math.max(.01,([1,2,2.5,5].find(n=>n*unit>=step0)||10)*unit);
  const first=Math.floor(lo/step),last=hi===lo?4:Math.ceil(hi/step);
  const ticks=Array.from({length:last-first+1},(_,i)=>(first+i)*step);
  const label=v=>Number(v.toFixed(3))+'%';
  return {ticks,label,pos:value=>(value/step-first)/(last-first)};
}
function sheet(box,title,subtitle,width,height,note){
  const svg=elem(box,'svg',{viewBox:'0 0 '+width+' '+height,width,height,
    role:'group','aria-label':title+' · '+subtitle,'font-family':'Microsoft YaHei, system-ui, sans-serif',
    'font-size':14,style:'display:block;width:100%;height:auto;min-width:'+Math.round(width*.82)+'px;font-variant-numeric:tabular-nums'});
  elem(svg,'title',{},title+' · '+subtitle);
  rectangle(svg,0,0,width,height,'#fff');
  text(svg,16,28,title,'start',ink,18,700);
  text(svg,16,54,subtitle,'start',dim,13);
  text(svg,16,height-12,note,'start',dim,13);
  return svg;
}
function grouped(box,rows,ctx){
  const {title,subtitle,api}=ctx,w=856,top=101,left=276,right=692;
  const groups=bucket(rows,x=>x.manager_id+'_'+x.plan);
  const h=top+rows.length*35+groups.length*13+32;
  const svg=sheet(box,title,subtitle,w,h,'条长使用同一百分比刻度。灰色文字标注缺失原因，不计为零。');
  const s=scale(rows),px=v=>left+(right-left)*s.pos(v),base=px(0);
  for(const v of s.ticks){
    line(svg,px(v),top-5,px(v),h-36,v===0?'#91a8b1':grid,v===0?1.7:1);
    text(svg,px(v),top-15,s.label(v),'middle',dim,12);
  }
  const many=unique(rows.map(x=>x.manager_id)).length>1;
  text(svg,16,top-15,many?'机构与计划':'计划','start',dim,13);
  text(svg,151,top-15,'组合','start',dim,13);
  text(svg,836,top-15,'收益率','end',dim,13);
  let y=top;
  for(const group of groups){
    const first=group[0],height=35*group.length;
    line(svg,16,y-5,w-16,y-5);
    const plan=api.labels.plan[first.plan];
    if(many&&group.length===1){
      text(svg,16,y+11,first.name,'start',ink,13,600);
      text(svg,16,y+29,plan,'start',dim,12);
    }else{
      if(many)text(svg,16,y+height/2-5,first.name,'start',ink,14,600);
      text(svg,16,y+height/2+(many?16:5),plan,'start',many?dim:ink,14,many?400:600);
    }
    for(const x of group){
      const g=clickable(svg,x,api),center=y+17;
      rectangle(g,144,y,w-160,35,'transparent');
      text(g,151,center+5,api.labels.category[x.category]);
      if(valid(x)){
        const end=px(Number(x.value));
        if(Number(x.value)===0)elem(g,'circle',{cx:base,cy:center,r:3,fill:colors[x.category]});
        else rectangle(g,Math.min(base,end),center-8,Math.abs(base-end),16,colors[x.category],2);
      }
      text(g,836,center+5,display(x),'end',valid(x)?ink:dim,14,valid(x)?600:400);
      y+=35;
    }
    y+=13;
  }
  return svg;
}
function matrix(box,rows,ctx){
  const {title,subtitle,api,quarters}=ctx,l=api.labels;
  const time=quarters.length>1,many=unique(rows.map(x=>x.manager_id)).length>1;
  const rowKey=x=>time?[x.manager_id,x.plan,x.category].join('_'):many?x.manager_id:x.plan;
  const colKey=x=>time?x.report_q:many?x.plan+'_'+x.category:x.category;
  const rowName=x=>time?[many?x.name:'',l.plan[x.plan],l.category[x.category]].filter(Boolean).join(' · '):many?x.name:l.plan[x.plan];
  const groups=bucket(rows,rowKey),cols=time?quarters:unique(rows.map(colKey));
  box.classList.add('matrix-viewport');
  const compact=html(box,'table','matrix-mobile');
  const header=html(html(compact,'thead'),'tr');
  html(header,'th','',quarters.length===1?quarters[0]:'报告季');
  for(const k of cols)html(header,'th','',time?k:many?l.plan[k.split('_')[0]]+' · '+l.category[k.split('_')[1]]:l.category[k]);
  const body=html(compact,'tbody');
  const left=time?(many?304:191):144,cell=Math.max(time?81:106,Math.floor((840-left)/cols.length));
  const width=left+cell*cols.length+16,top=!time&&many?137:113,h=top+groups.length*43+39;
  const svg=sheet(box,title,subtitle,width,h,'颜色深浅表示收益率绝对值大小。橙色表示负值，青色表示正值，灰色表示缺失。');
  const max=Math.max(...rows.filter(valid).map(x=>Math.abs(Number(x.value))),0)||1;
  text(svg,16,top-14,time?'收益口径':many?'投管人':'计划','start',dim,13);
  cols.forEach((k,i)=>{
    const cx=left+cell*(i+.5);
    if(!time&&many)text(svg,cx,top-35,l.plan[k.split('_')[0]],'middle',dim,13);
    text(svg,cx,top-14,time?k:l.category[k.split('_').at(-1)],'middle',ink,14,600);
  });
  groups.forEach((group,index)=>{
    const tr=html(body,'tr');html(tr,'th','',rowName(group[0]));
    const y=top+index*43,byCol=new Map(group.map(x=>[colKey(x),x]));
    text(svg,16,y+26,rowName(group[0]),'start',ink,14,500);
    cols.forEach((k,i)=>{
      const x=byCol.get(k),x0=left+i*cell,good=valid(x),n=good?Number(x.value):0;
      const g=clickable(svg,x,api);
      const intensity=Math.abs(n)/max;
      const base=n<0?[170,76,42]:[17,108,107];
      // Keep mid-tones light enough for dark text and high values dark enough for white text.
      const depth=intensity<.75?intensity*.72:.85+(intensity-.75)*.6;
      const rgb=base.map(v=>Math.round(255-(255-v)*depth));
      const fill=!good?soft:'rgb('+rgb.join(',')+')';
      const td=html(tr,'td'),action=html(td,'button','',display(x));
      action.style.background=fill;action.style.color=good&&intensity>=.75?'white':ink;
      action.setAttribute('aria-label',g.getAttribute('aria-label')||'未披露');
      action.onclick=()=>x&&api.source(x);action.disabled=!x;
      const tile=rectangle(g,x0+1,y+1,cell-3,40,fill,3);
      if(good&&intensity<.08)tile.setAttribute('stroke',grid);
      text(g,x0+cell/2,y+26,display(x),'middle',!good?dim:intensity>=.75?'#fff':ink,14,good?600:400);
    });
  });
  return svg;
}
function trend(box,rows,ctx){
  const {title,subtitle,api,quarters,kind}=ctx,l=api.labels;
  const facets=bucket(rows,x=>x.manager_id+'_'+x.plan);
  const categories=unique(rows.map(x=>x.category));
  const left=143,step=Math.max(85,Math.floor((840-left)/quarters.length)),w=left+step*quarters.length+16;
  const top=78,plot=174,table=categories.length*30,caption=42;
  const size=group=>caption+table+(group.some(valid)?plot+34:0)+24;
  const h=top+facets.reduce((sum,g)=>sum+size(g),0)+35;
  const svg=sheet(box,title,subtitle,w,h,kind==='YTD'?'每年从第一季度重新累计，跨年及缺失季度断线。各图使用相同刻度。':'缺失季度断线。各图使用相同刻度。');
  const px=i=>left+(i+.5)*step,scaleY=scale(rows);
  let y=top;
  for(const group of facets){
    const first=group[0],hasData=group.some(valid);
    line(svg,16,y,w-16,y);
    text(svg,16,y+25,first.name+' · '+l.plan[first.plan],'start',ink,15,600);
    const bottom=y+caption+(hasData?plot:0),py=v=>bottom-plot*scaleY.pos(v);
    if(hasData){
      for(const v of scaleY.ticks){
        line(svg,left,py(v),w-16,py(v),v===0?'#9cb0b8':grid);
        text(svg,left-14,py(v)+4,scaleY.label(v),'end',dim,12);
      }
    }
    quarters.forEach((q,i)=>text(svg,px(i),bottom+(hasData?22:9),q,'middle',dim,13));
    const rowTop=bottom+(hasData?34:18);
    categories.forEach((category,index)=>{
      const c=colors[category],vY=rowTop+index*30;
      line(svg,16,vY+14,36,vY+14,c,3);
      text(svg,44,vY+19,l.category[category],'start',ink,13);
      const map=new Map(group.filter(x=>x.category===category).map(x=>[x.report_q,x]));
      let last=null;
      quarters.forEach((q,i)=>{
        const x=map.get(q),cx=px(i);
        if(valid(x)){
          const cy=py(Number(x.value));
          if(last&&seq(q)===seq(last.q)+1&&(kind!=='YTD'||q.slice(0,4)===last.q.slice(0,4))){
            line(svg,last.cx,last.cy,cx,cy,c,2.5);
          }
          last={cx,cy,q};
        }else last=null;
        const g=clickable(svg,x,api);
        if(last){
          elem(g,'circle',{cx,cy:last.cy,r:9,fill:'transparent'});
          elem(g,'circle',{cx,cy:last.cy,r:4.5,fill:c,stroke:'white','stroke-width':1.5});
        }
        rectangle(g,cx-step/2+1,vY+1,step-2,27,valid(x)?'#f7fafa':soft,2);
        text(g,cx,vY+19,display(x),'middle',valid(x)?c:dim,13,valid(x)?600:400);
      });
    });
    y+=size(group);
  }
  return svg;
}
function html(parent,tag,className,value){
  const el=document.createElement(tag);
  if(className)el.className=className;
  if(value)el.textContent=value;
  parent.append(el);
  return el;
}
function picker(parent,label,items,current,action){
  if(items.length<2)return;
  const wrap=html(parent,'label','sub',label+' ');
  const input=html(wrap,'select','rv-filter');
  input.setAttribute('aria-label',label);
  for(const [key,name] of items)input.add(new Option(name,key));
  input.value=current;
  input.onchange=()=>action(input.value);
}
// A focus is a projection of the full result. Keep the original rank, denominator and evidence.
const focusKinds=new WeakMap();
window.renderReturnFocus=function(r,root,api){
  const data=r.return_overview.items,labels=api.labels;
  const names=new Map(data.map(x=>[x.manager_id,x.name]));
  const actors=unique(r.focus_ids).filter(id=>names.has(id));
  if(!actors.length)return [];
  const items=data.filter(x=>actors.includes(x.manager_id));
  const kinds=['YTD','ROLL3_CUM'].filter(k=>items.some(x=>x.kind===k));
  if(!kinds.length)return [];
  const tools=html(root,'div','flex'),title=html(tools,'strong');
  const note=html(root,'div','sub'),area=html(root,'div','scroll focus-scroll');
  const subject=actors.length===1?names.get(actors[0]):'关注机构';
  const selected=focusKinds.get(r)||kinds[0];
  picker(tools,'关注机构的收益期间',kinds.map(k=>[k,labels.kind[k]]),selected,paint);
  function paint(kind){
    focusKinds.set(r,kind);
    const rows=items.filter(x=>x.kind===kind);
    const quarters=unique(rows.map(x=>x.report_q)).sort();
    title.textContent=subject+' · '+labels.kind[kind]+'收益率与同类排名';
    note.textContent=(kind==='YTD'?'每列为当年年初至该季末的累计值。':'每列为截至该季末的近三年累计值。')+
      '排名显示为“名次 / 同类有效机构数”。点击收益率可核对原表。';
    area.replaceChildren();
    const table=html(area,'table','focus-grid');
    table.setAttribute('aria-label',title.textContent);
    const head=html(html(table,'thead'),'tr');
    html(head,'th','','计划与组合').scope='col';
    for(const q of quarters)html(head,'th','',q).scope='col';
    const body=html(table,'tbody');
    const groups=bucket(rows,x=>[x.plan,x.category,x.manager_id].join('_'));
    groups.sort((a,b)=>actors.indexOf(a[0].manager_id)-actors.indexOf(b[0].manager_id));
    for(const group of groups){
      const x=group[0],line=html(body,'tr');
      const label=html(line,'th');label.scope='row';
      if(actors.length>1)html(label,'strong','',x.name);
      html(label,'span','',labels.plan[x.plan]);
      html(label,'span','',labels.category[x.category]);
      const cells=new Map(group.map(v=>[v.report_q,v]));
      for(const q of quarters){
        const cell=cells.get(q),td=html(line,'td');
        if(!cell){td.textContent='未披露';td.className='unavailable';continue}
        const good=valid(cell),rank=good&&cell.rank!=null&&cell.valid_count?cell.rank+' / '+cell.valid_count:'';
        const button=html(td,'button',good?'':'unavailable',display(cell));button.type='button';
        if(rank)html(button,'span','',rank);
        button.title=[cell.name,q,labels.plan[cell.plan],labels.category[cell.category],labels.kind[kind],
          display(cell),rank&&'同类排名 '+rank,cell.start&&cell.end&&cell.start+' 至 '+cell.end,'查看原始披露'].filter(Boolean).join(' · ');
        button.setAttribute('aria-label',button.title);
        button.onclick=()=>api.source(cell);
      }
    }
  }
  paint(selected);
  return actors.map(id=>names.get(id));
};
window.renderReturnViz=function(r,root,mode,api){
  const items=r.return_overview.items,labels=api.labels;
  if(!items.length)return;
  const kinds=['YTD','ROLL3_CUM'].filter(k=>items.some(x=>x.kind===k));
  const plans=['SINGLE','COLLECTIVE','OTHER'],cats=['FI','EQ'];
  const names=new Map(items.map(x=>[x.manager_id,x.name]));
  const actors=unique([...(r.focus_ids||[]).filter(id=>names.has(id)),...names.keys()]);
  const state=choices.get(r)||{kind:kinds[0],actor:'',plan:'',quarter:''};
  choices.set(r,state);
  const wrap=html(root,'div','rv-figure');
  function paint(){
    wrap.replaceChildren();
    const refresh=field=>value=>{
      const old=[...wrap.querySelectorAll('select')].indexOf(document.activeElement);
      state[field]=value;paint();if(old>=0)wrap.querySelectorAll('select')[old]?.focus({preventScroll:true})
    };
    const tools=html(wrap,'div','tools rv-tools');
    picker(tools,'收益期间',kinds.map(k=>[k,labels.kind[k]]),state.kind,refresh('kind'));
    let rows=items.filter(x=>x.kind===state.kind);
    const quarters=unique(rows.map(x=>x.report_q)).sort();
    if(!quarters.includes(state.quarter))state.quarter=quarters.at(-1);
    const single=mode==='grouped';
    if(single){
      picker(tools,'报告季',quarters.slice().reverse().map(q=>[q,q]),state.quarter,refresh('quarter'));
      rows=rows.filter(x=>x.report_q===state.quarter);
    }
    const available=actors.filter(a=>rows.some(x=>x.manager_id===a));
    if(!available.includes(state.actor))state.actor='';
    if(available.length>1){
      picker(tools,'投管人',[['','全部投管人'],...available.map(k=>[k,names.get(k)])],state.actor,refresh('actor'));
    }
    if(state.actor)rows=rows.filter(x=>x.manager_id===state.actor);
    const types=plans.filter(p=>rows.some(x=>x.plan===p));
    if(!types.includes(state.plan))state.plan='';
    if(types.length>1&&(actors.length>1||mode==='trend')){
      picker(tools,'计划',[['','全部计划'],...types.map(p=>[p,labels.plan[p]])],state.plan,refresh('plan'));
    }else state.plan='';
    if(state.plan)rows=rows.filter(x=>x.plan===state.plan);
    rows=rows.slice().sort((a,b)=>actors.indexOf(a.manager_id)-actors.indexOf(b.manager_id)||
      plans.indexOf(a.plan)-plans.indexOf(b.plan)||cats.indexOf(a.category)-cats.indexOf(b.category)||a.report_q.localeCompare(b.report_q));
    const view=mode==='trend'&&quarters.length===1?'grouped':mode;
    const name={grouped:'分组条形图',matrix:'热力矩阵',trend:'季度趋势'}[view];
    const period=single?state.quarter:quarters.length===1?quarters[0]:quarters[0]+' 至 '+quarters.at(-1);
    const count=unique(rows.map(x=>x.manager_id)).length;
    const entity=count>1?count+' 家投管人':rows[0].name;
    const title=entity+' · '+labels.kind[state.kind]+'收益率';
    const good=rows.filter(valid).length;
    const subtitle=[period,name,good+' 项有效',rows.length-good+' 项缺失'].join('　');
    const download=html(tools,'button','rv-download','下载图片');
    download.type='button';
    const tips=['点击数值可查看来源。'];
    if(kinds.length>1)tips.push('可切换收益期间，各期间单独比较。');
    if(view!==mode)tips.push('本期间只有一个报告季，已展示分组条形图。');
    const hint=html(wrap,'div','sub rv-legend',tips.join(''));
    const box=html(wrap,'div','scroll rv-canvas');
    const svg=({grouped,matrix,trend})[view](box,rows,{title,subtitle,quarters,kind:state.kind,api});
    if(view==='matrix'&&!window.matchMedia('(max-width:600px)').matches){
      const readout=html(wrap,'div','rv-coordinate','');wrap.insertBefore(readout,box);
      const targets=[...svg.querySelectorAll('g[role=button]')];
      const displayPoint=g=>{if(g)readout.textContent=g.getAttribute('aria-label').replace(' · 查看原始披露','')};
      const update=()=>{
        const a=box.getBoundingClientRect();
        displayPoint(targets.find(g=>{const r=g.getBoundingClientRect();return r.left>=a.left&&r.top>=a.top&&r.right<=a.right&&r.bottom<=a.bottom}));
      };
      for(const g of targets)for(const event of ['pointerenter','focus','touchstart'])g.addEventListener(event,()=>displayPoint(g),{passive:true});
      box.addEventListener('scroll',update,{passive:true});update();
    }
    if(box.scrollWidth>box.clientWidth)hint.append('左右滑动查看完整图表。');
    download.onclick=()=>api.download(svg,[entity,period,labels.kind[state.kind]+'收益率',name].join('-'));
  }
  paint();
};
})();
