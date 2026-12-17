"""Cobertura ausente de ensemble nunca se presenta como 0 %."""
import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from browser_support import NODE, ROOT, require_browser  # noqa: E402

JS = r'''
const {chromium}=require('playwright');
const fs=require('node:fs');
const assert=require('node:assert/strict');
const [chrome,file]=process.argv.slice(1);
(async()=>{
 const browser=await chromium.launch({executablePath:chrome,headless:true,args:['--no-sandbox']});
 try{
  const page=await browser.newPage();
  const html=fs.readFileSync(file,'utf8');
  await page.route('**/*',route=>route.request().url()==='http://meteo.test/'?route.fulfill({contentType:'text/html',body:html}):route.abort());
  await page.goto('http://meteo.test/');
  const out=await page.evaluate(()=>{
   S.series={ensemble:{
     start:'2026-12-17T00:00:00',n:2,hourly_n:[0,1,2],exceed:{'1':[null,0,.5]},
     cum:[[null,null],[0,null]],hist24:[],p24_point:{'10':null},p24_point_n:0,
     p24_neigh:{'10':null},p24_neigh_n:0,p24_neigh_km:null
   }};
   renderEnsembleX();
   const unknown={hist:document.querySelector('#hist-sub').textContent,
                  heat:document.querySelector('#ch-exceed').textContent,
                  chart:document.querySelector('#ch-hist24').textContent};
   S.series.ensemble.hist24=[12];
   S.series.ensemble.p24_point={'10':1};
   S.series.ensemble.p24_point_n=1;
   renderEnsembleX();
   const partial=document.querySelector('#hist-sub').textContent;
   delete S.series.ensemble.hourly_n;
   renderEnsembleX();
   return {unknown,partial,legacy:document.querySelector('#hist-sub').textContent};
  });
  assert.match(out.unknown.hist,/UNKNOWN/);
  assert.doesNotMatch(out.unknown.hist,/0 %/);
  assert.match(out.unknown.heat,/UNKNOWN/);
  assert.match(out.unknown.chart,/UNKNOWN/);
  assert.match(out.partial,/1\/2 miembros completos/);
  assert.match(out.partial,/≥10 mm 1\/1 \(100 %\)/);
  assert.match(out.partial,/vecindad.*UNKNOWN/);
  assert.match(out.legacy,/UNKNOWN/);
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
'''

class EnsembleCoverageBrowser(unittest.TestCase):
    def test_unknown_and_denominators(self):
        chrome = require_browser(self)
        proc = subprocess.run([NODE, '-e', JS, chrome, str(ROOT / 'src/portinatx_app.html')],
                              cwd=ROOT, capture_output=True, text=True, timeout=40, env=os.environ.copy())
        self.assertEqual(proc.returncode, 0, proc.stderr)
