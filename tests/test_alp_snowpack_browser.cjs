const {chromium}=require("playwright");
const assert=require("node:assert/strict");
(async()=>{const browser=await chromium.launch({channel:"chrome",headless:true,args:["--no-sandbox"]});
try{for(const width of [1280,390]){const page=await browser.newPage({viewport:{width,height:900}});const errors=[];page.on("pageerror",e=>errors.push(String(e)));
await page.goto("http://127.0.0.1:8765/");await page.waitForFunction(()=>Number(document.getElementById("terrain").dataset.rendered)>0);
assert.ok(await page.locator("#model option").count()>0);await page.locator("#lang").click();assert.match(await page.locator("#notice").innerText(),/CONDITIONAL/);
await page.locator("#scenario").selectOption("bare");const known=Number(await page.locator("#terrain").getAttribute("data-known"));assert.ok(known>0,"No valid natural simulation at first hour");
await page.locator("#scenario").selectOption("machine_patch30");await page.locator("#price").fill("0.2");await page.locator("#layer").selectOption("6");assert.match(await page.locator("#scale").innerText(),/SWE/);
await page.locator("#scenario").selectOption("initial30");await page.locator("#layer").selectOption("1");await page.locator("#hour").fill("239");await page.locator("#hour").fill("0");
assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));assert.deepEqual(errors,[]);
await page.screenshot({path:"evidence/snowpack-"+width+".png",fullPage:true});await page.close();}
console.log("PASS H9 desktop/mobile, model/scenario/time, conditional labels and energy controls");
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exit(1)});
