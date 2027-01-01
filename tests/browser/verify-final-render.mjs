import {spawn} from 'node:child_process';
import {promises as fs} from 'node:fs';
import path from 'node:path'; import os from 'node:os'; import assert from 'node:assert/strict';
const dir=path.dirname(new URL(import.meta.url).pathname),url='http://127.0.0.1:8131',pw=(await fs.readFile(path.join(dir,'lab-password.txt'),'utf8')).trim(),pin=(await fs.readFile(path.join(dir,'pin.txt'),'utf8')).trim().split('=')[1];
const profile=await fs.mkdtemp(path.join(os.tmpdir(),'vz-sms-qa-'));const chrome='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const delay=ms=>new Promise(r=>setTimeout(r,ms));let child,ws,seq=0,pending=new Map();
const deep=`(root)=>[...root.querySelectorAll('*')].flatMap(e=>[e,...(e.shadowRoot?deep(e.shadowRoot):[])])`;
async function wait(check,timeout=20000){const t=Date.now();while(Date.now()-t<timeout){try{if(await check())return;}catch{}await delay(100);}throw Error('timeout');}
async function cdp(method,params={}){const id=++seq,p=new Promise((res,rej)=>pending.set(id,{res,rej}));ws.send(JSON.stringify({id,method,params}));return await p;}
async function evaluate(expression){const r=await cdp('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error('browser evaluation failed');return r.result.value;}
async function size(width,height){await cdp('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:width<500});await delay(300);}
async function shot(name){let r=await cdp('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});await fs.writeFile(path.join(dir,'evidence',name+'.png'),Buffer.from(r.data,'base64'));}
async function clickText(names,tags=['HA-BUTTON','MWC-BUTTON','BUTTON','HA-LIST-ITEM','MWC-LIST-ITEM','DIV']) { const ok=await evaluate(`(()=>{const deep=${deep}; const names=${JSON.stringify(names)},tags=${JSON.stringify(tags)}; let e=deep(document).find(e=>tags.includes(e.tagName)&&e.checkVisibility()&&names.includes(e.textContent.trim())); if(!e)return false; (e.shadowRoot?.querySelector('button')||e).click(); return true})()`);assert.ok(ok,'element not found '+names.join('/')); }
async function visibleText(){return evaluate(`(()=>{const deep=${deep};return deep(document).filter(e=>e.checkVisibility()&&['HA-BUTTON','BUTTON','HA-LIST-ITEM','MWC-LIST-ITEM','HA-DIALOG','H1','H2','H3','INPUT','TEXTAREA'].includes(e.tagName)).map(e=>[e.tagName,e.tagName==='INPUT'||e.tagName==='TEXTAREA'?(e.getAttribute('name')||e.getAttribute('placeholder')||e.type||'input'):e.textContent.trim().slice(0,100)]).slice(0,100)})()`);}
async function contains(text){return evaluate(`(()=>{const deep=${deep};return deep(document).some(e=>e.checkVisibility()&&e.textContent.trim()===${JSON.stringify(text)})})()`);}
async function input(name,value){await evaluate(`(()=>{const deep=${deep};const e=deep(document).find(e=>e.matches('input[name='+${JSON.stringify(name)}+']'));e.focus()})()`);await cdp('Input.insertText',{text:value});}
try{
 child=spawn(chrome,['--headless=new','--no-first-run','--disable-background-networking','--disable-component-update','--disable-sync','--disable-extensions','--lang=it-IT','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:'ignore'});let active;
 await wait(async()=>{try{active=await fs.readFile(path.join(profile,'DevToolsActivePort'),'utf8');return true;}catch{return false;}});
 const port=active.trim().split('\n')[0];const targets=await (await fetch('http://127.0.0.1:'+port+'/json/list')).json();ws=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);await new Promise((res,rej)=>{ws.addEventListener('open',res,{once:true});ws.addEventListener('error',rej,{once:true});});ws.addEventListener('message',e=>{const o=JSON.parse(e.data);if(o.method==='Runtime.exceptionThrown')console.log('EXCEPTION',JSON.stringify(o.params.exceptionDetails).slice(0,1000));if(o.method==='Runtime.consoleAPICalled'&&o.params.type==='error')console.log('CONSOLE_ERROR',JSON.stringify(o.params.args).slice(0,1000));if(o.id){const p=pending.get(o.id);pending.delete(o.id);if(p)o.error?p.rej(Error('CDP error')):p.res(o.result);}});
 await cdp('Page.enable');await cdp('Runtime.enable');await cdp('Emulation.setEmulatedMedia',{features:[{name:'prefers-color-scheme',value:'dark'}]});await size(1200,900);await cdp('Page.navigate',{url:url+'/config/integrations'});
 await wait(()=>evaluate(`(()=>{const deep=${deep};return deep(document).some(e=>e.matches('input[name=username]'))})()`)); await input('username','laboratorio-sms');await input('password',pw);await clickText(['Accedi','Log in','Sign in'],['HA-BUTTON','BUTTON']);

await wait(()=>evaluate(`(()=>{const deep=${deep};return deep(document).some(e=>e.tagName==='HOME-ASSISTANT')})()`),25000);
await cdp('Page.navigate',{url:url+'/vz-fritz-sms'});
await wait(()=>contains('Messaggi SMS'),25000);await wait(async()=>await contains('Attiva sirena')||await contains('Disattiva sirena'));if(await contains('Disattiva sirena')){await clickText(['Disattiva sirena'],['BUTTON']);await wait(()=>contains('Attiva sirena'));}await size(390,844);await shot('050-initial-390');
await clickText(['Carica messaggi'],['BUTTON']);await wait(()=>evaluate(`(()=>{const deep=${deep};return deep(document).filter(e=>e.classList.contains('message-row')).length>=7})()`));
for(const [w,h] of [[320,700],[390,844],[430,932],[768,1024],[1024,768],[1440,900]]){
 await size(w,h);const g=await evaluate(`(()=>{const deep=${deep};const e=deep(document).find(e=>e.tagName==='VZ-SMS-PANEL');let s=e.shadowRoot.querySelector('.shell'),r=s.getBoundingClientRect();return {width:r.width,client:s.clientWidth,scroll:s.scrollWidth,host:e.clientWidth,hostScroll:e.scrollWidth,body:document.documentElement.scrollWidth,viewport:innerWidth}})()`);
 console.log('GEOMETRY',w,g);assert.ok(g.scroll<=g.client+1);assert.ok(g.hostScroll<=g.host+1);await shot('050-dark-'+w);
}
await size(390,844);

await cdp('Emulation.setEmulatedMedia',{features:[{name:'prefers-color-scheme',value:'light'}]});await delay(400);await shot('050-final-light-390');await size(1440,900);await shot('050-final-light-1440');
await cdp('Emulation.setEmulatedMedia',{features:[{name:'prefers-color-scheme',value:'dark'}]});await size(390,844);await clickText(['Nuovo SMS'],['BUTTON']);await wait(()=>contains('Rivedi e conferma'));await shot('050-final-compose-390');await size(390,450);await shot('050-final-compose-keyboard-390');console.log('FINAL STYLE RENDER PASS; NO MUTATION');
}catch(e){console.error(String(e));try{console.log(JSON.stringify(await visibleText()));await shot('failure')}catch{};process.exitCode=1;}
finally{ws?.close();child?.kill('SIGTERM');await delay(200);await fs.rm(profile,{recursive:true,force:true});}
