/* Orthographic terrain mesh viewer. All overlay paths are deliberately X-ray,
   drawn above terrain; no cable geometry or occlusion claims. */
"use strict";
(()=>{
const $=id=>document.getElementById(id);
let M=null,W=null,timer=null,ready=false,weatherReady=false,terrainCache=null;
const canvas=$("terrain3d"),ctx=canvas.getContext("2d");
const controls=["weatherModel","weatherHour","weatherPlay"];
const labels={es:{title:"Gemelo digital 3D",note:"Malla visual 60 m · DSM 30 m · líneas de superficie superpuestas (sin oclusión). No es un mapa de navegación.",layer:"Capa",terrain:"Altitud",solar:"Radiación directa",sx:"Exposición Sx",az:"Giro",tilt:"Inclinación",scale:"Exageración vertical",date:"Fecha solar",direction:"Viento desde (°)",missing:"Malla no disponible",legend:"Gris: sin dato · morado: remonte · turquesa: pista"},en:{title:"3D digital twin",note:"60 m display mesh · 30 m DSM · surface paths overlaid (no occlusion). Not a navigation map.",layer:"Layer",terrain:"Elevation",solar:"Direct radiation",sx:"Sx exposure",az:"Rotation",tilt:"Tilt",scale:"Vertical exaggeration",date:"Solar date",direction:"Wind from (°)",missing:"Mesh unavailable",legend:"Grey: missing · purple: lift · teal: piste"}};
Object.assign(labels.es,{temperature:"Temperatura",wetbulb:"Bulbo húmedo",model:"Modelo",hour:"Hora UTC",play:"Reproducir",pause:"Pausa",weatherNote:"Temperatura interpolada por altitud sobre pistas; no campo horizontal ni observación.",weatherMissing:"Meteorología no disponible",known:"Segmentos con dato"});
Object.assign(labels.en,{temperature:"Temperature",wetbulb:"Wet bulb",model:"Model",hour:"UTC hour",play:"Play",pause:"Pause",weatherNote:"Altitude-interpolated piste temperatures; not a horizontal field or observation.",weatherMissing:"Weather unavailable",known:"Segments with data"});
function localize(){const l=labels[document.documentElement.lang]||labels.es;canvas.setAttribute("aria-label",l.title+". "+l.note);document.querySelectorAll("[data-3d]").forEach(e=>e.textContent=l[e.dataset["3d"]]);$("meshStatus").textContent=M?M.nx+" × "+M.ny+" · "+M.paths.length+" OSM":l.missing;}
function currentModel(){return weatherReady?W?.models[Number($("weatherModel").value)]:null}
function weather(p,z,mode){const m=currentModel(),d=W?.domains[p.id],s=m?.stations[d];if(p.kind!=="piste"||!s||!Number.isFinite(z))return null;const a=Math.floor(z/50)*50,b=Math.ceil(z/50)*50,i=Number($("weatherHour").value),k=mode==="t"?0:1;const x=s.bands[String(a)]?.[i]?.[k],y=s.bands[String(b)]?.[i]?.[k];return Number.isFinite(x)&&Number.isFinite(y)?(a===b?x:x+(y-x)*(z-a)/(b-a)):null}
function weatherStatus(known,total){const l=labels[document.documentElement.lang]||labels.es,m=currentModel();$("weatherTime").textContent=m?W.axis[Number($("weatherHour").value)]+" · "+m.model+" · "+m.cycle+" · "+l.known+": "+known+"/"+total:l.weatherMissing;$("weatherPlay").textContent=timer?l.pause:l.play}
function color(v,lo,hi){if(v==null||!Number.isFinite(v))return "#78848a";const q=Math.max(0,Math.min(1,(v-lo)/(hi-lo)));return "hsl("+Math.round(220-185*q)+" 70% 53%)"}
function draw(){if(!M||!ctx||!ready)return;const w=Math.max(280,canvas.clientWidth),h=Math.round(w*.63);canvas.width=w;canvas.height=h;ctx.fillStyle="#0c171c";ctx.fillRect(0,0,w,h);
const [ox,oy]=M.origin,step=M.step_m,cx=ox+(M.nx-1)*step/2,cy=oy-(M.ny-1)*step/2;
const valid=M.elevation_m.filter(Number.isFinite),lo=Math.min(...valid),hi=Math.max(...valid);
const a=Number($("meshAz").value)*Math.PI/180,b=Number($("meshTilt").value)*Math.PI/180,ex=Number($("meshScale").value);
const scale=Math.min(w*.8,h*.85)/Math.max(M.nx*step,M.ny*step,1);
function project(x,y,z){const xx=x-cx,yy=y-cy,zz=(z-(lo+hi)/2)*ex,u=xx*Math.cos(a)-yy*Math.sin(a),v=xx*Math.sin(a)+yy*Math.cos(a);return [w/2+u*scale,h*.52-(v*Math.sin(b)+zz*Math.cos(b))*scale,v*Math.cos(b)-zz*Math.sin(b)]}
const cacheKey=[w,h,a,b,ex].join(":");
if(!terrainCache||terrainCache.mesh!==M||terrainCache.key!==cacheKey){
const projected=M.elevation_m.map((z,i)=>z==null?null:project(ox+(i%M.nx)*step,oy-Math.floor(i/M.nx)*step,z));
const faces=[];for(let r=0;r<M.ny-1;r++)for(let c=0;c<M.nx-1;c++){const i=r*M.nx+c,ids=[i,i+1,i+M.nx+1,i+M.nx];for(const q of [[ids[0],ids[1],ids[2]],[ids[0],ids[2],ids[3]]]){if(q.some(j=>!projected[j]))continue;const ps=q.map(j=>projected[j]),z=q.reduce((n,j)=>n+M.elevation_m[j],0)/3;faces.push({ps,z,depth:ps.reduce((n,v)=>n+v[2],0)/3})}}
const layer=document.createElement("canvas");layer.width=w;layer.height=h;const terrain=layer.getContext("2d");
faces.sort((a,b)=>a.depth-b.depth);for(const f of faces){terrain.beginPath();f.ps.forEach((v,i)=>i?terrain.lineTo(v[0],v[1]):terrain.moveTo(v[0],v[1]));terrain.closePath();const q=(f.z-lo)/Math.max(1,hi-lo);terrain.fillStyle="hsl("+Math.round(125-95*q)+" 22% "+Math.round(23+43*q)+"%)";terrain.fill();terrain.strokeStyle=terrain.fillStyle;terrain.lineWidth=.5;terrain.stroke()}
terrainCache={mesh:M,key:cacheKey,layer,count:faces.length};
}
ctx.drawImage(terrainCache.layer,0,0);
const mode=$("meshLayer").value,di=Number($("meshDate").value),wi=Number($("meshDirection").value);
let known=0,total=0;const dynamic=mode==="t"||mode==="tw";for(const p of M.paths){for(let i=1;i<p.samples.length;i++){const a=p.samples[i-1],b=p.samples[i];if(a[2]==null||b[2]==null)continue;const A=project(...a),B=project(...b);const v=dynamic?weather(p,(a[2]+b[2])/2,mode):null;if(dynamic&&p.kind==="piste"){total++;if(v!=null)known++}ctx.strokeStyle=dynamic?color(v,-15,5):mode==="solar"?color(p.solar[i][di],0,25):mode==="sx"?color(p.sx[i][wi],-30,30):p.kind==="aerialway"?"#c58cff":"#5fd0c4";ctx.lineWidth=p.id===$("asset").value?3.5:p.kind==="aerialway"?1.5:1.9;ctx.beginPath();ctx.moveTo(A[0],A[1]);ctx.lineTo(B[0],B[1]);ctx.stroke()}}
canvas.dataset.selectedAsset=$("asset").value;canvas.dataset.rendered=String(terrainCache.count);$("meshLegendValue").textContent=mode==="solar"?"0–25 MJ/m²/day":mode==="sx"?"−30° … +30°":dynamic?"−15 … +5 °C":"";canvas.dataset.weatherKnown=String(known);weatherStatus(known,total);
}
for(const id of ["meshLayer","meshAz","meshTilt","meshScale","meshDate","meshDirection","weatherModel","weatherHour"])$(id).addEventListener("input",draw);
$("weatherPlay").onclick=()=>{if(timer){clearInterval(timer);timer=null;draw();return}if(!["t","tw"].includes($("meshLayer").value))$("meshLayer").value="tw";timer=setInterval(()=>{const i=Number($("weatherHour").value);if(i===239){clearInterval(timer);timer=null}else $("weatherHour").value=String(i+1);draw()},650);draw()};
document.addEventListener("visibilitychange",()=>{if(document.hidden&&timer){clearInterval(timer);timer=null;draw()}});
function attachWeather(){
 if(typeof D==="undefined"||!D||!M)return;
 if(M.source_sha256?.terrain!==D.source_sha256?.terrain){M=null;ready=false;canvas.width=canvas.width;canvas.dataset.rendered="0";localize();return}
 ready=true;draw();
 if(!W||weatherReady)return;
 if(W.schema!=="alp-dynamic/1"||W.axis.length!==240||W.calibrated!==false||
 W.source_sha256?.mesh!==M._sha||W.source_sha256?.forecast!==D.source_sha256?.forecast||
 W.source_sha256?.micro!==D.source_sha256?.microclimate||W.source_sha256?.topology!==D.source_sha256?.topology||
 typeof D.source_sha256?.forecast!=="string"||typeof D.source_sha256?.microclimate!=="string"){
 W=null;draw();return
 }
 const sel=$("weatherModel");sel.replaceChildren();
 W.models.forEach((m,i)=>{const o=document.createElement("option");o.value=i;o.textContent=m.model;sel.append(o)});
 sel.value=String(Math.max(0,W.models.findIndex(m=>m.model==="ncep_gfs_seamless")));
 weatherReady=true;for(const id of controls)$(id).disabled=!W.models.length;draw()
}
for(const id of controls)$(id).disabled=true;
$("asset").addEventListener("change",draw);
$("domain").addEventListener("change",draw);
document.addEventListener("alp-data-ready",attachWeather);
new MutationObserver(()=>{localize();draw()}).observe(document.documentElement,{attributes:true,attributeFilter:["lang"]});window.addEventListener("resize",draw);new MutationObserver(draw).observe($("content"),{attributes:true,attributeFilter:["hidden"]});localize();
fetch("alp-mesh.json",{cache:"no-store"}).then(r=>{if(!r.ok)throw Error("mesh HTTP");return r.arrayBuffer()}).then(async raw=>{const m=JSON.parse(new TextDecoder().decode(raw));m._sha=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",raw))).map(v=>v.toString(16).padStart(2,"0")).join("");if(m.schema!=="alp-mesh/1"||m.operational_graph_ready!==false||m.elevation_m.length!==m.nx*m.ny||m.step_m!==60||!m.paths.length)throw Error("mesh schema");M=m;localize();attachWeather()}).catch(()=>{M=null;localize()});
fetch("alp-dynamic.json",{cache:"no-store"}).then(r=>{if(!r.ok)throw Error("weather HTTP");return r.json()}).then(w=>{W=w;attachWeather()}).catch(()=>{W=null});
})();
