const {chromium}=require("playwright");
const assert=require("node:assert/strict");
(async()=>{const browser=await chromium.launch({channel:"chrome",headless:true,args:["--no-sandbox"]});
try{for(const width of [1280,390]){const page=await browser.newPage({viewport:{width,height:900}});const errors=[];page.on("pageerror",e=>errors.push(String(e)));
await page.goto("http://127.0.0.1:8765/");await page.locator("#content").waitFor({state:"visible"});
assert.equal(await page.locator("#summary .card").count(),4);assert.ok(await page.locator("#map polyline").count()>0);
await page.locator("#en").click();assert.equal(await page.locator("html").getAttribute("lang"),"en");assert.match(await page.locator("#notice").innerText(),/NOT a current/);
assert.match(await page.locator("#operatorReports").innerText(),/Transport only/);assert.match(await page.locator("#operatorReports").innerText(),/Declared km: 7 \/ 71/);assert.match(await page.locator("#operatorReports").innerText(),/report issue time unknown/);
assert.match(await page.locator("#nwp").innerText(),/Complete members/);assert.match(await page.locator("#nwp").innerText(),/ncep_gefs_seamless/);await page.waitForFunction(()=>Number(document.getElementById("terrain3d").dataset.rendered)>0);await page.locator("#meshLayer").selectOption("solar");assert.match(await page.locator("#meshLegendValue").innerText(),/MJ/);await page.locator("#meshLayer").selectOption("sx");assert.match(await page.locator("#meshLegendValue").innerText(),/30/);await page.locator("#weatherModel").waitFor({state:"visible"});await page.waitForFunction(()=>!document.getElementById("weatherHour").disabled);await page.locator("#meshLayer").selectOption("tw");assert.match(await page.locator("#meshLegendValue").innerText(),/°C/);assert.ok(Number(await page.locator("#terrain3d").getAttribute("data-weather-known"))>0);await page.locator("#weatherHour").fill("239");assert.equal(await page.locator("#terrain3d").getAttribute("data-weather-known"),"0");await page.locator("#weatherHour").fill("0");await page.locator("#domain").selectOption("masella");assert.ok(await page.locator("#asset option").count()>0);
await page.locator("#gust").selectOption("100");assert.match(await page.locator("#wind").innerText(),/crosswind/);
assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));assert.deepEqual(errors,[]);
await page.screenshot({path:"evidence/alp-"+width+".png",fullPage:true});await page.close();}
const fail=await browser.newPage();await fail.route("**/alp-data.json",r=>r.abort());await fail.goto("http://127.0.0.1:8765/");await fail.locator("#error").waitFor({state:"visible"});assert.equal(await fail.locator("#content").isVisible(),false);await fail.close();
console.log("PASS ALP desktop/mobile, language, filters, wind and fail-closed");
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exit(1)});
