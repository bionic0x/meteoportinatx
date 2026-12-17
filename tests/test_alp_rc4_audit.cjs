const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const fs=require("node:fs");
(async()=>{
 const browser=await chromium.launch({channel:"chrome",headless:true,args:["--no-sandbox"]});
 const origin="http://127.0.0.1:8765";
 const findings=[];
 try{
 for(const width of [1280,390,320]){
   const page=await browser.newPage({viewport:{width,height:900},reducedMotion:"reduce"});
   const external=[],errors=[];
   page.on("pageerror",e=>errors.push(String(e)));
   await page.route("**/*",r=>{if(new URL(r.request().url()).origin!==origin){external.push(new URL(r.request().url()).origin);return r.abort()}return r.continue()});
   await page.goto(origin+"/");await page.locator("#content").waitFor({state:"visible"});
   await page.waitForFunction(()=>Number(document.getElementById("terrain3d").dataset.rendered)>0&&!document.getElementById("weatherHour").disabled);
   await page.screenshot({path:"evidence/"+width+"-overview.png",fullPage:false});
   await page.keyboard.press("Tab");
   const firstFocus=await page.evaluate(()=>document.activeElement?.getAttribute("href"));
   if(firstFocus==="#main")await page.keyboard.press("Enter");
   const skipTarget=await page.evaluate(()=>document.activeElement?.id);
   await page.locator("#en").click();
   await page.locator('#moduleNav a[href="#meshSection"]').click();
   await page.locator("#meshLayer").selectOption("tw");
   await page.screenshot({path:"evidence/"+width+"-forecast.png",fullPage:false});
   const timing=width===390?await page.evaluate(()=>{
     const e=document.getElementById("weatherHour"),durations=[];
     for(let i=0;i<240;i++){const t=performance.now();e.value=String(i);e.dispatchEvent(new Event("input",{bubbles:true}));durations.push(performance.now()-t)}
     durations.sort((a,b)=>a-b);
     e.value="0";e.dispatchEvent(new Event("input",{bubbles:true}));
     return {frames:durations.length,median_ms:durations[120],p95_ms:durations[227],max_ms:durations[239],over_50ms:durations.filter(t=>t>50).length}
   }):null;
   await page.locator('#moduleNav a[href="#econSection"]').click();
   await page.locator("#tariffDomain").selectOption("all");
   await page.screenshot({path:"evidence/"+width+"-economics.png",fullPage:false});
   const dimensions=await page.evaluate(()=>({viewport:innerWidth,scrollWidth:document.documentElement.scrollWidth}));
   findings.push({width,firstFocus,skipTarget,dimensions,external_requests:external,page_errors:errors,timing});
   await page.close();
 }
 // Inject harmless markup in an external source field; it must remain literal text.
 const page=await browser.newPage({viewport:{width:390,height:900}});
 await page.route("**/alp-data.json",async r=>{const response=await r.fetch();const json=await response.json();json.tariff_snapshot.products[0].conditions='<img id="rc4-untrusted" src="x">';await r.fulfill({response,json})});
 await page.goto(origin+"/");await page.locator("#content").waitFor({state:"visible"});
 await page.locator("#tariffDomain").selectOption("alp2500");
 const literal=(await page.locator("#tariffRows").innerText()).includes('<img id="rc4-untrusted" src="x">');
 assert.equal(await page.locator("#rc4-untrusted").count(),0);
 assert.equal(literal,true);
 await page.close();
 const result={schema:"alp-rc4-browser-audit/1",findings,untrusted_markup_rendered_as_text:true,
               scope:"automated regression and synchronous draw timings; not a full accessibility or security audit"};
 fs.writeFileSync("evidence/audit.json",JSON.stringify(result,null,2));
 console.log(JSON.stringify(result));
 assert.ok(findings.every(f=>f.external_requests.length===0&&f.page_errors.length===0&&f.dimensions.scrollWidth<=f.dimensions.viewport+1));
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
