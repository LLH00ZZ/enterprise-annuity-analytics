'use strict';
(()=>{
 const report=e=>$('msg').textContent=e.message;
 const safe=fn=>async()=>{if(busy)return;try{await fn()}catch(e){report(e)}};
 function addLimit(c={}){
   const root=$('rules218');if(root.children.length>=6)throw Error('最多 6 个条件。');
   const row=el('div','',root);row.className='tools';
   const field=el('select','',row);field.name='metric';field.setAttribute('aria-label','筛选字段');
   for(const [k,t] of Object.entries({assets_yi:'规模（亿元）',assets_wan:'规模（万元）',share_pct:'份额（%）',portfolio_count:'组合数（个）'}))opt(field,k,t);
   field.value=c.metric==='assets_wan'&&c.unit?.startsWith('亿')?'assets_yi':c.metric||'assets_yi';
   const op=el('select','',row);op.name='op';op.setAttribute('aria-label','比较方式');
   for(const v of ['>','>=','=','<=','<'])opt(op,v,v);op.value=c.op||'>';
   const raw=el('input','',row);raw.name='raw';raw.setAttribute('aria-label','阈值');raw.placeholder='输入数字';raw.required=true;raw.inputMode='decimal';raw.value=c.unit==='元'?c.value:c.raw||'';
   btn('移除',row,()=>row.remove()).type='button';
 }
 $('add218').onclick=safe(()=>addLimit());$('drop218').onclick=()=>$('rules218').replaceChildren();
 function edit(r){
   const fs=r.groups.map(g=>g.filters),f=fs[0];
   if(fs.some(x=>x.topic!==f.topic&&x.topic==='overview'||x.start!==f.start||x.end!==f.end||String(x.ids)!==String(f.ids)))throw Error('各组条件不同，请从本轮继续提问。');
   $('topic').value=f.topic==='overview'?'nation':cat.metrics[f.metric].grain==='manager'?'manager':'industry';
   $('unit').value=fs.some(x=>x.metric==='assets_wan')?'assets_wan':'assets_yi';
   filters();$('start').value=f.start;$('end').value=f.end;
   $('rules218').replaceChildren();
   const rules=r.selection?.conditions||[];
   const canEdit=rules.length>0&&rules.length<=6&&!r.selection.stages.some(x=>x.limit);
   if(canEdit)rules.forEach(addLimit);
   $('limits218').open=canEdit;
   const ids=canEdit?r.selection.candidates:f.limit?[...new Set(r.groups[0].rows.map(v=>v.manager_id))]:f.ids;
   for(const i of $('names').querySelectorAll('input'))i.checked=ids.includes(i.value);
   for(const i of $('metrics').querySelectorAll('input'))i.checked=fs.some(x=>x.metric===i.value||x.metric==='overview');
   for(const k of ['plan','category','kind']){
    const a=new Set(fs.map(x=>x[k]).filter(Boolean));$(k).value=a.size===1?[...a][0]:'';
   }
   $('view').value=r.charts?.[0]?.kind||'auto';sync();mode(true);$('start').focus();
   $('msg').textContent=canEdit?'已还原原始候选范围及筛选条件，可修改阈值。':f.limit||r.selection?'已按实际命中的固定名单载入，修改日期不会重新排名。':'已载入第 '+r.turn_id.slice(1)+' 轮条件，修改后点击取数。';
 }
 window.resume218=r=>{
   const box=$('resume');box.replaceChildren();
   const base=base218||focus;
   el('span',r.retired?'已被更正':base?'提问基准为第 '+base.slice(1)+' 轮':'尚无确认结果',box).className='sub';
   if(r.retired||!r.planning_summary?.state_committed)return;
   if(cat.live&&r.turn_id!==base)btn('从此轮继续',box,()=>{base218=r.turn_id;mode(false);$('anchor').textContent='接着第 '+base218.slice(1)+' 轮提问';$('q').focus();window.resume218(r)});
   if(r.groups?.length){
     btn('编辑查询条件',box,safe(()=>edit(r)));
     if(cat.live&&r.turn_id===focus&&historyRows.some(x=>x!==r&&!x.retired&&x.planning_summary?.state_committed))btn('撤销上一轮',box,()=>send('撤销上一轮'));
     if(r.selection?.conditions?.length)el('strong',r.selection.conditions.map(c=>({share_pct:'份额',portfolio_count:'组合数',assets_wan:'规模'}[c.metric]+c.op+c.raw+(c.unit||''))).join(' 且 '),box);
     const changes=(r.planning_summary?.changes||[]).map(x=>({actors:'机构',focus_ids:'关注机构',period:'时间',basis:'收益口径',metrics:'指标',comparison:'对比期'}[x.field])).filter(Boolean);
     if(changes.length)el('strong','已变更 '+changes.join('、'),box);
     for(const fmt of ['csv','xlsx'])btn(fmt==='csv'?'CSV':'Excel',box,safe(async()=>{
       const response=await fetch('/api/detail',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({session_id:sid,turn:r.turn_id,expected_revision:rev,format:fmt})});
       if(!response.ok)throw Error('该轮缺少完整的可导出材料。');
       const link=el('a','');link.href=URL.createObjectURL(await response.blob());link.download='企业年金-'+r.turn_id+'.'+fmt;link.click();setTimeout(()=>URL.revokeObjectURL(link.href),4000);
     }));
     const facts=r.fact_set?.choices||[];
     if(facts.length){
       const fold=el('details','',box);el('summary','收藏结论与公式',fold);
       for(const x of facts){
         const l=el('label','',el('p','',fold)),cb=el('input','',l);cb.type='checkbox';cb.checked=r.starred?.includes(x.id)||false;
         l.append(x.text+' '+(r.fact_set.evidence[x.id].formula||''));
         cb.onchange=safe(async()=>{const ids=new Set(r.starred||[]);if(cb.checked)ids.add(x.id);else ids.delete(x.id);
           const v=await api('star',{session_id:sid,turn:r.turn_id,expected_revision:rev,facts:[...ids]});r.starred=v.facts;
           deckDraft218?.refresh('收藏已更新，请重新确认材料与顺序。');
         });
       }
     }
   }
 };
 window.proof218=(cell,g,root)=>{
   const r=g.rows.find(v=>v.record_id===cell.record_id);if(!r)return false;
   const k=cell.field||'return_pct',own=g.sources.filter(v=>v.record_id===r.record_id);
   const refs=own.filter(v=>v.field_name===k);
   const fmt=v=>Number(v).toLocaleString('zh-CN',{maximumFractionDigits:6});
   const heading=[r.report_q,r.name,cat.metrics[k]?.label].filter(Boolean).join('　');
   el('strong',heading,root);
   if(k==='share_pct'||k==='assets_yi'){
     const numerator=own.filter(v=>v.field_name==='assets_wan');
     el('p',k==='assets_yi'?fmt(r.assets_wan)+' 万元 ÷ 10,000 = '+fmt(r.assets_yi)+' 亿元':fmt(r.assets_wan)+' 万元 ÷ '+fmt(r.total_wan)+' 万元 × 100% = '+fmt(r.share_pct)+'%',root);
     sources(numerator);
     if(k==='share_pct'){
       const d=el('details','',root);el('summary','分母依据 · 当季全体投管人管理规模',d);
       const other=g.sources.filter(v=>v.field_name==='assets_wan'&&v.report_q===r.report_q);
       if(other.length){sources(other);d.append(root.lastElementChild)}
     }
   }else if(k==='return_pct'){
     const status={NO_SAMPLE:'无样本，不参与排名',DASH:'原表横线，不参与排名',NOT_DISCLOSED:'未披露，不参与排名',VALID:'有效收益率，参与排名'};
     el('p','原表 '+(refs[0]?.raw_text??'未披露')+(refs[0]?.unit_raw||'')+'　样本 '+(r.sample_count??'未披露')+'　'+(status[r.return_pct_status]||r.return_pct_status),root);
     sources(own.filter(v=>['return_pct','sample_count'].includes(v.field_name)));
   }else sources(refs.length?refs:own);
   if(cell.xgroup){
      const x=current.groups.find(v=>v.id===cell.xgroup);
      if(x){el('strong','横轴 · '+x.title,root);sources(x.sources.filter(v=>v.record_id===cell.xrecord))}
   }
   btn('查看本组全部来源',root,()=>draw());return true;
 };
 async function browse(){
   const box=$('saved');box.replaceChildren();
   const {items}=await api('sessions');
   if(!items.length)el('p','暂未保存会话。',box);
   for(const item of items){
    const row=el('div','',box);row.className='tools';
    el('span',item.title+' · '+item.revision+' 轮 · 数据截至 '+item.as_of,row);
    btn('恢复',row,safe(async()=>{
      const v=await api('sessions/'+item.id+'/restore',{});
      if(v.read_only){
        el('p','旧版数据 '+v.version+'，原会话仅可回看。',box);
        btn('按新数据重算原焦点轮次',box,safe(async()=>{
          const d=await api('sessions/'+item.id+'/recalculate',{});
          if(busy||d.current!==cat.version||!confirm('将另开会话，使用原日期和机构范围重算第 '+d.turn.slice(1)+' 轮。请先保存当前工作。'))return;
          clearView();await send('按新数据重算第 '+d.turn.slice(1)+' 轮','series',d.spec);
          const groups=historyRows[0]?.groups;if(!groups?.length)return;
          const changes=[];
          groups.forEach((g,i)=>{
            const k=g.filters.metric,old=new Map(d.before[i].map(([q,id,val,s])=>[q+' '+id,String(val??s??'缺失')]));
            for(const r of g.rows){
              const key=r.report_q+' '+(r.manager_id||''),a=old.get(key)??'未披露',b=String(r[k]??r.return_pct_status??'缺失');
              if(a!==b)changes.push(key+' '+g.title+' '+a+' → '+b);old.delete(key);
            }
            for(const [key,a] of old)changes.push(key+' '+g.title+' '+a+' → 未披露');
          });
          $('msg').textContent=d.previous+' → '+d.current+'，'+(changes.length?changes.length+' 项变化，'+changes.join('，'):'所选数据无变化。');
        }));
        for(const h of v.history)el('p',h.question+'　'+h.answer,box);return
      }
      clearView();saved218=item.id;sid=v.session_id;rev=v.revision;focus=v.focus;historyRows=v.history;
      historyRows.forEach((r,i)=>opt($('history'),i,'第 '+r.turn_id.slice(1)+' 轮 · '+r.question));
      $('anchor').textContent='接着第 '+focus.slice(1)+' 轮提问';updateDeck(v.materials);
      show(historyRows.find(h=>h.turn_id===focus));$('msg').textContent='已恢复独立会话，后续修改需重新保存。';
    }));
    btn('永久删除',row,safe(async()=>{
      if(!confirm('永久删除该会话、引用和保存的材料？'))return;
      await api('sessions/'+item.id,null,'DELETE');if(saved218===item.id)clearView();await browse();
    }));
   }
 }
 $('browse').onclick=safe(browse);
 const storage='annuity.peer.v1';
 function groups(){try{return JSON.parse(localStorage.getItem(storage)||'[]')}catch{return []}}
 function fill(){
  $('groups218').replaceChildren();opt($('groups218'),'','已保存的研究组');
  groups().forEach((v,i)=>opt($('groups218'),i,v.q+' · '+v.label+' · '+v.ids.length+' 家'));
 }
 fill();
 $('saveGroup').onclick=safe(()=>{
   const ids=selected('names'),mode=$('lens').value;
   if(!ids.length&&mode==='fixed')throw Error('请在直接取数面板勾选机构。');
   const group={ids,mode,q:$('end').value,created:Date.now(),label:$('lens').selectedOptions[0].text,order:mode==='fixed'?'rank':'gap'};
   localStorage.setItem(storage,JSON.stringify([group,...groups()].slice(0,20)));fill();$('groups218').value='0';
 });
 $('forgetGroup').onclick=()=>{if(!$('groups218').value)return;const list=groups();list.splice(Number($('groups218').value),1);localStorage.setItem(storage,JSON.stringify(list));fill()};
 $('groups218').onchange=()=>{
   if(!$('groups218').value)return;
   const v=groups()[Number($('groups218').value)];$('end').value=v.q;$('lens').value=v.mode;
   for(const n of $('names').querySelectorAll('input'))n.checked=v.ids.includes(n.value);
   sync();$('study').click();
 };
 $('study').onclick=safe(async()=>{
   const root=$('inspector');root.replaceChildren();
   const [v,cal]=await Promise.all([api('research',{q:$('end').value,mode:$('lens').value,ids:selected('names'),kind:$('kind').value||'YTD',plan:$('plan').value,category:$('category').value}),api('calendar?'+selected('names').map(i=>'id='+encodeURIComponent(i)).join('&'))]);
   const cover=v.coverage,states=cover.states;
   const calendar=el('details','',root);el('summary','披露日历 · 最新可查季及完整季',calendar);
   for(const [key,item] of Object.entries(cal)){
      el('p',({national:'全国',scale:'管理规模',YTD:'当年累计',ROLL3_CUM:'近三年累计'})[key]+'　最新 '+item.latest+'　完整 '+item.complete,calendar);
      for(const d of item.periods.filter(x=>!x.complete))el('p',d.q+' 已披露 '+d.actual+' / '+d.expected+' 格，缺少 '+(d.missing.join('、')||'该季数据'),calendar);
   }
   el('p',v.q+' 收益披露 · '+cover.managers+' 家，'+cover.cells+' / '+cover.expected+' 格，有效 '+(states.VALID||0)+'，无样本 '+(states.NO_SAMPLE||0)+'，原表横线 '+(states.DASH||0)+'。其中已披露的样本组合数按单元格相加为 '+cover.items.reduce((n,x)=>n+Number(x.sample_count||0),0)+'，缺少样本数 '+cover.items.filter(x=>x.sample_count==null).length+' 格，跨口径未去重。',root);
   el('strong',v.q+' 命中 '+v.rows.length+' 家 · 相对 '+(v.prev||'无基期')+' 新增 '+(v.added.join('、')||'无')+'，退出 '+(v.removed.join('、')||'无'),root);
   const wrap=el('div','',root);wrap.className='scroll';const table=el('table','',wrap),head=el('tr','',table);
   for(const s of ['投管人','行业排名','组内排名','市场份额 %','组内份额 %','规模增速 %','增速差（百分点）'])el('th',s,head);
   const detail=el('div','',root);
   for(const x of v.rows){
     const tr=el('tr','',table);btn(x.name,el('td','',tr),()=>{
       detail.replaceChildren();
       el('p',x.name+'　市场份额 = '+x.assets+' ÷ '+x.denominator+' × 100%。'+(x.base_assets?'机构增速与行业增速分别采用本季末除以上季末减一，基期分别为 '+x.base_assets+' 万元、'+x.base_total+' 万元。':'')+'组内占比仅使用命中机构的合计规模。',detail);
       for(const id of [x.record,x.base_record].filter(Boolean)){const link=el('a',id===x.record?' 本季规模依据 ':' 基期规模依据 ',detail);link.href='/api/source/'+id+'/assets_wan';link.target='_blank';link.rel='noopener'}
     });
     for(const z of [x.rank,x.group_rank,x.share,x.group_share,x.growth,x.gap])el('td',z==null?'—':Number(z).toLocaleString('zh-CN',{maximumFractionDigits:5}),tr);
   }
 });
 $('preserve').onclick=safe(async()=>{
   if(!focus)throw Error('请先完成一次查询。');
   const v=await api('sessions',{session_id:sid,expected_revision:rev});saved218=v.id;
   $('msg').textContent='已保存当前版本，7 天内可在此浏览器恢复。';await browse();
 });
 function exportLabels(x){
   const labels=new Set(x.table?['可编辑收益表']:[]);
   for(const c of x.charts){
     labels.add([chartViews.typeName(c,c.kind),c.basis,c.unit].filter(Boolean).join(' '));
   }
   return [...labels].join('、');
 }
 $('pick').onclick=safe(async()=>{
   if(!material?.count)throw Error('请先完成一次可导出的查询。');
   if(pendingPlots.size||job)return;
   if(deckDraft218)return deckDraft218.refresh();
   const dest=$('choices218'),session=sid,revision=rev;
   const fetchPreview=turns=>api('decks/preview',{session_id:session,expected_revision:revision,turns});
   let order=[],selection,info,generation=0;
   const valid=n=>session===sid&&revision===rev&&generation===n;
   async function refresh(message=''){
     const n=++generation;
     picked218=null;updateDeck(material);dest.textContent='正在更新材料…';
     try{
       const v=await fetchPreview();
       if(!valid(n))return;
       info=v;
       // Keep the user's ordering and checkboxes, but always use the latest chart metadata.
       const byTurn=new Map(v.options.map(x=>[x.turn,x]));
       order=order.map(x=>byTurn.get(x.turn)).filter(Boolean);
       const existing=new Set(order.map(x=>x.turn));
       order.push(...v.options.filter(x=>!existing.has(x.turn)));
       selection??=new Set(v.turns);
       render(message);
     }catch(e){if(valid(n))dest.textContent=e.message+' 请点击「选择 PPT 材料」重试。'}
   }
   function render(message=''){
     dest.replaceChildren();picked218=null;updateDeck(material);
     if(message)el('p',message,dest);
     for(const [i,x] of order.entries()){
       const row=el('div','',dest);row.className='tools';
       const l=el('label','',row),checkbox=el('input','',l);checkbox.type='checkbox';checkbox.checked=selection.has(x.turn);
       l.append(' 第 '+x.turn.slice(1)+' 轮　'+x.title+' · '+x.pages+' 页 · '+exportLabels(x));
       checkbox.onchange=()=>{if(checkbox.checked)selection.add(x.turn);else selection.delete(x.turn);render()};
       const move=j=>{[order[i],order[j]]=[order[j],order[i]];render()};
       if(i)btn('上移',row,()=>move(i-1));if(i<order.length-1)btn('下移',row,()=>move(i+1));
     }
     for(const [k,v] of Object.entries(info.skipped))el('p','第 '+k.slice(1)+' 轮 · '+v,dest).className='sub';
     const sum=order.filter(x=>selection.has(x.turn)).reduce((n,x)=>n+x.pages,0);
     const note=el('p','预计 '+sum+' 张分析页。'+(sum>48?'请移除长图或改用热力图。':''),dest);
     const apply=btn('确认材料与顺序',dest,safe(async()=>{
       if(pendingPlots.size||job||apply.disabled)return;
       apply.disabled=true;
       try{
         const v=await fetchPreview(order.filter(x=>selection.has(x.turn)).map(x=>x.turn));
         if(session!==sid||revision!==rev||!apply.isConnected)return;
         note.textContent=v.notice+' 已选 '+v.turns.map(t=>'第 '+t.slice(1)+' 轮').join('、')+'，点击上方生成分析 PPT。';
         picked218=v;updateDeck(material);
         if(!job)$('deck').textContent='';
       }finally{apply.disabled=false}
     }));apply.disabled=sum>48||!sum;
   }
   deckDraft218={refresh};await refresh();
 });
})();
