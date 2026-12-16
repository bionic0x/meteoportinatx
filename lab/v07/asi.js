/* MeteoPortinatx v0.7 · Atmospheric Spatial Intelligence (laboratorio, no publicado).
   Lee datos/campos.json (scripts/atmos_fields.py) y datos/ventanas.json (scripts/nwp_experimental_10d.py).
   Sin dependencias. Un valor ausente se dibuja como «sin dato» (trama), nunca como 0. */
"use strict";
(() => {
const $ = id => document.getElementById(id);
const L = () => document.documentElement.lang === "en" ? "en" : "es";
const T = {
  es: { nodata: "sin datos de campos: ejecuta el workflow «atmos-fields» y guarda campos.json en lab/v07/datos/",
        play: "Animar", stop: "Parar", reduced: "Animación desactivada (reducir movimiento)", hour: "Hora",
        frac: "fracción cruda de miembros (no es probabilidad)", fams: "familias", night: "Noche",
        front: "zona frontal diagnóstica", under: "850 hPa bajo el terreno (sin dato)", iso0: "isoterma 0 °C", fl: "isocero", terrain: "relieve del modelo",
        model: "Modelo", none: "sin dato" },
  en: { nodata: "no field data: run the “atmos-fields” workflow and save campos.json in lab/v07/datos/",
        play: "Animate", stop: "Stop", reduced: "Animation off (reduced motion)", hour: "Time",
        frac: "raw member fraction (not a probability)", fams: "families", night: "Night",
        front: "diagnostic frontal zone", under: "850 hPa below terrain (no data)", iso0: "0 °C isotherm", fl: "freezing level", terrain: "model terrain",
        model: "Model", none: "no data" }};
const t = k => T[L()][k];
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
let F = null, W = null, step = 0, timer = null;

// --- escalas de color ----------------------------------------------------------------------------------------
const STOPS = { div: [[-10,"#2c3e91"],[-6,"#3b6fd8"],[-3,"#59a9e6"],[-1,"#9fd3c7"],[0,"#f0e2a8"],[3,"#f2a65a"],[8,"#d9534f"]],
                seq: [[0,"#f7fbff"],[0.25,"#c6dbef"],[0.5,"#6baed6"],[0.75,"#2171b5"],[1,"#08306b"]] };
function ramp(stops, v) {
  if (v == null || Number.isNaN(v)) return null;
  if (v <= stops[0][0]) return stops[0][1];
  for (let k = 1; k < stops.length; k++) if (v <= stops[k][0]) {
    const [a, ca] = stops[k - 1], [b, cb] = stops[k], f = (v - a) / (b - a);
    const p = c => [1, 3, 5].map(o => parseInt(c.slice(o, o + 2), 16));
    const A = p(ca), B = p(cb);
    return `rgb(${A.map((x, i) => Math.round(x + (B[i] - x) * f)).join(",")})`;
  }
  return stops[stops.length - 1][1];
}
const VARS = {
  tw_2m: { es: "Bulbo húmedo 2 m (°C)", en: "Wet-bulb 2 m (°C)", col: v => ramp(STOPS.div, v) },
  temperature_2m: { es: "Temperatura 2 m (°C)", en: "Temperature 2 m (°C)", col: v => ramp(STOPS.div, v) },
  snowfall: { es: "Nieve horaria (cm)", en: "Hourly snow (cm)", col: v => v == null ? null : ramp(STOPS.seq, Math.min(1, v / 2)) },
  wind_gusts_10m: { es: "Racha 10 m (km/h)", en: "Gust 10 m (km/h)", col: v => v == null ? null : ramp(STOPS.div, (v - 40) / 8) },
  freezing_level_height: { es: "Isocero (m)", en: "Freezing level (m)", col: v => v == null ? null : ramp(STOPS.div, (v - 1800) / 250) },
};

// --- utilidades de dibujo --------------------------------------------------------------------------------------
function canvas(id, w, h) {
  const c = $(id), r = devicePixelRatio || 1;
  c.width = w * r; c.height = h * r; c.style.aspectRatio = `${w}/${h}`;
  const x = c.getContext("2d"); x.setTransform(r, 0, 0, r, 0, 0); x.clearRect(0, 0, w, h); return x;
}
function hatch(x, X, Y, w, h) { x.save(); x.strokeStyle = "rgba(128,128,128,.6)"; x.beginPath();
  for (let k = -h; k < w; k += 4) { x.moveTo(X + k, Y + h); x.lineTo(X + k + h, Y); } x.stroke(); x.restore(); }
function hillshade(el, j, i) {
  const g = (a, b) => (el[a] && el[a][b] != null) ? el[a][b] : el[j][i];
  const dzdx = (g(j, i + 1) - g(j, i - 1)) / 8000, dzdy = (g(j + 1, i) - g(j - 1, i)) / 8000;
  const s = Math.atan(Math.hypot(dzdx, dzdy)), a = Math.atan2(dzdy, -dzdx), az = 315 * Math.PI / 180, alt = Math.PI / 4;
  return Math.max(0, Math.cos(alt) * Math.cos(s) + Math.sin(alt) * Math.sin(s) * Math.cos(az - a));
}
function arrow(x, cx, cy, spd, dir, k) {
  if (spd == null || dir == null) return;
  const len = Math.min(18, 4 + spd / 4) * k, r = (dir + 180) * Math.PI / 180;   // dirección hacia donde va
  const dx = Math.sin(r) * len, dy = -Math.cos(r) * len;
  x.beginPath(); x.moveTo(cx - dx / 2, cy - dy / 2); x.lineTo(cx + dx / 2, cy + dy / 2);
  const a = Math.atan2(dy, dx); x.lineTo(cx + dx / 2 - 4 * Math.cos(a - .5), cy + dy / 2 - 4 * Math.sin(a - .5));
  x.moveTo(cx + dx / 2, cy + dy / 2); x.lineTo(cx + dx / 2 - 4 * Math.cos(a + .5), cy + dy / 2 - 4 * Math.sin(a + .5)); x.stroke();
}
function legend(id, stops, fmt) {
  $(id).innerHTML = stops.map(([v, c]) => `<span><i class="sw" style="background:${c}"></i> ${fmt(v)}</span>`).join("")
    + `<span><i class="sw" style="background:repeating-linear-gradient(45deg,#888 0 2px,transparent 2px 4px)"></i> ${t("none")}</span>`;
}

// --- 1. relieve y superficie --------------------------------------------------------------------------------
function drawSurface() {
  const g = F.meso, v = $("asi-var").value, Wd = 560, Hd = 300, x = canvas("asi-surf", Wd, Hd);
  const ny = g.lats.length, nx = g.lons.length, cw = Wd / nx, ch = Hd / ny, field = g.campos[v][step], el = g.cota_modelo_m;
  let miss = 0;
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
    const X = i * cw, Y = (ny - 1 - j) * ch, c = VARS[v].col(field[j][i]);
    if (!c) { miss++; hatch(x, X, Y, cw + 1, ch + 1); continue; }
    x.fillStyle = c; x.fillRect(X, Y, cw + 1, ch + 1);
    if (el[j][i] != null) { x.fillStyle = `rgba(0,0,0,${(0.25 * (1 - hillshade(el, j, i))).toFixed(3)})`; x.fillRect(X, Y, cw + 1, ch + 1); }
  }
  x.strokeStyle = "#101820"; x.lineWidth = 1.2;
  for (let j = 0; j < ny; j += 2) for (let i = 0; i < nx; i += 2)
    arrow(x, (i + .5) * cw, (ny - 1 - j + .5) * ch, g.campos.wind_speed_10m[step][j][i], g.campos.wind_direction_10m[step][j][i], 1);
  $("asi-surf").setAttribute("aria-label", `${VARS[v][L()]} · ${g.tiempos[step]} UTC · ${nx * ny - miss}/${nx * ny}`);
  legend("asi-surf-leg", v === "snowfall" ? [[0, STOPS.seq[0][1]], [1, STOPS.seq[2][1]], [2, STOPS.seq[4][1]]] : STOPS.div.map(([a, c]) =>
    [v === "freezing_level_height" ? 1800 + a * 250 : v === "wind_gusts_10m" ? 40 + a * 8 : a, c]), n => Math.round(n));
}

// --- 2. frentes (sinóptica) -----------------------------------------------------------------------------------
function drawFronts() {
  const g = F.sinoptica, Wd = 560, Hd = 360, x = canvas("asi-front", Wd, Hd);
  const ny = g.lats.length, nx = g.lons.length, cw = Wd / nx, ch = Hd / ny;
  // 850 hPa bajo el terreno del modelo (cota > 1300 m): extrapolado → sin dato y nunca zona frontal
  const under = g.bajo_terreno_850 || g.cota_modelo_m.map(r => r.map(z => z != null && z > 1300 ? 1 : 0));
  const te = g.campos.theta_e_850[step].map((r, j) => r.map((v, i) => under[j][i] ? null : v));
  const m = g.campos.zona_frontal[step].map((r, j) => r.map((v, i) => under[j][i] ? 0 : v));
  const vals = te.flat().filter(Number.isFinite), lo = Math.min(...vals), hi = Math.max(...vals);
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
    const X = i * cw, Y = (ny - 1 - j) * ch, v = te[j][i];
    if (v == null) { x.fillStyle = "#8a8f94"; x.fillRect(X, Y, cw + 1, ch + 1); hatch(x, X, Y, cw + 1, ch + 1); continue; }
    x.fillStyle = ramp(STOPS.div, -6 + 14 * (v - lo) / Math.max(1, hi - lo)); x.fillRect(X, Y, cw + 1, ch + 1);
  }
  x.lineWidth = 2.5; x.strokeStyle = "#111";
  // Seguir las celdas realmente contiguas. Nunca trazar sobre huecos.
  x.beginPath();
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) if (m[j][i] && te[j][i] != null) {
    for (const [a,b] of [[1,0],[0,1],[1,1],[-1,1]]) {
      if (!m[j+b]?.[i+a] || te[j+b]?.[i+a] == null) continue;
      x.moveTo((i+.5)*cw,(ny-j-.5)*ch);
      x.lineTo((i+a+.5)*cw,(ny-j-b-.5)*ch);
    }
  }
  x.stroke();
  x.lineWidth = 1; x.strokeStyle = "rgba(255,255,255,.9)";
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++)
    if (te[j][i] != null) arrow(x, (i + .5) * cw, (ny - 1 - j + .5) * ch, g.campos.wind_speed_850hPa[step][j][i], g.campos.wind_direction_850hPa[step][j][i], .8);
  // caja del dominio publicado
  const bx = lon => (lon - g.lons[0]) / (g.lons[nx - 1] - g.lons[0]) * (Wd - cw) + cw / 2, by = lat => Hd - ((lat - g.lats[0]) / (g.lats[ny - 1] - g.lats[0]) * (Hd - ch) + ch / 2);
  x.setLineDash([4, 3]); x.strokeStyle = "#ffd166"; x.strokeRect(bx(1.4), by(42.80), bx(2.22) - bx(1.4), by(42.28) - by(42.80)); x.setLineDash([]);
  $("asi-front-leg").innerHTML = !vals.length ? t("none") : `<span>θe 850 hPa: ${lo.toFixed(0)}–${hi.toFixed(0)} K</span><span><i class="sw" style="border:2px solid #111"></i> ${t("front")} (|∇θe| ≥ ${F.umbral_frente_k_100km} K/100 km, TFP ≥ 0, máximo local)</span><span><i class="sw" style="background:repeating-linear-gradient(45deg,#8a8f94 0 2px,#ccc 2px 4px)"></i> ${t("under")}</span>`;
  $("asi-front").setAttribute("aria-label", `θe 850 · ${g.tiempos[step]} UTC · ${m.flat().filter(Boolean).length} ${t("front")}`);
}

// --- 3. corte vertical con perfiles ---------------------------------------------------------------------------
function km(a, b, c, d) { const r = Math.PI / 180, h = Math.sin((c - a) * r / 2) ** 2 + Math.cos(a * r) * Math.cos(c * r) * Math.sin((d - b) * r / 2) ** 2; return 12742 * Math.asin(Math.sqrt(h)); }
function drawSection() {
  const p = F.perfiles, Wd = 560, Hd = 300, P = 55, x = canvas("asi-cut", Wd, Hd);
  let d = 0; const xs = p.lat.map((la, k) => (k && (d += km(p.lat[k - 1], p.lon[k - 1], la, p.lon[k])), d));
  const zt = 4200, zb = 600, X = v => P + v / d * (Wd - 2 * P), Y = z => Hd - P - (z - zb) / (zt - zb) * (Hd - 2 * P);
  const keep = p.niveles_hpa.map((_, l) => l).filter(l => p.z_m[step].every(c => c[l] != null) && p.t_c[step].some(c => c[l] != null));
  const tt = p.t_c[step].map(c => keep.map(l => c[l])), zz = p.z_m[step].map(c => keep.map(l => c[l])), nl = keep.length;
  for (let k = 0; k < xs.length - 1; k++) for (let l = 0; l < nl - 1; l++) {
    const vals = [tt[k][l], tt[k + 1][l], tt[k][l + 1], tt[k + 1][l + 1]], zs = [zz[k][l], zz[k + 1][l], zz[k][l + 1], zz[k + 1][l + 1]];
    if (zs.some(z => z == null)) continue;
    const ok = vals.filter(v => v != null); x.fillStyle = ok.length ? ramp(STOPS.div, ok.reduce((a, b) => a + b) / ok.length) : "transparent";
    x.beginPath(); x.moveTo(X(xs[k]), Y(zs[0])); x.lineTo(X(xs[k + 1]), Y(zs[1])); x.lineTo(X(xs[k + 1]), Y(zs[3])); x.lineTo(X(xs[k]), Y(zs[2])); x.closePath(); x.fill();
  }
  // isoterma 0 °C: interpolación vertical dentro de cada perfil (no entre perfiles)
  x.strokeStyle = "#111"; x.lineWidth = 2.5; x.setLineDash([6, 3]); x.beginPath(); let started = false;
  xs.forEach((xv, k) => { let z0 = null;
    for (let l = 0; l < nl - 1; l++) { const a = tt[k][l], b = tt[k][l + 1];
      if (a != null && b != null && zz[k][l] != null && zz[k][l + 1] != null && a >= 0 && b < 0) { z0 = zz[k][l] + (zz[k][l + 1] - zz[k][l]) * a / (a - b); break; } }
    if (z0 == null) { started = false; return; }
    started ? x.lineTo(X(xv), Y(z0)) : x.moveTo(X(xv), Y(z0)); started = true; });
  x.stroke(); x.setLineDash([]);
  x.fillStyle = getComputedStyle(document.body).getPropertyValue("--line") || "#888"; x.strokeStyle = "#666"; x.lineWidth = 1;
  x.beginPath(); x.moveTo(X(0), Hd - P); p.cota_terreno_m.forEach((z, k) => x.lineTo(X(xs[k]), Y(z ?? zb))); x.lineTo(X(d), Hd - P); x.closePath(); x.fill(); x.stroke();
  x.fillStyle = getComputedStyle(document.body).color; x.font = "14px system-ui";
  for (let z = 1000; z <= 4000; z += 1000) x.fillText(z + " m", 2, Y(z) + 4);
  p.nombres.forEach((n, k) => { if (k % 3 === 0) x.fillText(n.split(" ")[0], X(xs[k]) - 14, Hd - 8); });
  $("asi-cut").setAttribute("aria-label", `${t("iso0")} · ${p.tiempos[step]} UTC`);
}

// --- 4. atmósfera 3D (isométrica, sin WebGL) -----------------------------------------------------------------
function draw3D() {
  const g = F.meso, Wd = 560, Hd = 340, x = canvas("asi-3d", Wd, Hd);
  const ang = +$("asi-rot").value * Math.PI / 180, ex = Math.min(3, +$("asi-exa").value) / 2, ny = g.lats.length, nx = g.lons.length;
  const el = g.cota_modelo_m, fl = g.campos.freezing_level_height[step], tw = g.campos.tw_2m[step];
  const S = Math.min(24, 390/Math.hypot(nx,ny)), proj = (i, j, z) => { const u = (i - nx / 2) * S, v = (j - ny / 2) * S, ru = u * Math.cos(ang) - v * Math.sin(ang), rv = u * Math.sin(ang) + v * Math.cos(ang);
    return [Wd / 2 + ru, Hd * 0.62 - rv * 0.5 - (z ?? 0) / 1000 * 22 * ex]; };
  const order = []; for (let j = 0; j < ny - 1; j++) for (let i = 0; i < nx - 1; i++) {
    const c = [(i - nx / 2) * Math.cos(ang) - (j - ny / 2) * Math.sin(ang), (i - nx / 2) * Math.sin(ang) + (j - ny / 2) * Math.cos(ang)]; order.push([c[1], i, j]); }
  order.sort((a, b) => b[0] - a[0]);
  for (const [, i, j] of order) {
    const zs = [el[j][i], el[j][i + 1], el[j + 1][i + 1], el[j + 1][i]]; if (zs.some(z => z == null)) continue;
    const q = [[i, j], [i + 1, j], [i + 1, j + 1], [i, j + 1]].map(([a, b], k) => proj(a, b, zs[k]));
    x.fillStyle = ramp(STOPS.div, tw[j][i]) || "#777"; x.beginPath(); q.forEach(([a, b], k) => k ? x.lineTo(a, b) : x.moveTo(a, b)); x.closePath(); x.fill();
    x.fillStyle = `rgba(0,0,0,${(0.3 * (1 - hillshade(el, j, i))).toFixed(3)})`; x.fill();
    const f = fl[j][i]; if (f != null && f > zs[0]) {
      const qf = [[i, j], [i + 1, j], [i + 1, j + 1], [i, j + 1]].map(([a, b]) => proj(a, b, f));
      x.fillStyle = "rgba(80,140,255,.18)"; x.beginPath(); qf.forEach(([a, b], k) => k ? x.lineTo(a, b) : x.moveTo(a, b)); x.closePath(); x.fill(); }
  }
  $("asi-3d").setAttribute("aria-label", `${t("terrain")} · Tw · ${t("fl")} · ${g.tiempos[step]} UTC`);
}

// --- 5. Snowmaking Intelligence ---------------------------------------------------------------------------------
function drawSnowmaking() {
  const th = $("asi-th").value, sites = [...new Set(W.puntos.map(p => p.site))], cotas = [...new Set(W.puntos.map(p => p.z))].sort((a, b) => a - b);
  const nights = Object.keys(W.ventanas[W.puntos[0].id]).sort().slice(0, 10), names = { masella: "Masella", la_molina: "La Molina", font_romeu: "Font-Romeu", les_angles: "Les Angles", formigueres: "Formiguères", porte: "Porté-Puymorens", pas_casa: "Pas de la Casa", grandvalira: "Grandvalira" };
  let h = `<table class="snow"><caption class="mut">${L() === "en" ? "Nights" : "Noches"} 17–09 UTC · Tw ≤ ${th} °C ≥ 4 h · ${t("frac")}</caption><thead><tr><th scope="col"></th><th scope="col">m</th>` + nights.map(n => `<th scope="col">${n.slice(5)}</th>`).join("") + "</tr></thead><tbody>";
  for (const s of sites) cotas.forEach((z, k) => {
    const id = `${s}:${z}`; if (!W.ventanas[id]) return;
    h += `<tr>${k === 0 ? `<th scope="rowgroup" rowspan="${cotas.length}">${names[s] || s}</th>` : ""}<th scope="row">${z}</th>` + nights.map(n => {
      const r = W.ventanas[id][n]; const v = r && r.conjunto_uniforme ? r.conjunto_uniforme[th] : null;
      const fam = r && r.familias ? Object.entries(r.familias).map(([f, x]) => `${f.toUpperCase()} ${x[th] == null ? "—" : Math.round(x[th] * 100) + "%"}`).join(" · ") : "";
      return v == null ? `<td class="nd" title="${t("none")}">—</td>` : `<td style="background:${ramp(STOPS.seq, v)};color:${v > .55 ? "#fff" : "#111"}" title="${fam} · ${r.n_familias} ${t("fams")}">${Math.round(v * 100)}</td>`;
    }).join("") + "</tr>"; });
  $("asi-snow").innerHTML = h + "</tbody></table>";
  $("asi-snow-meta").textContent = `${L() === "en" ? "Issued" : "Emitido"} ${W.emitido_utc} · ${W.clase}`;
}

// --- tiempo y animación --------------------------------------------------------------------------------------------
function drawTime() { if (!F) return; $("asi-time").textContent = F.meso.tiempos[step] + " UTC"; drawSurface(); drawFronts(); drawSection(); draw3D(); }
function setup() {
  $("asi-var").innerHTML = Object.entries(VARS).map(([k, v]) => `<option value="${k}">${v[L()]}</option>`).join("");
  ["asi-var", "asi-rot", "asi-exa"].forEach(i => $(i).addEventListener("input", drawTime));
  $("asi-step").max = F.meso.tiempos.length - 1; $("asi-step").addEventListener("input", e => { step = +e.target.value; drawTime(); });
  $("asi-play").disabled = reduced; if (reduced) $("asi-play").title = t("reduced");
  $("asi-play").addEventListener("click", () => { if (timer) { clearInterval(timer); timer = null; $("asi-play").textContent = t("play"); return; }
    $("asi-play").textContent = t("stop"); timer = setInterval(() => { step = (step + 1) % F.meso.tiempos.length; $("asi-step").value = step; drawTime(); }, 900); });
  $("asi-meta").textContent = `${t("model")}: ${F.modelo} · ${F.generado_utc} · ${F.fuente}`;
  drawTime();
}
async function init() {
  try { W = await (await fetch("datos/ventanas.json")).json(); $("asi-th").addEventListener("change", drawSnowmaking); drawSnowmaking(); }
  catch (e) { $("asi-snow").textContent = t("nodata"); }
  try { const r = await fetch(new URLSearchParams(location.search).get("campos") || "datos/campos.json"); if (!r.ok) throw new Error(r.status); F = await r.json(); setup(); }
  catch (e) { document.querySelectorAll(".asi-need").forEach(n => { n.insertAdjacentHTML("afterbegin", `<p class="pend">${t("nodata")}</p>`); }); }
}
if ($("space-views")) {
  window.renderASI = (fields, time, point) => {
    const visible = [];
    function layer(key, ids, draw) {
      step = fields[key]?.tiempos?.indexOf(time) ?? -1;
      const cards = ids.map(id=>$(id).closest("article"));
      for(const el of cards) el.hidden = true;
      if(step < 0) return;
      try {
        draw();
        for(const el of cards) el.hidden = false;
        visible.push(key);
      } catch (error) {
        console.warn("Capa incompleta",key,error);
      }
    }
    F = fields;
    if (!$("asi-var").options.length) {
      for (const [key,label] of Object.entries(VARS)) $("asi-var").add(new Option(label[L()],key));
    }
    layer("perfiles", ["asi-cut"], drawSection);
    layer("sinoptica", ["asi-front"], drawFronts);
    layer("meso", ["asi-surf","asi-3d"], () => {
      drawSurface(); draw3D();
      const g=F.meso, c=$("asi-surf"), ctx=c.getContext("2d");
      const pos=(coord,axis)=>((coord-axis[0])/(axis[1]-axis[0])+.5)/axis.length;
      const px=560*pos(point.lon,g.lons), py=300*(1-pos(point.lat,g.lats));
      ctx.beginPath(); ctx.arc(px,py,6,0,Math.PI*2);
      ctx.strokeStyle="#fff"; ctx.lineWidth=5; ctx.stroke();
      ctx.strokeStyle="#112331"; ctx.lineWidth=2; ctx.stroke();
      c.setAttribute("aria-label", c.getAttribute("aria-label")+" · "+point.nombre);
    });
    return visible;
  };
  return;
}
document.getElementById("lang").addEventListener("change", () => { if (W) drawSnowmaking(); if (F) { $("asi-var").innerHTML = Object.entries(VARS).map(([k, v]) => `<option value="${k}">${v[L()]}</option>`).join(""); drawTime(); } });
init();
})();
