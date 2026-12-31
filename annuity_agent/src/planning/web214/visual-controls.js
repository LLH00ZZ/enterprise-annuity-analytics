/* Display-only views of the current response. No SQL, model requests or new turns. */
'use strict';
const chartViews=(()=>{
 const types={card:'数值卡',line:'折线图',bar:'柱状图',horizontal:'横向条形图',heat:'热力图',scatter:'散点图',dot:'点图',rankbar:'排序点图',range:'分布区间图',slope:'首尾对照图',facets:'分面折线图'};
 const typeName=(c,k)=>k==='bar'&&!c.kinds.includes('horizontal')?'条形图':types[k];
 const goal={card:'看数值',bar:'比大小',horizontal:'横向条形图',dot:'看点位',rankbar:'看排序',line:'看趋势',range:'看分布',slope:'比首尾',facets:'分开看趋势',heat:'看热力图'};
 const paths={
  card:'M2 4h16v12H2zM6 8h8M6 12h3',bar:'M4 17V3M10 17V7M16 17V11',horizontal:'M3 4h14M3 10h8M3 16h11',
  dot:'M5 4h.3M15 10h.3M8 16h.3',line:'M2 15l6-8 4 4 6-8',
  rankbar:'M2 3h16M2 8h12M2 13h8M2 18h3',range:'M2 6h12M7 4v4M7 14h11M14 12v4',
  slope:'M3 14l14-8M3 12v4M17 4v4',facets:'M2 8l4-5 3 3M12 7l4-4 2 2M2 17l3-4 4 4M12 17l5-5',
  heat:'M2 2h16v16H2zM2 10h16M10 2v16',table:'M2 3h16v14H2zM2 8h16M2 12h16M8 3v14',
  scatter:'M3 15h.4M8 7h.4M12 11h.4M17 4h.4'
 };
 const hints={card:'数值卡适合单家机构或单个市场的一季数据',line:'折线图需要多个季度，超过 6 家可用分面折线图',dot:'多季度点图最多同时展示 6 家机构',range:'分布区间图需要至少 3 家机构',rankbar:'排序点图需要同一季度的多家机构',slope:'首尾对照需要多个季度，最多同时展示 6 家机构',facets:'分面折线图需要多家机构和多个季度',scatter:'散点图需要同一季度的两个可比指标和至少两家有效机构',heat:'热力图需要多个季度或多家机构'};
 const modeByTurn=new WeakMap();
 function mini(parent,text,fn,symbol){
   const b=btn(text,parent,fn);b.className='viz-btn';
   const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),p=document.createElementNS(ns,'path');
   svg.setAttribute('viewBox','0 0 20 20');svg.setAttribute('aria-hidden','true');
   p.setAttribute('d',paths[symbol]);svg.append(p);b.prepend(svg);return b;
 }
 function download(svg,name){
   if(!svg)return;
   const clone=svg.cloneNode(true),v=svg.viewBox.baseVal;
   clone.style.removeProperty('min-width');clone.style.removeProperty('height');clone.style.removeProperty('width');
   clone.setAttribute('role','img');
   clone.querySelectorAll('[data-actor]').forEach(mark=>{
     for(const key of ['role','tabindex','data-actor'])mark.removeAttribute(key);
     mark.style.removeProperty('cursor');
   });
   if(v.width&&v.height){clone.setAttribute('width',v.width);clone.setAttribute('height',v.height)}
   const link=el('a','');
   link.href=URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(clone)],{type:'image/svg+xml;charset=utf-8'}));
   link.download=name.replace(/[\\/:*?"<>|]/g,'-')+'.svg';link.click();
   setTimeout(()=>URL.revokeObjectURL(link.href),3500);
 }
 function controls(box,c,list,peer){
   const switches=el('div','',list.parentElement);
   switches.className='viz-quick';switches.setAttribute('role','group');switches.setAttribute('aria-label','快捷切换图表');
   const buttons=[];
   const columns=c.kinds.includes('horizontal');
   const order=columns?['bar','horizontal','rankbar','range','heat','dot']:['card','line','rankbar','range','slope','facets','heat','dot','bar'];
   for(const type of order.filter(t=>c.kinds.includes(t))){
     const icon=type==='bar'&&!columns?'horizontal':type;
     const b=mini(switches,type==='bar'&&columns?types.bar:goal[type],()=>{list.value=type;list.dispatchEvent(new Event('change'))},icon);
     b.title=typeName(c,type);b.dataset.kind=type;buttons.push(b);
   }
   const note=el('div','',box);note.className='sub viz-note';
   return function(refreshing){
     for(const b of buttons){
       b.disabled=refreshing;b.setAttribute('aria-pressed',String(b.dataset.kind===list.value));
     }
     if(peer){peer.hidden=!['card','line','dot','slope'].includes(list.value);peer.firstChild.disabled=refreshing}
     const want=current.requested_view;
     if(columns&&list.value==='bar')note.dataset.axis=[c.periods[0],c.title+(c.unit?'（'+c.unit+'）':''),c.basis].filter(Boolean).join(' · ');
     else delete note.dataset.axis;
     note.textContent=want&&want!=='scatter'&&hints[want]&&!c.kinds.includes(want)?hints[want]+'。已按本组数据选择可用图型。':'';
   }
 }
 function overview(r,root,table,source){
   const multi=new Set(r.return_overview.items.map(x=>x.report_q)).size>1;
   const modes=[['table','收益表','table'],['grouped','分组对比','bar'],['matrix','热力矩阵','heat']];
   if(multi)modes.push(['trend','季度趋势','line']);
   const initial=({line:multi?'trend':'grouped',bar:'grouped',heat:'matrix',facets:multi?'trend':'grouped'})[r.requested_view]||'table';
   const selected=modeByTurn.get(r)||initial;
   const nav=el('div','',root);nav.className='viz-modes';
   nav.setAttribute('role','group');nav.setAttribute('aria-label','切换收益总览的展示方式');
   const body=el('div','',root);
   function switchTo(mode){
     modeByTurn.set(r,mode);
     for(const b of nav.children)b.setAttribute('aria-pressed',String(b.dataset.view===mode));
     body.replaceChildren();
     if(mode==='table'){table(r,body);return}
     if(!multi&&['line','facets'].includes(r.requested_view)&&mode==='grouped'){
        el('p','当前只有一个报告季，可按计划和组合比较。查看趋势需要选择多个季度。',body).className='sub';
     }
     window.renderReturnViz(r,body,mode,{source,labels:cat.dimensions,download});
   }
   for(const [id,label,icon] of modes){const b=mini(nav,label,()=>switchTo(id),icon);b.dataset.view=id}
   switchTo(selected);
 }
 // Each column has its own unit, basis and zero line. Never compare unlike metrics on a shared axis.
 function columns(r){
   return (r.charts||[]).filter(c=>c.kind!=='scatter'&&!c.xgroup);
 }
 function compare(r,root,source){
   const series=columns(r);
   const panel=el('div','',root);panel.className='viz-compare';
   const info=el('div','每列独立缩放。点击列名排序，点击数值查看原始出处。',panel);info.className='sub';
   const table=el('table','',el('div','',panel));table.parentElement.className='scroll';table.className='metric-grid';
   const head=el('tr','',el('thead','',table)),body=el('tbody','',table);
   const rows=new Map(),limits=[];
   const order=[];
   function header(title,basis,col){
     const th=el('th','',head),b=btn(title,th,()=>sort(col));
     b.className='viz-sort';b.title='按'+title+'排序';order.push([th,b,title]);
     if(basis)el('small',basis,th);
   }
   header('报告季','',-2);header('机构 / 范围','',-1);
   series.forEach((c,i)=>{
     const vv=[];
     for(const p of c.points){
       const key=JSON.stringify([p.q,p.actor||p.name]);
       if(!rows.has(key))rows.set(key,{q:p.q,name:p.name,points:[]});
       rows.get(key).points[i]=p;
       if(p.value!=null)vv.push(Number(p.value));
     }
     const lo=Math.min(0,...vv),hi=Math.max(0,...vv);
     limits.push([lo,hi-lo||1]);header(c.title+'（'+c.unit+'）',c.basis,i);
   });
   let by,dir;
   function sort(col){
     dir=by===col?-dir:col===-1||series[col]?.rank?1:-1;by=col;
     order.forEach(([th,b,label],i)=>{
        th.setAttribute('aria-sort',col===i-2?(dir<0?'descending':'ascending'):'none');
        b.textContent=label+(col===i-2?dir<0?' ↓':' ↑':'');
     });
     const data=Array.from(rows.values()).sort((a,b)=>{
        if(col<0)return dir*(col===-2?a.q.localeCompare(b.q):a.name.localeCompare(b.name,'zh-CN'));
        const x=a.points[col]?.value,y=b.points[col]?.value;
        if(x==null||y==null)return Number(x==null)-Number(y==null);
        return dir*(Number(x)-Number(y));
     });
     body.replaceChildren();
     for(const row of data){
       const tr=el('tr','',body);
       el('td',row.q,tr);el('td',row.name,tr);
       series.forEach((c,i)=>{
         const p=row.points[i],td=el('td','',tr);
         if(p?.value==null){td.textContent=p?.missing||'—';td.className='unavailable';return}
         const v=Number(p.value),[lo,span]=limits[i];
         const band=el('div','',td);band.className='metric-band';
         const bar=el('i','',band);bar.style.left=((Math.min(0,v)-lo)/span*100)+'%';
         bar.style.width=(Math.abs(v)/span*100)+'%';if(v<0)bar.className='negative';
         const b=btn(v.toLocaleString('zh-CN',{maximumFractionDigits:6}),band,()=>source({group:c.group,record_id:p.record,field:c.field}));
         b.title=p.name+' · '+p.q+' · '+c.title+' · 查看来源';
       });
     }
   }
   sort(-2);
 }
 return {types,typeName,download,controls,overview,compare,columns};
})();
