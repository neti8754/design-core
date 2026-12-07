import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {readFileSync,writeFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import {resolve} from 'node:path';
const phase=process.argv[2]??'prototype';
const proto=phase==='prototype', final=phase==='final';
const base=resolve(proto?'.':'app');
const req=createRequire(base+'/package.json');
const {chromium}=req('playwright'),{build}=req('esbuild');
const js=(await build({entryPoints:[base+'/src/main.js'],bundle:true,write:false})).outputFiles[0].text;
const css=readFileSync(base+'/src/style.css','utf8');
const pageHtml='<html lang="he" dir="rtl"><head><meta charset="utf-8"><style>'+css+'</style></head><body><div id="root"></div><script src="/bundle.js"></script></body></html>';
const server=createServer((q,r)=>{r.setHeader('content-type',q.url==='/bundle.js'?'text/javascript':'text/html');r.end(q.url==='/bundle.js'?js:pageHtml);});
await new Promise(res=>server.listen(0,'127.0.0.1',res));
const url='http://127.0.0.1:'+server.address().port;
if(process.argv[3]==='serve'){console.log(url);await new Promise(()=>{});}
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH||undefined,args:['--no-sandbox']});
try {
 const page=await browser.newPage({viewport:{width:600,height:500}});
 await page.goto(url);
 const input=page.getByLabel('כיתוב'),save=page.getByRole('button',{name:'שמירה'}),status=page.locator('#status'),frame=page.locator('[data-slot="aspect-ratio"]');
 await frame.waitFor();
 assert.equal(await input.inputValue(),'');
 const first=await frame.boundingBox();assert.ok(Math.abs(first.width/first.height-16/9)<0.02);
 await page.setViewportSize({width:320,height:500});
 const second=await frame.boundingBox();assert.ok(second.width<first.width);assert.ok(Math.abs(second.width/second.height-16/9)<0.02);
 assert.equal(await page.locator('html').getAttribute('dir'),'rtl');
 await input.focus();assert.equal(await input.evaluate(e=>e===document.activeElement),true);
 if(proto){
  const launcher=page.getByRole('button',{name:'פתח כלי סימולציה'});
  await launcher.waitFor();const box=await launcher.boundingBox();assert.equal(box.width,36);
  await launcher.click();const sw=page.getByRole('switch');assert.equal(await sw.getAttribute('aria-checked'),'false');
  assert.equal(await save.isDisabled(),true);
  await sw.click();await page.getByRole('button',{name:'מלא דוגמה'}).click();
  await page.waitForFunction(()=>document.querySelector('#caption').value==='דוגמה');
  await page.getByRole('button',{name:'מלא דוגמה'}).press('Escape');
  await sw.waitFor({state:'hidden'});
  await input.fill('נערך');await page.waitForFunction(()=>document.querySelector('[data-slot=aspect-ratio]').textContent==='נערך');
  await save.click();await status.getByText('נשמר בסימולציה').waitFor();
  assert.equal(await page.evaluate(()=>localStorage.length),0);
  await launcher.click();
  await page.getByRole('button',{name:'נקה נתוני דמה'}).click();await page.waitForFunction(()=>document.querySelector('#caption').value==='');
  await page.getByRole('button',{name:'אפס לברירת המחדל'}).click();await page.waitForFunction(()=>document.querySelector('#caption').value==='התחלה');
  await sw.click();await page.waitForFunction(()=>document.querySelector('#caption').value==='');
  await page.getByRole('button',{name:'סגור כלי סימולציה'}).press('Escape');await launcher.waitFor();
 }else{
  assert.equal(await page.locator('.dc-sim-launcher').count(),0);
  assert.ok(!/SimulationToolbar|createSimulation|runMock/.test(js));
  await input.fill('כיתוב אמיתי');assert.equal(await frame.textContent(),'כיתוב אמיתי');
  if(final){
   await save.click();await status.getByText('נשמר').waitFor();
   assert.equal(await page.evaluate(()=>localStorage.getItem('dc-e2e-caption')),'כיתוב אמיתי');
   await page.reload();assert.equal(await input.inputValue(),'כיתוב אמיתי');
   await page.evaluate(()=>{Storage.prototype.setItem=()=>{throw new DOMException('Denied','SecurityError');};});
   await input.fill('לא נשמר');await save.click();await status.getByText('שגיאת שמירה').waitFor();
   assert.equal(await page.evaluate(()=>localStorage.getItem('dc-e2e-caption')),'כיתוב אמיתי');
  }else{
   assert.equal(await save.isDisabled(),true);assert.equal(await page.evaluate(()=>localStorage.length),0);
  }
 }
 const evidence=proto?'evidence/runtime.json':'design-core-target/evidence/'+phase+'-runtime.json';
 writeFileSync(evidence,JSON.stringify({phase,geometry:[first,second],checks:proto?['clean mode','small launcher','scenario','caption edit','mock action without storage','clear','reset','disable','RTL','responsive','keyboard focus']:['native render','geometry','RTL','responsive','keyboard focus','no simulator in DOM/bundle',...(final?['actual localStorage write','reload persistence','storage denial and no overwrite']:['disconnected action','no storage writes'])]},null,2)+'\n');
 console.log(phase+' browser checks passed');
} finally {await browser.close();await new Promise(res=>server.close(res));}
