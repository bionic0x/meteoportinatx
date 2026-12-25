"""Prototipo vNext G2 (#144): contrato de estado visual en Node y en navegador real, sin red."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from browser_support import CHROME, NODE, ROOT, require_browser  # noqa: E402

ESTADO = r'''
const a = require('node:assert/strict'), E = require(process.argv[1] + '/lab/vnext/estado.js');
const c = require(process.argv[1] + '/docs/ux-review/vNext/casos/casos.json'), k = c.capas_catalogo;
const caso = id => c.casos.find(x => x.id === id).esperado;
// CE-02: sin salto silencioso
const r = E.datoEn(k.cota_efectiva.eje, '2026-11-29T17:00:00Z');
a.deepEqual([r.hay, r.proxima, r.minutos], [false, caso('CE-02').mas_proxima_utc, caso('CE-02').distancia_min]);
a.deepEqual(E.datoEn([], '2026-11-29T17:00:00Z'), {hay: false, proxima: null, minutos: null});
// CE-03 y CE-04: el hueco es un paso propio y la reproducción no cruza de lo observado a lo previsto
const p = E.pasos(k.radar.eje, k.radar.huecos, k.viento_nivel.eje), h = p.findIndex(x => x.t === caso('CE-03').hueco_visible_utc);
a.equal(p[h].naturaleza, 'desconocido');
const u = p.findIndex(x => x.t === caso('CE-04').corte_visible_utc);
a.equal(p[u + 1].naturaleza, caso('CE-04').naturaleza_despues); a.equal(E.siguiente(p, u), null); a.equal(E.siguiente(p, h), h + 1);
a.equal(E.siguiente(p, p.length - 1), null);
// CE-08: el enlace solo lleva claves del contrato y se puede volver a leer
const e = {territorio: 'pirineo', foco: {id: 'font_romeu'}, corte: {a: 'das', b: 'alp'}, tiempo: {valido_utc: '2026-11-29T17:00:00Z'},
  capas: [{id: 'radar', visible: true}, {id: 'viento', visible: false}], gpx: 'secreto', usuario: 'x'};
const q = new URLSearchParams(E.aEnlace(e)); for (const x of q.keys()) a.ok(caso('CE-08').claves_permitidas_en_url.includes(x), x);
a.ok(!E.aEnlace(e).includes('secreto')); a.equal(E.deEnlace(E.aEnlace(e)).capas, 'radar'); a.equal(E.deEnlace('tiempo=<script>&gpx=1').tiempo, undefined); a.equal(E.deEnlace('gpx=1').gpx, undefined);
// Un vértice sin dato no se rellena; el cero medido sigue siendo cero
a.equal(E.enRejilla([0, 1], [0, 1], [1, 2, null, 4], .5, .5), null); a.equal(E.enRejilla([0, 1], [0, 1], [0, 0, 0, 0], .5, .5), 0); a.equal(E.enRejilla([0, 1], [0, 1], [0, 0, 0, 0], 5, .5), null);
// Regla única de nieve: valores exactos, y lo que falta nunca suma como cero ni como calma
const s = (precip, cota, i, racha = 10 * i) => ({t: '2026-11-29T' + String(i).padStart(2, '0') + ':00:00Z', precip, cota, racha});
a.deepEqual([[2, 1500], [2, 1900], [.1, 1500], [null, 1500], [2, null], [.1, null]].map(([p, c]) => E.fase(p, c, 1755)), ['nieve', 'lluvia', 'seco', 'desconocido', 'desconocido', 'seco']);
let z = E.resumen([s(2, 1900, 1), s(2, 1500, 4), s(1.5, 1400, 7), s(0, 1450, 10), s(1, 1450, 13)], 1755);
a.deepEqual([z.nieva, z.desde, z.hasta, z.sigue, z.horasSinDato, z.horas, z.nieve_mm, z.racha, z.cota], [true, s(0, 0, 4).t, s(0, 0, 10).t, true, 0, 15, {valor: 4.5, parcial: false}, {valor: 130, parcial: false}, {valor: 1400, parcial: false}]);
z = E.resumen([s(2, null, 1, null), s(0, 1500, 4)], 1755); a.deepEqual([z.nieva, z.horasSinDato, z.nieve_mm, z.racha], [false, 3, {valor: 0, parcial: true}, {valor: 40, parcial: true}]);
z = E.resumen([s(2, 1500, 1), s(null, 1500, 4)], 1755); a.deepEqual([z.finIncierto, z.sigue, z.hasta], [true, false, s(0, 0, 4).t]);
z = E.resumen([s(null, null, 1, null)], 1755); a.deepEqual([z.nieva, z.nieve_mm, z.racha, z.cota], [false, null, null, null]);
const cuadro = [[0, 0], [2, 0], [2, 2], [0, 2]]; a.deepEqual([E.dentro(cuadro, 1, 1), E.dentro(cuadro, 3, 1)], [true, false]);
const av = {desde: '2026-11-29T18:00:00Z', hasta: '2026-11-30T12:00:00Z'}; a.deepEqual(['2026-11-29T17:59:00Z', '2026-11-29T18:00:00Z', '2026-11-30T12:00:00Z'].map(t => E.vigencia(av, t)), ['antes', 'vigor', 'fin']);
a.equal(E.desfase('2026-11-29T17:00:00Z'), 'UTC+1'); a.equal(E.desfase('2026-07-01T10:00:00Z'), 'UTC+2');
// Los dos idiomas tienen las mismas claves
global.window = {}; require(process.argv[1] + '/lab/vnext/textos.js'); const T = window.VNextTextos;
const claves = (o, b = '') => Object.entries(o).flatMap(([x, v]) => typeof v === 'object' ? claves(v, b + x + '.') : [b + x]).sort();
a.deepEqual(claves(T.es), claves(T.en));
'''

NAVEGADOR = r'''
const {chromium} = require('playwright'), fs = require('node:fs'), path = require('node:path'), a = require('node:assert/strict');
const [chrome, root] = process.argv.slice(1), tipos = {html: 'text/html', js: 'text/javascript', css: 'text/css', json: 'application/json', webp: 'image/webp'};
(async () => {
 const b = await chromium.launch({executablePath: chrome, headless: true, args: ['--no-sandbox']});
 async function abrir(q = '', opciones = {}) {
  const x = await b.newContext({viewport: {width: 1440, height: 900}, timezoneId: 'America/New_York', ...opciones}), p = await x.newPage(), fuera = [];
  p.setDefaultTimeout(8000); p.fallos = []; p.on('pageerror', e => p.fallos.push(e.message)); p.fuera = fuera;
  await p.route('**/*', r => { const u = new URL(r.request().url()); if (u.host !== 'vnext.test') { fuera.push(u.host); return r.abort(); }
   const f = path.join(root, decodeURIComponent(u.pathname)); return fs.existsSync(f) ? r.fulfill({body: fs.readFileSync(f), contentType: tipos[f.split('.').pop()]}) : r.fulfill({status: 404}); });
  await p.goto('http://vnext.test/lab/vnext/index.html' + q); await p.waitForSelector('html[data-listo]'); return p;
 }
 /** Textos con contraste insuficiente sobre su fondo real: leerlos en el DOM no prueba que se vean. */
 const ilegibles = p => p.evaluate(() => {
  const n = c => (c.match(/[\d.]+/g) || []).map(Number), lum = c => c.slice(0, 3).map(v => (v /= 255) <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4).reduce((s, v, i) => s + v * [.2126, .7152, .0722][i], 0);
  return [...document.querySelectorAll('body *')].filter(e => e.offsetParent && !e.closest('svg,:disabled,[aria-disabled=true]') && [...e.childNodes].some(x => x.nodeType === 3 && x.data.trim())).map(e => {
   let f = e, c; do { c = n(getComputedStyle(f).backgroundColor); f = f.parentElement; } while (f && (c[3] ?? 1) < .75);
   const [x, y] = [lum(n(getComputedStyle(e).color)), lum(c)].sort((m, o) => o - m); return [(x + .05) / (y + .05), e.textContent.trim().slice(0, 40)]; }).filter(x => x[0] < 4.5);
 });
 const texto = (p, s) => p.locator(s).innerText(), paso = (p, i) => p.locator(`.p[data-i="${i}"]`).click();
 const estado = p => p.evaluate(() => ({t: VNext.estado.valor.tiempo.valido_utc, f: VNext.estado.valor.foco.id, v: VNext.estado.valor.vista}));
 try {
  let p = await abrir();
  a.match(await texto(p, '#ejemplo'), /inventados\. No es una previsión/);
  a.deepEqual([...new Set(p.fuera)].filter(h => !/^fonts\./.test(h)), [], 'sin terceros salvo tipografía');
  // CE-01: foco y hora se conservan al cambiar de vista
  await p.selectOption('#punto', 'les_angles'); await paso(p, 8); const antes = await estado(p);
  for (const v of ['nieve', 'atmosfera', 'terreno', 'prevision']) { await p.click(`[data-v=${v}]`); const d = await estado(p); a.deepEqual([d.t, d.f, d.v], [antes.t, antes.f, v]); }
  a.match(await texto(p, '#inspector'), /Les Angles/);
  // Al entrar en una vista de previsión desde lo observado, se salta a lo previsto: no hay pronóstico rotulado como medida
  await p.click('[data-v=ahora]'); await paso(p, 5); await p.click('[data-v=prevision]'); a.equal((await estado(p)).t, '2026-11-29T20:00:00Z'); a.match(await texto(p, '#ahora-dice'), /^21:00\s+Pronóstico/);
  await p.click('[data-v=ahora]'); await paso(p, 5); await p.check('#c-precipitacion'); a.match(await texto(p, '#ahora-dice'), /Observado\s+Pronóstico[\s\S]*y, encima, lo que prevé AROME/); await paso(p, 8);
  // El teclado no pierde el sitio al cambiar de punto
  await p.focus('#punto'); await p.selectOption('#punto', 'soldeu'); a.equal(await p.evaluate(() => document.activeElement.id), 'punto'); await p.selectOption('#punto', 'les_angles');
  // Inspector con los valores exactos del archivo; mapa, línea de tiempo y resumen con la misma fase en todos los puntos y horas
  const leeJson = f => JSON.parse(fs.readFileSync(path.join(root, 'lab/vnext/datos', f), 'utf8')), G = leeJson('api/grid.json'), X = leeJson('extras.json'), pois = leeJson('api/core.json').pois, min = t => t.slice(0, 16);
  const en = (f, q) => {                                   // bilineal escrita aparte de la aplicación
   const fx = (q.lon - G.lons[0]) / (G.lons[1] - G.lons[0]), fy = (q.lat - G.lats[0]) / (G.lats[1] - G.lats[0]), i = Math.floor(fx), j = Math.floor(fy), w = G.lons.length, u = fx - i, v = fy - j;
   const c = [f[j * w + i], f[j * w + i + 1], f[(j + 1) * w + i], f[(j + 1) * w + i + 1]]; return c.some(x => x == null) ? null : (c[0] * (1 - u) + c[1] * u) * (1 - v) + (c[2] * (1 - u) + c[3] * u) * v; };
  const horas = X.cota.time.map(min).filter(t => t > '2026-11-29T17:00'), serie = (q, ts = horas) => ts.map(t => { const k = G.time.map(min).indexOf(t); return {t, precip: en(G.fields.precipitation[k], q), racha: en(G.fields.wind_gusts_10m[k], q), cota: en(X.cota.m[X.cota.time.map(min).indexOf(t)], q)}; });
  const faseDe = (x, q) => x.precip == null ? 'desconocido' : x.precip < .3 ? 'seco' : x.cota == null ? 'desconocido' : q.alt_dem >= x.cota ? 'nieve' : 'lluvia';
  let vistos = new Set();
  for (const q of pois.filter((_, i) => i % 9 === 0)) {
   const quiere = serie(q), ve = await p.evaluate(([id, ts]) => { const S = VNext.estado; return ts.map(t => { S.cambiar({foco: {id}, tiempo: {valido_utc: t + ':00Z'}});
     const m = [...document.querySelectorAll('#inspector tbody tr')].map(f => f.children[1].textContent);
     return {m, marcas: [...document.querySelectorAll('.p')].map(e => (e.querySelector('u') || {}).className || 'seco')}; }); }, [q.id, horas]);
   const numero = x => /Desconocido/.test(x) ? null : Number(x.replace('−', '-').replace(/\./g, '').replace(',', '.').match(/-?[\d.]+/)[0]);
   quiere.forEach((x, i) => { const [, , pr, ra, , co] = ve[i].m.map(numero); vistos.add(faseDe(x, q));
    for (const [visto, real, tol] of [[pr, x.precip, .051], [ra, x.racha, .51], [co, x.cota, .51]]) a.ok(real == null ? visto == null : visto != null && Math.abs(visto - real) <= tol, `${q.id} ${x.t} ${visto} ${real}`); });
   a.deepEqual(ve[0].marcas.slice(-horas.length), quiere.map(x => faseDe(x, q)), 'línea de tiempo ' + q.id);
   a.deepEqual(await p.evaluate(() => [...document.querySelectorAll('#inspector svg circle')].map(c => c.getAttribute('class'))), serie(q, ['2026-11-29T17:00', ...horas]).map(x => faseDe(x, q)).filter(k => /nieve|lluvia/.test(k)), 'gráfico ' + q.id);
  }
  a.ok(['nieve', 'lluvia', 'seco'].every(k => vistos.has(k)));
  await p.selectOption('#punto', 'les_angles'); await paso(p, 8);
  // Mapa: qué marca se dibuja en cada caso, y que la aplicación le pasa los campos de la hora elegida
  const marcas = await p.evaluate(() => {
   const anota = () => { const l = []; return [l, new Proxy({}, {get: (_, k) => k === 'log' ? l : (...x) => { l.push([k, ...x]); return {addColorStop() {}}; }, set: (_, k, v) => { l.push([k, v]); return true; }})]; };
   const una = (precip, cota) => { const [l, g] = anota(); VNextCapas.semitono(g, {aCoordenadas: () => [0, 0]}, {precip: {v: precip}, cota: {v: cota}, leer: c => c.v, altitud: () => 1700, fase: VNextEstado.fase}, 5, 5);
    return !l.length || l.every(x => typeof x[1] === 'number' || x[0] === 'lineWidth') ? 'nada' : l.some(x => x[0] === 'fill') ? 'lleno' : l.some(x => x[0] === 'arc') ? 'anillo' : l.some(x => x[0] === 'stroke') ? 'aspa' : 'nada'; };
   const raya = v => { const [l, g] = anota(); VNextCapas.aviso(g, {proyectar: () => [0, 0]}, [[0, 0], [1, 1]], '#f80', v); return l.find(x => x[0] === 'setLineDash')[1].length > 0; };
   const S = VNext.estado, orig = {...VNextCapas}, visto = {}, ver = (t, capas) => { VNextCapas.semitono = (g, m, d) => { visto.d = d; }; VNextCapas.aviso = (...x) => { visto.vigor = x[4]; };
    S.cambiar({tiempo: {valido_utc: t}, capas: ['precipitacion', 'aviso'].map(id => ({id, visible: true}))}); };
   const antes = S.valor; ver('2026-11-29T17:00:00Z'); return new Promise(ok => requestAnimationFrame(() => requestAnimationFrame(() => { const v1 = visto.vigor; ver('2026-11-30T02:00:00Z');
    requestAnimationFrame(() => requestAnimationFrame(() => { const d = visto.d, q = [[1.6, 42.5], [2.04, 42.5], [1.85, 42.7]]; Object.assign(VNextCapas, orig); S.cambiar({tiempo: antes.tiempo, capas: antes.capas});
     ok({casos: [una(3, 1500), una(3, 1900), una(null, 1500), una(3, null), una(.1, 1500)], raya: [raya(true), raya(false)], vigor: [v1, visto.vigor], campos: q.map(([x, y]) => [d.leer(d.precip, x, y), d.leer(d.cota, x, y), d.altitud(x, y)])}); })); }))); });
  a.deepEqual([marcas.casos, marcas.raya, marcas.vigor], [['lleno', 'anillo', 'aspa', 'aspa', 'nada'], [false, true], [false, true]]);
  const M = leeJson('api/dem.json'), H = Buffer.from(M.data, 'base64'), alt = (x, y) => H.readUInt16LE(2 * (Math.round((M.lat_n - y) / M.step) * M.nlon + Math.round((x - M.lon_w) / M.step)));
  [[1.6, 42.5], [2.04, 42.5], [1.85, 42.7]].forEach(([lon, lat], i) => { const k = G.time.map(min).indexOf('2026-11-30T02:00'), c = X.cota.time.map(min).indexOf('2026-11-30T02:00'), real = [en(G.fields.precipitation[k], {lon, lat}), en(X.cota.m[c], {lon, lat})];
   real.forEach((v, j) => a.ok(Math.abs(v - marcas.campos[i][j]) < 1e-6, 'campo del mapa')); a.equal(marcas.campos[i][2], alt(lon, lat)); });
  // Naturaleza de cada fila del inspector, y la estación antigua se ve tramada
  a.deepEqual(await p.locator('#inspector tbody .sello').evaluateAll(l => l.map(e => e.className.replace('sello ', ''))), ['desconocido', 'pronostico', 'pronostico', 'pronostico', 'pronostico', 'diagnostico']);
  a.match(await texto(p, '#panel .fuentes'), /No sustituye a AEMET, Protección Civil, Meteocat, SMA ni Météo-France[\s\S]*todos los derechos reservados/);
  // CE-02: a una hora prevista, la medida no se arrastra
  a.match(await texto(p, '#inspector tbody tr:first-child'), /Desconocido[\s\S]*Sin dato a esta hora[\s\S]*17:40/);
  // CE-03: el hueco de radar queda a la vista. «Ahora» vuelve a la última observación
  await p.click('[data-v=ahora]'); a.equal((await estado(p)).t, '2026-11-29T17:00:00Z');
  a.equal(await p.locator('#inspector tbody .sello').first().getAttribute('class'), 'sello observado');
  a.match(await p.locator('.m.viejo b').first().evaluate(e => getComputedStyle(e).borderTopStyle), /dashed/); a.equal(await p.locator('.m.est:not(.viejo):not(.fuera) b').first().evaluate(e => getComputedStyle(e).backgroundImage), 'none'); await paso(p, 2); a.match(await texto(p, '#ahora-dice'), /17:30[\s\S]*Desconocido[\s\S]*No hay imagen/); a.match(await texto(p, '#leyenda'), /Sin dato a esta hora/);
  // CE-04: la reproducción se detiene en la última observación
  await paso(p, 4); await p.click('#reproducir'); await p.waitForFunction(() => VNext.estado.valor.tiempo.valido_utc === '2026-11-29T17:00:00Z' && !VNext.reproduciendo);
  // El aviso oficial dice si está en vigor a la hora elegida
  a.match(await texto(p, '#oficial'), /Aún no ha empezado/); await paso(p, 7); a.match(await texto(p, '#oficial'), /En vigor a la hora elegida/);
  // CE-12: teclado y anuncio con hora, zona y naturaleza
  await paso(p, 5); await p.focus('#barra'); await p.keyboard.press('ArrowRight');
  a.match(await p.getAttribute('#barra', 'aria-valuetext'), /29 de noviembre, 21:00, UTC\+1\. Se ve lo que prevé AROME[\s\S]*ejecución 06 UTC/);
  await p.keyboard.press('Space'); await p.waitForFunction(() => VNext.reproduciendo); await p.keyboard.press('Space'); a.equal(await p.evaluate(() => VNext.reproduciendo), false);
  // Mapa con teclado
  const lugar = () => p.evaluate(() => VNext.motor.proyectar(2, 42.5).map(Math.round)); const l0 = await lugar(); await p.focus('#mapa'); for (let i = 0; i < 4; i++) await p.keyboard.press('+'); const l1 = await lugar(); a.notDeepEqual(l1, l0); await p.keyboard.press('ArrowRight'); a.equal(l1[0] - (await lugar())[0], 70); await p.keyboard.press('ArrowLeft'); for (let i = 0; i < 4; i++) await p.keyboard.press('-');
  // Mapa: clic en un punto cualquiera y equivalente en texto
  await p.mouse.click(700, 330); a.match(await texto(p, '#inspector h2'), /cerca de /); await p.click('#texto summary'); a.match(await texto(p, '#texto'), /Aviso oficial ficticio/);
  // Inglés completo y sin restos
  await p.click('#idioma'); a.equal(await p.getAttribute('html', 'lang'), 'en'); a.deepEqual(await ilegibles(p), []); a.doesNotMatch(await texto(p, 'body'), /fictici[oa]|Nevadas|Pronóstico|Desconocido|Observado|Capas|Racha|Reproducir|Aviso/);
  a.deepEqual(p.fallos, []); await p.context().close();

  // CE-09: todo desconocido, nunca calma ni ceros
  p = await abrir('?caso=desconocido'); a.equal(await p.locator('.m.est:not(.fuera)').count(), 0); a.match(await texto(p, '#oficial'), /no significa que no haya riesgo/);
  for (const v of ['ahora', 'prevision', 'nieve']) { await p.click(`[data-v=${v}]`); a.doesNotMatch(await texto(p, '#inspector'), /\b0(,0)? (mm|km|°C)/); }
  // Sin dato, el mapa se cubre de trama: el relieve limpio parecería calma
  await p.click('[data-v=prevision]'); a.match(await texto(p, '#ahora-dice'), /Desconocido[\s\S]*No hay datos/);
  const pinta = q => q.evaluate(() => { const c = document.querySelector('#sobre'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) n += d[i] > 60; return n / (d.length / 4); });
  a.ok(await pinta(p) > .35, 'velo ' + await pinta(p)); await p.click('[data-v=terreno]'); a.ok(await pinta(p) < .2, 'sin capas de datos no hay velo');
  a.deepEqual(p.fallos, []); await p.context().close();
  p = await abrir('?caso=desconocido', {viewport: {width: 390, height: 844}}); a.match(await texto(p, '#hoy'), /No se puede valorar la nieve/); a.deepEqual(await ilegibles(p), []);
await p.context().close();

  // Error de carga: se dice, se ofrece reintentar y no queda meteorología pintada
  p = await abrir('?caso=error'); a.match(await texto(p, '#avisos-estado'), /No se han podido cargar[\s\S]*Reintentar/); a.equal(await p.locator('.m').count(), 0); a.equal(await p.locator('#reproducir').isVisible(), false); await p.click('#zoom button'); a.match(await texto(p, '#ejemplo'), /inventados/); a.deepEqual(p.fallos, []); await p.context().close();
  p = await abrir('?caso=relieve'); a.match(await texto(p, '#avisos-estado'), /No se ha podido cargar el relieve/); a.match(await texto(p, '#ejemplo'), /inventados/); a.deepEqual(p.fallos, []); await p.context().close();
  // Enlace: un punto libre vuelve a su sitio; capas inválidas y texto hostil no rompen ni ejecutan nada
  p = await abrir('#foco=1.7123,42.6011&capas=nada,%3Cimg%20src=x%20onerror=window.mal=1%3E&vista=ahora'); a.match(await texto(p, '#inspector h2'), /cerca de /); a.ok(await p.locator('#capas input:checked').count() > 0); a.equal(await p.evaluate(() => window.mal), undefined); a.deepEqual(p.fallos, []); await p.context().close();
  // Datos hostiles en el JSON: se ven como texto y no ejecutan nada, también en «Hoy»
  for (const viewport of [{width: 1440, height: 900}, {width: 390, height: 780}]) {
   const x = await b.newContext({viewport}), h = await x.newPage(), malo = '<img src=x onerror=window.mal=1>';
   await h.route('**/*', r => { const u = new URL(r.request().url()), f = path.join(root, u.pathname); if (u.host !== 'vnext.test' || !fs.existsSync(f)) return r.abort(); let body = fs.readFileSync(f);
    if (/core\.json$/.test(f)) { const c = JSON.parse(body); c.modelo_nombre[c.modelos[0]] = malo; Object.assign(c.avisos[0], {organismo: malo, area: malo, evento: malo, nivel: malo}); c.pois.forEach(q => { q.nombre += malo; }); c.pois.at(-1).id = '"' + '>' + malo; body = JSON.stringify(c); }
    return r.fulfill({body, contentType: tipos[f.split('.').pop()]}); });
   await h.goto('http://vnext.test/lab/vnext/index.html'); await h.waitForSelector('html[data-listo]', {timeout: 8000});
   if (viewport.width > 820) for (const v of ['prevision', 'nieve', 'ahora']) await h.click(`[data-v=${v}]`);
   a.deepEqual(await h.evaluate(() => [window.mal, document.querySelectorAll('img').length]), [undefined, 0]); await x.close();
  }
  // CE-05: una ejecución más reciente se anuncia, no se empalma
  p = await abrir('?caso=ejecucion'); a.match(await texto(p, '#avisos-estado'), /12 UTC[\s\S]*no se mezclan/); await p.context().close();
  // MapLibre no disponible: el motor propio toma el relevo y se avisa
  p = await abrir('?motor=maplibre'); a.equal(await p.getAttribute('html', 'data-listo'), 'lienzo'); a.match(await texto(p, '#avisos-estado'), /MapLibre no está disponible/); await p.context().close();

  // Móvil: abre con la respuesta, sin desbordes, objetivos táctiles y CE-06
  for (const width of [390, 320]) {
   p = await abrir('', {viewport: {width, height: 780}, hasTouch: true, isMobile: true, reducedMotion: 'reduce'});
   a.equal(await p.getAttribute('body', 'data-pantalla'), 'hoy'); a.match(await texto(p, '.respuesta'), /El modelo espera nieve en Font-Romeu desde el domingo a las 23:00 hasta el lunes a las 14:00\./);
   a.equal(await p.evaluate(() => VNext.reproduciendo), false); a.match(await texto(p, '#hoy .oficial'), /Font-Romeu está fuera de la zona avisada[\s\S]*Todavía no ha empezado/); a.match(await texto(p, '#hoy dl'), /13 mm[\s\S]*72 km\/h\s+o más/); a.match(await texto(p, '#hoy .fuentes'), /No sustituye a AEMET/);
   await p.focus('#punto-hoy'); await p.selectOption('#punto-hoy', 'ax'); a.equal(await p.evaluate(() => document.activeElement.id), 'punto-hoy'); a.match(await texto(p, '#hoy'), /no da nieve en Ax-les-Thermes en las próximas 48 horas[\s\S]*está dentro de la zona avisada[\s\S]*\b0 mm/); await p.selectOption('#punto-hoy', 'font_romeu');
   await p.evaluate(() => scrollTo(0, 900)); a.ok(await p.evaluate(() => document.querySelector('.ejemplo').getBoundingClientRect().top >= 0), 'el cartel acompaña'); await p.evaluate(() => scrollTo(0, 0));
   for (const s of ['hoy', 'mapa', 'capas']) {
    await p.click(`#abajo [data-p=${s}]`); a.deepEqual(await ilegibles(p), [], s);
    const m = await p.evaluate(() => ({sobra: document.documentElement.scrollWidth - innerWidth,
     bajos: [...document.querySelectorAll('button:not(.m),select')].filter(e => e.offsetParent && e.offsetHeight < 44).map(e => e.id || e.textContent),
     chico: [...document.querySelectorAll('body *')].filter(e => e.offsetParent && !e.closest('svg') && [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim()) && parseFloat(getComputedStyle(e).fontSize) < 13).map(e => e.textContent)}));
    a.deepEqual(m, {sobra: 0, bajos: [], chico: []}, width + ' ' + s);
   }
   // Sin las tipografías propias la letra de reserva puede ser mucho más ancha: nada debe desbordar ni pisarse
   for (const caso of ['', '?caso=desconocido']) {
    const w = await abrir(caso, {viewport: {width, height: 780}}); await w.addStyleTag({content: '*{letter-spacing:.12em!important}'});
    for (const s of ['hoy', 'mapa', 'capas']) {
     await w.click(`#abajo [data-p=${s}]`);
     a.deepEqual(await w.evaluate(() => ({sobra: document.documentElement.scrollWidth - innerWidth, pisan: [...document.querySelectorAll('#hoy dd,#hoy dt,td,th,#abajo button')].filter(e => { if (!e.offsetParent) return false; const g = document.createRange(); g.selectNodeContents(e); return g.getBoundingClientRect().right > e.getBoundingClientRect().right + 1.5; }).map(e => e.textContent)})), {sobra: 0, pisan: []}, `letra ancha ${width} ${caso} ${s}`);
    }
    await w.context().close();
   }
   await p.click('#abajo [data-p=hoy]'); await p.click('#ver-mapa'); a.deepEqual(await estado(p), {t: '2026-11-29T23:00:00Z', f: 'font_romeu', v: 'nieve'}); a.deepEqual(p.fallos, []); await p.context().close();
  }
 } finally { await b.close(); }
})().catch(e => { console.error(e); process.exit(1); });
'''


class VNextPrototipo(unittest.TestCase):
    def node(self, code, *args):
        done = subprocess.run([NODE, "-e", code, *args], cwd=ROOT, capture_output=True, text=True, timeout=150)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    @unittest.skipUnless(NODE, "Node required")
    def test_estado_cumple_los_casos_del_contrato(self):
        self.node(ESTADO, str(ROOT))

    def test_contrato_en_navegador(self):
        require_browser(self)
        self.node(NAVEGADOR, CHROME, str(ROOT))

    def test_datos_de_ejemplo_y_sin_publicar(self):
        core = json.loads((ROOT / "lab/vnext/datos/api/core.json").read_text(encoding="utf-8"))
        self.assertIs(core["ejemplo"], True)
        self.assertTrue(all("ficticio" in a["organismo"] for a in core["avisos"]))
        self.assertTrue(all(o["red"] == "Estación de ejemplo" for o in core["obs"]))
        grid = json.loads((ROOT / "lab/vnext/datos/api/grid.json").read_text(encoding="utf-8"))
        contract = json.loads((ROOT / "docs/ux-review/UI-00/contratos/pirineo_grid.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(set(grid["fields"]), set(contract["fields"]))
        cells = len(grid["lats"]) * len(grid["lons"])
        self.assertTrue(all(len(f) == cells for v in grid["fields"].values() for f in v))
        # La web solo lleva «Hoy» con datos reales: ni el mapa ni los datos inventados
        self.assertEqual(re.findall(r".*vnext.*", (ROOT / "scripts/build_site.py").read_text(encoding="utf-8")),
                         ["        from build_vnext_preview import stage_today"])
        with tempfile.TemporaryDirectory() as tmp:
            sys.path.insert(0, str(ROOT / "scripts"))
            from build_vnext_preview import stage_today
            stage_today(Path(tmp) / "hoy")
            names = {p.name for p in (Path(tmp) / "hoy").iterdir()}
        self.assertEqual(names, {"index.html", "estilo.css", "textos.js", "estado.js", "reales.js", "hoy.js", "hoy-comun.js",
                                 "hoy-real.js", "public_fetch.js", "tipos"})


if __name__ == "__main__":
    unittest.main()
