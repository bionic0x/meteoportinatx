// Reproducible UI audit: synthetic data, offline browser, no WCAG certification.
const {chromium}=require('playwright');
const fs=require('node:fs'),path=require('node:path');
const [chrome,out]=process.argv.slice(2);
const src=path.resolve(__dirname,'../src');
const pages=['nowcast_hub.html','portinatx_app.html','pirineo_app.html','pirineo_clasica.html','decision_app.html','device_app.html','pirineo_ruta.html'];
const widths=[320,390,1280];
(async()=>{
 const browser=await chromium.launch({executablePath:chrome,headless:true,args:['--no-sandbox']});
 const results=[];
 try{
  for(const width of widths)for(const file of pages){
   const ctx=await browser.newContext({viewport:{width,height:800},isMobile:width<600,hasTouch:width<600});
   const page=await ctx.newPage(),errors=[];
   const row={file,width,errors};
   results.push(row);
   page.on('pageerror',e=>errors.push(e.message));
   try{
    await page.route('**/*',r=>{
     const u=new URL(r.request().url()),f=path.join(src,path.basename(u.pathname));
     if(u.host!=='meteo.test'||!fs.existsSync(f)||!fs.statSync(f).isFile())return r.abort();
     const types={'.js':'application/javascript','.css':'text/css','.json':'application/json','.html':'text/html'};
     return r.fulfill({contentType:types[path.extname(f)]||'application/octet-stream',body:fs.readFileSync(f)});
    });
    await page.goto('http://meteo.test/x/'+file);
    await page.waitForTimeout(400);
    if(file==='portinatx_app.html'){
     // Same synthetic input as the existing 360px regression; not provider data.
     const runs=await page.evaluate(()=>{const now=Date.now(), L=['quiet','watch','alert','alarm','unknown'], iso=t=>new Date(t).toISOString(), isoZ=t=>iso(t).slice(0,16);
     const T=Array.from({length:48},(_,k)=>isoZ(now+(k-3)*3600e3)), seq=f=>T.map((_,k)=>f(k)), PR=[1000,925,850,700,500,300];
     const rows=Array.from({length:8},(_,k)=>({t:iso(now-(8-k)*3600e3),hm0:1+k/10,hmax:2+k/10,vv_md:5+k,vv_mx:7+k,dv_md:40}));
     const lvl=pr=>({T:seq(()=>15-(1000-pr)/30),Td:seq(()=>10-(1000-pr)/25),ws:seq(()=>5+(1000-pr)/50),wd:seq(()=>200+(1000-pr)/10)});
     S.core={history:Array.from({length:12},(_,i)=>({id:`ciclo-20261126T${String(i).padStart(2,'0')}00Z`,nowcast:L[i%5],level:L[(i+1)%5]})),
      official:{all:[{evento:'Aviso de lluvias de nivel amarillo',nivel:'amarillo',desde:iso(now-3600e3),hasta:iso(now+6*3600e3),activo:true},
                     {evento:'Aviso de lluvias de nivel amarillo',nivel:'naranja',desde:iso(now),hasta:iso(now+8*3600e3),activo:true},
                     {evento:'Aviso de fenómenos costeros de nivel naranja',tipo:'costero',desde:iso(now),hasta:iso(now+9*3600e3),activo:true}]},
      hazard:{radar:{estado:'UNKNOWN'}},
      governance:{episode:{id:'EP-1',phase:'ACTIVE',opened:iso(now-7200e3),closure_blockers:[]},claims:[{epistemic:'UNKNOWN',text:'x',source_root:'r',scope:'s',expires:iso(now)}],claims_count:{UNKNOWN:1},predictions:[],anomalies:[]}};
     S.series={portus:{'Boya Dragonera':{kind:'boya',rows},'Estación Ibiza':{kind:'viento',rows}},
      models:{arome_hd:{time:T,pr:seq(k=>k%7),pr_neigh_max:seq(k=>k%9)}},
      ensemble:{start:T[0],p50:seq(()=>1),max:seq(()=>4),p10:seq(()=>0),p90:seq(()=>2),n:3,hourly_n:seq(()=>3),
       total72:{p10:null,p50:null,p90:null,max:null},total72_n:0,
       exceed:{'1':seq(k=>k%3/3),'5':seq(k=>k%2/3)},cum:[1,2,3].map(d=>seq(k=>k/d).slice(0,16)),hist24:[1,8,13],
       p24_point:{'10':1/3},p24_point_n:3,p24_neigh:{'10':2/3},p24_neigh_n:3,p24_neigh_km:27.4},
      tracks:{arome_hd:[{init:iso(now-12*3600e3),max_dist_km:30,max12:20,centered:false},{init:iso(now-6*3600e3),max_dist_km:15,max12:25,centered:true}]},
      marine:{time:T,hs:seq(()=>1.2)},
      surface:{LEIB:Array.from({length:8},(_,k)=>({t:iso(now-(8-k)*3600e3),T:15+k/4,Td:10,P:1012+k/5,U:10+k,G:20+k}))}};
     S.atmos={model:'sintético',profile:{time:T,levels:Object.fromEntries(PR.map(p=>[p,lvl(p)])),wind10:{ws:seq(()=>4),wd:seq(()=>180)},indices:{},
      physics:{thetae:Object.fromEntries(PR.map(p=>[p,seq(()=>330-(1000-p)/40)])),shear_by_height:seq(()=>[[0,0],[1,4],[3,9],[6,15]])}}};
     S.mar={ocean:{time:T,sea_surface_temperature:seq(()=>20),ocean_current_velocity:seq(()=>1)},time:T,waves:{ecmwf_wam:{wave_height:seq(()=>1.1)}},boyas:{},
      surge:{serie:rows.map(r=>({t:r.t,obs:.1,mod:.05,res:.05})),res_ultimo:.05,res_max:.08,n:8}};
     S.modx={time:T,ventanas:{ecmwf_ifs:{}},series:{ecmwf_ifs:{pr:seq(k=>k%3)}},superens:{time:T,sistemas:{a:{nombre:'Sistema A',familia:'física',n:10,ventanas:{},mediana_h:seq(()=>.5)}}}};
     S.forense={modelos:['ecmwf_ifs'],pares_cols:[],pares:[],dias:[],puntuacion:{},aprendizaje:{},historial_aprendizaje:{'2026-11-20':{'ecmwf_ifs|D0':1.1},'2026-11-21':{'ecmwf_ifs|D0':1.2}}};
     const out={};
     // renderAtmos se corta en los índices compuestos tras pintar perfil y hodógrafa; el resto debe completarse.
     for(const f of ['renderHistory','renderCharts','renderSurface','renderEnsembleX','renderAtmos','renderPhysics','renderMar','renderModelsX','renderForense','renderGov','renderAxes']){
      try{eval(f+'()');out[f]='ok'}catch(e){out[f]=String(e)}}
     document.querySelector('main').insertAdjacentHTML('beforeend','<p id="a11y-pills">'+L.map(l=>pill(l)).join(' ')+'</p>');
     return out;});
     row.synthetic_render=runs;
     if(runs.renderCharts==='ok'){
      row.chart_redraw=await page.evaluate(()=>{
       for(let i=0;i<5;i++){renderCharts();void document.documentElement.offsetWidth;}
       const samples=[];
       for(let i=0;i<30;i++){
        const start=performance.now();renderCharts();void document.documentElement.offsetWidth;
        samples.push(performance.now()-start);
       }
       samples.sort((a,b)=>a-b);
       const p95=samples[Math.ceil(samples.length*.95)-1];
       return {samples:samples.length,p95_ms:p95,threshold_ms:80,under_threshold:p95<80,
               scope:'renderCharts synchronous execution plus forced layout; excludes paint and network'};
      });
     }else row.chart_redraw={state:'UNKNOWN',reason:'synthetic render failed'};
    }
    row.geometry=await page.evaluate(()=>({inner:innerWidth,scroll:document.documentElement.scrollWidth,
                                           overflow:document.documentElement.scrollWidth>innerWidth}));
    await page.addScriptTag({path:require.resolve('axe-core/axe.min.js')});
    const result=await page.evaluate(async()=>await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}}));
    row.violations=result.violations.map(v=>({id:v.id,impact:v.impact,description:v.description,nodes:v.nodes.map(n=>n.target)}));
    row.incomplete=result.incomplete.map(v=>({id:v.id,nodes:v.nodes.length}));
    row.axe_passes=result.passes.length;
    row.audit_state='MEASURED';
   }catch(e){row.audit_state='UNKNOWN';row.failure=String(e);}
   finally{await ctx.close();}
  }
 }finally{await browser.close();}
 const targetedFailures=results.flatMap(r=>(r.violations||[]).filter(v=>['color-contrast','scrollable-region-focusable'].includes(v.id)).map(v=>({file:r.file,width:r.width,id:v.id,nodes:v.nodes})));
 const report={schema:'meteo-ui-audit/1',chrome:browser.version(),fixture:'synthetic portinatx; other pages empty/offline',
              results,expected_cases:widths.length*pages.length,measured_cases:results.filter(x=>x.audit_state==='MEASURED').length,
              targeted_gate:{state:targetedFailures.length?'FAIL':'PASS',failures:targetedFailures},
              note:'Targeted contrast and keyboard-scroll gate; other violations and p95 are diagnostic, not full accessibility certification.'};
 fs.writeFileSync(out,JSON.stringify(report,null,2)+'\n');
 console.log(JSON.stringify({expected:report.expected_cases,measured:report.measured_cases,targeted_gate:report.targeted_gate,
  rows:results.map(r=>({file:r.file,width:r.width,state:r.audit_state,overflow:r.geometry?.overflow,violations:r.violations?.length,errors:r.errors.length,redraw:r.chart_redraw,failure:r.failure}))}));
 if(report.measured_cases!==report.expected_cases||targetedFailures.length)process.exitCode=2;
})().catch(e=>{console.error(e);process.exit(1)});
