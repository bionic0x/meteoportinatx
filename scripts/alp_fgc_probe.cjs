// Public browser diagnostic only: no login, no tokens, no bypass.
const {chromium}=require("playwright");
const fs=require("node:fs");
(async()=>{
 const browser=await chromium.launch({channel:"chrome",headless:true,args:["--no-sandbox"]});
 try {
  const page=await browser.newPage({locale:"es-ES"});
  const requests=new Map();
  page.on("response",r=>{
   if(!["xhr","fetch"].includes(r.request().resourceType()))return;
   const u=new URL(r.url());
   // Never record query, fragment, credentials, headers, request or response body.
   // Host and status suffice to locate public providers without leaking URL tokens.
   const k=u.hostname+" "+r.status();
   requests.set(k,(requests.get(k)||0)+1);
  });
  const url="https://pirineu365.cat/es/lamolina/en-directo/infonieve/";
  const response=await page.goto(url,{waitUntil:"domcontentloaded",timeout:45000});
  await page.waitForTimeout(8000);
  const text=await page.locator("body").innerText();
  const lines=text.split("\n").map(x=>x.trim()).filter(Boolean);
  const snippets=[];
  for(let i=0;i<lines.length;i++)if(/kilómetros|km esquiables|remontes|espesor|conexión|pistas abiertas|última actualización/i.test(lines[i]))
    snippets.push(lines.slice(Math.max(0,i-1),i+4).join(" | ").slice(0,250));
  fs.mkdirSync("evidence",{recursive:true});
  const result={url,retrieved_at:new Date().toISOString(),http_status:response?.status(),hosts:[...requests],public_report_snippets:snippets.slice(0,40),semantic:"diagnostic_only_not_parsed"};
  fs.writeFileSync("evidence/fgc-probe.json",JSON.stringify(result,null,2));
  console.log(JSON.stringify(result));
 }finally{await browser.close()}
})().catch(e=>{console.error(String(e));process.exit(1)});
