"""Prototipo vNext G3 (#145): relieve 3D, animación y escenarios esquemáticos, en Node y en navegador real, sin red."""
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from browser_support import CHROME, NODE, ROOT, require_browser  # noqa: E402

ESCENARIOS = r'''
const a = require('node:assert/strict'), fs = require('node:fs'), raiz = process.argv[1], X = require(raiz + '/lab/vnext/escenarios.js');
for (const id of X.IDS) for (const l of X.lineas(id)) { a.ok(l.length > 10); for (const p of l) a.ok(p.length === 3 && p.every(Number.isFinite) && p[1] > 42.2 && p[1] < 42.9 && p[2] > 500 && p[2] < 4500); a.ok(l[0][1] > 42.8, 'llega del norte'); }
a.ok(X.lineas('bloqueo').every(l => l.every(([x, y]) => y > X.cresta(x))), 'bloqueado no cruza la cresta');
a.ok(X.lineas('paso').every(l => l.at(-1)[1] < X.cresta(l[0][0]) && Math.max(...l.map(p => p[2])) > 3200), 'el que pasa cruza por encima');
// Es un dibujo: ni horas ni datos detrás
a.doesNotMatch(fs.readFileSync(raiz + '/lab/vnext/escenarios.js', 'utf8'), /Date|fetch|require\(|grid|ejecucion/);
global.window = {}; require(raiz + '/lab/vnext/textos.js');
for (const [z, si, malo] of [['es', /no es previsión/, /previsi|pronóst|probab|hoy (?!ni)|mañana/i], ['en', /not a forecast/, /forecast|probab|tomorrow/i]]) { const t = window.VNextTextos[z]; a.match(t.n.escenario, si); a.doesNotMatch(JSON.stringify(t.esc), malo); }
'''

COMUN = r'''
const {chromium} = require('playwright'), fs = require('node:fs'), path = require('node:path'), a = require('node:assert/strict');
const [chrome, root] = process.argv.slice(1), tipos = {html: 'text/html', js: 'text/javascript', css: 'text/css', json: 'application/json', webp: 'image/webp', png: 'image/png'};
let b;
async function abrir(q = '', {sinTeselas, antes, rejilla, ...opciones} = {}) {
 const x = await b.newContext({viewport: {width: 1200, height: 760}, reducedMotion: 'no-preference', ...opciones}), p = await x.newPage(); p.setDefaultTimeout(12000); p.fallos = []; p.teselas = []; p.fuera = [];
 p.on('pageerror', e => p.fallos.push(e.message)); if (antes) await p.addInitScript(antes);
 await p.route('**/*', r => { const u = new URL(r.request().url()); if (u.host !== 'vnext.test') { p.fuera.push(u.host); return r.abort(); } const f = path.join(root, u.pathname);
  if (/\/dem\/\d+\//.test(u.pathname)) { p.teselas.push(u.pathname.split('/dem/')[1]); if (sinTeselas === 'cuelga') return; if (sinTeselas) return r.fulfill({status: 404}); }
  if (rejilla && /(grid|extras)\.json$/.test(f)) { const g = JSON.parse(fs.readFileSync(f)); rejilla(g, path.basename(f)); return r.fulfill({body: JSON.stringify(g), contentType: tipos.json}); }
  return fs.existsSync(f) ? r.fulfill({body: fs.readFileSync(f), contentType: tipos[f.split('.').pop()]}) : r.fulfill({status: 404}); });
 await p.goto('http://vnext.test/lab/vnext/index.html' + q); await p.waitForSelector('html[data-listo]'); return p;
}
const texto = (p, s) => p.locator(s).innerText(), paso = (p, i) => p.click(`.p[data-i="${i}"]`), motor = p => p.getAttribute('html', 'data-motor');
const quieto = async p => { await p.waitForFunction(() => VNext.motor.tresD && VNext.motor.quieto()); await p.waitForTimeout(60); await p.waitForFunction(() => VNext.motor.quieto()); };
const en3d = async p => { await p.click('#tres'); await quieto(p); };
const estado = p => p.evaluate(() => JSON.stringify(VNext.estado.valor));
/** Proporción de píxeles del relieve que cumplen algo. Se mira lo pintado, no las variables. */
const pinta = async (p, regla) => { await quieto(p); await p.evaluate(() => document.querySelectorAll('.suelto,#marcas,#sobre').forEach(e => e.style.visibility = 'hidden')); const f = (await p.locator('#mapa').screenshot()).toString('base64'); await p.evaluate(() => document.querySelectorAll('.suelto,#marcas,#sobre').forEach(e => e.style.visibility = ''));
 return p.evaluate(async ([f, regla]) => { const i = new Image(); i.src = 'data:image/png;base64,' + f; await i.decode(); const c = document.createElement('canvas'); c.width = i.width; c.height = i.height; const g = c.getContext('2d'); g.drawImage(i, 0, 0); const d = g.getImageData(0, 0, c.width, c.height).data, r = eval(regla); let n = 0; for (let k = 0; k < d.length; k += 4) n += r(d[k], d[k + 1], d[k + 2]) ? 1 : 0; return n / (d.length / 4); }, [f, regla]); };
const BLANCO = '(r, g, b) => r > 225 && g > 230', NARANJA = '(r, g, b) => r > 225 && g > 110 && g < 175 && b < 110', AZUL = '(r, g, b) => b > 180 && b - r > 90', TODO = '(r, g, b) => r + g + b > 90';
(async () => {
 b = await chromium.launch({executablePath: chrome, headless: true, args: ['--no-sandbox', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']});
 try { /*PRUEBA*/ } finally { await b.close(); }
})().catch(e => { console.error(e); process.exit(1); });
'''

RELIEVE = r'''
  let p = await abrir(); a.deepEqual(p.teselas, [], 'el relieve 3D no pesa hasta que se pide');
  // CE-01: cambiar de dibujo no cambia foco, hora, capas ni corte
  await p.click('[data-v=nieve]'); await paso(p, 8); await p.selectOption('#punto', 'les_angles'); const antes = await estado(p); await en3d(p); a.equal(await motor(p), 'relieve3d'); a.equal(await estado(p), antes); a.equal(await p.locator('#mapa canvas.base').count(), 1);
  a.ok(p.teselas.length > 0 && p.teselas.length <= 30 && new Set(p.teselas).size === p.teselas.length && p.teselas.every(t => /^(8|9|10)\//.test(t)), 'teselas por niveles: ' + p.teselas.length);
  a.match(await texto(p, '#inspector'), /Les Angles/); a.match(await texto(p, '#oficial'), /En vigor a la hora elegida/);
  // Niveles de detalle: de lejos, teselas gruesas; de cerca, finas; y nunca huecos a mitad de carga
  a.deepEqual(await p.evaluate(async () => { const m = VNext.motor, marco = () => new Promise(requestAnimationFrame), ver = async d => { m.camara.d = d; m.girar(0); do await marco(); while (!m.quieto()); await marco(); return m.detalle; }; const l = await ver(260), c = await ver(12); return [Math.min(...l) < 10, Math.max(...c)]; }), [true, 10]);
  // Las altitudes del relieve son las reales y un punto de pantalla vuelve a su sitio
  const ida = await p.evaluate(() => { const m = VNext.motor; m.mirarA(1.95, 42.5, 60, 20, 40); return new Promise(ok => requestAnimationFrame(() => requestAnimationFrame(() => ok([[1.85, 42.52], [2.04, 42.5], [1.95, 42.45]].map(([x, y]) => { const [u, v] = m.proyectar(x, y), g = m.aCoordenadas(u, v); return [m.visible(x, y), Math.hypot((g[0] - x) * 82, (g[1] - y) * 111)]; }))))); });
  a.ok(ida.filter(x => x[0]).length >= 2 && ida.every(([v, km]) => !v || km < .4), JSON.stringify(ida));
  // CE-07: exagerar solo cambia el dibujo
  const alt = () => p.evaluate(() => { const f = VNext.motor.altitud(2.042, 42.504); return Math.round(f); }), a1 = await alt(), ficha = await texto(p, '#inspector h2'), y1 = await p.evaluate(() => VNext.motor.proyectar(2.042, 42.504)[1]);
  await p.selectOption('#exagera', '2'); await quieto(p); a.equal(await alt(), a1); a.ok(a1 > 1500 && a1 < 2000); a.equal(await texto(p, '#inspector h2'), ficha); a.match(await texto(p, '#exagera-dice'), /exageración 2× \(solo visual\)/i); a.notEqual(await p.evaluate(() => VNext.motor.proyectar(2.042, 42.504)[1]), y1);
  await p.selectOption('#exagera', '1'); a.match(await texto(p, '#exagera-dice'), /Sin exagerar/); a.equal(await p.evaluate(() => VNext.estado.valor.camara3d.exageracion), 1);
  // Teclado y botones: girar, inclinar y desplazar
  const cam = () => p.evaluate(() => { const c = VNext.motor.camara; return [c.rumbo, c.inclinacion, c.x, c.z].map(v => Math.round(v * 100)); }); let c0 = await cam(); await p.focus('#mapa'); await p.keyboard.press('Shift+ArrowRight'); let c1 = await cam(); a.notEqual(c1[0], c0[0]); a.deepEqual(c1.slice(2), c0.slice(2)); await p.keyboard.press('ArrowRight'); a.notDeepEqual((await cam()).slice(2), c1.slice(2)); await p.click('[data-g="0,-8"]'); a.equal((await cam())[1], c1[1] - 800);
  // Desde arriba del todo sigue habiendo mapa; el norte se señala al girar; y la cámara se conserva al ir y volver
  for (let i = 0; i < 9; i++) await p.click('[data-g="0,-8"]'); a.ok(await pinta(p, TODO) > .25, 'vista cenital'); await p.click('[data-g="15,0"]'); a.match(await p.locator('#norte i').getAttribute('style'), /rotate\(-/); a.match(await p.getAttribute('#norte', 'aria-label'), /La vista mira al /);
  const c2 = await cam(); await p.click('#tres'); a.equal(await motor(p), 'lienzo'); await en3d(p); a.deepEqual(await cam(), c2);
  a.deepEqual(await p.locator('#mandos3d button,#tres').evaluateAll(l => l.filter(e => !e.getAttribute('aria-label')).length), 0);
  // Volver al mapa: mismo estado, sin restos del 3D
  const fin = await estado(p); await p.click('#tres'); a.equal(await motor(p), 'lienzo'); a.equal(await estado(p), fin); a.equal(await p.locator('#mapa canvas.base').count(), 1); a.equal(await p.locator('#exagera-dice').isVisible(), false); a.deepEqual(p.fuera.filter(h => !/^fonts\./.test(h)), []); a.deepEqual(p.fallos, []); await p.context().close();
'''

CAPAS = r'''
  let p = await abrir('', {reducedMotion: 'reduce'}); await en3d(p);
  const solo = async (...ids) => { await p.evaluate(ids => VNext.estado.cambiar({capas: VNext.estado.valor.capas.map(c => ({...c, visible: ids.includes(c.id)}))}), ids); };
  await solo(); await paso(p, 5); const limpio = {b: await pinta(p, BLANCO), n: await pinta(p, NARANJA), z: await pinta(p, AZUL)}; a.ok(limpio.n < .001 && limpio.z < .001, JSON.stringify(limpio));
  // Observado: el eco se ve a su hora; en el hueco de las 17:30 (CE-03) hay trama, no cielo limpio
  await solo('radar'); a.ok(await pinta(p, AZUL) > .02); const gris = '(r, g, b) => r > 105 && Math.abs(r - g) < 14 && Math.abs(g - b) < 14 && b > 108', sin = await pinta(p, gris); await paso(p, 2); a.ok(await pinta(p, AZUL) < .001); a.ok(await pinta(p, gris) > sin + .05, 'hueco velado'); a.match(await texto(p, '#ahora-dice'), /17:30[\s\S]*Desconocido/);
  // CE-04: a una hora prevista el radar no se arrastra
  await p.evaluate(() => VNext.estado.cambiar({tiempo: {valido_utc: '2026-11-30T02:00:00Z'}})); a.ok(await pinta(p, AZUL) < .001); a.ok(await pinta(p, gris) > sin + .05);
  // Pronóstico: nieve blanca y lluvia en anillo azul; nada donde no hay precipitación
  await solo('precipitacion'); a.ok(await pinta(p, BLANCO) > limpio.b + .02); await paso(p, 18); a.ok(await pinta(p, BLANCO) < limpio.b + .004);
  // Diagnóstico y aviso oficial
  await paso(p, 8); await solo('aviso'); const contorno = JSON.parse(fs.readFileSync(root + '/lab/vnext/datos/api/core.json')).avisos[0].contorno;
  const seguido = async () => { await pinta(p, NARANJA); const v = await p.evaluate(async c => { const m = VNext.motor, q = []; c.forEach((A, i) => { const B = c[(i + 1) % c.length]; for (let k = 0; k < 40; k++) { const x = A[0] + (B[0] - A[0]) * k / 40, y = A[1] + (B[1] - A[1]) * k / 40; if (m.visible(x, y)) q.push(m.proyectar(x, y).slice(0, 2)); } }); return q; }, contorno);
   await p.evaluate(() => document.querySelectorAll('.suelto,#marcas,#sobre').forEach(e => e.style.visibility = 'hidden')); const f = (await p.locator('#mapa').screenshot()).toString('base64'); await p.evaluate(() => document.querySelectorAll('.suelto,#marcas,#sobre').forEach(e => e.style.visibility = ''));
   return p.evaluate(async ([f, v]) => { const i = new Image(); i.src = 'data:image/png;base64,' + f; await i.decode(); const c = document.createElement('canvas'); c.width = i.width; c.height = i.height; const g = c.getContext('2d'); g.drawImage(i, 0, 0); const en = v.filter(([x, y]) => x > 8 && y > 8 && x < i.width - 8 && y < i.height - 8); return en.filter(([x, y]) => { const d = g.getImageData(x - 4, y - 4, 9, 9).data; for (let k = 0; k < d.length; k += 4) if (d[k] > 225 && d[k + 1] > 110 && d[k + 1] < 175 && d[k + 2] < 110) return true; return false; }).length / en.length; }, [f, v]); };
  const lleno = await seguido(); await paso(p, 5); const rota = await seguido(); a.ok(lleno > .9 && rota > .4 && rota < .92, `marco seguido en vigor y a trazos antes: ${lleno} ${rota}`); await paso(p, 8); await solo('cota'); a.ok(await pinta(p, '(r, g, b) => r + g + b > 560') > .02);
  // Un vértice sin dato no se pinta como sequía: aspas
  const aspas = '(r, g, b) => r > 132 && r < 145 && g > 146 && g < 160 && b > 154 && b < 168'; await solo('precipitacion'); const s0 = await pinta(p, aspas);
  await p.evaluate(() => { const f = VNext.campos(); VNext.motor.datos({campos: {...f, precip: f.precip.map(() => null)}, precipitacion: true}); }); a.ok(await pinta(p, aspas) > s0 + .01, 'aspas');
  // Corte: se abre el terreno, con altitudes reales y la cota en la cara; el corte del panel sigue ahí para quien no vea el 3D
  await solo('cota'); const entero = await pinta(p, TODO); await p.click('#cortar'); await quieto(p); a.equal(await p.evaluate(() => VNext.estado.valor.cortar), true); a.ok(await p.evaluate(() => { const m = VNext.motor, c = VNext.estado.valor.corte; return m.rayo(m.proyectar(1.75, 42.3)[0], m.proyectar(1.75, 42.3)[1]) === null || !m.visible(1.75, 42.3); }), 'el lado cercano se ha retirado'); a.ok(entero > .2); const abierto = await pinta(p, TODO); await p.evaluate(() => VNext.motor.cortar(null)); a.ok(await pinta(p, TODO) > abierto + .1, 'el terreno cercano no se dibuja con el corte'); a.match(await texto(p, '#corte'), /Andorra la Vella[\s\S]*Font-Romeu/);
  a.deepEqual(p.fallos, []); await p.context().close();
  // CE-09 en 3D: todo desconocido se ve velado
  p = await abrir('?caso=desconocido', {reducedMotion: 'reduce'}); await en3d(p); await p.click('[data-v=prevision]'); a.ok(await pinta(p, gris) > .08); a.equal(await p.locator('.m.est:not(.fuera)').count(), 0); a.deepEqual(p.fallos, []); await p.context().close();
'''

GEOGRAFIA = r'''
  // Con formas sintéticas pequeñas y la cámara girada: lo pintado cae donde dicen sus coordenadas
  let p = await abrir('', {reducedMotion: 'reduce'}); await en3d(p);
  // Con `base`, cuenta lo que cambia respecto a esa escena
  const centro = async (q, regla, base) => { if (base) { await centro(base, 'window.previa = null, () => false'); regla = '(r, g, b, k) => Math.abs(r - window.previa[k]) + Math.abs(g - window.previa[k + 1]) + Math.abs(b - window.previa[k + 2]) > 24'; } await p.evaluate(q => { VNext.motor.datos(q); }, q); await quieto(p); await p.evaluate(() => document.querySelectorAll('.suelto,#marcas,#sobre').forEach(e => e.style.visibility = 'hidden')); const f = (await p.locator('#mapa').screenshot()).toString('base64');
   return p.evaluate(async ([f, regla]) => { const i = new Image(); i.src = 'data:image/png;base64,' + f; await i.decode(); const c = document.createElement('canvas'); c.width = i.width; c.height = i.height; const g = c.getContext('2d'); g.drawImage(i, 0, 0); const d = g.getImageData(0, 0, c.width, c.height).data, r = eval(regla); let n = 0, x = 0, y = 0; for (let k = 0; k < d.length; k += 4) if (r(d[k], d[k + 1], d[k + 2], k)) { n++; x += k / 4 % c.width; y += Math.floor(k / 4 / c.width); } window.previa = d; return [n, ...(n ? VNext.motor.aCoordenadas(x / n, y / n) : [])]; }, [f, regla]); };
  const km = (g, lon, lat) => Math.hypot((g[1] - lon) * 82, (g[2] - lat) * 111), malla = {lat_n: 42.86, lon_w: .98, step: .02, nlat: 31, nlon: 67}, i = 14, j = 40, lon = .98 + (j + .5) * .02, lat = 42.86 - (i + .5) * .02;
  await p.evaluate(([x, y]) => VNext.motor.mirarA(x, y, 26, 35, 20), [lon, lat]);
  const celdas = Array(31 * 67).fill(0); celdas[i * 67 + j] = 45; const cuadro = r => [[lon - r, lat - r * .74], [lon + r, lat - r * .74], [lon + r, lat + r * .74], [lon - r, lat + r * .74]];
  const eco = await centro({radar: {...malla, celdas}}, '(r, g, b) => b > 160 && b - r > 60'); a.ok(eco[0] > 200 && km(eco, lon, lat) < .5, 'radar ' + eco);
  const sin = await centro({sinCobertura: cuadro(.03)}, '', {}); a.ok(sin[0] > 500 && km(sin, lon, lat) < .7, `sin cobertura ${sin}`);
  const marco = await centro({aviso: {contorno: cuadro(.03), vigente: true}}, NARANJA); a.ok(marco[0] > 200 && km(marco, lon, lat) < .7, 'aviso ' + marco);
  // CE-07: la fase se decide con la altitud real. Con la cota a 2.000 m, la proporción de nieve no cambia al exagerar
  const plana = await p.evaluate(() => { const f = VNext.campos(), n = f.lats.length * f.lons.length; return {lats: f.lats, lons: f.lons, precip: Array(n).fill(9), cota: Array(n).fill(2000)}; }); await p.evaluate(() => VNext.motor.mirarA(1.7, 42.55, 60, 0, 5));
  const fase = async e => { await p.evaluate(e => VNext.motor.exagerar(e), e); const q = {campos: plana, precipitacion: true}, n = (await centro(q, BLANCO))[0], l = (await centro(q, '(r, g, b) => b > 235 && r > 120 && r < 165'))[0]; return n / (n + l * 2); }; const f1 = await fase(1), f2 = await fase(2); a.ok(f1 > .15 && f1 < .95 && Math.abs(f1 - f2) < .06, `fase ${f1} ${f2}`);
  // La cota sin dato lleva trama también en el relieve
  const trama = '(r, g, b) => Math.abs(r - 102) < 26 && Math.abs(g - 117) < 26 && Math.abs(b - 125) < 26', conCota = (await centro({campos: plana, cota: true}, trama))[0], sinCota = (await centro({campos: {...plana, cota: plana.cota.map(() => null)}, cota: true}, trama))[0]; a.ok(sinCota > conCota * 1.5 + 5000, `trama ${conCota} ${sinCota}`);
  // Viento: la flecha apunta hacia donde va el aire, con la cámara girada
  const flechas = await p.evaluate(async () => { const m = VNext.motor, sale = []; for (const rumbo of [0, 70, 200]) { m.mirarA(1.65, 42.55, 90, rumbo, 40); await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); const giros = [], g = new Proxy({}, {get: (_, k) => k === 'rotate' ? x => giros.push(x) : () => {}, set: () => true}); const f = VNext.campos(), n = f.lats.length * f.lons.length;
    VNextCapas.viento(g, {...m, visible: undefined, proyectar: m.proyectar, angulo: m.angulo, escala: m.escala}, {...f, racha: Array(n).fill(40), dir: Array(n).fill(270)}, 9999, 9999); const h = m.altitud(1.65, 42.55), a = m.proyectar(1.65, 42.55, h), b = m.proyectar(1.67, 42.55, h), quiere = Math.atan2(b[1] - a[1], b[0] - a[0]); sale.push(Math.min(...giros.map(x => Math.abs(Math.atan2(Math.sin(x - quiere), Math.cos(x - quiere)))))); sale.push(Math.max(...giros.map(x => Math.abs(Math.atan2(Math.sin(x - quiere), Math.cos(x - quiere)))))); } return sale; });
  a.ok(flechas.every(x => x < .75), 'viento del oeste hacia el este ' + flechas); a.deepEqual(p.fallos, []); await p.context().close();
  // Los rótulos de altitud del corte están a su altura, también exagerados
  p = await abrir('', {reducedMotion: 'reduce', antes: () => { window.letras = []; const f = CanvasRenderingContext2D.prototype.fillText; CanvasRenderingContext2D.prototype.fillText = function (t, x, y) { letras.push([t, y]); return f.apply(this, arguments); }; }}); await en3d(p); await p.selectOption('#exagera', '2'); await p.click('#cortar'); await quieto(p);
  const alturas = await p.evaluate(() => { const A = [1.5218, 42.5063], c = VNext.estado.valor.corte; return [1000, 2000, 3000, 4000].map(m => letras.filter(l => l[0].replace(/\D/g, '') === String(m)).at(-1)[1]); }), paso1 = alturas.slice(1).map((y, k) => alturas[k] - y), esperado = await p.evaluate(() => { const m = VNext.motor, x = m.camara; const q = h => m.proyectar(1.46, 42.51, h)[1]; return q(1000) - q(2000); }); a.ok(paso1.every(d => d > 0 && Math.abs(d / esperado - 1) < .12), `corte ${alturas} ${esperado}`); a.deepEqual(p.fallos, []); await p.context().close();
'''

REPRODUCCION = r'''
  // Lo observado se repite fotograma a fotograma: nunca hay transición, ni con el hueco, ni hacia el pronóstico
  let p = await abrir(); await p.evaluate(() => { window.vistos = []; window.entres = []; const mira = () => { const v = VNext.estado.valor.tiempo.valido_utc; if (vistos.at(-1) !== v) vistos.push(v); if (VNext.entre) entres.push([VNext.entre.a, VNext.entre.b, VNext.entre.f, v, document.querySelector('#ahora-dice').innerText, document.querySelector('#cabezal') !== null]); requestAnimationFrame(mira); }; mira(); });
  await paso(p, 0); await p.evaluate(() => { vistos.length = 0; }); await p.click('#reproducir'); await p.waitForFunction(() => VNext.reproduciendo); await p.waitForFunction(() => !VNext.reproduciendo);
  a.deepEqual(await p.evaluate(() => [vistos.map(t => t.slice(11, 16)), entres.length]), [['16:10', '16:20', '16:30', '16:40', '16:50', '17:00'], 0]);
  // Lo previsto: entre dos horas hay una transición, rotulada, y el estado y el panel siguen en la hora válida
  await p.click('[data-v=prevision]'); await paso(p, 7); const panel = await texto(p, '#inspector'), t0 = await p.evaluate(() => VNext.estado.valor.tiempo.valido_utc); await p.click('#reproducir'); await p.waitForFunction(() => VNext.entre && VNext.entre.f > .2);
  const q = await p.evaluate(() => { const u = VNext.campos(), e = {...VNext.entre}, S = VNext.estado; return {e, u, panel: document.querySelector('#inspector').innerText, dice: document.querySelector('#ahora-dice').innerText, t: S.valor.tiempo.valido_utc, marcada: document.querySelector('.p[aria-current],.p.ya,.p[data-i="7"]').dataset.i}; });
  a.equal(q.t, t0); a.equal(q.panel, panel); a.match(q.dice, /Interpolado[\s\S]*Entre las 00:00 y las 03:00: transición dibujada, no es un dato/);
  const G = JSON.parse(fs.readFileSync(root + '/lab/vnext/datos/api/grid.json')), k = t => G.time.findIndex(x => x.slice(0, 13) === t.slice(0, 13)); a.equal(k(q.e.b) - k(q.e.a), 1, 'horas contiguas de la misma ejecución');
  for (const [c, n] of [['precip', 'precipitation'], ['racha', 'wind_gusts_10m']]) { const A = G.fields[n][k(q.e.a)], B = G.fields[n][k(q.e.b)]; q.u[c].forEach((v, i) => A[i] == null || B[i] == null ? a.equal(v, null) : a.ok(v >= Math.min(A[i], B[i]) - 1e-9 && v <= Math.max(A[i], B[i]) + 1e-9)); a.ok(q.u[c].some((v, i) => Math.abs(v - A[i]) > 1e-6 && Math.abs(v - B[i]) > 1e-6)); }
  a.match(panel, /Precipitación en 3 h[\s\S]*de 23:00 a 02:00/);                      // el motor suma desde una hora antes de la etiqueta
  // Pausar a mitad vuelve a una hora con dato
  await p.click('#reproducir'); a.equal(await p.evaluate(() => VNext.entre), null); a.match(await texto(p, '#ahora-dice'), /^0[03]:00\s+Pronóstico/); a.equal(await p.locator('#cabezal').count(), 0);
  // Cambiar de vista mientras suena la para: no queda una transición de otra vista
  await p.click('#reproducir'); await p.waitForFunction(() => VNext.entre); await p.click('[data-v=ahora]'); a.deepEqual(await p.evaluate(() => [VNext.entre, VNext.reproduciendo]), [null, false]);
  a.ok((await p.evaluate(() => entres)).every(([x, y, , t, dice, aguja]) => x === t && y > x && x >= '2026-11-29T20' && /Interpolado/.test(dice) && aguja)); a.deepEqual(p.fallos, []); await p.context().close();
  // Lo que falta en una de las dos horas falta también en medio: no se inventa a partir de la otra
  p = await abrir('', {rejilla: (g, n) => { if (n !== 'grid.json') { const k = g.viento_dir.time ? g.viento_dir.time.findIndex(t => t.startsWith('2026-11-30T02')) : 0; g.viento_dir.grados[k - 1][40] = 350; g.viento_dir.grados[k][40] = 10; return; } const i = g.time.findIndex(t => t.startsWith('2026-11-30T02')); g.fields.precipitation[i][30] = null; g.fields.wind_gusts_10m[i][31] = null; }}); await p.click('[data-v=prevision]'); await paso(p, 7); await p.click('#reproducir'); await p.waitForFunction(() => VNext.entre && VNext.entre.f > .2 && VNext.entre.f < .9);
  a.deepEqual(await p.evaluate(() => { const c = VNext.campos(); return [c.precip[30], c.racha[31], c.precip[31] === null, Math.min(c.dir[40], 360 - c.dir[40]) < 11]; }), [null, null, false, true], 'y el viento gira por el camino corto'); await p.context().close();
  // Tocar la hora a mitad la para: rótulo, mapa y panel vuelven a decir lo mismo, y no se salta de lo observado a lo previsto
  p = await abrir(); await p.click('[data-v=prevision]');
  for (const [toca, quiere] of [[() => p.click('#despues'), '2026-11-30T02:00:00Z'], [() => p.click('#antes'), '2026-11-29T20:00:00Z'], [() => p.focus('#barra').then(() => p.keyboard.press('ArrowRight')), '2026-11-30T02:00:00Z'], [() => paso(p, 5), '2026-11-29T17:00:00Z']]) {
   await paso(p, 7); await p.click('#reproducir'); await p.waitForFunction(() => VNext.entre && VNext.entre.f > .1); a.match(await texto(p, '#leyenda'), /Lluvia y nieve en 3 h\s+Interpolado/); a.match(await texto(p, '#capas'), /Lluvia y nieve en 3 h\s+Interpolado/); await toca();
   a.deepEqual(await p.evaluate(() => [VNext.entre, VNext.reproduciendo, VNext.estado.valor.tiempo.valido_utc]), [null, false, quiere]); a.doesNotMatch(await texto(p, 'main'), /Interpolado/); await p.waitForTimeout(100); a.equal(await p.evaluate(() => VNext.estado.valor.tiempo.valido_utc), quiere); }
  // Quitar o poner capas a mitad corta la transición: ni «Interpolado» sin nada interpolado ni una capa a medias
  await paso(p, 7); await p.click('#reproducir'); await p.waitForFunction(() => VNext.entre); await p.evaluate(() => VNext.estado.cambiar({capas: VNext.estado.valor.capas.map(c => ({...c, visible: c.id === 'radar'}))})); a.equal(await p.evaluate(() => VNext.entre), null); a.doesNotMatch(await texto(p, 'main'), /Interpolado/); await p.waitForFunction(() => VNext.estado.valor.tiempo.valido_utc !== '2026-11-29T23:00:00Z'); a.equal(await p.evaluate(() => VNext.entre), null);
  await p.evaluate(() => VNext.estado.cambiar({capas: VNext.estado.valor.capas.map(c => ({...c, visible: c.id === 'precipitacion' || c.id === 'cota'}))})); await paso(p, 12); await p.click('#reproducir'); await p.waitForFunction(() => VNext.estado.valor.tiempo.valido_utc.startsWith('2026-11-30T17')); a.match(await texto(p, '#leyenda'), /Terreno sobre la cota de nieve\s+Sin dato/); a.deepEqual(p.fallos, []); await p.context().close();
  // CE-05: llega otra ejecución a mitad; se avisa y no se empalma
  p = await abrir('?caso=ejecucion_tarde'); await p.click('[data-v=prevision]'); a.equal(await p.locator('#a-ejecucion').count(), 0); await p.click('#reproducir'); await p.evaluate(() => { window.escrituras = 0; new MutationObserver(() => escrituras++).observe(document.querySelector('#avisos-estado'), {childList: true, subtree: true, characterData: true}); }); await p.waitForFunction(() => VNext.entre && VNext.entre.f > .4); a.ok(await p.evaluate(() => escrituras) <= 2, 'el aviso se anuncia una vez'); a.match(await texto(p, '#avisos-estado'), /12 UTC[\s\S]*no se mezclan/); a.match(await texto(p, '#inspector'), /ejecución\s+06 UTC/); await p.context().close();
  // CE-06: con movimiento reducido no arranca nada solo, no hay transiciones y los pasos se ven igual
  p = await abrir('', {reducedMotion: 'reduce'}); await p.evaluate(() => { window.entres = 0; const m = () => { entres += VNext.entre ? 1 : 0; requestAnimationFrame(m); }; m(); }); a.equal(await p.evaluate(() => VNext.reproduciendo), false); await p.click('[data-v=prevision]'); await p.click('#reproducir'); const t1 = await p.evaluate(() => VNext.estado.valor.tiempo.valido_utc); await p.waitForFunction(t => VNext.estado.valor.tiempo.valido_utc > t, t1); a.equal(await p.evaluate(() => entres), 0); await p.click('#reproducir');
  await p.click('[data-v=escenarios]'); /* al ocultarse la línea de tiempo el mapa crece: se espera a ese ajuste */ await p.waitForFunction(() => { const c = document.querySelector('#sobre'), m = document.querySelector('#mapa'); return !document.querySelector('#tiempo').offsetParent && Math.abs(c.height / devicePixelRatio - m.clientHeight) <= 1; }); const foto = async () => (await p.locator('#sobre').evaluate(c => c.toDataURL())); const f1 = await foto(); await p.waitForTimeout(300); a.equal(await foto(), f1, 'el esquema no se mueve'); await p.context().close();
  // En 3D la transición también se rotula y se puede parar
  p = await abrir(); await en3d(p); await p.click('[data-v=nieve]'); await paso(p, 7);
  await p.evaluate(() => { window.traza = []; const t0 = performance.now(), m = t => { traza.push([Math.round(t - t0), VNext.reproduciendo, VNext.estado.valor.tiempo.valido_utc.slice(8, 13), VNext.entre && +VNext.entre.f.toFixed(2)].join()); if (traza.length < 400) requestAnimationFrame(m); }; requestAnimationFrame(m); });
  await p.click('#reproducir'); await p.waitForFunction(() => VNext.entre && VNext.entre.f > .1).catch(async e => { throw new Error(e.message + ' movimiento reducido: ' + (await p.evaluate(() => VNext.quieto)) + ' traza: ' + (await p.evaluate(() => traza.slice(0, 60).join(' ')))); }); a.match(await texto(p, '#ahora-dice'), /Interpolado/); await p.click('#reproducir'); await quieto(p); a.match(await texto(p, '#ahora-dice'), /Pronóstico/); a.deepEqual(p.fallos, []); await p.context().close();
'''

ALTERNATIVAS = r'''
  // CE-11: el escenario lleva su rótulo, y ni hora, ni fecha, ni aviso, ni la palabra previsión sin negar; en mapa, en 3D, en móvil y en inglés
  for (const [q, opciones, idioma] of [['?3d', {viewport: {width: 320, height: 780}, isMobile: true, hasTouch: true}, 'es'], ['', {}, 'es'], ['?3d', {}, 'es'], ['?3d', {viewport: {width: 390, height: 780}, isMobile: true, hasTouch: true}, 'es'], ['', {}, 'en']]) {
   const p = await abrir(q, opciones); if (opciones.isMobile) await p.click('#abajo [data-p=mapa]'); if (idioma === 'en') await p.click('#idioma'); await p.click('[data-v=escenarios]');
   for (const s of opciones.isMobile ? ['mapa', 'capas'] : ['mapa']) { if (opciones.isMobile) await p.click(`#abajo [data-p=${s}]`); for (const id of ['bloqueo', 'paso']) { if (await p.locator('#esc-' + id).isVisible()) await p.click('#esc-' + id);
    const t = await p.evaluate(() => [...document.querySelectorAll('main,#oficial')].map(e => e.innerText).join(' ')), ligado = idioma === 'es' ? /Escenario esquemático, no es previsión/ : /Schematic scenario, not a forecast/; a.match(t, ligado); a.doesNotMatch(t, /\d\d:\d\d|\bUTC|AROME|km\/h|Aviso oficial|Official warning/); a.doesNotMatch(t.replace(/no es previsión|not a forecast/gi, ''), /previsión|pronóstico|forecast/i); if (s === 'mapa') a.match(await texto(p, '#oficial'), ligado); a.equal(await p.locator('#tiempo').isVisible(), false); a.equal(await p.locator('.m').count(), 0); } }
   if (opciones.isMobile) { await p.click('#abajo [data-p=mapa]'); if (q) { a.ok(await p.evaluate(() => { const s = document.querySelector('#mandos3d summary').getBoundingClientRect(), l = document.querySelector('#leyenda').getBoundingClientRect(); return s.right <= l.left || l.right <= s.left || s.bottom <= l.top || l.bottom <= s.top; }), 'mandos y leyenda no se pisan'); await p.click('#mandos3d summary'); await p.click('[data-g="15,0"]'); await p.click('#mandos3d summary'); } a.deepEqual(await p.evaluate(() => ({sobra: document.documentElement.scrollWidth - innerWidth, bajos: [...document.querySelectorAll('button,select,summary')].filter(e => e.offsetParent && e.offsetHeight < 40).map(e => e.id || e.textContent)})), {sobra: 0, bajos: []}); }
   await p.evaluate(() => document.querySelector('[data-v=ahora]').click()); a.match(await p.evaluate(() => document.querySelector('#ahora-dice').textContent), idioma === 'es' ? /18:00.*Observado/ : /18:00.*Observed/); a.deepEqual(p.fallos, []); await p.context().close(); }
  // En pantallas pequeñas el botón de los mandos se puede tocar de verdad, y abrirlos deja el aviso legible
  for (const [width, height] of [[390, 780], [360, 640], [320, 640], [320, 568]]) { const m = await abrir('?3d', {viewport: {width, height}, isMobile: true, hasTouch: true}); await m.click('#abajo [data-p=mapa]');
   for (const v of ['ahora', 'nieve']) { await m.click(`[data-v=${v}]`); const libre = s => m.evaluate(s => { const e = document.querySelector(s), r = e.getBoundingClientRect(); let n = 0; for (let i = 1; i < 10; i++) for (let j = 1; j < 10; j++) { const t = document.elementFromPoint(r.left + r.width * i / 10, r.top + r.height * j / 10); n += t && (t === e || e.contains(t)) ? 1 : 0; } return n / 81; }, s);
    for (const s of ['#mandos3d summary', '#tres', '[data-z="1.4"]', ...(height > 600 ? ['#oficial .vigor'] : [])]) a.ok(await libre(s) > .98, `${s} ${width}x${height} ${v} ${await libre(s)}`); await m.tap('#mandos3d summary'); await m.tap('[data-g="15,0"]'); await m.tap('#mandos3d summary'); }
   a.match(await m.locator('#exagera-dice').innerText(), /solo visual/); await m.context().close(); }
  // Sin WebGL 2: se dice, se queda el mapa con todo su contenido y el corte dibujado, y el resto sigue
  const nada = () => { const g = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function (t, ...x) { return /webgl/.test(t) ? null : g.call(this, t, ...x); }; };
  let p = await abrir('', {antes: nada}); const s0 = await estado(p); await p.click('#tres'); a.match(await texto(p, '#avisos-estado'), /no puede mostrar el relieve en 3D[\s\S]*mapa en 2D, con los mismos datos/); a.equal(await motor(p), 'lienzo'); a.equal(await p.getAttribute('#tres', 'aria-pressed'), 'false'); a.equal(await estado(p), s0); a.deepEqual(p.teselas, []); a.ok(await p.locator('#corte svg').isVisible()); await p.click('[data-v=escenarios]'); a.ok(await p.locator('#inspector svg[role=img]').isVisible()); a.match(await p.getAttribute('#inspector svg', 'aria-label'), /El aire llega del norte/); a.deepEqual(p.fallos, []); await p.context().close();
  // Sin teselas, o si el navegador retira el WebGL a mitad: vuelve al mapa y lo dice
  p = await abrir('', {sinTeselas: true}); await p.click('#tres'); await p.waitForSelector('#a-tresd'); a.match(await texto(p, '#avisos-estado'), /No se ha podido cargar el relieve en 3D/); a.equal(await motor(p), 'lienzo'); a.equal(await p.locator('#mapa canvas.base').count(), 1); a.deepEqual(p.fallos, []); await p.context().close();
  p = await abrir('', {sinTeselas: 'cuelga'}); await p.click('#tres'); await p.waitForSelector('#a-tresd'); a.match(await texto(p, '#avisos-estado'), /Cargando el relieve/); a.equal(await motor(p), 'lienzo'); a.ok(await p.locator('.m').count() > 3, 'el mapa sigue mientras carga'); await p.click('#tres'); await p.waitForFunction(() => /No se ha podido cargar/.test(document.querySelector('#avisos-estado').textContent), null, {timeout: 15000}); a.equal(await p.locator('#mapa canvas.base').count(), 1); await p.click('#idioma'); a.match(await texto(p, '#avisos-estado'), /could not be loaded/); a.deepEqual(p.fallos, []); await p.context().close();
  p = await abrir(); await paso(p, 4); await en3d(p); const s1 = await estado(p); await p.evaluate(() => document.querySelector('#mapa canvas.base').getContext('webgl2').getExtension('WEBGL_lose_context').loseContext()); await p.waitForSelector('html[data-motor=lienzo]'); a.match(await texto(p, '#avisos-estado'), /se ha interrumpido/); a.equal(await estado(p), s1); await p.click('#zoom button'); a.deepEqual(p.fallos, []); await p.context().close();
'''


class VNext3D(unittest.TestCase):
    def node(self, code):
        done = subprocess.run([NODE, "-e", code, *([CHROME] if "chromium" in code else []), str(ROOT)], cwd=ROOT, capture_output=True, text=True, timeout=170)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def browser(self, body):
        require_browser(self)
        self.node(COMUN.replace("/*PRUEBA*/", body))

    @unittest.skipUnless(NODE, "Node required")
    def test_escenarios_son_dibujos(self):
        self.node(ESCENARIOS)

    def test_relieve_comparte_estado_y_no_altera_altitudes(self):
        self.browser(RELIEVE)

    def test_capas_en_el_relieve(self):
        self.browser(CAPAS)

    def test_geografia_y_exageracion(self):
        self.browser(GEOGRAFIA)

    def test_reproduccion_distingue_naturalezas(self):
        self.browser(REPRODUCCION)

    def test_escenarios_rotulados_y_alternativas_sin_3d(self):
        self.browser(ALTERNATIVAS)


if __name__ == "__main__":
    unittest.main()
