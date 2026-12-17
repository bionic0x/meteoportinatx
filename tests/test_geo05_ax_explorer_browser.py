"""Real Chromium tests for AX-E7b: bilingual map, filters, missing evidence and reflow."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from browser_support import NODE, ROOT, require_browser  # noqa: E402

JS = r'''
const {chromium}=require('playwright');
const fs=require('node:fs');
const assert=require('node:assert/strict');
const [chrome,file,shots]=process.argv.slice(1);
(async()=>{
 const browser=await chromium.launch({executablePath:chrome,headless:true,args:['--no-sandbox']});
 try{
  const page=await browser.newPage({viewport:{width:1440,height:1000}});
  const errors=[], external=[];
  page.on('pageerror',e=>errors.push(String(e)));
  const html=fs.readFileSync(file,'utf8');
  await page.route('**/*',r=>{if(r.request().url()==='http://ax.test/')return r.fulfill({contentType:'text/html',body:html});external.push(r.request().url());return r.abort()});
  await page.goto('http://ax.test/');
  const data=await page.locator('#data').evaluate(e=>JSON.parse(e.textContent));
  assert.equal(await page.locator('#piste option').count(),data.pistes.length);
  assert.equal(await page.locator('#map path[data-piste]').count(),data.pistes.length);
  assert.match(await page.locator('#status').textContent(),data.kind==='SYNTHETIC'?/SINTÉTICOS/:/EXPERIMENTAL/);
  assert.equal(await page.locator('#map circle[data-cannon]').count(),(data.cannons||[]).length);
  assert.equal(await page.locator('#map path[data-lift]').count(),(data.lift_ways||[]).length);
  if((data.cannons||[]).length){await page.uncheck('#show-cannons');assert.equal(await page.locator('#map circle[data-cannon]').count(),0);await page.check('#show-cannons')}
  if((data.lift_ways||[]).length){await page.uncheck('#show-lifts');assert.equal(await page.locator('#map path[data-lift]').count(),0);await page.check('#show-lifts')}
  const known=data.pistes.find(p=>p.controlled_assets>0);
  const unknown=data.pistes.find(p=>p.controlled_assets===0);
  if(unknown){await page.selectOption('#piste',unknown.id);assert.match(await page.locator('#weather').textContent(),/Desconocido/)}
  if(known){
   await page.selectOption('#piste',known.id);
   assert.equal(await page.locator('#map path[stroke="#ffffff"]').getAttribute('data-piste'),known.id);
   assert.equal(await page.locator('#profile path').count(),1);
   await page.locator('#hour').focus();await page.keyboard.press('End');
   assert.equal(await page.locator('#time').textContent(),data.times.at(-1));
   assert.equal(await page.locator('#hour').getAttribute('aria-valuetext'),data.times.at(-1));
  }
  const category=data.pistes[0].difficulty||'unknown';
  await page.selectOption('#difficulty',category);
  const expected=data.pistes.filter(p=>(p.difficulty||'unknown')===category).length;
  assert.equal(await page.locator('#map path[data-piste]').count(),expected);
  assert.equal(await page.locator('#piste option').count(),expected);
  await page.selectOption('#lang','en');
  assert.equal(await page.locator('html').getAttribute('lang'),'en');
  assert.equal(await page.locator('[data-i="profile"]').textContent(),'Longitudinal profile');
  assert.equal(await page.locator('#difficulty').inputValue(),category);
  await page.reload();
  assert.equal(await page.locator('#lang').inputValue(),'en');
  await page.selectOption('#lang','es');
  if(known)await page.selectOption('#piste',known.id);
  for(const width of [1440,390,320]){
   await page.setViewportSize({width,height:900});
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),'Horizontal overflow at '+width);
   assert.equal(await page.locator('#piste').isVisible(),true);
   assert.equal(await page.locator('#profile').isVisible(),true);
   if(shots)await page.screenshot({path:shots+'/ax-'+width+'.png',fullPage:true});
  }
  assert.deepEqual(errors,[]);
  assert.deepEqual(external,[]);
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
'''


def fixture():
    return {"schema":"ax-explorer/1","kind":"SYNTHETIC","issued_utc":None,
            "times":["2026-12-17T00:00:00+00:00","2026-12-17T01:00:00+00:00"],
            "pistes":[
                {"id":"a","name":"Example A","difficulty":"easy",
                 "points":[[1.8,42.7,0,1800],[1.81,42.69,1000,1500]],
                 "length_m":1000,"endpoint_drop_m":300,"controlled_assets":1,
                 "ambiguous_candidates":0,"retention_pct":80,"retention_valid_assets":1,
                 "weather":{"m":[[-5,1],[-4,1]]}},
                {"id":"b","name":None,"difficulty":"advanced",
                 "points":[[1.8,42.7,0,1800],[1.79,42.69,1000,1500]],
                 "length_m":1000,"endpoint_drop_m":300,"controlled_assets":0,
                 "ambiguous_candidates":1,"retention_pct":None,"retention_valid_assets":0,
                 "weather":{"m":[[None,0],[None,0]]}}]}


class AxExplorerBrowser(unittest.TestCase):
    def test_browser(self):
        chrome=require_browser(self)
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/"fixture.html"
            file.write_text((ROOT/"src/ax_explorer.html").read_text(encoding="utf-8").replace(
                "__AX_DATA__",json.dumps(fixture())),encoding="utf-8")
            generated=os.environ.get("AX_EXPLORER_HTML")
            shots=os.environ.get("AX_EXPLORER_SCREENSHOTS","")
            if shots:
                Path(shots).mkdir(parents=True,exist_ok=True)
            result=subprocess.run([NODE,"-e",JS,chrome,generated or str(file),shots],
                                  cwd=ROOT,capture_output=True,text=True,timeout=90)
            self.assertEqual(result.returncode,0,result.stderr)


if __name__=="__main__":
    unittest.main()
