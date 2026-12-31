// Run with Node + Playwright against the local app. Only accesses a new private browser context.
'use strict';
const {chromium}=require('playwright'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
async function run(){
 const base=new URL(process.argv[2]);
 if(!['127.0.0.1','localhost'].includes(base.hostname))throw Error('local verification only');
 const live=process.argv.includes('--live');
 const out=path.resolve(__dirname,'../../acceptance/v217');
 fs.mkdirSync(out,{recursive:true});
 const executablePath=[process.env.CHROME_PATH,path.join(process.env.LOCALAPPDATA||'','Google/Chrome/Application/chrome.exe'),path.join(process.env['ProgramFiles(x86)']||'','Microsoft/Edge/Application/msedge.exe')].find(p=>p&&fs.existsSync(p));
 const browser=await chromium.launch({executablePath,headless:true,args:['--disable-background-networking','--disable-sync','--no-first-run']});
 const page=await browser.newPage({viewport:{width:1280,height:930},acceptDownloads:true});
 const calls=[],errors=[];
 page.on('pageerror',e=>errors.push(String(e)));
 page.on('response',res=>{
   const route=new URL(res.url()).pathname;
   if(route.startsWith('/api/')&&res.request().method()==='POST')calls.push([route.split('/')[2],res.status()]);
   if(res.status()>=400&&route!=='/favicon.ico')errors.push(route+' '+res.status());
 });
 page.setDefaultTimeout(12500);
 const $=s=>page.locator(s);
 const tab=async name=>$('#tabs').getByText(name,{exact:true}).click();
 const over=async mode=>$('.viz-modes [data-view="'+mode+'"]').click();
 const snap=async name=>$('#body').screenshot({path:path.join(out,name+'.png')});
 const mobile=async name=>{
   await page.setViewportSize({width:390,height:844});
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'mobile width '+name);
   await snap(name);
   await page.setViewportSize({width:1280,height:930});
 };
 const download=async (locator,file)=>{
   const [item]=await Promise.all([page.waitForEvent('download'),locator.click()]);
   const dest=path.join(out,file+'.svg');await item.saveAs(dest);
   const s=fs.readFileSync(dest,'utf8');assert(s.includes('<svg')&&s.includes('viewBox=')&&!s.includes('NaN'));
 };
 const submit=async(fields,from,to,actors=[],view='auto',topic='manager')=>{
   await $('#structured').click();await page.selectOption('#topic',topic);
   if(topic==='manager'){
     if(!await $('#names').isVisible())await $('#actors summary').click();
     await $('#all').click();
     for(const id of actors)await $('#names input[value="'+id+'"]').check();
     await $('#actors summary').click();
   }
   for(const input of await $('#metrics input').all())await input.setChecked(fields.includes(await input.getAttribute('value')));
   await page.selectOption('#start',from);await page.selectOption('#end',to);await page.selectOption('#view',view);
   if(fields.includes('return_pct'))for(const k of ['plan','category','kind'])await page.selectOption('#'+k,'');
   const [resp]=await Promise.all([page.waitForResponse(r=>r.url().endsWith('/api/series')),$('#plot').click()]);
   const data=await resp.json();assert(data.charts?.length,data.answer);
   await page.waitForFunction(turn=>document.querySelector('#scope')?.textContent.startsWith('第 '+turn+' 轮'),data.turn_id.slice(1));
   await page.click('#nl');
 };
 const switchKind=async (type,i=0)=>{
   const box=$('.figure').nth(i);
   const choice=box.locator('select');
   await choice.waitFor();await box.locator('.viz-download:enabled').waitFor();
   if(await choice.inputValue()!==type)await choice.selectOption(type);
   await box.locator('.viz-download:enabled').waitFor();
   assert.equal(await box.locator('.canvas svg').count(),1);
   assert.equal(await choice.inputValue(),type);
 };
 try{
   await page.goto(base.href);await $('#examples button').first().waitFor();
   if(live){
     await $('#nl').click();await $('#q').fill('2025Q1，招商基金的收益率怎么样？');
     await $('#ask').click();await $('.return-grid').waitFor({timeout:50000});
   }else await submit(['return_pct'],'2025Q1','2025Q1',['M06']);
   assert.equal(await $('.return-point').count(),8);assert.equal(await $('.rail').count(),8);
   await over('grouped');await snap('returns-grouped');
   assert.equal(await $('.rv-canvas svg').count(),1);assert.equal(await $('.viz-modes [data-view=trend]').count(),0);
   assert((await $('.rv-canvas svg').textContent()).includes('0.31%'));
   await $('.rv-tools select[aria-label="收益期间"]').selectOption('ROLL3_CUM');
   assert((await $('.rv-canvas svg').textContent()).includes('10.13%'));
   await over('matrix');await download($('.rv-download'),'returns-matrix');
   await $('.rv-canvas [role=button]').first().click();
   const href=await $('#content a').first().getAttribute('href');assert(href.startsWith('/api/source/'));assert.equal((await page.request.get(new URL(href,base).href)).status(),200);
   await tab('收益总览');await over('table');
   if(live){
     assert.equal(calls.filter(a=>a[0]==='ask').length,1);assert.deepEqual(errors,[]);console.log('live query and local chart switching passed');return;
   }
   await submit(['return_pct'],'2024Q1','2026Q3',['M06']);
   await over('trend');await snap('returns-trend');await mobile('returns-mobile');await over('matrix');await snap('returns-matrix');
   await submit(['assets_yi','portfolio_count'],'2025Q3','2025Q3');
   await switchKind('rankbar');await switchKind('dot',1);await snap('ranked');
   await tab('指标对照');await $('.viz-sort').nth(2).click();await snap('compare');await mobile('compare-mobile');
   await $('.metric-band button').first().click();assert(await $('#content a').count()>0);
   await tab('关联散点图');await switchKind('scatter');assert.equal(await $('.canvas circle').count(),22);
   await submit(['assets_yi'],'2025Q1','2026Q3',['M04','M06','M08'],'facets');
   await switchKind('facets');await snap('facets');await switchKind('slope');await snap('slope');
   await switchKind('range');await snap('range');await mobile('range-mobile');
   await download($('.viz-download').first(),'distribution');
   await submit(['accumulated_yi','enterprise_count'],'2025Q1','2026Q3',[],'auto','nation');
   await switchKind('line');await switchKind('dot');await tab('指标对照');
   assert.equal(await $('.metric-grid tbody tr').count(),7);
   await submit(['cr5_pct'],'2025Q1','2025Q1',[],'line','industry');
   await switchKind('card');assert((await $('.viz-note').innerText()).includes('需要多个季度'));
   await page.selectOption('#history','0');await over('grouped');
   assert.equal(calls.filter(a=>a[0]==='series').length,6);
   assert.equal(calls.filter(a=>['ask','insight'].includes(a[0])).length,0);
   assert.deepEqual(errors,[]);console.log('direct queries, views, mobile, sources, history and SVG downloads passed');
 }catch(e){await page.screenshot({path:path.join(out,'diagnostic.png')});console.error(errors);throw e}
 finally{fs.writeFileSync(path.join(out,live?'live-view.json':'browser-views.json'),JSON.stringify({errors,calls}));await browser.close()}
}
run().catch(e=>{console.error(e.message,e.stack?.split('\n').slice(-3));process.exitCode=1});
