/* MeteoPortinatx v0.7 · GEO-05 E4 · Simulador paramétrico (sombra). Lee datos/simulacion.json
   (scripts/geo05_simulador.py). Resultados de supuestos explícitos: no son probabilidades ni producción real. */
"use strict";
(() => {
const $ = id => document.getElementById(id);
const N = { masella: "Masella", grandvalira: "Grandvalira", "la-molina": "La Molina", "ordino-arcalis": "Ordino Arcalís", "pal-arinsal": "Pal Arinsal",
  "font-romeu": "Font-Romeu", "les-angles": "Les Angles", formigueres: "Formiguères", "porte-puymorens": "Porté-Puymorens" };
const fmt = v => v == null ? "sin dato" : typeof v === "number" ? v.toLocaleString("es-ES") : v;
async function init() {
  let S; try { const r = await fetch("datos/simulacion.json"); if (!r.ok) throw 0; S = await r.json(); }
  catch (e) { $("sim-t").innerHTML = '<p class="pend">sin datos: ejecuta scripts/geo05_simulador.py</p>'; return; }
  const draw = () => {
    const amb = $("sim-amb").value;
    let h = `<table class="snow"><thead><tr><th scope="col">Estación</th><th scope="col">Escenario</th><th scope="col">Agua m³</th><th scope="col">Nieve t</th><th scope="col">Equiv. agua m³</th><th scope="col">Volumen nieve m³</th><th scope="col">Energía MWh</th><th scope="col">Espesor medio cm</th><th scope="col">Hidráulica</th><th scope="col">Retenido 24/48/72 h %</th></tr></thead><tbody>`;
    for (const [slug, nom] of Object.entries(N)) Object.entries(S.escenarios).forEach(([esc, d], k) => {
      const e = d[slug]; const head = k === 0 ? `<th scope="rowgroup" rowspan="3">${nom}</th>` : "";
      if (!e || e.estado === "UNKNOWN") { h += `<tr>${head}<td>${esc}</td><td colspan="8" class="nd">UNKNOWN · ${e ? e.motivo : ""}</td></tr>`; return; }
      const r = e[amb];
      if (!r || r.estado === "UNKNOWN") { h += `<tr>${head}<td>${esc}</td><td colspan="8" class="nd">UNKNOWN · ${r ? r.motivo : ""}</td></tr>`; return; }
      const c = e.conservacion || {}; const ret = ["24h", "48h", "72h"].map(x => c[x] && c[x].retenido_pct != null ? c[x].retenido_pct : "—").join(" / ");
      h += `<tr>${head}<td>${esc}</td><td>${fmt(r.agua_m3)}</td><td>${fmt(r.masa_nieve_t)}</td><td>${fmt(r.equivalente_agua_m3)}</td><td>${fmt(r.volumen_nieve_m3)}</td><td>${fmt(r.energia_MWh)}</td><td>${fmt(r.espesor_medio_cm)}</td><td>${r.hidraulica}${r.horas_limitadas_hidraulica ? ` (${r.horas_limitadas_hidraulica} h al techo)` : ""}</td><td title="${c.ventana_produccion ? "capa de la primera ventana " + c.ventana_produccion.join(" → ") : c.estado || ""}">${ret}</td></tr>`;
    });
    $("sim-t").innerHTML = h + "</tbody></table>";
  };
  $("sim-meta").textContent = `${S.emitido_utc} · ${S.clase}`;
  $("sim-sup").innerHTML = Object.entries(S.motivos).map(([k, m]) => `<li><b>${k}</b>: ${Object.entries(S.supuestos).map(([e, p]) => `${e} ${p[k]}`).join(" · ")} — ${m}</li>`).join("");
  $("sim-adv").innerHTML = S.advertencias.map(a => `<li>${a}</li>`).join("");
  $("sim-amb").addEventListener("change", draw); draw();
}
init();
})();
