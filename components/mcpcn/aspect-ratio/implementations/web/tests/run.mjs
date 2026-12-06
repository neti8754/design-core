import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const src=fileURLToPath(new URL('../src/',import.meta.url));
const req=createRequire(src+'package.json');
const {chromium}=req('playwright'),{build}=req('esbuild');
const react=src.includes('/react/');
const prefix=react?`import React from 'react';import {createRoot} from 'react-dom/client';import {AspectRatio} from './index.js';const root=createRoot(document.querySelector('main'));window.render=(ratio,style)=>root.render(React.createElement(AspectRatio,{ratio,className:'custom',id:'ratio','aria-label':'Preview',onClick:()=>window.clicks++,...(style?{style}:{})},React.createElement('span',null,'child')));`:`import {createAspectRatio} from './index.js'; window.render=(ratio,style)=>document.querySelector('main').replaceChildren(createAspectRatio({ratio,className:'custom',attributes:{id:'ratio','aria-label':'Preview'},children:'child',onClick:()=>window.clicks++,...(style?{style}:{})}));`;
const bundled=await build({stdin:{contents:prefix+'window.clicks=0;',resolveDir:src},bundle:true,write:false});
const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||undefined,headless:true,args:['--no-sandbox']});
const results=[];
try {
 const page=await browser.newPage(); await page.setContent('<main style="width:320px"></main>');
 await page.addStyleTag({path:src+'index.css'});await page.addScriptTag({content:bundled.outputFiles[0].text});
 const el=page.locator('#ratio');
 for(const ratio of [1,16/9,0.5,4/3]) {
  await page.evaluate(r=>window.render(r),ratio);await el.waitFor();
  await page.waitForFunction(r=>Math.abs(document.querySelector('#ratio').getBoundingClientRect().height-320/r)<1,ratio);
  results.push({ratio,box:await el.boundingBox()});
 }
 await page.locator('main').evaluate(e=>e.style.width='160px');
 await page.waitForFunction(()=>Math.abs(document.querySelector('#ratio').getBoundingClientRect().height-120)<1);
 assert.equal(await el.getAttribute('data-slot'),'aspect-ratio');
 assert.equal(await el.getAttribute('aria-label'),'Preview');
 assert.equal(await el.textContent(),'child');assert.ok((await el.getAttribute('class')).includes('custom'));
 assert.equal(await el.evaluate(e=>getComputedStyle(e).position),'relative');
 await el.click();assert.equal(await page.evaluate(()=>window.clicks),1);
 await page.evaluate(()=>window.render(2,{aspectRatio:'3 / 1',backgroundColor:'red'}));
 await page.waitForFunction(()=>Math.abs(document.querySelector('#ratio').getBoundingClientRect().height-160/3)<1);
 assert.equal(await el.evaluate(e=>getComputedStyle(e).backgroundColor),'rgb(255, 0, 0)');
 for(const ratio of [0,-1,NaN]){await page.evaluate(r=>window.render(r),ratio);await el.waitFor();await page.waitForFunction(r=>document.querySelector('#ratio').style.getPropertyValue('--ratio')===String(r),ratio);assert.equal(await el.textContent(),'child');results.push({boundary:String(ratio),computed:await el.evaluate(e=>getComputedStyle(e).aspectRatio)});}
 writeFileSync('evidence/runtime.json',JSON.stringify({platform:react?'react':'web',browser:'Chromium',checks:['valid values','parent resize','relative div','slot','class','accessible label','children','native click','style override','invalid ratio no crash'],observations:results},null,2)+'\n');
 console.log('All ratio, composition, interaction and boundary checks passed');
} finally { await browser.close(); }
