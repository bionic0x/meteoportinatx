"""Prototipo vNext G2 (#144): contrato de estado visual en Node y en navegador real, sin red."""
import json
import subprocess
import sys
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
// Respuesta de nieve: sin cota no se afirma nada
const s = (precip, cota, i) => ({t: '2026-11-29T' + String(i).padStart(2, '0') + ':00:00Z', precip, cota});
a.deepEqual(E.tramoNieve([s(2, 1900, 1), s(2, 1500, 4), s(1, 1400, 7), s(0, 1400, 10)], 1755), {nieva: true, desde: s(0, 0, 4).t, hasta: s(0, 0, 7).t, desconocidas: 0});
a.deepEqual(E.tramoNieve([s(2, null, 1), s(null, 1500, 4)], 1755), {nieva: false, desconocidas: 2});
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
  p.setDefaultTimeout(12000); p.fallos = []; p.on('pageerror', e => p.fallos.push(e.message)); p.fuera = fuera;
  await p.route('**/*', r => { const u = new URL(r.request().url()); if (u.host !== 'vnext.test') { fuera.push(u.host); return r.abort(); }
   const f = path.join(root, decodeURIComponent(u.pathname)); return fs.existsSync(f) ? r.fulfill({body: fs.readFileSync(f), contentType: tipos[f.split('.').pop()]}) : r.fulfill({status: 404}); });
  await p.goto('http://vnext.test/lab/vnext/index.html' + q); await p.waitForSelector('html[data-listo]'); return p;
 }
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
  // CE-02: a una hora prevista, la medida no se arrastra
  a.match(await texto(p, '#inspector tbody tr:first-child'), /Desconocido[\s\S]*Sin dato a esta hora[\s\S]*17:40/);
  // CE-03: el hueco de radar queda a la vista
  await p.click('[data-v=ahora]'); await paso(p, 2); a.match(await texto(p, '#ahora-dice'), /17:30[\s\S]*Desconocido[\s\S]*No hay imagen/); a.match(await texto(p, '#leyenda'), /Sin dato a esta hora/);
  // CE-04: la reproducción se detiene en la última observación
  await paso(p, 4); await p.click('#reproducir'); await p.waitForFunction(() => VNext.estado.valor.tiempo.valido_utc === '2026-11-29T17:00:00Z' && !VNext.reproduciendo);
  // El aviso oficial dice si está en vigor a la hora elegida
  a.match(await texto(p, '#oficial'), /No está en vigor/); await paso(p, 7); a.match(await texto(p, '#oficial'), /En vigor a la hora elegida/);
  // CE-12: teclado y anuncio con hora, zona y naturaleza
  await paso(p, 5); await p.focus('#barra'); await p.keyboard.press('ArrowRight');
  a.match(await p.getAttribute('#barra', 'aria-valuetext'), /29 de noviembre, 21:00, UTC\+1\. Se ve lo que prevé AROME[\s\S]*ejecución 06 UTC/);
  await p.keyboard.press('Space'); await p.waitForFunction(() => VNext.reproduciendo); await p.keyboard.press('Space'); a.equal(await p.evaluate(() => VNext.reproduciendo), false);
  // Mapa: clic en un punto cualquiera y equivalente en texto
  await p.mouse.click(700, 330); a.match(await texto(p, '#inspector h2'), /cerca de /); await p.click('#texto summary'); a.match(await texto(p, '#texto'), /Aviso oficial ficticio/);
  // Inglés completo y sin restos
  await p.click('#idioma'); a.equal(await p.getAttribute('html', 'lang'), 'en'); a.doesNotMatch(await texto(p, 'body'), /Pronóstico|Desconocido|Observado|Capas|Racha|Reproducir|Aviso/);
  a.deepEqual(p.fallos, []); await p.context().close();

  // CE-09: todo desconocido, nunca calma ni ceros
  p = await abrir('?caso=desconocido'); a.equal(await p.locator('.m.est:not(.fuera)').count(), 0); a.match(await texto(p, '#oficial'), /no significa que no haya riesgo/);
  for (const v of ['ahora', 'prevision', 'nieve']) { await p.click(`[data-v=${v}]`); a.doesNotMatch(await texto(p, '#inspector'), /\b0(,0)? (mm|km|°C)/); }
  a.deepEqual(p.fallos, []); await p.context().close();
  p = await abrir('?caso=desconocido', {viewport: {width: 390, height: 844}}); a.match(await texto(p, '#hoy'), /No se puede valorar la nieve/); await p.context().close();

  // Error de carga: se dice, se ofrece reintentar y no queda meteorología pintada
  p = await abrir('?caso=error'); a.match(await texto(p, '#avisos-estado'), /No se han podido cargar[\s\S]*Reintentar/); a.equal(await p.locator('.m').count(), 0); a.deepEqual(p.fallos, []); await p.context().close();
  // CE-05: una ejecución más reciente se anuncia, no se empalma
  p = await abrir('?caso=ejecucion'); a.match(await texto(p, '#avisos-estado'), /12 UTC[\s\S]*no se mezclan/); await p.context().close();
  // MapLibre no disponible: el motor propio toma el relevo y se avisa
  p = await abrir('?motor=maplibre'); a.equal(await p.getAttribute('html', 'data-listo'), 'lienzo'); a.match(await texto(p, '#avisos-estado'), /MapLibre no está disponible/); await p.context().close();

  // Móvil: abre con la respuesta, sin desbordes, objetivos táctiles y CE-06
  for (const width of [390, 320]) {
   p = await abrir('', {viewport: {width, height: 780}, hasTouch: true, isMobile: true, reducedMotion: 'reduce'});
   a.equal(await p.getAttribute('body', 'data-pantalla'), 'hoy'); a.match(await texto(p, '.respuesta'), /El modelo espera nieve en Font-Romeu desde el lunes a las 00:00 hasta las 15:00\./);
   a.equal(await p.evaluate(() => VNext.reproduciendo), false);
   for (const s of ['hoy', 'mapa', 'capas']) {
    await p.click(`#abajo [data-p=${s}]`);
    const m = await p.evaluate(() => ({sobra: document.documentElement.scrollWidth - innerWidth,
     bajos: [...document.querySelectorAll('button:not(.m),select')].filter(e => e.offsetParent && e.offsetHeight < 44).map(e => e.id || e.textContent),
     chico: [...document.querySelectorAll('body *')].filter(e => e.offsetParent && !e.closest('svg') && [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim()) && parseFloat(getComputedStyle(e).fontSize) < 13).map(e => e.textContent)}));
    a.deepEqual(m, {sobra: 0, bajos: [], chico: []}, width + ' ' + s);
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
        self.assertNotIn("vnext", (ROOT / "scripts/build_site.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
