/* Orthographic terrain mesh viewer. All overlay paths are deliberately X-ray,
   drawn above terrain; no cable geometry or occlusion claims. */
"use strict";
(()=>{
const $=id=>document.getElementById(id);
let M=null;
const canvas=$("terrain3d"),ctx=canvas.getContext("2d");
const labels={es:{title:"Gemelo digital 3D",note:"Malla visual 60 m · DSM 30 m · líneas de superficie superpuestas (sin oclusión). No es un mapa de navegación.",layer:"Capa",terrain:"Altitud",solar:"Radiación directa",sx:"Exposición Sx",az:"Giro",tilt:"Inclinación",scale:"Exageración vertical",date:"Fecha solar",direction:"Viento desde (°)",missing:"Malla no disponible",legend:"Gris: sin dato · morado: remonte · turquesa: pista"},en:{title:"3D digital twin",note:"60 m display mesh · 30 m DSM · surface paths overlaid (no occlusion). Not a navigation map.",layer:"Layer",terrain:"Elevation",solar:"Direct radiation",sx:"Sx exposure",az:"Rotation",tilt:"Tilt",scale:"Vertical exaggeration",date:"Solar date",direction:"Wind from (°)",missing:"Mesh unavailable",legend:"Grey: missing · purple: lift · teal: piste"}};
function localize(){const l=labels[document.documentElement.lang]||labels.es;document.querySelectorAll("[data-3d]").forEach(e=>e.textContent=l[e.dataset["3d"]]);$("meshStatus").textContent=M?M.nx+" × "+M.ny+" · "+M.paths.length+" OSM":l.missing;}
function color(v,lo,hi){if(v==null||!Number.isFinite(v))return "#78848a";const q=Math.max(0,Math.min(1,(v-lo)/(hi-lo)));return "hsl("+Math.round(220-185*q)+" 70% 53%)"}
function draw(){if(!M||!ctx)return;const w=Math.max(280,canvas.clientWidth),h=Math.round(w*.63);canvas.width=w;canvas.height=h;ctx.fillStyle="#0c171c";ctx.fillRect(0,0,w,h);
const [ox,oy]=M.origin,step=M.step_m,cx=ox+(M.nx-1)*step/2,cy=oy-(M.ny-1)*step/2;
const valid=M.elevation_m.filter(Number.isFinite),lo=Math.min(...valid),hi=Math.max(...valid);
const a=Number($("meshAz").value)*Math.PI/180,b=Number($("meshTilt").value)*Math.PI/180,ex=Number($("meshScale").value);
const scale=Math.min(w*.8,h*.85)/Math.max(M.nx*step,M.ny*step,1);
function project(x,y,z){const xx=x-cx,yy=y-cy,zz=(z-(lo+hi)/2)*ex,u=xx*Math.cos(a)-yy*Math.sin(a),v=xx*Math.sin(a)+yy*Math.cos(a);return [w/2+u*scale,h*.52-(v*Math.sin(b)+zz*Math.cos(b))*scale,v*Math.cos(b)-zz*Math.sin(b)]}
const projected=M.elevation_m.map((z,i)=>z==null?null:project(ox+(i%M.nx)*step,oy-Math.floor(i/M.nx)*step,z));
const faces=[];for(let r=0;r<M.ny-1;r++)for(let c=0;c<M.nx-1;c++){const i=r*M.nx+c,ids=[i,i+1,i+M.nx+1,i+M.nx];for(const q of [[ids[0],ids[1],ids[2]],[ids[0],ids[2],ids[3]]]){if(q.some(j=>!projected[j]))continue;const ps=q.map(j=>projected[j]),z=q.reduce((n,j)=>n+M.elevation_m[j],0)/3;faces.push({ps,z,depth:ps.reduce((n,v)=>n+v[2],0)/3})}}
faces.sort((a,b)=>a.depth-b.depth);for(const f of faces){ctx.beginPath();f.ps.forEach((v,i)=>i?ctx.lineTo(v[0],v[1]):ctx.moveTo(v[0],v[1]));ctx.closePath();const q=(f.z-lo)/Math.max(1,hi-lo);ctx.fillStyle="hsl("+Math.round(125-95*q)+" 22% "+Math.round(23+43*q)+"%)";ctx.fill();ctx.strokeStyle=ctx.fillStyle;ctx.lineWidth=.5;ctx.stroke()}
const mode=$("meshLayer").value,di=Number($("meshDate").value),wi=Number($("meshDirection").value);
for(const p of M.paths){for(let i=1;i<p.samples.length;i++){const a=p.samples[i-1],b=p.samples[i];if(a[2]==null||b[2]==null)continue;const A=project(...a),B=project(...b);ctx.strokeStyle=mode==="solar"?color(p.solar[i][di],0,25):mode==="sx"?color(p.sx[i][wi],-30,30):p.kind==="aerialway"?"#c58cff":"#5fd0c4";ctx.lineWidth=p.kind==="aerialway"?1.5:1.9;ctx.beginPath();ctx.moveTo(A[0],A[1]);ctx.lineTo(B[0],B[1]);ctx.stroke()}}
canvas.dataset.rendered=String(faces.length);$("meshLegendValue").textContent=mode==="solar"?"0–25 MJ/m²/day":mode==="sx"?"−30° … +30°":"";
}
for(const id of ["meshLayer","meshAz","meshTilt","meshScale","meshDate","meshDirection"])$(id).addEventListener("input",draw);
new MutationObserver(localize).observe(document.documentElement,{attributes:true,attributeFilter:["lang"]});window.addEventListener("resize",draw);new MutationObserver(draw).observe($("content"),{attributes:true,attributeFilter:["hidden"]});localize();
fetch("alp-mesh.json",{cache:"no-store"}).then(r=>{if(!r.ok)throw Error("mesh HTTP");return r.json()}).then(m=>{if(m.schema!=="alp-mesh/1"||m.operational_graph_ready!==false||m.elevation_m.length!==m.nx*m.ny||m.step_m!==60||!m.paths.length)throw Error("mesh schema");M=m;localize();draw()}).catch(()=>{M=null;localize()});
})();
