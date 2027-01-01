import {chromium} from 'playwright';
import fs from 'node:fs'; import path from 'node:path'; import http from 'node:http'; import assert from 'node:assert/strict'; import {createRequire} from 'node:module';
const require=createRequire(import.meta.url),{createCoverageMap}=require('istanbul-lib-coverage');
const dir=path.resolve(process.argv[2]||'current-instrumented');
const html='<!doctype html><meta charset="utf-8"><title>VZ SMS isolated test fixture</title><body><main id="mount"></main><script type="module" src="/fixture.js"></script></body>';
const fixture=`
import '/vz-sms-host.js';
const number='+39000000000',token='a'.repeat(32);
const makeRows=()=>[
{key:'old',direction:'incoming',sender:number,recipient:'',date:'2026-01-01T10:00:00+01:00',text:'OLD_CANARY_2026'},
{key:'new',direction:'outgoing',sender:'',recipient:number,date:'2026-12-31T17:09:45.123456+00:00',text:'NEW_CANARY_2026'},
{key:'alpha',direction:'incoming',sender:'LAB',recipient:'',date:'31/12/2026 10:00',text:'ALPHA ENTRY'},
{key:'unknown',direction:'unknown',sender:'LAB',recipient:'',date:'not date',text:'UNKNOWN ENTRY'}];
window.lab={};
lab.mount=(opts={})=>{
 document.querySelector('#mount').replaceChildren(); lab.calls=[];delete lab.release;delete lab.releaseConfirm;delete lab.releaseLoad;lab.rows=opts.rows||makeRows();lab.opts=opts;
 const adapter={
  load: async()=>{lab.calls.push(['load']);if(opts.loadDelay)await new Promise(r=>lab.releaseLoad=r);if(opts.loadError)throw Error('load');if(opts.badLoad)return {readEnabled:true,manualEnabled:true,deleteEnabled:true,messages:'invalid',expiresIn:300};return {readEnabled:opts.read!==false,manualEnabled:opts.manual!==false,deleteEnabled:opts.delete!==false,messages:lab.rows,expiresIn:opts.ttl||300,previousDelete:opts.previous??null,clockHoldSeconds:opts.hold??0,quotaTransitionSeconds:opts.transitionSeconds??0,quotaUnavailable:opts.quotaUnavailable??false,journalWarning:opts.journalWarning??'none'}},
  prepareSend: async(intent)=>{lab.calls.push(['prepareSend',intent]);let value={token,recipient:intent.recipient,text:intent.text,previous:opts.sendPrevious===undefined?'none':opts.sendPrevious};if(opts.badPreview)value.text='CHANGED';if(opts.noToken)delete value.token;if(opts.delay)await new Promise(r=>lab.release=r);if(opts.prepareError)throw Error('prepare');return value;},
  prepareDelete: async({keys})=>{lab.calls.push(['prepareDelete',keys]);if(opts.delay)await new Promise(r=>lab.release=r);if(opts.badDeleteShape)return {token,messages:'malformed'};return {token,messages:keys.map(k=>{let m=lab.rows.find(m=>m.key===k);return opts.badDelete?{...m,text:'CHANGED'}:m}),previous:opts.deletePrevious||{status:'none',confirmed:0,uncertain:0,remaining:0}}},
  confirmSend: async(data)=>{lab.calls.push(['confirmSend',data]);if(opts.confirmDelay)await new Promise(r=>lab.releaseConfirm=r);if(opts.confirmError)throw Error('confirm');return opts.confirmResult||{status:'router_accepted',message:'Accettato'};},
  confirmDelete:async(data)=>{lab.calls.push(['confirmDelete',data]);if(opts.confirmDeleteDelay)await new Promise(r=>lab.releaseConfirm=r);if(opts.confirmError)throw Error('confirm');return opts.deleteResult||{status:'confirmed',confirmed:1,uncertain:0,remaining:0};},
  cancel:async(data)=>{lab.calls.push(['cancel',data]);if(opts.cancelError)throw Error('offline cancel');return {cancelled:true}},
 };
 const el=document.createElement('vz-sms-panel');el.hass={language:opts.language||'it',user:{id:'test',is_admin:opts.admin!==false},themes:{darkMode:opts.dark!==false}};el.panel={};el.adapter=adapter;document.querySelector('#mount').append(el);lab.panel=el;lab.adapter=adapter;lab.token=token;
};
lab.mountHost=()=>{
 document.querySelector('#mount').replaceChildren();lab.calls=[];
 const host=document.createElement('vz-sms-host');const hass={language:'it',user:{id:'test',is_admin:true},connection:{},themes:{darkMode:true},states:{'input_boolean.vz_sms_demo_alarm':{state:'off'}},callWS:async d=>{lab.calls.push(['ws',d.type]);return {readEnabled:true,manualEnabled:true,deleteEnabled:true,messages:makeRows(),expiresIn:300,previousDelete:null}},callService:async(...a)=>{lab.calls.push(['demo',a]);hass.states['input_boolean.vz_sms_demo_alarm']={state:a[1]==='turn_on'?'on':'off'};host.hass=hass}};
 host.hass=hass;host.panel={};host.narrow=true;document.querySelector('#mount').append(host);lab.host=host;lab.hass=hass;
};
`;
const server=http.createServer((req,res)=>{if(req.url==='/'){res.setHeader('content-type','text/html');res.end(html);}else if(req.url==='/fixture.js'){res.setHeader('content-type','text/javascript');res.end(fixture);}else if(['/vz-sms-panel.js','/vz-sms-host.js','/vz-sms-i18n.js'].includes(req.url.split('?')[0])){res.setHeader('content-type','text/javascript');res.end(fs.readFileSync(path.join(dir,req.url.split('?')[0].slice(1))));}else{res.statusCode=404;res.end();}});
await new Promise(r=>server.listen(0,'127.0.0.1',r));const origin='http://127.0.0.1:'+server.address().port;
const browser=await chromium.launch({executablePath:process.env.CHROME_BIN || (fs.existsSync('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome') ? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' : chromium.executablePath()),headless:true,args:['--disable-background-networking','--no-first-run','--disable-sync','--disable-component-update']});
const ctx=await browser.newContext({viewport:{width:390,height:844},serviceWorkers:'block'});await ctx.route('**/*',route=>route.request().url().startsWith(origin+'/')?route.continue():route.abort());
const page=await ctx.newPage();await page.goto(origin);await page.waitForFunction(()=>window.lab?.mount);
const results=[];const errors=[];const browserVersion=browser.version();const timezoneCoverage=[];const partial=process.argv.includes('--partial');
if(partial!==Boolean(process.env.ONLY_TEST)){await browser.close();server.close();throw new Error('ONLY_TEST requires explicit --partial; full gate cannot be filtered');}page.on('pageerror',e=>errors.push(String(e)));
const btn=n=>page.getByRole('button',{name:n,exact:true});
const txt=n=>page.getByText(n,{exact:true});
const panel=()=>page.locator('vz-sms-panel');
const wait=async n=>page.waitForTimeout(n);
async function mount(opts={}){await page.evaluate(o=>lab.mount(o),opts);await page.waitForTimeout(20);}
async function load(){await btn('Carica messaggi').click();await page.waitForFunction(()=>lab.panel._loaded);}
async function rows(){return page.evaluate(()=>[...lab.panel.shadowRoot.querySelectorAll('.message-row')].map(e=>e.textContent))}
async function calls(){return page.evaluate(()=>lab.calls)}
async function compose(){await btn('Nuovo SMS').click();await page.getByLabel('Destinatario',{exact:true}).fill('+39000000000');await page.getByLabel('Messaggio',{exact:true}).fill('Synthetic body');}
async function test(name,fn){if(process.env.ONLY_TEST&&!name.includes(process.env.ONLY_TEST))return;try{await fn();results.push({name,pass:true});console.log('PASS',name)}catch(e){results.push({name,pass:false,error:String(e)});console.log('FAIL',name,String(e).slice(0,400))}}
await test('load and microsecond timestamps order',async()=>{await mount();await load();let r=await rows();assert.equal(r.length,4);assert.match(r[0],/NEW_CANARY/);assert.match(r[3],/UNKNOWN ENTRY/);assert.equal((await calls())[0][0],'load')});
await test('filters, search, singular and reset',async()=>{await mount();await load();await txt('Inviati').click();assert.equal((await rows()).length,1);assert.match(await panel().locator('[role=status]').first().textContent(),/1 messaggio trovato/);await txt('Tutti').click();assert.equal((await rows()).length,4);await page.getByRole('searchbox').fill('ALPHA');await btn('Cerca').click();assert.equal((await rows()).length,1);await btn('Azzera').click();assert.equal((await rows()).length,4)});
await test('unknown direction prevents mutation and restores focus',async()=>{await mount();await load();await txt('UNKNOWN ENTRY').click();assert.equal(await btn('Rivedi eliminazione').isDisabled(),true);assert.equal(await btn('Rispondi').isDisabled(),true);assert.equal(await page.getByText(/Eliminazione non disponibile/).isVisible(),true);await page.getByRole('button',{name:/Indietro/}).click();assert.match(await page.evaluate(()=>lab.panel.shadowRoot.activeElement.textContent),/UNKNOWN ENTRY/);assert.equal((await calls()).length,1)});
await test('validation precise and cancel preview keeps SMS unchanged',async()=>{await mount();await load();await btn('Nuovo SMS').click();await page.getByLabel('Destinatario',{exact:true}).fill('123');await page.getByLabel('Messaggio',{exact:true}).fill('🙂');assert.equal(await btn('Rivedi SMS').isDisabled(),true);assert.equal(await page.getByText(/Rimuovi emoji/).isVisible(),true);await page.getByLabel('Destinatario',{exact:true}).fill('+39000000000');await page.getByLabel('Messaggio',{exact:true}).fill('Synthetic body');await btn('Rivedi SMS').click();await page.getByRole('dialog').waitFor();assert.equal(await btn('Invia SMS').isDisabled(),true);await page.getByRole('dialog').getByRole('button',{name:'Annulla',exact:true}).click();assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,0)});
await test('valid single consent and exact adapter send token',async()=>{await mount();await load();await compose();await btn('Rivedi SMS').click();await page.getByRole('dialog').waitFor();assert.equal(await btn('Invia SMS').isDisabled(),true);await page.getByRole('dialog').getByRole('checkbox').check();await btn('Invia SMS').click();await page.waitForFunction(()=>lab.calls.some(x=>x[0]==='confirmSend'));assert.deepEqual((await calls()).filter(x=>x[0]==='confirmSend'),[['confirmSend',{token:'a'.repeat(32),confirm:true}]]);assert.equal(await page.getByText(/consegna non verificata/).first().isVisible(),true)});
await test('delete preview cancellation and consent',async()=>{await mount();await load();await txt('OLD_CANARY_2026').click();await btn('Rivedi eliminazione').click();await page.getByRole('dialog').waitFor();assert.equal((await calls()).filter(x=>x[0]==='prepareDelete').length,1);assert.equal(await page.getByRole('dialog').getByRole('checkbox').isChecked(),false);await page.getByRole('dialog').getByRole('button',{name:'Annulla',exact:true}).click();assert.equal((await calls()).filter(x=>x[0]==='confirmDelete').length,0)});
await test('TTL clears data and late intent after cancel',async()=>{await mount({ttl:1,delay:true});await load();await compose();await btn('Rivedi SMS').click();await page.waitForFunction(()=>typeof lab.release==='function');await page.evaluate(()=>lab.panel._cancelPreparation());try{await page.waitForFunction(()=>lab.panel._messages.size===0,{},{timeout:4000})}catch(e){if(e.name!=='TimeoutError')throw e}assert.equal(await page.evaluate(()=>lab.panel._messages.size),0,'TTL must clear the in-memory register without user interaction');assert.equal(await page.getByText('OLD_CANARY_2026',{exact:true}).count(),0);assert.equal(await page.evaluate(()=>lab.panel._draft===null),true);await page.evaluate(()=>lab.release());await page.waitForFunction(()=>lab.calls.some(x=>x[0]==='cancel'));assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,0);assert.equal(await page.evaluate(()=>lab.panel._messages.size),0)});
await test('revoked user clears DOM and disables action',async()=>{await mount();await load();await page.evaluate(()=>lab.panel.hass={language:'it',user:{id:'test',is_admin:false},themes:{darkMode:false}});assert.equal((await rows()).length,0);assert.equal(await page.evaluate(()=>lab.panel._messages.size),0)});
await test('malformed response and duplicate IDs rejected',async()=>{await mount({rows:[{key:'dup',direction:'incoming',sender:'LAB',recipient:'',date:'bad',text:'secret'},{key:'dup',direction:'incoming',sender:'LAB',recipient:'',date:'bad',text:'secret2'}]});await btn('Carica messaggi').click();await page.waitForFunction(()=>lab.panel._phase==='');assert.equal(await page.evaluate(()=>lab.panel._loaded),false);assert.equal((await rows()).length,0)});
await test('clock wait visible, no new SMS button active',async()=>{await mount({manual:false,hold:125});await load();assert.equal(await btn('Nuovo SMS').isDisabled(),true);assert.equal(await page.locator("vz-sms-panel .workspace > .notice").getByText(/attesa prudenziale 3 min/).isVisible(),true)});
await test('host opens with exactly one automatic foreground read and no mutation',async()=>{await page.evaluate(()=>lab.mountHost());await page.waitForFunction(()=>lab.host.view?._loaded);assert.equal(await btn('Nuovo SMS').isEnabled(),true);assert.equal(await txt('OLD_CANARY_2026').isVisible(),true);await page.evaluate(()=>{lab.host.hass={...lab.hass};lab.host.hass={...lab.hass};document.dispatchEvent(new Event('visibilitychange'));window.dispatchEvent(new Event('focus'))});assert.deepEqual(await calls(),[['ws','vz_fritz_sms/panel_load']]);await btn('Nuovo SMS').click();assert.equal(await page.getByRole('heading',{name:'Nuovo SMS'}).isVisible(),true);assert.deepEqual(await calls(),[['ws','vz_fritz_sms/panel_load']]);});
await test('hidden opening waits for visibility, expiry and ordinary updates never auto reload',async()=>{await page.evaluate(()=>{Object.defineProperty(document,'visibilityState',{configurable:true,value:'hidden'});lab.mountHost()});assert.deepEqual(await calls(),[]);assert.equal(await btn('Nuovo SMS').isDisabled(),true);await page.evaluate(()=>{delete document.visibilityState;document.dispatchEvent(new Event('visibilitychange'))});await page.waitForFunction(()=>lab.host.view?._loaded);assert.equal(await btn('Nuovo SMS').isEnabled(),true);await page.evaluate(()=>{const now=Date.now;try{Date.now=()=>now()+301000;window.dispatchEvent(new Event('focus'))}finally{Date.now=now}document.dispatchEvent(new Event('visibilitychange'));lab.host.hass={...lab.hass}});assert.equal(await txt('Sessione scaduta').isVisible(),true);assert.equal(await txt('OLD_CANARY_2026').count(),0);assert.deepEqual(await calls(),[['ws','vz_fritz_sms/panel_load']]);});
await test('opening without panel metadata waits, revoked admin cannot auto read and failures never retry',async()=>{await page.evaluate(()=>{let h=document.createElement('vz-sms-host');lab.mountHost();let hass=lab.hass;document.querySelector('#mount').replaceChildren(h);lab.host=h;lab.calls=[];h.hass={...hass,user:{id:'test',is_admin:false}};document.dispatchEvent(new Event('visibilitychange'))});assert.deepEqual(await calls(),[]);await page.evaluate(()=>{lab.hass.callWS=async d=>{lab.calls.push(['ws',d.type]);throw Error('synthetic opening failure')};lab.host.hass=lab.hass});assert.deepEqual(await calls(),[]);await page.evaluate(()=>{lab.host.panel={}});await txt('Caricamento non riuscito').waitFor();await page.evaluate(()=>{lab.host.hass={...lab.hass};document.dispatchEvent(new Event('visibilitychange'))});assert.deepEqual(await calls(),[['ws','vz_fritz_sms/panel_load']]);assert.equal(await btn('Nuovo SMS').isDisabled(),true);assert.equal(await btn('Carica messaggi').isEnabled(),true);});
await test('equivalent HA panel metadata replay during cold load preserves one read; genuine change clears data',async()=>{await page.evaluate(()=>{lab.mountHost();lab.hass.callWS=async d=>{lab.calls.push(['ws',d.type]);await new Promise(r=>lab.releaseOpening=r);return {readEnabled:true,manualEnabled:true,deleteEnabled:true,messages:[{key:'synthetic',direction:'incoming',sender:'LAB',recipient:'',date:'2027-01-01',text:'OPENING CANARY'}],expiresIn:300,previousDelete:null}};lab.host.panel={url_path:'vz-fritz-sms',config:{_panel_custom:{name:'vz-sms-host'}}};lab.host.hass=lab.hass});await page.waitForFunction(()=>typeof lab.releaseOpening==='function');assert.equal(await btn('Nuovo SMS').isDisabled(),true);await page.evaluate(()=>{lab.oldEpoch=lab.host.view._epoch;const p=lab.host._panel;lab.host.panel=p;lab.host.panel=JSON.parse(JSON.stringify(p));lab.host.hass={...lab.hass}});assert.equal(await page.evaluate(()=>lab.host.view._epoch===lab.oldEpoch&&lab.host.view._phase==='load'),true);await page.evaluate(()=>lab.releaseOpening());await page.waitForFunction(()=>lab.host.view._loaded);assert.equal(await btn('Nuovo SMS').isEnabled(),true);assert.equal(await txt('OPENING CANARY').isVisible(),true);assert.deepEqual(await calls(),[['ws','vz_fritz_sms/panel_load']]);await page.evaluate(()=>lab.host.panel={...lab.host._panel,url_path:'different'});assert.equal(await txt('OPENING CANARY').count(),0);assert.equal(await btn('Nuovo SMS').isDisabled(),true);await page.evaluate(()=>{const cyclic={};cyclic.self=cyclic;lab.host.panel=cyclic;lab.host.panel=null});assert.deepEqual(await calls(),[['ws','vz_fritz_sms/panel_load']]);});
await test('pending opening response cannot revive removed or revoked host; reattachment is a new opening',async()=>{await page.evaluate(()=>{lab.mountHost();lab.hass.callWS=async d=>{lab.calls.push(['ws',d.type]);await new Promise(r=>lab.releaseLateOpening=r);return {readEnabled:true,manualEnabled:true,deleteEnabled:true,messages:[{key:'synthetic',direction:'incoming',sender:'LAB',recipient:'',date:'2027-01-01',text:'LATE OPEN CANARY'}],expiresIn:300,previousDelete:null}};lab.host.hass=lab.hass});await page.waitForFunction(()=>typeof lab.releaseLateOpening==='function');await page.evaluate(()=>{lab.removedView=lab.host.view;lab.host.hass={...lab.hass,user:{id:'test',is_admin:false}};lab.releaseLateOpening()});await page.waitForFunction(()=>lab.host.view===null);assert.equal(await page.evaluate(()=>lab.removedView._messages.size),0);assert.deepEqual(await calls(),[['ws','vz_fritz_sms/panel_load']]);await page.evaluate(()=>lab.host.hass=lab.hass);assert.equal(await btn('Carica messaggi').isEnabled(),true);assert.deepEqual(await calls(),[['ws','vz_fritz_sms/panel_load']]);await page.evaluate(()=>{let h=lab.host;h.remove();lab.hass.callWS=async d=>{lab.calls.push(['ws',d.type]);return {readEnabled:true,manualEnabled:true,deleteEnabled:true,messages:[],expiresIn:300,previousDelete:null}};document.querySelector('#mount').append(h);h.hass=lab.hass});await page.waitForFunction(()=>lab.host.view._loaded);assert.equal(await btn('Nuovo SMS').isEnabled(),true);assert.deepEqual(await calls(),Array(2).fill(['ws','vz_fritz_sms/panel_load']));});
await test('host actual adapter and demo synthetic toggle',async()=>{await page.evaluate(()=>lab.mountHost());await page.waitForFunction(()=>lab.host.view?._loaded);assert.equal((await calls()).some(x=>x[0]==='ws'&&x[1]==='vz_fritz_sms/panel_load'),true);await page.getByText('Info e demo',{exact:false}).first().click();await page.getByRole('switch',{name:'Attiva sirena'}).click();await page.waitForFunction(()=>lab.calls.some(x=>x[0]==='demo'));assert.equal((await calls()).filter(x=>x[0]==='demo').length,1)});
await test('multiple delete preview contains hidden selection and mock success',async()=>{await mount({deleteResult:{status:'confirmed',confirmed:2,uncertain:0,remaining:0}});await load();await txt('Seleziona').click();await page.getByRole('checkbox',{name:/Seleziona SMS 1:/}).check();await page.getByRole('checkbox',{name:/Seleziona SMS 3:/}).check();await txt('Inviati').click();assert.equal(await page.getByText(/1 fuori dai risultati/).isVisible(),true);await btn('Rivedi eliminazione').click();await page.getByRole('dialog').waitFor();assert.equal(await page.getByRole('dialog').getByText(/2 messaggi da eliminare/).isVisible(),true);await page.getByRole('dialog').getByRole('checkbox').check();await btn('Elimina definitivamente').click();await page.waitForFunction(()=>lab.calls.some(x=>x[0]==='confirmDelete'));assert.deepEqual((await calls()).find(x=>x[0]==='confirmDelete'),['confirmDelete',{token:'a'.repeat(32),confirm:true}]);assert.equal((await calls()).find(x=>x[0]==='prepareDelete')[1].length,2)});
await test('long journal selection preserves row identity, focus and scroll position',async()=>{
  const messages=Array.from({length:90},(_,i)=>({key:'scroll'+i,direction:'incoming',sender:'LAB',recipient:'',date:'2026-01-01T10:00:00+01:00',text:'Synthetic message '+i+' with a long enough body for the second line.'}));
  try {
    for (const [width,height,nested] of [[320,568,false],[390,844,true],[1024,768,true]]) {
      await page.setViewportSize({width,height});
      await page.evaluate(({nested,height})=>{const el=document.querySelector('#mount');el.style.cssText=nested?'height:'+String(height-16)+'px;overflow:auto;':''},{nested,height});
      await mount({rows:messages});await load();await btn('Seleziona').click();
      const count=panel().locator('.selection .small');
      const scroller=()=>page.evaluate(({nested})=>nested?document.querySelector('#mount').scrollTop:document.scrollingElement.scrollTop,{nested});
      const checkbox=page.getByRole('checkbox',{name:/Seleziona SMS 45:/});
      await checkbox.scrollIntoViewIfNeeded();
      const before=await checkbox.boundingBox(); assert.ok(before&&before.y>0&&before.y+before.height<height,JSON.stringify(before));
      const initial=await scroller();assert.ok(initial>500,'test did not scroll into the middle of the journal');
      const original=await checkbox.elementHandle();
      const row=await page.getByText('Synthetic message 44 with a long enough body for the second line.',{exact:true}).elementHandle();
      if(process.env.SCROLL_CAPTURE==='1')await page.screenshot({path:path.join(dir,'scroll-before-'+width+'.png')});
      await page.mouse.click(before.x+before.width/2,before.y+before.height/2);
      assert.equal(await checkbox.isChecked(),true);assert.match(await count.innerText(),/1 SMS selezionato/);
      assert.equal(await original.evaluate(e=>e.isConnected),true,'selection destroyed the original native checkbox');
      assert.equal(await row.evaluate(e=>e.isConnected),true,'selection rebuilt the row');
      assert.equal(await original.evaluate(e=>e.getRootNode().activeElement===e),true,'native focus lost');
      assert.ok(Math.abs((await scroller())-initial)<=1,'selection moved the scroll container');
      const after=await checkbox.boundingBox();assert.ok(Math.abs(after.y-before.y)<=1,JSON.stringify({before,after}));
      if(process.env.SCROLL_CAPTURE==='1')await page.screenshot({path:path.join(dir,'scroll-after-'+width+'.png')});
      await page.keyboard.press('Space');assert.equal(await checkbox.isChecked(),false);assert.match(await count.innerText(),/0 SMS selezionati/);
      assert.equal(await original.evaluate(e=>e.isConnected&&e.getRootNode().activeElement===e),true);
      assert.ok(Math.abs((await scroller())-initial)<=1,'keyboard changed scroll');
      assert.equal(await btn('Rivedi eliminazione').isDisabled(),true);
      assert.deepEqual(await calls(),[['load']]);
      await original.dispose();await row.dispose();
    }
  } finally {await page.evaluate(()=>document.querySelector('#mount').removeAttribute('style'));await page.setViewportSize({width:390,height:844});}
});
await test('detached selection control cannot toggle after filtering',async()=>{await mount();await load();await btn('Seleziona').click();const stale=await page.getByRole('checkbox',{name:/Seleziona SMS 1:/}).elementHandle();await txt('Ricevuti').click();assert.equal(await stale.evaluate(e=>e.isConnected),false);await stale.evaluate(e=>{e.checked=true;e.dispatchEvent(new Event('change',{bubbles:true}))});assert.equal(await page.evaluate(()=>lab.panel._selected.size),0);await txt('Tutti').click();const unknown=page.getByRole('checkbox',{name:/Seleziona SMS 4:/});assert.equal(await unknown.isDisabled(),true);await page.evaluate(()=>lab.panel._setSelected('unknown',true));assert.equal(await unknown.isChecked(),false);assert.equal(await page.evaluate(()=>lab.panel._selected.size),0);assert.equal(await btn('Rivedi eliminazione').isDisabled(),true);assert.deepEqual(await calls(),[['load']]);await stale.dispose()});
await test('selection cap ten and deselection',async()=>{let many=Array.from({length:12},(_,i)=>({key:'K'+i,direction:'incoming',sender:'+39000000000',recipient:'',date:'2026-01-01T10:00:00+01:00',text:'Row '+i}));await mount({rows:many});await load();await txt('Seleziona').click();for(let i=1;i<=10;i++)await page.getByRole('checkbox',{name:new RegExp('Seleziona SMS '+i+':')}).check();assert.equal(await page.getByRole('checkbox',{name:/Seleziona SMS 11:/}).isDisabled(),true);await page.getByRole('checkbox',{name:/Seleziona SMS 1:/}).uncheck();assert.equal(await page.getByRole('checkbox',{name:/Seleziona SMS 11:/}).isEnabled(),true);await txt('Fine selezione').click();assert.equal(await page.getByRole('checkbox',{name:/Seleziona SMS/}).count(),0)});
await test('reply binds recipient and returns detail',async()=>{await mount();await load();await txt('OLD_CANARY_2026').click();await btn('Rispondi').click();assert.equal(await page.getByLabel('Destinatario',{exact:true}).evaluate(e=>e.readOnly),true);assert.equal(await page.getByLabel('Destinatario',{exact:true}).inputValue(),'+39000000000');await page.getByLabel('Messaggio',{exact:true}).fill('X'.repeat(71));assert.equal(await btn('Rivedi SMS').isDisabled(),true);assert.equal(await page.getByText(/Superi il limite/).isVisible(),true);await btn('Annulla').click();assert.equal(await panel().locator('.message-body').getByText('OLD_CANARY_2026',{exact:true}).isVisible(),true)});
await test('reply for alphanumeric sender unavailable',async()=>{await mount();await load();await txt('ALPHA ENTRY').click();assert.equal(await btn('Rispondi').isDisabled(),true);assert.equal(await btn('Rivedi eliminazione').isEnabled(),true)});
await test('mismatched and rejected send preview never confirm',async()=>{for(const opts of [{badPreview:true},{prepareError:true}]){await mount(opts);await load();await compose();await btn('Rivedi SMS').click();await page.waitForFunction(()=>lab.panel._phase==='');assert.equal(await page.getByText('Conferma non disponibile',{exact:true}).isVisible(),true);assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,0);if(opts.badPreview)assert.equal((await calls()).filter(x=>x[0]==='cancel').length,1)}});
await test('uncertain send result and prior confirmation require extra acknowledgement',async()=>{await mount({sendPrevious:'uncertain',confirmResult:{status:'uncertain'}});await load();await compose();await btn('Rivedi SMS').click();const dlg=page.getByRole('dialog');await dlg.waitFor();assert.equal(await dlg.getByText('Almeno un tentativo conservato ha esito incerto',{exact:true}).isVisible(),true);assert.equal(await dlg.getByText(/Registro tentativi/).isVisible(),true);let checks=dlg.getByRole('checkbox');assert.equal(await checks.count(),2);await checks.nth(0).check();assert.equal(await btn('Invia SMS').isDisabled(),true);await checks.nth(0).uncheck();await checks.nth(1).check();assert.equal(await btn('Invia SMS').isDisabled(),true);await checks.nth(0).check();await btn('Invia SMS').click();await page.waitForFunction(()=>lab.panel._phase==='');assert.equal(await page.getByText('Esito incerto — controlla il registro',{exact:true}).isVisible(),true);assert.equal(await page.evaluate(()=>lab.panel._messages.size),0)});
await test('direct internal confirmation without explicit consent rejects',async()=>{await mount();await load();await compose();await btn('Rivedi SMS').click();await page.getByRole('dialog').waitFor();await page.evaluate(async()=>{let p=lab.panel;await p._confirm(p._pending,p.shadowRoot.querySelector('dialog input[type=checkbox]'),null)});assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,0);assert.equal(await btn('Invia SMS').isDisabled(),true)});
await test('confirmation transport failure remains uncertain, no retry',async()=>{await mount({confirmError:true});await load();await compose();await btn('Rivedi SMS').click();await page.getByRole('dialog').getByRole('checkbox').check();await btn('Invia SMS').click();await page.waitForFunction(()=>lab.panel._phase==='');assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,1);assert.equal(await page.getByText('Esito incerto — controlla il registro',{exact:true}).isVisible(),true)});
await test('no results, empty register, read disabled and load failure states',async()=>{await mount();await load();await page.getByRole('searchbox').fill('no match whatsoever');await btn('Cerca').click();assert.equal(await txt('Nessun messaggio corrispondente.').isVisible(),true);await mount({rows:[]});await load();assert.equal(await txt('Nessun messaggio nel registro.').isVisible(),true);await mount({read:false,manual:false,delete:false});await load();assert.equal(await page.getByText('Lettura non abilitata.',{exact:true}).isVisible(),true);await mount({loadError:true});await btn('Carica messaggi').click();await page.waitForFunction(()=>lab.panel._phase==='');assert.equal(await txt('Caricamento non riuscito').isVisible(),true)});
await test('TTL clears a detached panel and realm identities',async()=>{await mount();await load();await page.evaluate(()=>{let p=lab.panel;p.remove();document.querySelector('#mount').append(p)});assert.equal(await page.evaluate(()=>lab.panel._messages.size),0);assert.equal(await txt('OLD_CANARY_2026').count(),0);await btn('Carica messaggi').click();await page.waitForFunction(()=>lab.panel._loaded);await page.evaluate(()=>{lab.panel.panel={config:{id:'changed'}}});assert.equal(await page.evaluate(()=>lab.panel._messages.size),0)});
await test('dialog keyboard escape and focus cycles',async()=>{await mount();await load();await compose();await btn('Rivedi SMS').click();let dlg=page.getByRole('dialog');await dlg.waitFor();await page.waitForFunction(()=>lab.panel.shadowRoot.activeElement?.textContent==='Annulla');await page.keyboard.press('Tab');assert.equal(await page.evaluate(()=>lab.panel.shadowRoot.activeElement?.getAttribute('tabindex')),'0');await page.keyboard.press('Tab');assert.equal(await page.evaluate(()=>lab.panel.shadowRoot.activeElement?.type),'checkbox');await page.keyboard.press('Shift+Tab');assert.equal(await page.evaluate(()=>lab.panel.shadowRoot.activeElement?.getAttribute('tabindex')),'0');await page.keyboard.press('Shift+Tab');assert.match(await page.evaluate(()=>lab.panel.shadowRoot.activeElement.textContent),/Annulla/);await page.keyboard.press('Escape');assert.equal(await dlg.count(),0);assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,0)});
await test('host routes every adapter method and revokes disconnected actor',async()=>{await page.evaluate(()=>lab.mountHost());await page.evaluate(async()=>{let a=lab.host.view.adapter;await a.prepareSend({recipient:'+39000000000',text:'synthetic',replyKey:null});await a.confirmSend({token:'a'.repeat(32),confirm:true});await a.prepareDelete({keys:['k']});await a.confirmDelete({token:'a'.repeat(32),confirm:true});await a.cancel({token:'a'.repeat(32)});});let seen=(await calls()).filter(x=>x[0]==='ws').map(x=>x[1]);assert.deepEqual(seen,['vz_fritz_sms/panel_load','vz_fritz_sms/panel_prepare_send','vz_fritz_sms/panel_confirm_send','vz_fritz_sms/panel_prepare_delete','vz_fritz_sms/panel_confirm_delete','vz_fritz_sms/panel_cancel']);let denied=await page.evaluate(async()=>{let a=lab.host.view.adapter;lab.host.hass={...lab.hass,user:{id:'test',is_admin:false}};try{await a.load();return false}catch{return true}});assert.equal(denied,true)});
await test('date formats and invalid calendars and offsets',async()=>{const make=(key,date)=>({key,direction:'incoming',sender:'LAB',recipient:'',date,text:key});const list=[make('bad calendar','2026-02-31T10:00:00Z'),make('bad offset','2026-12-31T10:00:00+29:00'),make('UTC instant','2026-12-31T12:00:00Z'),make('offset earlier','2026-12-31T12:00:00+02:00'),make('local midnight','01.01.26'),make('bad local daylight','29/03/2026 02:30'),make('no date','')];await mount({rows:list});await load();let r=await rows();assert.match(r[0],/UTC instant/);assert.match(r[1],/offset earlier/);assert.match(r.at(-1),/no date/);assert.equal(r.length,list.length)});

await test('civil timestamp DST gap is rejected in Europe Rome but valid in UTC',async()=>{
  const make=(key,date)=>({key,direction:'incoming',sender:'LAB',recipient:'',date,text:key});
  // Real browser contexts with explicit IANA zones; no date monkeypatching.
  const input=[make('gap','29/03/2026 02:30'),make('before','2026-03-28T23:00:00Z'),make('later','2026-03-29T04:00:00Z'),make('anchor','2026-03-29T01:00:00Z'),make('valid civil','29/03/2026 03:30')];
  for(const [zone,expected] of [
    ['Europe/Rome',['later','valid civil','anchor','before','gap']],
    ['UTC',['later','valid civil','gap','anchor','before']]
  ]){
    const c=await browser.newContext({timezoneId:zone,viewport:{width:390,height:844},serviceWorkers:'block'});
    try{
      await c.route('**/*',route=>route.request().url().startsWith(origin+'/')?route.continue():route.abort());
      const pg=await c.newPage();
      pg.on('pageerror',e=>errors.push(zone+': '+String(e)));
      await pg.goto(origin);
      await pg.waitForFunction(()=>window.lab?.mount);
      assert.equal(await pg.evaluate(()=>Intl.DateTimeFormat().resolvedOptions().timeZone),zone);
      await pg.evaluate(rows=>lab.mount({rows}),input);
      await pg.getByRole('button',{name:'Carica messaggi',exact:true}).click();
      await pg.waitForFunction(()=>lab.panel._loaded);
      assert.deepEqual(await pg.evaluate(()=>[...lab.panel.shadowRoot.querySelectorAll('.message-row .snippet')].map(e=>e.textContent)),expected);
      assert.deepEqual(await pg.evaluate(()=>lab.calls.map(x=>x[0])),['load']);
      // Merge the executed counters from these successfully asserted real contexts,
      // instrumented by the same run and same source digest as the main page.
      const cov=await pg.evaluate(()=>window.__coverage__);
      const zero=JSON.parse(fs.readFileSync(path.join(dir,'coverage-zero.json')));
      assert.deepEqual(Object.keys(cov).sort(),Object.keys(zero).sort());
      for(const name of Object.keys(zero)){
        for(const map of ['statementMap','fnMap','branchMap'])assert.deepEqual(JSON.parse(JSON.stringify(cov[name][map])),zero[name][map]);
      }
      timezoneCoverage.push(cov);
    }finally{await c.close()}
  }
});
await test('prior uncertain deletion requires reload and explicit review acknowledgement',async()=>{await mount({previous:{status:'uncertain',confirmed:0,uncertain:1,remaining:1}});await load();assert.equal(await btn('Nuovo SMS').isDisabled(),true);let review=page.getByRole('checkbox',{name:/Ho verificato/});assert.equal(await review.count(),1);await review.check();let button=page.getByRole('button',{name:/Dichiaro|Ho verificato|Conferma controllo/});if(await button.count()===0)button=panel().locator('.notice').getByRole('button').last();assert.equal(await button.isEnabled(),true);await button.click();assert.equal(await btn('Nuovo SMS').isEnabled(),true)});
await test('retained uncertain deletion requires separate preview review and explicit deletion consent',async()=>{
 const state={status:'uncertain',confirmed:0,uncertain:1,remaining:1};
 await mount({previous:state,deletePrevious:state});
 await load();
 assert.equal(await btn('Nuovo SMS').isDisabled(),true);
 await page.getByRole('checkbox',{name:/Ho verificato/}).check();
 await btn('Riabilita dopo verifica').click();
 await txt('OLD_CANARY_2026').click();
 await btn('Rivedi eliminazione').click();
 const dlg=page.getByRole('dialog');await dlg.waitFor();
 assert.equal(await dlg.getByText('Esito precedente incerto',{exact:true}).isVisible(),true);
 assert.equal(await dlg.getByText(/Registro precedente/).isVisible(),true);
 const confirm=dlg.getByRole('button',{name:'Elimina definitivamente'});
 const checks=dlg.getByRole('checkbox');assert.equal(await checks.count(),2);
 assert.equal(await confirm.isDisabled(),true);
 await checks.nth(0).check();assert.equal(await confirm.isDisabled(),true);
 await checks.nth(0).uncheck();
 await checks.nth(1).check();assert.equal(await confirm.isDisabled(),true);
 assert.equal((await calls()).filter(x=>x[0]==='confirmDelete').length,0);
 await checks.nth(0).check();assert.equal(await confirm.isEnabled(),true);
 await dlg.getByRole('button',{name:'Annulla',exact:true}).click();
 assert.equal((await calls()).filter(x=>x[0]==='confirmDelete').length,0);
 assert.equal((await calls()).filter(x=>x[0]==='cancel').length,1);
});
await test('retained uncertain deletion confirms only once with both independent consents',async()=>{
 const state={status:'uncertain',confirmed:0,uncertain:1,remaining:1};
 await mount({previous:state,deletePrevious:state});await load();
 await page.getByRole('checkbox',{name:/Ho verificato/}).check();await btn('Riabilita dopo verifica').click();
 await txt('OLD_CANARY_2026').click();await btn('Rivedi eliminazione').click();
 const dlg=page.getByRole('dialog');await dlg.waitFor();
 const checks=dlg.getByRole('checkbox'),confirm=dlg.getByRole('button',{name:'Elimina definitivamente'});
 await checks.nth(0).check();assert.equal(await confirm.isDisabled(),true);
 assert.equal((await calls()).filter(x=>x[0]==='confirmDelete').length,0);
 await checks.nth(1).check();assert.equal(await confirm.isEnabled(),true);
 await confirm.click();await page.waitForFunction(()=>lab.panel._phase==='');
 assert.deepEqual((await calls()).filter(x=>x[0]==='confirmDelete'),[['confirmDelete',{token:'a'.repeat(32),confirm:true}]]);
 assert.equal((await calls()).filter(x=>x[0]==='cancel').length,0);
});
await test('normal send preview is neutral and confirmed send clears capacity warning',async()=>{
 await mount({journalWarning:'near'});await load();
 const warning=panel().locator('#register-warning');assert.equal(await warning.isVisible(),true);
 await compose();await btn('Rivedi SMS').click();
 const dlg=page.getByRole('dialog');await dlg.waitFor();
 assert.equal(await dlg.getByText('Registro tentativi · Stato: nessuna operazione precedente',{exact:true}).isVisible(),true);
 assert.equal(await dlg.getByRole('checkbox').count(),1);
 await dlg.getByRole('checkbox').check();await btn('Invia SMS').click();
 await page.waitForFunction(()=>lab.panel._phase==='');
 assert.equal(await warning.count(),0);
 assert.deepEqual((await calls()).filter(x=>x[0]==='confirmSend'),[['confirmSend',{token:'a'.repeat(32),confirm:true}]]);
});
await test('missing token and mismatched delete preview are rejected',async()=>{await mount({noToken:true});await load();await compose();await btn('Rivedi SMS').click();await page.waitForFunction(()=>lab.panel._phase==='');assert.equal(await txt('Conferma non disponibile').isVisible(),true);assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,0);await mount({badDelete:true});await load();await txt('OLD_CANARY_2026').click();await btn('Rivedi eliminazione').click();await page.waitForFunction(()=>lab.panel._phase==='');assert.equal(await txt('Conferma non disponibile').isVisible(),true);assert.equal((await calls()).filter(x=>x[0]==='cancel').length,1);assert.equal((await calls()).filter(x=>x[0]==='confirmDelete').length,0)});
await test('revocation while load in progress discards late private register',async()=>{await mount({loadDelay:true});await btn('Carica messaggi').click();await page.waitForFunction(()=>typeof lab.releaseLoad==='function');await page.evaluate(()=>{lab.panel.hass={language:'it',user:{id:'test',is_admin:false}};lab.releaseLoad()});await page.waitForTimeout(100);assert.equal(await page.evaluate(()=>lab.panel._messages.size),0);assert.equal(await txt('OLD_CANARY_2026').count(),0)});
await test('load response arrives after TTL and never exposes messages',async()=>{await mount({loadDelay:true,ttl:1});await btn('Carica messaggi').click();await page.waitForFunction(()=>typeof lab.releaseLoad==='function');await page.waitForTimeout(1100);await page.evaluate(()=>lab.releaseLoad());await page.waitForFunction(()=>lab.panel._phase==='');assert.equal(await page.evaluate(()=>lab.panel._messages.size),0);assert.equal(await txt('OLD_CANARY_2026').count(),0)});
await test('late send response after expiry preserves review and never retries',async()=>{await mount({ttl:1,confirmDelay:true});await load();await compose();await btn('Rivedi SMS').click();await page.getByRole('dialog').getByRole('checkbox').check();await btn('Invia SMS').click();await page.waitForFunction(()=>typeof lab.releaseConfirm==='function');await page.waitForFunction(()=>lab.panel._messages.size===0,{},{timeout:4000});assert.equal(await page.evaluate(()=>lab.panel._review!==null),true);await page.evaluate(()=>lab.releaseConfirm());await page.waitForTimeout(100);assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,1);assert.equal(await page.evaluate(()=>lab.panel._review!==null),true);assert.equal(await page.evaluate(()=>lab.panel._messages.size),0)});
await test('native programmatic dialog close cancels token',async()=>{await mount();await load();await compose();await btn('Rivedi SMS').click();await page.getByRole('dialog').waitFor();await page.evaluate(()=>lab.panel.shadowRoot.querySelector('dialog').close());await page.waitForFunction(()=>lab.calls.some(x=>x[0]==='cancel'));assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,0);assert.equal(await page.evaluate(()=>lab.panel._pending===null),true)});
await test('modal opening failure cancels token and never confirms',async()=>{await mount();await load();await compose();await page.evaluate(()=>{lab.panel.shadowRoot.querySelector('dialog').showModal=()=>{throw new DOMException('synthetic race','InvalidStateError')}});await btn('Rivedi SMS').click();await page.waitForFunction(()=>lab.calls.some(x=>x[0]==='cancel'));assert.equal(await page.evaluate(()=>lab.panel._pending===null),true);assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,0)});
await test('adapter absent is explicit and fails closed',async()=>{await mount();await page.evaluate(()=>{lab.panel.adapter=null});assert.equal(await txt('Server non collegato').isVisible(),true);assert.equal((await calls()).length,0)});
await test('host demo absent, service error and invalid state fail safely',async()=>{await page.evaluate(()=>lab.mountHost());await page.evaluate(()=>{lab.hass.callService=async()=>{lab.calls.push(['err']);throw Error('synthetic failure')};lab.host.hass=lab.hass});await page.waitForFunction(()=>lab.host.view?._loaded);await page.getByText('Info e demo',{exact:false}).first().click();await page.getByRole('switch',{name:'Attiva sirena'}).click();await page.waitForFunction(()=>lab.calls.some(x=>x[0]==='err'));assert.equal(await page.getByText(/Comando non completato/).isVisible(),true);await page.evaluate(()=>{delete lab.hass.states['input_boolean.vz_sms_demo_alarm'];lab.host.hass=lab.hass});assert.equal(await page.getByRole('switch',{name:'Attiva sirena'}).count(),0);await page.evaluate(async()=>await lab.host.toggleDemo());assert.equal((await calls()).filter(x=>x[0]==='err').length,1)});

await test('malformed load shape and repeated in-flight click never leak',async()=>{await mount({badLoad:true,loadDelay:true});await btn('Carica messaggi').click();await page.waitForFunction(()=>typeof lab.releaseLoad==='function');await page.evaluate(()=>lab.panel._load());assert.equal((await calls()).length,1);await page.evaluate(()=>lab.releaseLoad());await page.waitForFunction(()=>lab.panel._phase==='');assert.equal(await txt('Caricamento non riuscito').isVisible(),true);assert.equal((await rows()).length,0)});
await test('stale list, compose and selection controls after actor revocation',async()=>{await mount();await load();await page.evaluate(()=>{lab.old=[...lab.panel.shadowRoot.querySelectorAll('button,input')].filter(x=>!x.disabled)});await txt('OLD_CANARY_2026').click();await page.evaluate(()=>lab.old.push(...lab.panel.shadowRoot.querySelectorAll('button:not(:disabled)')));await btn('Rispondi').click();await page.evaluate(()=>lab.old.push(...lab.panel.shadowRoot.querySelectorAll('button,input,textarea')));await page.evaluate(()=>{lab.panel.hass={language:'it',user:{id:'test',is_admin:false}};for(const e of lab.old){e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));e.dispatchEvent(new MouseEvent('click',{bubbles:true}))}});assert.equal((await calls()).length,1);assert.equal(await page.evaluate(()=>lab.panel._messages.size),0);assert.equal(await txt('Accesso non disponibile').isVisible(),true);assert.equal(await page.evaluate(()=>lab.panel._draft),null)});
await test('stale checkboxes and modal consent after removal cannot mutate',async()=>{await mount();await load();await btn('Seleziona').click();await page.evaluate(()=>lab.old=[...lab.panel.shadowRoot.querySelectorAll('input,button')]);await page.getByRole('checkbox').first().check();await page.evaluate(()=>lab.old.push(...lab.panel.shadowRoot.querySelectorAll('input,button')));await page.evaluate(()=>{lab.panel.remove();for(const e of lab.old){e.checked=true;e.dispatchEvent(new Event('change',{bubbles:true}));e.dispatchEvent(new MouseEvent('click',{bubbles:true}))}});assert.equal((await calls()).length,1);assert.equal(await page.evaluate(()=>lab.panel._messages.size),0)});
await test('stale consent after session invalidation, no confirmation request',async()=>{await mount();await load();await compose();await btn('Rivedi SMS').click();await page.getByRole('dialog').waitFor();await page.evaluate(()=>{lab.old=[...lab.panel.shadowRoot.querySelectorAll('dialog input,dialog button')];lab.panel.hass=null;for(const e of lab.old){e.checked=true;e.dispatchEvent(new Event('change',{bubbles:true}));e.dispatchEvent(new MouseEvent('click',{bubbles:true}))}});assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,0);assert.equal((await calls()).filter(x=>x[0]==='cancel').length,1);assert.equal(await page.getByRole('dialog').count(),0)});
await test('unknown previous report requires acknowledgment and missing peer labels',async()=>{await mount({previous:{},rows:[{key:'a',direction:'incoming',sender:'',recipient:'',date:'',text:''},{key:'b',direction:'outgoing',sender:'',recipient:'',date:'2026-01-01T10:00:00-03:00',text:'out'},{key:'c',direction:'unknown',sender:'',recipient:'',date:'invalid',text:'unknown'}]});await load();assert.equal(await txt('Controllo del registro necessario').isVisible(),true);assert.equal(await txt('Mittente sconosciuto').isVisible(),true);assert.equal(await txt('Destinatario sconosciuto').isVisible(),true);assert.equal(await txt('Contatto sconosciuto').isVisible(),true);assert.equal(await btn('Riabilita dopo verifica').isDisabled(),true);assert.equal(await btn('Nuovo SMS').isDisabled(),true);await page.getByRole('checkbox').check();await btn('Riabilita dopo verifica').click();assert.equal(await btn('Nuovo SMS').isDisabled(),false)});
await test('invalid deletion response shape is cancelled without mutation',async()=>{await mount({badDeleteShape:true});await load();await txt('OLD_CANARY_2026').click();await btn('Rivedi eliminazione').click();await page.waitForFunction(()=>lab.calls.some(x=>x[0]==='cancel'));assert.equal(await txt('Conferma non disponibile').isVisible(),true);assert.equal((await calls()).filter(x=>x[0]==='confirmDelete').length,0)});
await test('known failed send is displayed, never silently retries',async()=>{await mount({confirmResult:{status:'not_started'},sendPrevious:{}});await load();await compose();await btn('Rivedi SMS').click();await page.getByRole('dialog').getByRole('checkbox').check();await btn('Invia SMS').click();await page.waitForFunction(()=>lab.panel._phase==='');assert.equal(await txt('Operazione non riuscita').isVisible(),true);assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,1);assert.equal(await btn('Nuovo SMS').isDisabled(),true)});
await test('cancel preparation using visible button after asynchronous refusal',async()=>{await mount({delay:true,prepareError:true});await load();await compose();await btn('Rivedi SMS').click();await page.waitForFunction(()=>typeof lab.release==='function');await btn('Annulla preparazione').click();await page.evaluate(()=>lab.release());await wait(100);assert.equal(await txt('Preparazione annullata').isVisible(),true);assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,0);assert.equal(await page.getByLabel('Messaggio',{exact:true}).inputValue(),'Synthetic body')});
await test('native Escape while confirmation in flight cannot cancel or duplicate',async()=>{await mount({confirmDelay:true});await load();await compose();await btn('Rivedi SMS').click();await page.getByRole('dialog').getByRole('checkbox').check();await btn('Invia SMS').click();await page.waitForFunction(()=>typeof lab.releaseConfirm==='function');await page.keyboard.press('Escape');assert.equal(await page.getByRole('dialog').isVisible(),true);assert.equal((await calls()).filter(x=>x[0]==='cancel').length,0);await page.evaluate(()=>lab.releaseConfirm());await page.waitForFunction(()=>lab.panel._phase==='');assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,1)});
await test('host demo off no additional activation and lifecycle before connection',async()=>{await page.evaluate(()=>{let h=document.createElement('vz-sms-host');h.narrow=true;h.panel={};document.querySelector('#mount').replaceChildren(h)});await page.evaluate(()=>lab.mountHost());await page.getByText('Info e demo',{exact:false}).first().click();await page.getByRole('switch',{name:'Attiva sirena'}).click();await page.getByRole('switch',{name:'Disattiva sirena'}).click();assert.deepEqual((await calls()).filter(x=>x[0]==='demo').map(x=>x[1][1]),['turn_on','turn_off']);assert.equal(await page.getByText(/Nessun SMS richiesto dallo spegnimento/).isVisible(),true)});
await test('visibility and focus refresh lease; repeated adapter assignment preserves session',async()=>{await mount();await load();await page.evaluate(()=>{let p=lab.panel;let a=p.adapter;let h=p.hass;let c=p.panel;p.adapter=a;p.panel=c;p.hass=h;window.dispatchEvent(new Event('focus'));document.dispatchEvent(new Event('visibilitychange'));window.dispatchEvent(new Event('pageshow'))});assert.equal((await rows()).length,4);assert.equal((await calls()).length,1)});

await test('superseded host adapter cannot route on new HA connection',async()=>{await page.evaluate(()=>lab.mountHost());const result=await page.evaluate(async()=>{let old=lab.host.client;let next={...lab.hass,connection:{}};lab.host.hass=next;let rejected=false;try{await old.load()}catch{rejected=true}return {rejected,calls:lab.calls.length}});assert.deepEqual(result,{rejected:true,calls:1});await page.evaluate(()=>lab.host.client.load());assert.deepEqual(await calls(),Array(2).fill(['ws','vz_fritz_sms/panel_load']))});
await test('superseded host adapter and demo control cannot act on changed administrator',async()=>{await page.evaluate(()=>lab.mountHost());const result=await page.evaluate(async()=>{let old=lab.host.client;let stale=lab.host.demo.querySelector('button');lab.host.hass={...lab.hass,user:{id:'other',is_admin:true}};let rejected=false;try{await old.load()}catch{rejected=true}stale.dispatchEvent(new MouseEvent('click',{bubbles:true}));await Promise.resolve();return {rejected,calls:lab.calls.length}});assert.deepEqual(result,{rejected:true,calls:1})});

await test('quota unavailable makes send disabled; missing status and count-only summaries are explicit',async()=>{await mount({manual:false,quotaUnavailable:true,previous:{confirmed:[],uncertain:[],remaining:[]}});await load();assert.equal(await btn('Nuovo SMS').isDisabled(),true);assert.equal(await page.locator("vz-sms-panel .workspace > .notice").getByText(/Quota invio non verificabile/).isVisible(),true);await page.getByText('Info e demo',{exact:false}).first().click();assert.equal(await page.getByText(/Confermati: 0 · Incerti: 0 · Non tentati: 0/).isVisible(),true)});
await test('unrecognized status and empty preview body remain explicit',async()=>{await mount({previous:{status:'vendor-specific',confirmed:0,uncertain:0,remaining:0},rows:[{key:'empty',direction:'incoming',sender:'',recipient:'',date:'',text:''},{key:'long',direction:'outgoing',sender:'',recipient:'',date:'2026-01-01',text:'a'.repeat(90)}]});await load();await page.getByRole('checkbox').check();await btn('Riabilita dopo verifica').click();await page.getByText('Info e demo',{exact:false}).first().click();assert.equal(await page.getByText(/Stato: da verificare/).isVisible(),true);await btn('Seleziona').click();assert.equal(await page.getByRole('checkbox',{name:/Messaggio vuoto/}).count(),1);assert.equal(await page.getByRole('checkbox',{name:/aaaa…/}).count(),1);await txt('(Messaggio vuoto)').first().click();assert.equal(await page.locator('vz-sms-panel').getByText('(Messaggio vuoto)',{exact:true}).count(),2);await btn('Rivedi eliminazione').click();assert.equal(await page.getByRole('dialog').getByText('(Messaggio vuoto)',{exact:true}).isVisible(),true);await page.getByRole('dialog').getByRole('button',{name:'Annulla',exact:true}).click();assert.equal((await calls()).filter(x=>x[0]==='confirmDelete').length,0)});
await test('multiline SMS permitted while tab control rejected and compose cancel restores search focus',async()=>{await mount();await load();await compose();await page.getByLabel('Messaggio',{exact:true}).fill('line A\nline B');assert.equal(await btn('Rivedi SMS').isDisabled(),false);await page.getByLabel('Messaggio',{exact:true}).fill('line\tcontrol');assert.equal(await btn('Rivedi SMS').isDisabled(),true);await btn('Annulla').click();assert.equal(await page.evaluate(()=>lab.panel.shadowRoot.activeElement?.type),'search');assert.equal((await calls()).length,1)});
await test('cancel review from detail and multiple selection; stale earlier callback inert',async()=>{await mount({delay:true});await load();await txt('OLD_CANARY_2026').click();await btn('Rivedi eliminazione').click();await page.waitForFunction(()=>typeof lab.release==='function');await btn('Annulla preparazione').click();await page.evaluate(()=>lab.release());await page.waitForFunction(()=>lab.calls.some(x=>x[0]==='cancel'));assert.equal(await page.evaluate(()=>lab.panel.shadowRoot.activeElement?.dataset.focus),'delete-one');await page.getByRole('button',{name:/Indietro/}).click();await btn('Seleziona').click();await page.getByRole('checkbox').first().check();await page.getByRole('checkbox').first().uncheck();await page.getByRole('checkbox').first().check();await btn('Rivedi eliminazione').click();await page.waitForFunction(()=>lab.calls.filter(x=>x[0]==='prepareDelete').length===2);await btn('Annulla preparazione').click();await page.evaluate(()=>lab.release());await page.waitForFunction(()=>lab.calls.filter(x=>x[0]==='cancel').length===2);assert.equal((await calls()).filter(x=>x[0]==='confirmDelete').length,0)});
await test('cancel transport rejection remains safe and never becomes unhandled promise',async()=>{await mount({cancelError:true});await load();await compose();await btn('Rivedi SMS').click();await page.getByRole('dialog').getByRole('button',{name:'Annulla',exact:true}).click();await wait(100);assert.equal(await txt('Operazione annullata').isVisible(),true);assert.equal((await calls()).filter(x=>x[0]==='cancel').length,1);assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,0)});
await test('failed confirmation after actor change does not leak old actor details',async()=>{await mount({confirmDelay:true,confirmError:true});await load();await compose();await btn('Rivedi SMS').click();await page.getByRole('dialog').getByRole('checkbox').check();await btn('Invia SMS').click();await page.waitForFunction(()=>typeof lab.releaseConfirm==='function');await page.evaluate(()=>{lab.panel.hass={language:'it',user:{id:'next',is_admin:true}};lab.releaseConfirm()});await wait(100);assert.equal(await page.evaluate(()=>lab.panel._messages.size),0);assert.equal(await page.evaluate(()=>lab.panel._draft),null);assert.equal(await page.getByText('Synthetic body',{exact:true}).count(),0);assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,1)});
await test('confirmed delete negative report requires reload and no retry',async()=>{await mount({deleteResult:{status:'not_started',confirmed:0,uncertain:0,remaining:1}});await load();await txt('OLD_CANARY_2026').click();await btn('Rivedi eliminazione').click();await page.getByRole('dialog').getByRole('checkbox').check();await btn('Elimina definitivamente').click();await page.waitForFunction(()=>lab.panel._phase==='');assert.equal(await txt('Operazione non riuscita').isVisible(),true);assert.match(await page.locator("vz-sms-panel .workspace > .notice").first().innerText(),/Confermati: 0 · Incerti: 0 · Non tentati: 1/);assert.equal((await calls()).filter(x=>x[0]==='confirmDelete').length,1)});
await test('detached form submit events do not prepare new intents',async()=>{await mount();await load();await page.evaluate(()=>lab.oldSearch=lab.panel.shadowRoot.querySelector('form.search'));await compose();await page.evaluate(()=>lab.oldCompose=lab.panel.shadowRoot.querySelector('form.form'));await btn('Annulla').click();await page.evaluate(()=>{for(const f of [lab.oldSearch,lab.oldCompose])f.dispatchEvent(new Event('submit',{bubbles:true,cancelable:true}))});assert.equal((await calls()).length,1);assert.equal(await page.evaluate(()=>lab.panel._draft),null)});


await test('custom element tolerates repeated module load without replacing live panel',async()=>{await mount();await load();await page.evaluate(async()=>{let panelClass=customElements.get('vz-sms-panel'),hostClass=customElements.get('vz-sms-host');await import('/vz-sms-panel.js?duplicate');await import('/vz-sms-host.js?duplicate');if(customElements.get('vz-sms-panel')!==panelClass||customElements.get('vz-sms-host')!==hostClass)throw Error('class replaced')});assert.equal((await rows()).length,4);assert.equal((await calls()).length,1)});
await test('no principal or deadline is closed, focused fallback is safe after detach',async()=>{await mount();await page.evaluate(()=>{lab.panel.hass={language:'it',user:{is_admin:false}}});assert.equal(await txt('Accesso non disponibile').isVisible(),true);assert.equal(await page.evaluate(()=>lab.panel._remaining()),0);await page.evaluate(()=>{lab.panel.remove();lab.panel._focus('load','search')});assert.equal((await calls()).length,0)});
await test('wall clock advances while page still visible: no reload of expired register',async()=>{await mount();await load();await page.evaluate(()=>{const now=Date.now;try{Date.now=()=>now()+301000;lab.panel._load()}finally{Date.now=now}});assert.equal(await txt('Sessione scaduta').isVisible(),true);assert.equal((await rows()).length,0);assert.equal((await calls()).length,1);await load();assert.equal((await calls()).length,2)});
await test('browser lease callback early and stale generation after a new load',async()=>{await mount();await page.evaluate(()=>{let orig=window.setTimeout;lab.timers=[];window.setTimeout=(fn,ms,...a)=>{if(ms>200000)lab.timers.push(fn);return orig(fn,ms,...a)};lab.restoreTimer=()=>window.setTimeout=orig});await load();await page.evaluate(()=>{lab.timers[0]();if(lab.timers.length!==2)throw Error('early timer did not reschedule')});assert.equal((await rows()).length,4);await btn('Ricarica').click();await page.waitForFunction(()=>lab.panel._loaded);await page.evaluate(()=>{lab.timers[1]();lab.restoreTimer()});assert.equal((await rows()).length,4);assert.equal((await calls()).length,2)});
await test('wall clock expires as HA changes state, instantly hides previous messages',async()=>{await mount();await load();await page.evaluate(()=>{let now=Date.now;try{Date.now=()=>now()+301000;lab.panel.hass={...lab.panel.hass,themes:{darkMode:false}}}finally{Date.now=now}});assert.equal((await rows()).length,0);assert.equal(await txt('Sessione scaduta').isVisible(),true);assert.equal((await calls()).length,1)});
await test('tampered readonly reply address is rejected, no unintended recipient',async()=>{await mount();await load();await txt('OLD_CANARY_2026').click();await btn('Rispondi').click();await page.evaluate(()=>{let e=lab.panel.shadowRoot.querySelector('#vz-recipient');if(!e.readOnly)throw Error('reply recipient editable');e.value='+39000000002';e.dispatchEvent(new Event('input',{bubbles:true}))});await page.getByLabel('Messaggio',{exact:true}).fill('valid reply body');assert.equal(await btn('Rivedi SMS').isDisabled(),true);assert.equal(await page.getByText(/mittente non corrisponde/).isVisible(),true);await page.evaluate(()=>lab.panel._prepareSend());assert.equal((await calls()).filter(x=>x[0]==='prepareSend').length,0)});
await test('unknown reply and empty draft rejected even from stale command callback',async()=>{await mount();await load();await page.evaluate(()=>{lab.panel._compose('unknown');lab.panel._compose('missing');lab.panel._prepareSend()});assert.equal(await page.evaluate(()=>lab.panel._draft),null);assert.equal((await calls()).length,1);assert.equal(await page.evaluate(()=>lab.panel._draftErrors().body),'body_missing');assert.equal(await page.evaluate(()=>lab.panel._t(lab.panel._draftErrors().body)),'Messaggio mancante.')});
await test('stale preview detail cannot confirm altered message',async()=>{await mount();await load();await txt('OLD_CANARY_2026').click();await btn('Rivedi eliminazione').click();await page.getByRole('dialog').getByRole('checkbox').check();await page.evaluate(()=>{let m=lab.panel._messages.get('old');lab.panel._messages.set('old',{...m,text:'CHANGED'})});await btn('Elimina definitivamente').click();assert.equal(await txt('Conferma scaduta').isVisible(),true);assert.equal((await calls()).filter(x=>x[0]==='confirmDelete').length,0);assert.equal((await calls()).filter(x=>x[0]==='cancel').length,1)});
await test('closed dialog during send confirmation does not cancel or duplicate',async()=>{await mount({confirmDelay:true});await load();await compose();await btn('Rivedi SMS').click();await page.getByRole('dialog').getByRole('checkbox').check();await btn('Invia SMS').click();await page.waitForFunction(()=>typeof lab.releaseConfirm==='function');await page.evaluate(()=>{lab.panel.shadowRoot.querySelector('dialog').close();lab.panel._cancelDialog();lab.releaseConfirm()});await page.waitForFunction(()=>lab.panel._phase==='');assert.equal((await calls()).filter(x=>x[0]==='cancel').length,0);assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,1)});
await test('no pending operation: obsolete cancel and review callbacks are harmless',async()=>{await mount({previous:{status:'uncertain',confirmed:0,uncertain:1,remaining:0}});await load();await page.evaluate(()=>{lab.oldAck=[...lab.panel.shadowRoot.querySelectorAll('button')].find(x=>x.textContent==='Riabilita dopo verifica');lab.panel._cancelPreparation();lab.panel._cancelDialog();lab.panel._showConfirmation()});await btn('Ricarica').click();await page.waitForFunction(()=>lab.panel._loaded);await page.evaluate(()=>lab.oldAck.dispatchEvent(new MouseEvent('click',{bubbles:true})));assert.equal(await txt('Controllo del registro necessario').isVisible(),true);assert.equal(await btn('Nuovo SMS').isDisabled(),true)});
await test('delete-only disabled notice with send still authorized',async()=>{await mount({delete:false});await load();await page.getByText('Info e demo',{exact:false}).first().click();assert.equal(await page.getByText('Funzioni non abilitate: Eliminazione.',{exact:true}).isVisible(),true);assert.equal(await btn('Nuovo SMS').isDisabled(),false);assert.equal(await btn('Seleziona').isDisabled(),true)});


await test('native pre-upgrade property assignment preserves adapter identity and admin access',async()=>{const result=await page.evaluate(async()=>{let frame=document.createElement('iframe');document.querySelector('#mount').replaceChildren(frame);let w=frame.contentWindow;let d=w.document;let p=d.createElement('vz-sms-panel');let calls=0;let a={load:async()=>{calls++;return {readEnabled:true,manualEnabled:false,deleteEnabled:false,messages:[],expiresIn:300,previousDelete:null}},prepareSend:async()=>{},confirmSend:async()=>{},prepareDelete:async()=>{},confirmDelete:async()=>{}};let h={language:'it',user:{id:'preupgrade',is_admin:true}};p.adapter=a;p.hass=h;p.panel={};d.body.append(p);await w.eval('import('+JSON.stringify(location.origin+'/vz-sms-panel.js')+')');await p._load();let ok=p.adapter===a&&p.hass===h&&p._loaded&&calls===1;lab.frameCoverage=w.__coverage__;frame.remove();return ok});assert.equal(result,true)});
await test('focus fallback and empty modal focus trap survive absent targets',async()=>{await mount();await load();await page.evaluate(()=>{lab.panel._focus('missing','search');lab.panel._focus('missing')});assert.equal(await page.evaluate(()=>lab.panel.shadowRoot.activeElement?.type),'search');await compose();await btn('Rivedi SMS').click();await page.getByRole('dialog').waitFor();let prevented=await page.evaluate(()=>{let d=lab.panel.shadowRoot.querySelector('dialog');d.querySelectorAll('button,input,[tabindex="0"]').forEach(x=>{x.disabled=true;x.removeAttribute('tabindex')});let e=new KeyboardEvent('keydown',{key:'Tab',cancelable:true,bubbles:true});d.dispatchEvent(e);return e.defaultPrevented});assert.equal(prevented,true);await page.evaluate(()=>lab.panel._cancelDialog());assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,0)});
await test('load invalidation during render and rejection after revocation do not publish data',async()=>{await mount();await page.evaluate(()=>{let p=lab.panel,render=p._render;let first=true;p._render=function(){render.call(this);if(first){first=false;this.hass=null}};p._load();p._render=render});assert.equal((await calls()).length,0);await mount({loadDelay:true,loadError:true});await btn('Carica messaggi').click();await page.waitForFunction(()=>typeof lab.releaseLoad==='function');await page.evaluate(()=>{lab.panel.hass=null;lab.releaseLoad()});await wait(100);assert.equal((await rows()).length,0);assert.equal(await txt('Access unavailable').isVisible(),true)});
await test('stale search action and lease expiry during render fail closed',async()=>{const run=async(action)=>{await mount();await load();await page.evaluate(a=>{let p=lab.panel,original=p._render,now=Date.now,first=true;p._render=function(){original.call(this);if(first){first=false;Date.now=()=>now()+301000}};try{if(a==='search')p._applySearch();else if(a==='select')p._toggleSelection();else if(a==='filter')p.shadowRoot.querySelector('[data-focus="filter-incoming"]').click()}finally{p._render=original;Date.now=now}},action);assert.equal((await rows()).length,0);assert.equal((await calls()).length,1)};await run('search');await run('select');await run('filter');await page.evaluate(()=>lab.panel._applySearch());assert.equal((await calls()).length,1)});
await test('expiry while selecting a row cannot retain selection or leak content',async()=>{await mount();await load();await btn('Seleziona').click();await page.evaluate(()=>{let p=lab.panel,sync=p._syncSelection,now=Date.now,first=true;p._syncSelection=function(){sync.call(this);if(first){first=false;Date.now=()=>now()+301000}};try{p._setSelected('old',true)}finally{p._syncSelection=sync;Date.now=now}});assert.equal((await rows()).length,0);assert.equal(await page.evaluate(()=>lab.panel._selected.size),0);assert.equal((await calls()).length,1)});
await test('selection cap refuses disabled eleventh checkbox even with synthetic stale change event',async()=>{let messages=Array.from({length:11},(_,i)=>({key:'cap'+i,direction:'incoming',sender:'LAB',recipient:'',date:'2026-01-01',text:'Row '+i}));await mount({rows:messages});await load();await btn('Seleziona').click();for(let i=0;i<10;i++)await page.getByRole('checkbox').nth(i).check();await page.evaluate(()=>{let p=lab.panel,c=p.shadowRoot.querySelectorAll('input[type="checkbox"]')[10];if(!c.disabled)throw Error('eleventh checkbox not disabled');c.checked=true;c.dispatchEvent(new Event('change',{bubbles:true}))});assert.equal(await page.evaluate(()=>lab.panel._selected.size),10);assert.equal(await page.getByRole('checkbox').nth(10).isChecked(),false);assert.equal((await calls()).length,1)});
await test('prepare and confirm lease expires during synchronous rendering or status update',async()=>{await mount();await load();await compose();await page.evaluate(async()=>{let p=lab.panel,render=p._render,now=Date.now,first=true;p._render=function(){render.call(this);if(first){first=false;Date.now=()=>now()+301000}};try{await p._prepareSend()}finally{p._render=render;Date.now=now}});assert.equal((await calls()).filter(x=>x[0]==='prepareSend').length,0);await page.evaluate(()=>lab.panel._prepare('send',{recipient:'+39000000000',text:'stale',replyKey:null}));assert.equal((await calls()).length,1);await mount();await load();await compose();await btn('Rivedi SMS').click();await page.getByRole('dialog').getByRole('checkbox').check();await page.evaluate(async()=>{let p=lab.panel,old=p._announce,now=Date.now; p._announce=function(v){old.call(this,v);Date.now=()=>now()+301000};try{await p._confirm(p._pending,p.shadowRoot.querySelector('dialog input'),null)}finally{p._announce=old;Date.now=now}});assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,0);assert.equal((await rows()).length,0)});
await test('unrecognized send result never upgrades to known delivery and requires review',async()=>{await mount({confirmResult:{status:'vendor_unknown'}});await load();await compose();await btn('Rivedi SMS').click();await page.getByRole('dialog').getByRole('checkbox').check();await btn('Invia SMS').click();await page.waitForFunction(()=>lab.panel._phase==='');assert.equal(await txt('Esito incerto — controlla il registro').isVisible(),true);assert.equal(await btn('Nuovo SMS').isDisabled(),true);assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,1)});
await test('render failure after handed-off token cancels once, even if context changes',async()=>{for(const revoke of [false,true]){await mount();await load();await compose();await page.evaluate(async r=>{let p=lab.panel,render=p._render,first=true;p._render=function(){render.call(this);if(this._pending&&first){first=false;if(r)this.hass=null;throw Error('synthetic DOM failure')}};try{await p._prepareSend()}finally{p._render=render}},revoke);assert.equal((await calls()).filter(x=>x[0]==='cancel').length,1);assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,0)}});

await test('modal cleanup render exception cancels token exactly once',async()=>{await mount();await load();await compose();await page.evaluate(async()=>{let p=lab.panel,render=p._render;let failed=false;p.shadowRoot.querySelector('dialog').showModal=()=>{throw new DOMException('synthetic native failure','InvalidStateError')};p._render=function(){render.call(this);if(!failed && this._notice?.code==='confirmation_unavailable' && this.shadowRoot.textContent.includes('Impossibile aprire')){failed=true;throw Error('synthetic render cleanup failure')}};try{await p._prepareSend()}finally{p._render=render}if(!failed)throw Error('render fault not triggered')});assert.equal((await calls()).filter(x=>x[0]==='cancel').length,1);assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,0);assert.equal(await page.evaluate(()=>lab.panel._pending),null)});
await test('partial delete counts visible, uncertain operation remains blocked until review',async()=>{await mount({deleteResult:{status:'partial',confirmed:0,uncertain:1,remaining:0}});await load();await txt('OLD_CANARY_2026').click();await btn('Rivedi eliminazione').click();await page.getByRole('dialog').getByRole('checkbox').check();await btn('Elimina definitivamente').click();await page.waitForFunction(()=>lab.panel._phase==='');assert.match(await page.locator('vz-sms-panel .workspace > .notice').first().innerText(),/Incerti: 1/);assert.equal(await txt('Controllo del registro necessario').isVisible(),true);assert.equal(await btn('Nuovo SMS').isDisabled(),true);assert.equal((await calls()).filter(x=>x[0]==='confirmDelete').length,1)});
await test('legacy transition is informative and sending stays available',async()=>{await mount({transitionSeconds:125});await load();assert.equal(await page.locator('vz-sms-panel .workspace > .notice').getByText(/Quota temporanea di 5\/ora/).isVisible(),true);assert.equal(await btn('Nuovo SMS').isDisabled(),false);await mount({transitionSeconds:'invalid'});await load();assert.equal(await btn('Nuovo SMS').isDisabled(),false);await mount({transitionSeconds:125,hold:61,manual:false});await load();assert.equal(await page.locator('vz-sms-panel .workspace > .notice').getByText(/Quota temporanea di 5\/ora/).count(),0);assert.equal(await btn('Nuovo SMS').isDisabled(),true)});
await test('journal near capacity visible and full capacity blocks manual send',async()=>{await mount({journalWarning:'near'});await load();assert.equal(await page.locator('vz-sms-panel .workspace > .notice').first().getByText(/Registro vicino alla soglia/).isVisible(),true);assert.equal(await btn('Nuovo SMS').isDisabled(),false);await mount({journalWarning:'full',manual:false});await load();assert.equal(await page.locator('vz-sms-panel .workspace > .notice').first().getByText(/Registro pieno/).isVisible(),true);assert.equal(await btn('Nuovo SMS').isDisabled(),true);assert.equal(await btn('Seleziona').isDisabled(),false)});
await test('specific preflight reason stays visible with safe text and no automatic retry',async()=>{await mount({confirmResult:{status:'not_started',reason:'journal_full',message:'PRIVATE_CANARY'}});await load();await compose();await btn('Rivedi SMS').click();await page.getByRole('dialog').getByRole('checkbox').check();await btn('Invia SMS').click();await page.waitForFunction(()=>lab.panel._phase==='');assert.match(await page.locator('vz-sms-panel .workspace > .notice').first().innerText(),/Registro SMS pieno/);assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,1)});
await test('unknown direction filter is explicit, conditional and never grants deletion',async()=>{await mount();await load();const unknown=page.getByRole('button',{name:'Ignote · direzione sconosciuta',exact:true});assert.equal(await unknown.isVisible(),true);await unknown.click();assert.equal(await unknown.getAttribute('aria-pressed'),'true');assert.equal((await rows()).length,1);assert.match((await rows())[0],/UNKNOWN ENTRY/);await btn('Seleziona').click();assert.equal(await page.getByRole('checkbox').first().isDisabled(),true);await txt('UNKNOWN ENTRY').click();assert.equal(await btn('Rispondi').isDisabled(),true);assert.equal(await btn('Rivedi eliminazione').last().isDisabled(),true);assert.equal(await page.getByText(/numero internazionale/).isVisible(),true);assert.equal((await calls()).length,1);await mount({rows:[{key:'one',direction:'incoming',sender:'LAB',recipient:'',date:'2026-01-01',text:'Solo noto'}]});await load();assert.equal(await unknown.count(),0);assert.equal((await rows()).length,1)});
await test('compact cancellation at mobile width, dismiss restores focus and preserves selection',async()=>{await page.setViewportSize({width:320,height:568});try{await mount();await load();await btn('Seleziona').click();await page.getByRole('checkbox',{name:/Seleziona SMS 1:/}).check();await btn('Rivedi eliminazione').click();await page.getByRole('dialog').getByRole('button',{name:'Annulla',exact:true}).click();const n=panel().locator('.cancel-feedback');assert.equal(await n.isVisible(),true);assert.match(await n.innerText(),/Nessuna conferma inviata/);assert.equal(await page.getByRole('checkbox',{name:/Seleziona SMS 1:/}).isChecked(),true);const dim=await page.evaluate(()=>{let r=lab.panel.shadowRoot,notice=r.querySelector('.cancel-feedback'),selection=r.querySelector('.selection'),first=r.querySelector('.message-row');return {notice:notice.getBoundingClientRect().height,selection:selection.getBoundingClientRect().height,first:first.getBoundingClientRect().bottom,width:document.documentElement.scrollWidth,buttons:[...r.querySelectorAll('.filters button,.cancel-feedback button,.selection button')].map(e=>[e.getBoundingClientRect().width,e.getBoundingClientRect().height])}});assert.ok(dim.notice<=64,JSON.stringify(dim));assert.ok(dim.selection<=65,JSON.stringify(dim));assert.ok(dim.first<=568,JSON.stringify(dim));assert.equal(dim.width,320);assert.ok(dim.buttons.every(([w,h])=>w>=44&&h>=44));await page.getByRole('button',{name:'Chiudi notifica di annullamento'}).click();assert.equal(await n.count(),0);assert.equal(await page.getByRole('checkbox',{name:/Seleziona SMS 1:/}).isChecked(),true);assert.equal(await page.evaluate(()=>lab.panel.shadowRoot.activeElement?.dataset.focus),'select');assert.equal((await calls()).filter(x=>x[0]==='confirmDelete').length,0)}finally{await page.setViewportSize({width:390,height:844})}});

await test('wide theme fonts preserve compact selection, readable filters and safe cancellation',async()=>{
  for(const [width,height] of [[320,568],[390,844],[430,932]]){
    await page.setViewportSize({width,height});
    try{
      for(const dark of [true,false]){
        await mount({dark});
        // Supported HA theme font variable: exercise wider glyphs without changing product CSS.
        await page.evaluate(()=>lab.panel.style.setProperty('--paper-font-body1_-_font-family','monospace'));
        await load();
        await btn('Seleziona').click();
        await page.getByRole('checkbox',{name:/Seleziona SMS 1:/}).check();
        await btn('Rivedi eliminazione').click();
        await page.getByRole('dialog').getByRole('button',{name:'Annulla',exact:true}).click();
        const notice=panel().locator('.cancel-feedback');
        assert.equal(await notice.isVisible(),true);
        assert.match(await notice.innerText(),/Nessuna conferma inviata/);
        const metrics=await page.evaluate(()=>{
          const r=lab.panel.shadowRoot, sel=r.querySelector('.selection'), count=sel.querySelector('p');
          const whole=e=>e.scrollWidth<=e.clientWidth+1&&e.scrollHeight<=e.clientHeight+1;
          const targets=[...r.querySelectorAll('.filters button,.selection button,.cancel-feedback button')].map(e=>{
            const d=e.getBoundingClientRect();return [d.width,d.height,whole(e)]
          });
          const filterLines=[...r.querySelectorAll('.filters button')].map(e=>{
            const range=document.createRange();range.selectNodeContents(e);
            return new Set([...range.getClientRects()].filter(x=>x.width>1&&x.height>1).map(x=>Math.round(x.y))).size
          });
          return {notice:r.querySelector('.cancel-feedback').getBoundingClientRect().height,selection:sel.getBoundingClientRect().height,first:r.querySelector('.message-row').getBoundingClientRect().bottom,width:document.documentElement.scrollWidth,countWhole:whole(count),targets,filterLines}
        });
        assert.ok(metrics.notice<=64&&metrics.selection<=65&&metrics.first<=height&&metrics.width===width&&metrics.countWhole&&metrics.targets.every(([w,h,full])=>w>=44&&h>=44&&full)&&metrics.filterLines.every(n=>n===1),JSON.stringify(metrics));
        await page.getByRole('button',{name:'Chiudi notifica di annullamento'}).click();
        assert.equal(await notice.count(),0);
        assert.equal(await page.getByRole('checkbox',{name:/Seleziona SMS 1:/}).isChecked(),true);
        assert.equal(await page.evaluate(()=>lab.panel.shadowRoot.activeElement?.dataset.focus),'select');
        await page.getByRole('checkbox',{name:/Seleziona SMS 3:/}).check();
        await txt('Inviati').click();
        const hidden=panel().locator('.selection .small');
        assert.match(await hidden.innerText(),/1 fuori dai risultati/);
        assert.equal(await hidden.evaluate(e=>e.scrollWidth<=e.clientWidth+1&&e.scrollHeight<=e.clientHeight+1),true);
        assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
        assert.equal((await calls()).filter(x=>['confirmSend','confirmDelete'].includes(x[0])).length,0);
      }
    }finally{await page.setViewportSize({width:390,height:844})}
  }
});
await test('old cancel dismiss cannot hide a critical replacement or revive expired data',async()=>{const cancel=async()=>{await mount();await load();await compose();await btn('Rivedi SMS').click();await page.getByRole('dialog').getByRole('button',{name:'Annulla',exact:true}).click()};await cancel();await page.evaluate(()=>{let p=lab.panel,old=p.shadowRoot.querySelector('.cancel-feedback button');p._render();old.click()});assert.equal(await txt('Operazione annullata').isVisible(),true);await page.evaluate(()=>{let p=lab.panel,old=p.shadowRoot.querySelector('.cancel-feedback button');p._tell('uncertain','no_repeat','warning');old.click();p._render()});assert.equal(await txt('Esito incerto — controlla il registro').isVisible(),true);assert.equal(await page.getByRole('button',{name:'Chiudi notifica di annullamento'}).count(),0);await cancel();await page.evaluate(()=>{let p=lab.panel,old=p.shadowRoot.querySelector('.cancel-feedback button'),clock=Date.now;try{Date.now=()=>clock()+301000;old.click()}finally{Date.now=clock}});assert.equal(await page.evaluate(()=>lab.panel._messages.size),0);assert.equal(await page.evaluate(()=>lab.panel._draft),null);assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,0)});
await test('short view fills viewport and multi deletion instruction remains visible before scrolling',async()=>{await page.setViewportSize({width:320,height:568});try{await mount({rows:[]});await load();const dimensions=await panel().locator('.shell').evaluate(e=>({height:e.getBoundingClientRect().height,viewport:innerHeight}));assert.ok(dimensions.height>=dimensions.viewport);await mount();await load();await btn('Seleziona').click();await page.getByRole('checkbox',{name:/Seleziona SMS 1:/}).check();await page.getByRole('checkbox',{name:/Seleziona SMS 2:/}).check();await btn('Rivedi eliminazione').click();const dlg=page.getByRole('dialog');const instruction=dlg.getByText(/Scorri l’anteprima e verifica ogni SMS/);const geometry=()=>instruction.evaluate(e=>{let r=e.getBoundingClientRect(),d=e.closest('dialog').getBoundingClientRect();return {top:r.top,bottom:r.bottom,dialogTop:d.top,dialogBottom:d.bottom,viewport:innerHeight}});const assertInView=async()=>{let x=await geometry();assert.ok(x.top>=Math.max(0,x.dialogTop)&&x.bottom<=Math.min(x.dialogBottom,x.viewport),JSON.stringify(x))};await assertInView();assert.equal(await dlg.locator('article').count(),2);assert.equal(await btn('Elimina definitivamente').isDisabled(),true);const d=await dlg.locator('.dialog-content').evaluate(e=>({height:e.clientHeight,scroll:e.scrollHeight}));assert.ok(d.scroll>d.height);await dlg.locator('.dialog-content').evaluate(e=>e.scrollTop=e.scrollHeight);assert.ok(await dlg.locator('.dialog-content').evaluate(e=>e.scrollTop>0));await assertInView();await dlg.getByRole('button',{name:'Annulla',exact:true}).click();assert.equal((await calls()).filter(x=>x[0]==='confirmDelete').length,0)}finally{await page.setViewportSize({width:390,height:844})}});
await test('same millisecond ISO chronology preserves microseconds and nanoseconds across offsets',async()=>{const make=(key,date,text=key)=>({key,direction:'incoming',sender:'LAB',recipient:'',date,text});const long='LONG_CANARY_'+('x'.repeat(240));await mount({rows:[make('older fractional','2026-12-31T17:09:45.123001Z'),make('middle fractional','2026-12-31T17:09:45.123456Z',long),make('earlier nanos','2026-12-31T17:09:45.123456788Z'),make('latest nanos','2026-12-31T18:09:45.123456789+01:00'),make('same instant tie','2026-12-31T17:09:45.123456789Z'),make('next millisecond','2026-12-31T17:09:45.124Z'),make('latest micros','2026-12-31T17:09:45.123457Z')]});await load();const r=await rows();assert.match(r[0],/next millisecond/);assert.match(r[1],/latest micros/);assert.match(r[2],/latest nanos/);assert.match(r[3],/same instant tie/);assert.match(r[4],/earlier nanos/);assert.match(r[5],/LONG_CANARY_/);assert.match(r[6],/older fractional/);await page.setViewportSize({width:320,height:568});try{await page.getByText(long,{exact:true}).click();assert.equal(await panel().locator('.message-body').innerText(),long);const dim=await panel().locator('.message-body').evaluate(e=>({scroll:e.scrollWidth,client:e.clientWidth}));assert.equal(dim.scroll,dim.client);assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),320)}finally{await page.setViewportSize({width:390,height:844})}});
const warning = panel().locator('#register-warning');
const unknownName = 'Ignote · direzione sconosciuta';
async function checkMobileWarning(reason, width) {
  assert.equal(await warning.isVisible(),true);
  assert.match(await warning.innerText(),reason);
  assert.equal(await warning.locator('button').count(),0);
  assert.equal(await btn('Nuovo SMS').getAttribute('aria-describedby'),'register-warning');
  const metrics = await warning.evaluate(node=>{
    function luminance(rgb) {
      const [r,g,b] = rgb.match(/[0-9]+/g).map(n=>Number(n)/255)
        .map(v=>v<=0.04045 ? v/12.92 : ((v+0.055)/1.055)**2.4);
      return 0.2126*r + 0.7152*g + 0.0722*b;
    }
    const bg = luminance(getComputedStyle(node).backgroundColor);
    const ratios = [...node.querySelectorAll('p')].map(p=>{
      const fg = luminance(getComputedStyle(p).color);
      return (Math.max(fg,bg)+0.05)/(Math.min(fg,bg)+0.05);
    });
    const rect = node.getBoundingClientRect();
    return {ratios,left:rect.left,right:rect.right,overflow:node.scrollWidth-node.clientWidth,
      pageWidth:document.documentElement.scrollWidth};
  });
  assert.ok(metrics.ratios.length===2 && metrics.ratios.every(r=>r>=4.5),JSON.stringify(metrics));
  assert.ok(metrics.left>=0 && metrics.right<=width && metrics.overflow===0,JSON.stringify(metrics));
  assert.equal(metrics.pageWidth,width);
}

for (const width of [320,390]) {
  const size = {width,height:width===320 ? 568 : 844};
  for (const [name,opts,reason] of [
    ['full',{journalWarning:'full',manual:false},/Registro pieno .*100 SMS.*Invio bloccato/],
    ['near',{journalWarning:'near',manual:true},/Registro vicino alla soglia .*100 SMS.*90/],
    ['clock hold',{hold:125,manual:false},/Invio sospeso: attesa prudenziale 3 min/],
    ['quota unavailable',{quotaUnavailable:true,manual:false},/Quota invio non verificabile: invio bloccato/]
  ]) {
    await test(name+' survives cancelled preview until clean reload at '+width,async()=>{
      await page.setViewportSize(size);
      await mount({...opts,dark:width===320});
      const count = name==='full' ? 100 : name==='near' ? 90 : 4;
      await page.evaluate(total=>{
        while (lab.rows.length<total) {
          lab.rows.push({...lab.rows[0],key:'extra-'+lab.rows.length,text:'SMS '+lab.rows.length});
        }
      },count);
      await load();
      assert.equal((await rows()).length,count);
      assert.match(await panel().locator('[role=status]').first().textContent(),reason);
      await checkMobileWarning(reason,width);
      const unknown = btn(unknownName);
      assert.equal(await unknown.innerText(),'Ignote');
      const box = await unknown.boundingBox();
      assert.ok(box.width>=44 && box.height>=44);
      await btn('Seleziona').click();
      const selected = page.getByRole('checkbox',{name:/Seleziona SMS 1:/});
      await selected.check();
      await checkMobileWarning(reason,width);
      await btn('Rivedi eliminazione').click();
      await page.getByRole('dialog').getByRole('button',{name:'Annulla',exact:true}).click();
      await checkMobileWarning(reason,width);
      assert.equal(await btn('Nuovo SMS').isEnabled(),opts.manual);
      await btn('Chiudi notifica di annullamento').click();
      assert.equal(await selected.isChecked(),true);
      assert.equal(await page.evaluate(()=>lab.panel.shadowRoot.activeElement.dataset.focus),'select');
      await checkMobileWarning(reason,width);
      await page.evaluate(()=>{
        lab.rows = lab.rows.slice(0,4);
        Object.assign(lab.opts,{loadDelay:true,manual:true,journalWarning:'none',hold:0,quotaUnavailable:false});
      });
      await btn('Ricarica').click();
      assert.equal(await warning.count(),0);
      await page.evaluate(()=>lab.releaseLoad());
      await page.waitForFunction(()=>lab.panel._loaded);
      assert.equal((await rows()).length,4);
      assert.equal(await warning.count(),0);
      assert.equal(await btn('Nuovo SMS').getAttribute('aria-describedby'),null);
      assert.equal(await btn('Nuovo SMS').isEnabled(),true);
      assert.deepEqual((await calls()).map(c=>c[0]),['load','prepareDelete','cancel','load']);
    });
  }
  await test('combined warnings expire on TTL, revocation and actor change at '+width,async()=>{
    await page.setViewportSize(size);
    for (const transition of ['ttl','revoke','actor']) {
      await mount({manual:false,journalWarning:'full',quotaUnavailable:true,hold:125,ttl:transition==='ttl'?1:300});
      await load();
      await checkMobileWarning(/Registro pieno.*attesa prudenziale.*Quota invio/,width);
      if (transition==='ttl') await txt('Sessione scaduta').waitFor({timeout:3500});
      else await page.evaluate(t=>{lab.panel.hass={language:'it',user:{id:t==='actor'?'other':'test',is_admin:t==='actor'}}},transition);
      assert.equal(await warning.count(),0);
      assert.doesNotMatch(await panel().evaluate(p=>p.shadowRoot.textContent),/Registro pieno|attesa prudenziale|Quota invio|CANARY/);
      assert.deepEqual(await calls(),[['load']]);
    }
  });
  await test('host load accepts only exact capacity code and clears data at '+width,async()=>{
    await page.setViewportSize(size);
    for (const code of ['sms_capacity_exceeded','sms_capacity_exceeded ',undefined]) {
      await page.evaluate(()=>lab.mountHost());
      await page.waitForFunction(()=>lab.host.view._loaded);
      await txt('OLD_CANARY_2026').click();
      await page.evaluate(c=>{
        lab.hass.callWS=async d=>{
          lab.calls.push(['ws',d.type]);
          throw {code:c,message:'sms_capacity_exceeded RAW_CANARY',error:'PRIVATE_ERROR'};
        };
      },code);
      await btn('Ricarica').click();
      const notice = panel().locator('.workspace > .notice.warning');
      assert.match(await notice.innerText(),/Caricamento non riuscito/);
      if (code==='sms_capacity_exceeded') {
        assert.match(await notice.innerText(),/supera i 100 SMS.*interfaccia nativa del FRITZ!Box.*ricarica il registro/);
      } else {
        assert.match(await notice.innerText(),/Nessun dato aggiornato/);
        assert.doesNotMatch(await notice.innerText(),/FRITZ/);
      }
      assert.doesNotMatch(await panel().evaluate(p=>p.shadowRoot.textContent),/CANARY|PRIVATE_ERROR|sms_capacity_exceeded/);
      assert.deepEqual(await page.evaluate(()=>{
        const p=lab.host.view;
        return [p._loaded,p._messages.size,p._selected.size,p._activeKey,p._draft,p.shadowRoot.activeElement.dataset.focus];
      }),[false,0,0,null,null,'load']);
      assert.equal(await btn('Nuovo SMS').isDisabled(),true);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
      assert.deepEqual(await calls(),Array(2).fill(['ws','vz_fritz_sms/panel_load']));
    }
  });
}
await test('locale preference, fallback and catalog interpolation',async()=>{
  const result=await page.evaluate(async()=>{
    const {resolveLocale,translate,formatNumber,pluralKey}=await import('/vz-sms-i18n.js');
    return [
      resolveLocale({locale:{language:'it-CH'},language:'en'}),
      resolveLocale({locale:{language:'de-DE'},language:'it'}),
      resolveLocale({language:'IT-it'}),resolveLocale({}),
      translate('it','missing_key'),translate('en','missing_key'),
      translate('en','selection_label',{index:1,direction:'Received',peer:'<CANARY>',date:'raw',snippet:'{index}'}),
      formatNumber('it',12345),pluralKey('en',1,'messages'),pluralKey('en',2,'messages')
    ];
  });
  assert.deepEqual(result,['it','en','it','en','Testo non disponibile','Text unavailable','Select SMS 1: Received, <CANARY>, raw, {index}','12.345','messages_one','messages_other']);
});
await test('runtime language change preserves draft and lease, revokes unread consent',async()=>{
  await mount();await load();
  const lease=await page.evaluate(()=>lab.panel._deadline);
  await page.evaluate(()=>lab.panel.hass={...lab.panel.hass,language:'en'});
  assert.equal(await btn('New SMS').isEnabled(),true);
  assert.equal(await page.evaluate(()=>lab.panel._messages.size),4);
  assert.deepEqual(await page.evaluate(()=>lab.panel._deadline),lease);
  await page.evaluate(()=>lab.panel.hass={...lab.panel.hass,language:'it'});
  await compose();await btn('Rivedi SMS').click();
  await page.getByRole('dialog').getByRole('checkbox').check();
  const before=await page.evaluate(()=>({deadline:lab.panel._deadline,rows:[...lab.panel._messages],draft:{...lab.panel._draft}}));
  await page.evaluate(()=>lab.panel.hass={...lab.panel.hass,locale:{language:'en-GB'}});
  assert.equal(await panel().getAttribute('lang'),'en');
  assert.equal(await page.getByRole('dialog').count(),0);
  assert.equal(await btn('Review SMS').isEnabled(),true);
  assert.equal(await page.getByLabel('Message',{exact:true}).inputValue(),'Synthetic body');
  assert.deepEqual(await page.evaluate(()=>({deadline:lab.panel._deadline,rows:[...lab.panel._messages],draft:{...lab.panel._draft}})),before);
  assert.equal((await calls()).filter(x=>x[0]==='cancel').length,1);
  await btn('Review SMS').click();await page.getByRole('dialog').waitFor();
  assert.equal(await btn('Send SMS').isDisabled(),true);
  await page.evaluate(()=>{const now=Date.now;try{Date.now=()=>now()+301000;lab.panel.hass={...lab.panel.hass,locale:{language:'it-CH'}}}finally{Date.now=now}});
  assert.equal(await txt('Sessione scaduta').isVisible(),true);
  assert.equal(await page.evaluate(()=>lab.panel._messages.size),0);
  await page.evaluate(()=>lab.panel.hass={...lab.panel.hass,locale:{language:'de'}});
  assert.equal(await txt('Session expired').isVisible(),true);
  assert.equal(await page.evaluate(()=>lab.panel._draft),null);
  assert.equal((await calls()).filter(x=>x[0].startsWith('confirm')).length,0);
});
await test('locale change during confirmation preserves exactly once and localizes terminal outcome',async()=>{
  await mount({confirmDelay:true,confirmResult:{status:'not_started',message:'<img src=x onerror=alert(1)> PRIVATE_CANARY'}});
  await load();await compose();await btn('Rivedi SMS').click();await page.getByRole('dialog').getByRole('checkbox').check();await btn('Invia SMS').click();
  await page.waitForFunction(()=>lab.releaseConfirm);
  await page.evaluate(()=>lab.panel.hass={...lab.panel.hass,language:'en'});
  assert.equal(await page.getByRole('dialog').getByText('Confirming…').isVisible(),true);
  await page.evaluate(()=>lab.releaseConfirm());
  await page.waitForFunction(()=>lab.panel._phase==='');
  assert.equal(await txt('Sending not started. Check permissions and quota.').isVisible(),true);
  assert.doesNotMatch(await panel().evaluate(p=>p.shadowRoot.textContent),/PRIVATE_CANARY/);
  assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,1);
});
await test('unknown server failure text never enters localized surface',async()=>{
  await mount({confirmResult:{status:'failed',message:'PRIVATE_RAW_CANARY <script>'}});
  await load();await compose();await btn('Rivedi SMS').click();
  await page.getByRole('dialog').getByRole('checkbox').check();await btn('Invia SMS').click();
  await page.waitForFunction(()=>lab.panel._phase==='');
  assert.equal(await txt('Il server ha restituito un esito negativo.').isVisible(),true);
  assert.doesNotMatch(await panel().evaluate(p=>p.shadowRoot.textContent),/PRIVATE_RAW_CANARY/);
  assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,1);
});
await test('locale change during preparation cancels late token',async()=>{
  await mount({delay:true});await load();await compose();await btn('Rivedi SMS').click();
  await page.waitForFunction(()=>lab.release);
  await page.evaluate(()=>{lab.panel.hass={...lab.panel.hass,language:'en'};lab.release()});
  await page.waitForFunction(()=>lab.calls.some(x=>x[0]==='cancel'));
  assert.equal(await txt('Preparation cancelled').isVisible(),true);
  assert.equal(await page.getByRole('dialog').count(),0);
  assert.equal((await calls()).filter(x=>x[0].startsWith('confirm')).length,0);
});
await test('warning and previous changed register follow locale with no reload',async()=>{
  await mount({journalWarning:'near',hold:125,quotaUnavailable:true,previous:{status:'changed',confirmed:0,uncertain:0,remaining:2}});
  await load();
  await page.evaluate(()=>lab.panel.hass={...lab.panel.hass,locale:{language:'en'}});
  assert.match(await panel().locator('#register-warning').innerText(),/precautionary wait 3 min/);
  await txt('Info and demo').click();
  assert.match(await panel().locator('.aux-content').innerText(),/register changed/);
  assert.deepEqual(await calls(),[['load']]);
});
await test('host demo language follows HA without replacing view or service call',async()=>{
  await page.evaluate(()=>{lab.mountHost();lab.oldView=lab.host.view;lab.host.hass={...lab.hass,locale:{language:'en'}}});
  await txt('Info and demo').click();
  assert.equal(await page.getByRole('switch',{name:'Activate siren'}).isVisible(),true);
  assert.equal(await page.evaluate(()=>lab.oldView===lab.host.view),true);
  assert.deepEqual(await calls(),[['ws','vz_fritz_sms/panel_load']]);
});
async function assertPseudoSurface(demo=false){
  const violations=await page.evaluate(demo=>{
    const root=demo?lab.host.demo:lab.panel.shadowRoot;
    const values=new Set((lab.rows??[]).flatMap(row=>[row.sender,row.recipient,row.date,row.text]));
    values.add('SYNTHETIC {index} <tag>');values.add('+39000000000');
    const invalid=[];
    const acceptable=value=>!value.trim()||/^[\s—·.,:!?0-9]+$/u.test(value)||values.has(value)||value==='SMS'||/⟦[^⟧]*⟧/u.test(value);
    const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);
    while(walker.nextNode()){
      const node=walker.currentNode, parent=node.parentElement;
      if(!parent||parent.closest('style,script')||!parent.getClientRects().length)continue;
      if(parent.classList.contains('date'))continue; // Date data formatted by Intl, not a catalog label.
      if(!acceptable(node.textContent))invalid.push(node.textContent);
    }
    for(const element of [root,...root.querySelectorAll('[aria-label],[aria-description],[aria-valuetext],[placeholder],[title]')]){
      if(!element.getAttribute)continue;
      for(const attr of ['aria-label','aria-description','aria-valuetext','placeholder','title']){
        const value=element.getAttribute(attr);if(value&&!acceptable(value))invalid.push(attr+': '+value);
      }
    }
    return invalid;
  },demo);
  assert.deepEqual(violations,[]);
}
await test('synthetic render matrix IT EN fallback pseudo with font stress',async()=>{
  const screenshots=path.join(dir,'i18n-synthetic');fs.mkdirSync(screenshots,{recursive:true});
  for(const [width,height] of [[320,568],[390,844],[1280,900]]) {
    await page.setViewportSize({width,height});
    for(const dark of [true,false]) for(const language of ['it-CH','en','de','pseudo-test']) {
      const pseudo=language==='pseudo-test';
      await mount({dark,language:pseudo?'en':language});
      if(pseudo) await page.evaluate(async()=>{
        const {catalogs}=await import('/vz-sms-i18n.js');
        const panel=lab.panel;
        // Test harness only. Expand template before interpolation, never transform data.
        panel._t=(key,params={})=>{
          const template=catalogs.en[key];
          assertTemplate(template);
          return '⟦'+template.replace(/\{(\w+)\}|[aeiou]/gi,(match,name)=>name ? String(params[name]) : ({a:'áá',e:'éé',i:'íí',o:'óó',u:'úú'}[match.toLowerCase()]))+'⟧';
        };
        function assertTemplate(value){if(typeof value!=='string')throw Error('Missing pseudo template');}
        panel._render();
      });
      await page.evaluate(()=>lab.panel.style.setProperty('--paper-font-body1_-_font-family','Verdana, sans-serif'));
      await page.evaluate(()=>lab.panel._load());
      await page.waitForFunction(()=>lab.panel._loaded);
      assert.equal(await panel().getAttribute('lang'),language==='it-CH'?'it':'en');
      assert.equal(await txt('OLD_CANARY_2026').isVisible(),true);
      assert.equal(await txt('not date').isVisible(),true);
      if(pseudo){assert.match(await panel().locator('h1').textContent(),/⟦.*[áéíóú].*⟧/);await assertPseudoSurface();}
      const geometry=await panel().evaluate(p=>{
        const shell=p.shadowRoot.querySelector('.shell');
        return {overflow:shell.scrollWidth-shell.clientWidth,targets:[...p.shadowRoot.querySelectorAll('button')].filter(b=>b.getClientRects().length).every(b=>b.getBoundingClientRect().height>=44&&b.getBoundingClientRect().width>=44)};
      });
      assert.ok(geometry.overflow<=1,JSON.stringify({width,language,geometry}));
      assert.equal(geometry.targets,true);
      await page.screenshot({path:path.join(screenshots,width+'-'+language+'-'+dark+'.png')});
      assert.deepEqual(await calls(),[['load']]);
      await panel().locator('[data-focus=new]').click();
      await panel().locator('#vz-recipient').fill('+39000000000');
      await panel().locator('#vz-body').fill('SYNTHETIC {index} <tag>');
      if(pseudo)await assertPseudoSurface();
      await page.screenshot({path:path.join(screenshots,width+'-'+language+'-'+dark+'-compose.png')});
      await panel().locator('[data-focus=prepare-send]').click();
      const dlg=page.getByRole('dialog');await dlg.waitFor();
      assert.equal(await dlg.locator('.message-body').textContent(),'SYNTHETIC {index} <tag>');
      assert.equal(await dlg.getByRole('checkbox').isChecked(),false);
      assert.equal(await dlg.locator('.dialog-actions button').last().isDisabled(),true);
      assert.equal(await dlg.evaluate(d=>d.scrollWidth<=d.clientWidth+1),true);
      if(pseudo)await assertPseudoSurface();
      await page.screenshot({path:path.join(screenshots,width+'-'+language+'-'+dark+'-modal.png')});
      await dlg.locator('[data-focus=dialog-cancel]').click();
      await panel().locator('[data-focus=back]').click();
      await txt('OLD_CANARY_2026').click();
      await panel().locator('[data-focus=delete-one]').click();
      await dlg.waitFor();
      assert.equal(await dlg.locator('.message-body').textContent(),'OLD_CANARY_2026');
      assert.equal(await dlg.getByRole('checkbox').isChecked(),false);
      assert.equal(await dlg.locator('.dialog-actions button').last().isDisabled(),true);
      assert.equal(await dlg.evaluate(d=>d.scrollWidth<=d.clientWidth+1),true);
      if(pseudo)await assertPseudoSurface();
      await page.screenshot({path:path.join(screenshots,width+'-'+language+'-'+dark+'-delete.png')});
      await dlg.locator('[data-focus=dialog-cancel]').click();
      assert.equal((await calls()).filter(x=>x[0].startsWith('confirm')).length,0);
    }
  }
});
await test('preflight codes are localized and arbitrary reason or historical message is ignored',async()=>{
  for(const [reason,key] of [
    ['auth','preflight_auth'],['journal_full','preflight_journal_full'],
    ['journal_unavailable','preflight_journal_unavailable'],['journal_unreadable','preflight_journal_unreadable'],
    ['connection','preflight_connection'],['quota','preflight_quota'],['quota_store','preflight_quota_store'],
    ['clock_hold','preflight_clock_hold'],['previous_changed','preflight_previous_changed'],
    ['session_margin','preflight_session_margin'],['session_margin_reserved','preflight_session_margin_reserved'],
    ['reply_changed','preflight_reply_changed'],['block_time','preflight_block_time'],
    ['login_confirmation_required','preflight_login_confirmation_required'],
    ['__proto__','not_started'],['PRIVATE_CANARY','not_started'],[undefined,'not_started']
  ]){
    await mount({confirmResult:{status:'not_started',reason,message:'Registro SMS pieno o oltre la soglia prudenziale di 100: invio bloccato'}});
    await load();await compose();await btn('Rivedi SMS').click();
    await page.getByRole('dialog').getByRole('checkbox').check();await btn('Invia SMS').click();
    await page.waitForFunction(()=>lab.panel._phase==='');
    const expected=await page.evaluate(async key=>(await import('/vz-sms-i18n.js')).catalogs.it[key].replace('{wait_seconds}','—'),key);
    assert.equal(await txt(expected).isVisible(),true);
    await page.evaluate(()=>lab.panel.hass={...lab.panel.hass,language:'en'});
    const english=await page.evaluate(async key=>(await import('/vz-sms-i18n.js')).catalogs.en[key].replace('{wait_seconds}','—'),key);
    assert.equal(await txt(english).isVisible(),true);
    assert.doesNotMatch(await panel().locator('.workspace > .notice').first().innerText(),/Registro SMS pieno|PRIVATE_CANARY/);
    assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,1);
  }
});
await test('store availability and interrupted deletion differ; numeric quota wait is bounded',async()=>{
  for(const [status,label] of [['store_unavailable','registro esiti non disponibile'],['unavailable','operazione interrotta']]){
    await mount({previous:{status,confirmed:null,uncertain:null,remaining:null},delete:status!=='store_unavailable'});
    await load();await page.getByText('Info e demo',{exact:false}).first().click();
    assert.equal(await page.getByText('Stato: '+label,{exact:false}).isVisible(),true);
    if(status==='store_unavailable')assert.equal(await btn('Seleziona').isDisabled(),true);
    await mount({deleteResult:{status,confirmed:0,uncertain:0,remaining:1}});
    await load();await txt('OLD_CANARY_2026').click();await btn('Rivedi eliminazione').click();
    await page.getByRole('dialog').getByRole('checkbox').check();await btn('Elimina definitivamente').click();
    await page.waitForFunction(()=>lab.panel._phase==='');
    assert.match(await panel().locator('.workspace > .notice').first().innerText(),new RegExp(label));
    assert.equal((await calls()).filter(x=>x[0]==='confirmDelete').length,1);
  }
  for(const [waitSeconds,expected] of [[17,'17'],[0,'—'],[90000,'—'],['17','—']]){
    await mount({confirmResult:{status:'not_started',reason:'quota',waitSeconds}});
    await load();await compose();await btn('Rivedi SMS').click();
    await page.getByRole('dialog').getByRole('checkbox').check();await btn('Invia SMS').click();
    await page.waitForFunction(()=>lab.panel._phase==='');
    const notice=panel().locator('.workspace > .notice').first();
    assert.match(await notice.innerText(),new RegExp('ignota\\): '+expected+'\\.'));
    await page.evaluate(()=>lab.panel.hass={...lab.panel.hass,language:'en'});
    assert.match(await notice.innerText(),new RegExp('unknown\\): '+expected+'\\.'));
    assert.equal((await calls()).filter(x=>x[0]==='confirmSend').length,1);
  }
});
await test('control replacement metadata is translated without changing SMS or authorizing deletion',async()=>{
  const text='SYNTHETIC � <tag>';
  await mount({rows:[{key:'synthetic',direction:'incoming',sender:'LAB',recipient:'',date:'2026-01-01',text,controlsReplaced:true}]});
  await load();
  assert.equal(await txt('Caratteri di controllo o formato sostituiti').isVisible(),true);
  await txt(text).click();
  assert.equal(await panel().locator('.message-body').textContent(),text);
  await page.evaluate(()=>lab.panel.hass={...lab.panel.hass,language:'en'});
  assert.equal(await txt('Control or formatting characters replaced').last().isVisible(),true);
  await panel().locator('[data-focus=delete-one]').click();
  const dlg=page.getByRole('dialog');await dlg.waitFor();
  assert.equal(await dlg.getByText('Control or formatting characters replaced').isVisible(),true);
  assert.equal(await dlg.locator('.message-body').textContent(),text);
  assert.equal(await dlg.getByRole('checkbox').isChecked(),false);
  assert.equal((await calls()).filter(x=>x[0].startsWith('confirm')).length,0);
  await dlg.locator('[data-focus=dialog-cancel]').click();
});
await test('localized dates preserve exact source in deletion preview and reject malformed metadata',async()=>{
  const data=[
    {key:'iso',direction:'incoming',sender:'LAB',recipient:'',date:'2026-01-15T12:34:56.123+00:00',text:'ISO_CANARY',controlsReplaced:false},
    {key:'civil',direction:'incoming',sender:'LAB',recipient:'',date:'15/01/2026 10:11:12',text:'CIVIL_CANARY'},
    {key:'date',direction:'incoming',sender:'LAB',recipient:'',date:'2026-01-15',text:'DATE_CANARY'},
    {key:'empty',direction:'incoming',sender:'LAB',recipient:'',date:'',text:'EMPTY_DATE_CANARY'}
  ];
  await mount({rows:data});await load();
  const dates=()=>panel().locator('.message-row .date').allTextContents();
  assert.ok((await dates()).slice(0,3).every(value=>/gen/i.test(value)));
  assert.match((await dates())[0],/15 gen/i);
  await page.evaluate(()=>lab.panel.hass={...lab.panel.hass,language:'en'});
  assert.ok((await dates()).slice(0,3).every(value=>/Jan/i.test(value)));
  for(const [body,date] of [['ISO_CANARY',data[0].date],['EMPTY_DATE_CANARY',null]]){
    await txt(body).click();await panel().locator('[data-focus=delete-one]').click();
    const dlg=page.getByRole('dialog');await dlg.waitFor();
    if(date)assert.equal(await dlg.getByText(date,{exact:true}).isVisible(),true);
    else assert.equal(await dlg.getByText(await page.evaluate(async()=> (await import('/vz-sms-i18n.js')).catalogs.en.date_missing),{exact:true}).isVisible(),true);
    assert.equal(await dlg.getByRole('checkbox').isChecked(),false);
    await dlg.locator('[data-focus=dialog-cancel]').click();
    await panel().locator('[data-focus=back]').click();
  }
  assert.equal((await calls()).filter(x=>x[0].startsWith('confirm')).length,0);
  await mount({rows:[{...data[0],controlsReplaced:'true'}]});
  await btn('Carica messaggi').click();
  await page.waitForFunction(()=>lab.panel._phase==='');
  assert.equal(await rows().then(r=>r.length),0);
});
await test('demo status does not rewrite on repeated HA updates and revocation is safe',async()=>{
  await page.evaluate(()=>lab.mountHost());
  await page.getByText('Info e demo',{exact:false}).first().click();
  await page.getByRole('switch',{name:'Attiva sirena'}).click();
  await page.waitForFunction(()=>lab.host.demo.querySelector('.demo-status').dataset.code==='demo_on_done');
  const changes=await page.evaluate(async()=>{
    const status=lab.host.demo.querySelector('.demo-status');
    let mutations=0;const observer=new MutationObserver(records=>mutations+=records.length);
    observer.observe(status,{childList:true,characterData:true,subtree:true});
    lab.host.hass={...lab.hass};lab.host.hass={...lab.hass};
    await Promise.resolve();observer.disconnect();return mutations;
  });
  assert.equal(changes,0);
  await page.evaluate(async()=>{
    const {catalogs}=await import("/vz-sms-i18n.js");
    lab.host._t=key=>"⟦"+catalogs.en[key]+"⟧";lab.host.updateDemo();
  });
  await assertPseudoSurface(true);
  await page.evaluate(()=>{delete lab.host._t;lab.host.updateDemo()});
  await page.evaluate(()=>{
    lab.hass.callService=()=>new Promise(resolve=>lab.releaseDemo=resolve);
    lab.host.hass=lab.hass;
  });
  await page.getByRole('switch',{name:'Disattiva sirena'}).click();
  await page.waitForFunction(()=>lab.releaseDemo);
  await page.evaluate(()=>{lab.host.hass={...lab.hass,user:{id:'test',is_admin:false}};lab.releaseDemo()});
  await page.waitForFunction(()=>!lab.host.demoBusy);
  assert.equal(await page.evaluate(()=>lab.host.view===null&&lab.host.demo===null),true);
});
const map=createCoverageMap(JSON.parse(fs.readFileSync(path.join(dir,'coverage-zero.json'))));
const frameCoverage=await page.evaluate(()=>lab.frameCoverage||null);if(frameCoverage)map.merge(frameCoverage);map.merge(await page.evaluate(()=>window.__coverage__||{}));for(const cov of timezoneCoverage)map.merge(cov);const summary=map.getCoverageSummary().data;fs.writeFileSync(path.join(dir,partial?'partial-coverage.json':'functional-coverage.json'),JSON.stringify(map.toJSON(),null,2));fs.writeFileSync(path.join(dir,partial?'partial-results.json':'functional-results.json'),JSON.stringify({partial,browserVersion,results,errors,summary},null,2));console.log(JSON.stringify({pass:results.filter(x=>x.pass).length,fail:results.filter(x=>!x.pass).length,errors,summary}));await browser.close();server.close();if(!results.length||results.some(x=>!x.pass)||errors.length||(!partial&&['statements','functions','branches','lines'].some(k=>summary[k].covered!==summary[k].total)))process.exitCode=1;
