// Compare the same historical preview, browser and viewport; timings are not device FPS.
const {chromium}=require('playwright');
const fs=require('node:fs');
const assert=require('node:assert/strict');
(async()=>{
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--no-sandbox']});
  const results={baseline_commit:'abf9bed3380867dc663be9c4577e530c5200b039',viewport:{width:390,height:900},unit:'ms',samples:120};
  try{
    for(const mode of ['baseline','candidate']){
      const page=await browser.newPage({viewport:results.viewport});
      if(mode==='baseline') await page.route('**/alp_3d.js',r=>r.fulfill({status:200,contentType:'text/javascript',body:fs.readFileSync(process.env.BASELINE_JS,'utf8')}));
      await page.goto('http://127.0.0.1:8765/');
      await page.waitForFunction(()=>Number(document.getElementById('terrain3d').dataset.rendered)>0&&!document.getElementById('weatherHour').disabled);
      await page.locator('#meshLayer').selectOption('tw');
      await page.locator('#weatherHour').fill('0');
      await page.locator('#terrain3d').screenshot({path:`evidence/terrain-${mode}.png`});
      const observed=await page.evaluate(()=>{
        const c=document.getElementById('terrain3d'),input=document.getElementById('weatherHour');
        const tick=i=>{input.value=String(i);const t=performance.now();input.dispatchEvent(new Event('input',{bubbles:true}));return performance.now()-t};
        for(let i=0;i<10;i++)tick(i);
        const samples=[];for(let i=0;i<120;i++)samples.push(tick(i));
        samples.sort((a,b)=>a-b);
        return {p50:samples[59],p95:samples[113],max:samples[119],rendered:c.dataset.rendered,known:c.dataset.weatherKnown};
      });
      assert.ok(Number(observed.rendered)>0);
      results[mode]=observed;
      await page.close();
    }
    assert.equal(results.baseline.rendered,results.candidate.rendered);
    assert.equal(results.baseline.known,results.candidate.known);
    fs.writeFileSync('evidence/terrain-benchmark.json',JSON.stringify(results,null,2)+'\n');
    console.log(JSON.stringify(results));
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
