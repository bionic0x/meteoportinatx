/* MeteoPortinatx v0.7 · GEO-05 · Laboratorio de innivación por cañón (sombra, no publicado).
   Lee datos/innivacion.json (scripts/geo05_microclima.py). Sin dependencias.
   Capas que se distinguen siempre: posiciones cartografiadas (OSM, clase C) · modelos identificados ·
   cobertura oficial (solo agregada; no hay geometría por pista) · zonas UNKNOWN (sin cañones en OSM).
   Un valor ausente se dibuja como «sin dato», nunca como 0. Las clases de Tw son favorabilidad meteorológica
   propuesta y sin calibrar, no rendimiento de máquina. */
"use strict";
(() => {
const $ = id => document.getElementById(id);
const L = () => document.documentElement.lang === "en" ? "en" : "es";
const TX = {
  es: { nodata: "sin datos: ejecuta scripts/geo05_microclima.py", hour: "Hora (UTC)", view: "Vista", v2: "Mapa 2D", v3: "Relieve 3D",
        resort: "Estación", asset: "Cañón", mapped: "Posiciones cartografiadas (OSM, clase C)", models: "Modelos de máquina identificados",
        official: "Cobertura oficial (agregada, sin geometría por pista)", unknown: "Zona UNKNOWN: OSM no cartografía cañones (no significa que no existan)",
        none: "sin dato", windows: "Ventanas ≥ 4 h en clase limitada o mejor (Tw central)", nowin: "ninguna en el horizonte",
        band: "banda: mín–máx de 4 modelos × 3 escenarios de microclima", central: "Tw central (mediana de modelos, sin corrección)",
        pick: "Pulsa un cañón o elígelo en la lista", wind: "viento en el cañón", flags: "marcas (horas·modelo)",
        classes: { optima: "Óptima ≤ −6", eficiente: "Eficiente −6…−4", limitada: "Limitada −4…−2", marginal: "Marginal −2…−1", desfavorable: "Desfavorable > −1", UNKNOWN: "Sin dato" } },
  en: { nodata: "no data: run scripts/geo05_microclima.py", hour: "Time (UTC)", view: "View", v2: "2D map", v3: "3D relief",
        resort: "Resort", asset: "Snow gun", mapped: "Mapped positions (OSM, class C)", models: "Identified machine models",
        official: "Official coverage (aggregate, no per-piste geometry)", unknown: "UNKNOWN zone: OSM maps no snow guns (does not mean none exist)",
        none: "no data", windows: "Windows ≥ 4 h in class limited or better (central Tw)", nowin: "none in the horizon",
        band: "band: min–max of 4 models × 3 microclimate scenarios", central: "Central Tw (model median, no correction)",
        pick: "Click a snow gun or choose it from the list", wind: "wind at the gun", flags: "flags (hours·model)",
        classes: { optima: "Optimal ≤ −6", eficiente: "Efficient −6…−4", limitada: "Limited −4…−2", marginal: "Marginal −2…−1", desfavorable: "Unfavourable > −1", UNKNOWN: "No data" } }};
const t = k => TX[L()][k];
const COL = { optima: "#2c3e91", eficiente: "#3b6fd8", limitada: "#59a9e6", marginal: "#f0e2a8", desfavorable: "#d9534f", UNKNOWN: "#777" };
const NOMBRES = { masella: "Masella", "la-molina": "La Molina", grandvalira: "Grandvalira", "ordino-arcalis": "Ordino Arcalís",
  "pal-arinsal": "Pal Arinsal", "font-romeu": "Font-Romeu", "les-angles": "Les Angles", formigueres: "Formiguères", "porte-puymorens": "Porté-Puymorens" };
const cls = tw => tw == null ? "UNKNOWN" : tw <= -6 ? "optima" : tw <= -4 ? "eficiente" : tw <= -2 ? "limitada" : tw <= -1 ? "marginal" : "desfavorable";
let D = null, sel = null, pts = [];

function bbox(geo, act) {
  let w = 1e9, e = -1e9, s = 1e9, n = -1e9;
  const add = ([x, y]) => { w = Math.min(w, x); e = Math.max(e, x); s = Math.min(s, y); n = Math.max(n, y); };
  geo.filter(g => g.capa === "limite").forEach(g => g.c.forEach(add)); act.forEach(a => add([a.lon, a.lat]));
  if (w > e) geo.forEach(g => g.c.forEach(add));
  return { w, e, s, n };
}

function draw() {
  const est = $("inn-est").value, h = +$("inn-h").value, v3 = $("inn-view").value === "3d";
  const geo = (D.geometria && D.geometria[est]) || [], act = D.activos.filter(a => a.estacion === est);
  const cv = $("inn-cv"), x = cv.getContext("2d"), W = cv.width, H = cv.height, css = getComputedStyle(document.documentElement);
  x.clearRect(0, 0, W, H);
  const b = bbox(geo, act), k = Math.cos((b.s + b.n) / 2 * Math.PI / 180), pad = 24;
  const sc = Math.min((W - 2 * pad) / ((b.e - b.w) * k || 1), (H - 2 * pad) / ((b.n - b.s) || 1));
  const zs = act.map(a => a.z).filter(z => z != null), z0 = zs.length ? Math.min(...zs) : 0;
  const P = (lon, lat, z) => { const px = pad + (lon - b.w) * k * sc, py = pad + (b.n - lat) * sc;
    if (!v3) return [px, py];
    const cx = W / 2, cy = H / 2, dx = px - cx, dy = py - cy;
    return [cx + 0.85 * dx - 0.5 * dy * 0.6, cy + 0.35 * dx * 0.6 + 0.5 * dy - (z == null ? 0 : (z - z0) * 0.12)]; };
  const sinCanones = act.length === 0;
  geo.forEach(g => { x.beginPath(); g.c.forEach(([lo, la], i) => { const [px, py] = P(lo, la, z0); i ? x.lineTo(px, py) : x.moveTo(px, py); });
    if (g.capa === "limite") { x.setLineDash([6, 4]); x.strokeStyle = sinCanones ? css.getPropertyValue("--warn") : css.getPropertyValue("--mut"); x.lineWidth = 1.5; x.stroke(); x.setLineDash([]);
      if (sinCanones) { x.save(); x.clip(); x.strokeStyle = "rgba(242,193,78,.35)"; for (let i = -H; i < W; i += 10) { x.beginPath(); x.moveTo(i, 0); x.lineTo(i + H, H); x.stroke(); } x.restore(); } }
    else { x.strokeStyle = "rgba(160,176,184,.45)"; x.lineWidth = 1; x.stroke(); } });
  pts = act.map(a => { const tw = a.tw_central[h], c = cls(tw), [px, py] = P(a.lon, a.lat, a.z);
    if (v3 && a.z != null) { const [bx, by] = P(a.lon, a.lat, z0); x.strokeStyle = "rgba(160,176,184,.35)"; x.beginPath(); x.moveTo(bx, by); x.lineTo(px, py); x.stroke(); }
    x.fillStyle = COL[c]; x.beginPath(); x.arc(px, py, a === sel ? 6 : 3.5, 0, 7); x.fill();
    if (c === "UNKNOWN") { x.strokeStyle = "#fff"; x.lineWidth = 1; x.stroke(); }
    if (a === sel) { x.strokeStyle = css.getPropertyValue("--focus"); x.lineWidth = 2; x.stroke(); }
    return { a, px, py, c }; });
  const cuenta = {}; pts.forEach(p => { cuenta[p.c] = (cuenta[p.c] || 0) + 1; });
  cv.setAttribute("aria-label", `${NOMBRES[est]} · ${D.tiempos[h]} UTC · ` + (sinCanones ? t("unknown") :
    Object.entries(cuenta).map(([c, n]) => `${TX[L()].classes[c]}: ${n}`).join(", ")));
  $("inn-time").textContent = D.tiempos[h] + " UTC";
  capas(est, act, cuenta);
}

function capas(est, act, cuenta) {
  const r = (D.estaciones || {})[est] || {}, modelos = act.filter(a => a.modelo_maquina && a.modelo_maquina !== "UNKNOWN").length;
  const nom = NOMBRES[est], cob = (D.cobertura_oficial || []).filter(c => c.estacion === nom);
  const cobTxt = cob.length ? cob.map(c => `${c.magnitud.replace(/_/g, " ")}: ${c.valor} ${c.unidad}${c.verificado === "si" ? "" : " (" + c.clase_evidencia + ")"}`).join(" · ") : t("none");
  $("inn-capas").innerHTML =
    `<li><span class="sw" style="background:${COL.limitada}"></span> ${t("mapped")}: <b>${act.length}</b>${act.length ? "" : " — " + t("unknown")}</li>` +
    `<li><span class="sw" style="background:transparent;border:1px solid var(--mut)"></span> ${t("models")}: <b>${modelos}</b> / ${act.length} (UNKNOWN: ${act.length - modelos})</li>` +
    `<li><span class="sw" style="background:transparent;border:1px dashed var(--mut)"></span> ${t("official")}: ${cobTxt}</li>` +
    `<li class="mut">OSM: ${r.pistas_osm ?? "?"} pistas · ${r.limite || "?"} · ${JSON.stringify(r.asociacion || {}).replace(/[{}"]/g, "").replace(/,/g, " · ")}</li>`;
  $("inn-ley").innerHTML = Object.entries(TX[L()].classes).map(([c, n]) => `<span><span class="sw" style="background:${COL[c]}"></span> ${n}${cuenta[c] ? ` (${cuenta[c]})` : ""}</span>`).join("");
  const s = $("inn-asset"); s.innerHTML = `<option value="">${t("pick")}</option>` +
    act.map((a, i) => `<option value="${i}" ${a === sel ? "selected" : ""}>${a.id} · ${a.z == null ? t("none") : Math.round(a.z) + " m"} · ${a.pista_estado || ""}</option>`).join("");
}

function detalle() {
  const box = $("inn-det");
  if (!sel) { box.innerHTML = `<p class="mut">${t("pick")}</p>`; return; }
  const a = sel, n = D.tiempos.length, W = 640, H = 200, p = 30, ys = [-12, 6];
  const X = i => p + i * (W - 2 * p) / (n - 1), Y = v => H - p - (v - ys[0]) * (H - 2 * p) / (ys[1] - ys[0]);
  let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Tw ${a.id}">`;
  [[-6, "optima"], [-4, "eficiente"], [-2, "limitada"], [-1, "marginal"]].forEach(([v, c]) => { svg += `<line x1="${p}" x2="${W - p}" y1="${Y(v)}" y2="${Y(v)}" stroke="${COL[c]}" stroke-dasharray="3 3"/><text x="2" y="${Y(v) + 4}" font-size="10" fill="currentColor">${v}</text>`; });
  let band = "", up = [], lo = [];
  for (let i = 0; i < n; i++) if (a.tw_min[i] != null && a.tw_max[i] != null) { up.push(`${X(i)},${Y(Math.min(ys[1], a.tw_max[i]))}`); lo.unshift(`${X(i)},${Y(Math.max(ys[0], a.tw_min[i]))}`); }
  if (up.length) band = `<polygon points="${up.concat(lo).join(" ")}" fill="rgba(89,169,230,.25)"/>`;
  let line = "", seg = [];
  a.tw_central.forEach((v, i) => { if (v == null) { if (seg.length) line += `<polyline fill="none" stroke="currentColor" stroke-width="1.5" points="${seg.join(" ")}"/>`; seg = []; } else seg.push(`${X(i)},${Y(Math.max(ys[0], Math.min(ys[1], v)))}`); });
  if (seg.length) line += `<polyline fill="none" stroke="currentColor" stroke-width="1.5" points="${seg.join(" ")}"/>`;
  const h = +$("inn-h").value; svg += band + line + `<line x1="${X(h)}" x2="${X(h)}" y1="${p}" y2="${H - p}" stroke="var(--focus)"/>`;
  for (let i = 0; i < n; i += 24) svg += `<text x="${X(i)}" y="${H - 8}" font-size="10" fill="currentColor">${D.tiempos[i].slice(5, 13)}</text>`;
  svg += "</svg>";
  const f = v => v == null ? t("none") : v;
  const win = a.ventanas.length ? a.ventanas.map(w => `${w.desde} UTC · ${w.horas} h`).join("<br>") : t("nowin");
  box.innerHTML = `<p><b>${a.id}</b> · ${NOMBRES[a.estacion]} · ${f(a.z && Math.round(a.z))} m · pendiente ${f(a.pendiente)}° · orientación ${f(a.orientacion)}° · TPI ${f(a.tpi)} m · rad. 21-dic ${f(a.rad21dic)} MJ/m² · Sx N/NW/W/S ${["N","NW","W","S"].map(s => f(a.sx[s])).join("/")} · pista: ${a.pista_estado || t("none")} · modelo de máquina: ${a.modelo_maquina}</p>` +
    `<p class="mut">${t("central")} · ${t("band")} · ${t("wind")}: ${f(a.viento_ms[h])} m/s</p>` + svg +
    `<p><b>${t("windows")}</b><br>${win}</p><p class="mut">${t("flags")}: ${Object.entries(a.marcas_horas || {}).map(([k, v]) => `${k} ${v}`).join(" · ") || "—"}</p>`;
}

function pick(ev) {
  const cv = $("inn-cv"), r = cv.getBoundingClientRect(), mx = (ev.clientX - r.left) * cv.width / r.width, my = (ev.clientY - r.top) * cv.height / r.height;
  let best = null, d = 12;
  pts.forEach(p => { const q = Math.hypot(p.px - mx, p.py - my); if (q < d) { d = q; best = p.a; } });
  if (best) { sel = best; draw(); detalle(); }
}

async function init() {
  try { const r = await fetch("datos/innivacion.json"); if (!r.ok) throw new Error(r.status); D = await r.json(); }
  catch (e) { $("inn-det").innerHTML = `<p class="pend">${t("nodata")}</p>`; return; }
  $("inn-est").innerHTML = Object.entries(NOMBRES).map(([k, v]) => `<option value="${k}">${v}</option>`).join("");
  $("inn-h").max = D.tiempos.length - 1;
  $("inn-meta").textContent = `${D.emitido_utc} · ${D.clase} · ${Object.entries(D.modelos).map(([m, s]) => `${m}: ${s}`).join(" · ")}`;
  $("inn-adv").innerHTML = D.advertencias.map(a => `<li>${a}</li>`).join("");
  $("inn-est").addEventListener("change", () => { sel = null; draw(); detalle(); });
  ["inn-h", "inn-view"].forEach(i => $(i).addEventListener("input", () => { draw(); detalle(); }));
  $("inn-asset").addEventListener("change", e => { const act = D.activos.filter(a => a.estacion === $("inn-est").value); sel = e.target.value === "" ? null : act[+e.target.value]; draw(); detalle(); });
  $("inn-cv").addEventListener("click", pick);
  draw(); detalle();
}
document.getElementById("lang").addEventListener("change", () => { if (D) { draw(); detalle(); } });
init();
})();
