// Gera os prints do README. Sobe o painel de verdade com a pessoa inventada de
// docs/demo.py: nenhuma conta nem registro deste computador e' lido.
// Antes: npm --prefix web ci && npm --prefix web run build
import {createRequire} from 'node:module';
import {spawn} from 'node:child_process';
const require=createRequire(new URL('../web/package.json',import.meta.url));
const {chromium}=require('playwright');
const R=require('../streamdeck/digital.astronauta.claudeusage.sdPlugin/bin/render.js');
const porta=8099,base=`http://localhost:${porta}`,arq=n=>new URL(n,import.meta.url).pathname;
const demo=spawn(process.platform==='win32'?'python':'python3',[arq('demo.py'),String(porta)],{stdio:'ignore'});
const post=(rota,corpo)=>fetch(base+rota,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(corpo)});
const browser=await chromium.launch({headless:true,...(process.env.CHROME_CHANNEL?{channel:process.env.CHROME_CHANNEL}:{})});
try{
let pronto=false;
for(let i=0;i<60&&!pronto;i++){
  await new Promise(r=>setTimeout(r,500));
  pronto=await fetch(base+'/api/accounts').then(r=>r.json()).then(a=>a.accounts.length>=3&&a.accounts.every(c=>c.quotas?.length)).catch(()=>false);
}
if(!pronto)throw new Error('A demonstração não subiu');
const agora=Date.now()/1000;
await post('/api/onboarded',{done:true});
await post('/api/claude/limits',{rate_limits:{five_hour:{used_percentage:63,resets_at:agora+8400},seven_day:{used_percentage:44,resets_at:agora+300000}}});
for(const [id,valor] of [['principal',550],['codex',110]])await post(`/api/accounts/${id}`,{price_kind:'proprio',price_brl:valor});
const page=await browser.newPage({viewport:{width:1360,height:900},deviceScaleFactor:2,colorScheme:'light'});
const errors=[];page.on('pageerror',e=>errors.push(e.message));page.on('console',m=>m.type()==='error'&&errors.push(m.text()));
const cabe=async nome=>{if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth))throw new Error(`${nome}: rolagem para o lado`);};
await page.goto(base);await page.getByRole('heading',{name:'Quando você usa'}).waitFor();await page.waitForTimeout(1500);
await page.screenshot({path:arq('painel.png')});
const topo=async nome=>(await page.getByRole('heading',{name:nome,exact:true}).locator('xpath=ancestor::section').first().boundingBox()).y;
const de=await topo('Vale a assinatura?'),ate=await topo('Este computador');
await page.screenshot({path:arq('comparativo.png'),fullPage:true,clip:{x:0,y:de,width:1360,height:ate-de}});
for(const w of [1360,768,375]){await page.setViewportSize({width:w,height:812});await page.waitForTimeout(400);await cabe(`Painel em ${w}`);}
await page.emulateMedia({colorScheme:'light'});
await page.addInitScript(()=>{window.__opened=[];window.__TAURI__={core:{invoke:async c=>{window.__opened.push(c);}}};});
for(const [w,nome] of [[640,'widget-mac.png'],[440,'widget-compact.png']]){
  await page.setViewportSize({width:w,height:350});await page.goto(base+'/widget?native=1');
  await page.locator('.aw-account').nth(2).waitFor();await page.waitForTimeout(400);
  await page.screenshot({path:arq(nome),omitBackground:true});await cabe(nome);
  if(await page.evaluate(()=>{const l=document.querySelector('.aw-accounts');return l.scrollHeight>l.clientHeight+1;}))throw new Error(`${nome}: três contas não cabem`);
}
for(const s of ['.aw-brand','.aw-account:first-child','.aw-footer button'])await page.locator(s).click();
const abriu=await page.evaluate(()=>window.__opened);
if(abriu.length!==3||abriu.some(c=>c!=='open_dashboard'))throw new Error('O widget não abriu o painel');
const views=[['CLAUDE 5H','42%','reset 3h 0m',42],['CLAUDE 7D','31%','reset 4d 2h',31],['CODEX 7D','23%','reset 5d 0h',23],['FONTE','LICENÇA','Claude'],['CLAUDE /H','21M','tokens/h · 2h'],['CODEX /H','12M','tokens/h · 2h'],['CLAUDE ROI','0.8x','API / gasto'],['CODEX ROI','1.0x','API / gasto']].map(([label,value,sub,pct])=>({label,value,sub,pct,level:'safe',accent:label.includes('CODEX')?'#45d6aa':'#ef985d'}));
await page.setViewportSize({width:880,height:540});
await page.setContent(`<body style="margin:0;background:#080b10;padding:24px;font-family:Arial;color:white"><div style="display:grid;grid-template-columns:repeat(4,144px);justify-content:space-between;gap:20px">${views.map(v=>R.clean(v)).join('')}</div><div style="display:flex;justify-content:space-between;margin-top:24px">${[views[0],views[5],{...views[0],label:'CLAUDE DIA',value:'R$ 150',sub:'API estimada',pct:undefined},views[7]].map(v=>R.clean(v,true)).join('')}</div><p style="color:#acb8c8;font-size:13px">Consumo de IA · 8 teclas + 4 dials · dados demonstrativos</p>`);
await page.screenshot({path:arq('streamdeck.png')});
if(errors.length)throw new Error(errors.join('\n'));
console.log('Prints gerados; sem erro na tela, sem rolagem para o lado e com o widget abrindo o painel.');
}finally{await browser.close();demo.kill();}
