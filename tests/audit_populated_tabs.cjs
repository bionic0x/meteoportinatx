// Audit local source against frozen public packets, with no external browser traffic.
const {chromium}=require('playwright');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const [chrome,fixture,out]=process.argv.slice(2);
const src=path.resolve(__dirname,'../src'),receipt=JSON.parse(fs.readFileSync(path.join(fixture,'receipt.json')));
const widths=[320,390,1280],results=[],errors=[];
(async()=>{
 const browser=await chromium.launch({executablePath:chrome,headless:true,args:['--no-sandbox']});
 try{
  for(const domain of ['portinatx','pirineo'])for(const width of widths){
   const ctx=await browser.newContext({viewport:{width,height:800},isMobile:width<600,hasTouch:width<600});
   const page=await ctx.newPage(),row={domain,width,tabs:[],errors:[]};results.push(row);
   page.on('pageerror',e=>row.errors.push(e.message));
   try{
    await page.route('**/*',r=>{
     const u=new URL(r.request().url()),name=path.basename(u.pathname);
     if(u.host!=='meteo.test')return r.abort();
     const file=u.pathname.includes('/api/')?path.join(fixture,domain,name):path.join(src,name);
     if(!fs.existsSync(file)||!fs.statSync(file).isFile())return r.fulfill({status:404,body:''});
     const types={'.js':'application/javascript','.css':'text/css','.json':'application/json','.html':'text/html'};
     return r.fulfill({contentType:types[path.extname(file)]||'application/octet-stream',body:fs.readFileSync(file)});
    });
    await page.goto('http://meteo.test/'+domain+'/'+domain+'_app.html');
    await page.waitForFunction(({domain,issued,parts})=>{const state=domain==='portinatx'?S:D;
      return state.core?.issued===issued&&parts.every(p=>state[p]!=null)&&!!state.remote;},
      {domain,issued:receipt.domains[domain].issued,parts:Object.keys(receipt.domains[domain].parts)});
    await page.addScriptTag({path:require.resolve('axe-core/axe.min.js')});
    const tabs=await page.locator('nav.tabs a[data-tab]').evaluateAll(xs=>xs.map(x=>x.dataset.tab));
    assert.equal(tabs.length,11,'expected all 11 tabs');
    assert.equal(new Set(tabs).size,tabs.length);
    for(const tab of tabs){
     const result={tab};row.tabs.push(result);
     try{
      const a=page.locator('nav.tabs a[data-tab="'+tab+'"]');
      const details=a.locator('xpath=ancestor::details[1]');
      if(await details.count()&&!(await details.evaluate(x=>x.open)))await details.locator('summary').click();
      await a.click();
      assert.equal(await a.getAttribute('aria-current'),'page');
      assert.equal(await page.locator('#tab-'+tab).isVisible(),true);
      result.geometry=await page.evaluate(()=>({inner:innerWidth,scroll:document.documentElement.scrollWidth,
          overflow:document.documentElement.scrollWidth>innerWidth}));
      const audit=await page.evaluate(async()=>axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}}));
      result.violations=audit.violations.map(v=>({id:v.id,impact:v.impact,nodes:v.nodes.map(n=>n.target)}));
      result.incomplete=audit.incomplete.map(v=>({id:v.id,nodes:v.nodes.length}));
      result.state='MEASURED';
     }catch(e){result.state='UNKNOWN';result.error=String(e);}
    }
   }catch(e){row.failure=String(e);errors.push(row.failure);}
   finally{await ctx.close();}
  }
 }finally{await browser.close();}
 const tabs=results.flatMap(r=>r.tabs);
 const targeted=results.flatMap(r=>r.tabs.flatMap(t=>(t.violations||[]).filter(v=>['scrollable-region-focusable','color-contrast'].includes(v.id)).map(v=>({domain:r.domain,width:r.width,tab:t.tab,id:v.id,nodes:v.nodes}))));
 const report={schema:'meteo-populated-tabs/1',fixture:receipt,expected:66,measured:tabs.filter(t=>t.state==='MEASURED').length,
  violation_instances:tabs.reduce((n,t)=>n+(t.violations||[]).length,0),overflow_cases:tabs.filter(t=>t.geometry?.overflow).length,
  page_errors:results.reduce((n,r)=>n+r.errors.length,0),targeted_gate:{state:targeted.length?'FAIL':'PASS',failures:targeted},errors,results,note:'Public data replay, not all providers available; no accessibility certification.'};
 fs.writeFileSync(out,JSON.stringify(report,null,2)+'\n');
 console.log(JSON.stringify({expected:report.expected,measured:report.measured,violation_instances:report.violation_instances,
   overflow_cases:report.overflow_cases,page_errors:report.page_errors,targeted_gate:report.targeted_gate,errors}));
 if(report.measured!==report.expected||report.page_errors||report.overflow_cases||targeted.length)process.exitCode=2;
})().catch(e=>{console.error(e);process.exit(1)});
