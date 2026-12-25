"""Prototipo vNext G4 (#146): el mapa con los datos publicados por el motor, en Node y en navegador real, sin red."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from browser_support import CHROME, NODE, ROOT, require_browser  # noqa: E402
from test_vnext_hoy_browser import DATOS  # noqa: E402

MALLA = r'''
/** Malla y viento por punto a juego con `paquete`: 5 km, de 42,30 a 42,80 N y de 0,95 a 2,20 E. */
function conMalla(q, {lluvia = [], racha = 40, dir = 270, temp = 1} = {}) {
  const r = (a, n) => [...Array(n)].map((_, i) => +(a + i * .05).toFixed(2)), lats = r(42.3, 11), lons = r(.95, 26), n = lats.length * lons.length, plano = f => [...Array(16)].map((_, i) => Array(n).fill(f(i)));
  q.grid = {modelo: 'meteofrance_arome_france_hd', lats, lons, time: [...Array(16)].map((_, i) => et(3 * i)), paso_h: 3, fields: {precipitation: plano(i => i === 15 ? null : lluvia[i] ?? 0), wind_gusts_10m: plano(() => racha), temperature_2m: plano(() => temp)}};
  for (const s of Object.values(q.series)) Object.assign(s.m.meteofrance_arome_france_hd, {wind_gusts_10m: Array(25).fill(racha), wind_direction_10m: Array(25).fill(dir)}); return q;
}
const CAJA = {lat_s: 42.24, lat_n: 42.86, lon_w: .98, lon_e: 2.32};
'''

ADAPTADOR = "const root = process.argv[1];" + DATOS + MALLA + r'''
const M = require(root + '/lab/vnext/mapa-real.js'), abre = (q, t = ahora) => M.fuente(q, CAJA, () => Date.parse(t));
// La fase del mapa es la misma regla que la de «Hoy»: donde el mapa afirma algo, «Hoy» dice lo mismo. Mil perfiles al azar
let semilla = 7, dado = () => (semilla = semilla * 16807 % 2147483647) / 2147483647, afirma = 0, calla = 0; const elige = l => l[Math.floor(dado() * l.length)];
for (let k = 0; k < 4000; k++) {
 const h = [0, 1, 2].map(() => { const c = elige([null, 1000, 1400, 1800]); return {cota_copo_m: c, cota_cuajado_m: c == null ? null : elige([c, c + 200, c + 200, null]), cota_estado: elige(['OK', 'OK', 'CENSURADA_SUPERFICIE']), cota_condicion: elige(['x', 'x', 'x', 'x', 'GLACIACION_DUDOSA'])}; });
 const p = {elegido: new Map(h.map((x, i) => [i * H, x]))}, c = M.cotasBloque(p, 0), alt = elige([900, 1100, 1300, 1500, 1700, 1900, 2100]), mapa = M.fase(5, c.copo, alt, c.cuajado, c.tope), hoy = R.faseBloque(h.map(x => R.faseHora(x, alt)));
 if (mapa !== 'desconocido') { afirma++; a.equal(mapa, hoy, JSON.stringify({h, alt, c})); } else if (hoy !== 'desconocido') { calla++; a.ok(c.tope || c.cuajado == null); } }
a.ok(afirma > 200 && calla < afirma / 2, `${afirma} ${calla}`);
a.deepEqual([M.fase(null, 1, 2, 1, 0), M.fase(.1, null, 2, null, null), M.fase(5, 1500, NaN, 1500, 0), M.fase(5, 1500, 1400, 1700, 0), M.fase(5, 1500, 1600, 1700, 0), M.fase(5, 1500, 1800, 1700, 0), M.fase(5, 1500, 1400, 1700, 1)], ['desconocido', 'seco', 'desconocido', 'lluvia', 'mixta', 'nieve', 'desconocido']);
// Malla: los nodos del modelo conservan su valor exacto; fuera de ella no hay valor, y la hora sin dato sigue sin dato
let q = conMalla(paquete(), {lluvia: [0, 3]}); q.grid.fields.precipitation[1] = q.grid.fields.precipitation[1].map((_, i) => i % 7); q.grid.fields.precipitation[2][30] = null; let F = abre(q); const g = F.rejilla, lee = (f, lon, lat) => E.enRejilla(g.lats, g.lons, f, lon, lat);
q.grid.lats.forEach((la, i) => q.grid.lons.forEach((lo, j) => { const x = g.lons.indexOf(lo), y = g.lats.indexOf(la); if (x < 0) return; a.ok(Math.abs(g.fields.precipitation[1][y * g.lons.length + x] - q.grid.fields.precipitation[1][i * 26 + j]) < 1e-3, `${la} ${lo}`); }));
a.deepEqual([lee(g.fields.precipitation[1], 2.25, 42.5), lee(g.fields.precipitation[1], 1.5, 42.27), lee(g.fields.precipitation[1], 1.5, 42.82), lee(g.fields.precipitation[2], 1.16, 42.36), lee(g.fields.precipitation[15], 1.5, 42.5)], [null, null, null, null, null]);
// Cota: cada nodo toma el perfil del punto más próximo, y a más de 12 km no se sabe
F = abre(conMalla(paquete({cota: (i, l) => ({cota_copo_m: l === 'norte' ? 900 : 1500})}))); const cota = (lon, lat) => lee(F.copo[2], lon, lat); a.deepEqual([cota(2.075, 42.577), cota(2.0392, 42.45), cota(1.1, 42.6)], [900, 1500, null]);
a.deepEqual([F.ausentes, F.flechas[0].every(f => f.v === 40 && f.a === 270), F.pois.length], [['radar', 'presion'], true, 9]);
// Generaciones: tres partes de la misma hora, y con todos los campos
a.equal(M.coherente(...['core', 'grid', 'series'].map(k => conMalla(paquete())[k])), true); q = conMalla(paquete()); q.grid.time = q.grid.time.map((_, i) => et(3 * i + 1)); a.equal(M.coherente(q.core, q.grid, q.series), false); q.core.fuentes_edad_min = {malla: 60}; a.equal(M.coherente(q.core, q.grid, q.series), true);
q = conMalla(paquete()); q.grid.fields.precipitation.pop(); a.equal(M.coherente(q.core, q.grid, q.series), false); q = conMalla(paquete()); delete q.grid.fields.wind_gusts_10m; a.equal(M.coherente(q.core, q.grid, q.series), false); a.equal(M.coherente(q.core, null, q.series), false);
// Edad: cuenta la caché de la malla; pasadas 6 horas el mapa deja de pintar
q = conMalla(paquete()); a.equal(abre(q).caducado(), false); a.equal(abre(q, z(6.2)).caducado(), true); q.core.fuentes_edad_min = {malla: 400}; a.equal(abre(q).caducado(), true);
'''

PANTALLA = "const [chrome, root] = process.argv.slice(1);" + DATOS + MALLA + r'''
const {chromium} = require('playwright'), fs = require('node:fs'), path = require('node:path'), tipos = {html: 'text/html', js: 'text/javascript', css: 'text/css', json: 'application/json', webp: 'image/webp', png: 'image/png'};
(async () => {
 const b = await chromium.launch({executablePath: chrome, headless: true, args: ['--no-sandbox', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']});
 async function abrir(datos, {width = 1280, hora = ahora, falla = false, q = ''} = {}) {
  const x = await b.newContext({viewport: {width, height: 800}, timezoneId: 'America/New_York'}), p = await x.newPage(); p.setDefaultTimeout(9000); p.fallos = []; p.locales = []; p.on('pageerror', e => p.fallos.push(e.message));
  await p.clock.install({time: new Date(hora)});
  await p.route('**/*', r => { const u = new URL(r.request().url()), n = path.basename(u.pathname, '.json');
   if (u.host === 'bionic0x.github.io') return falla === n || falla === true ? r.abort() : r.fulfill({json: datos[n], headers: {'access-control-allow-origin': '*'}});
   if (u.host !== 'vnext.test') return r.abort(); p.locales.push(u.pathname); const f = path.join(root, u.pathname); return fs.existsSync(f) ? r.fulfill({body: fs.readFileSync(f), contentType: tipos[f.split('.').pop()]}) : r.fulfill({status: 404}); });
  await p.goto('http://vnext.test/lab/vnext/index.html?reales' + q); await p.waitForSelector('html[data-listo]'); return p;
 }
 const texto = (p, s) => p.locator(s).innerText(), paso = (p, i) => p.click(`.p[data-i="${i}"]`), cerrar = async p => { a.deepEqual(p.fallos, []); await p.context().close(); };
 try {
  const est = {nombre: 'Buena', red: 'AEMET', lat: 42.512, lon: 2.0392, alt: 1650, T: -1.5, viento: 12, t: z(0)};
  const lluvia = [0, 0, 4, 2.5], nieve = {lluvia: {arome: bloques(15, {2: 4, 3: 2.5})}, avisos: [aviso('france', 'Pyrénées-Orientales', -1, 9)], obs: [est]};
  let p = await abrir(conMalla(paquete(nieve), {lluvia})), t = await texto(p, 'body');
  // Ni un dato inventado: no se descargan los del ejemplo ni se dice que lo sean
  a.ok(!p.locales.some(f => /core\.json|grid\.json|extras\.json/.test(f)), 'sin ejemplo'); a.doesNotMatch(t, /inventad|fictici|ejecución/i); a.match(await texto(p, '#ejemplo'), /datos reales[\s\S]*sin validar\. No es un aviso oficial\. Datos calculados hace 6 min/);
  // Lo que el motor no publica se dice y no se puede activar
  a.match(await texto(p, '#capas'), /por nombre de zona, sin contorno[\s\S]*Radar\s+El motor no lo publica[\s\S]*Presión\s+El motor no lo publica/); a.equal(await p.locator('#c-radar,#c-presion').count(), 0); a.match(await texto(p, '#leyenda'), /Sin radar\s+Un mapa limpio no significa que no llueva/);
  a.match(await texto(p, '#oficial'), /Nivel amarillo\. Aviso por nieve o hielo[\s\S]*Pyrénées-Orientales[\s\S]*En vigor ahora/); a.match(await texto(p, '#inspector'), /−1,5\s+°C[\s\S]*Observado[\s\S]*Buena \(AEMET\), a 0,8 km y 123 m más abajo/); a.match(await texto(p, '#ahora-dice'), /Se ve la última medida de cada estación/);
  a.match(await texto(p, '#panel .fuentes'), /Copernicus[\s\S]*Open-Meteo\.com \(CC BY 4\.0\)[\s\S]*Fuente de prueba/);
  // Mapa, línea de tiempo, inspector y «Hoy» dicen lo mismo en un punto del motor
  await p.click('[data-v=nieve]'); await p.evaluate(() => VNext.estado.cambiar({tiempo: {valido_utc: '2026-12-28T21:00:00Z'}})); a.match(await texto(p, '#inspector'), /4,0\s+mm[\s\S]*de 21:00 a 00:00\. AROME HD 1,5 km, cálculo de las 16:06[\s\S]*1500\s+m[\s\S]*ARPEGE, perfil de la zona/);
  a.deepEqual(await p.locator('.p u').evaluateAll(l => l.map(e => e.className)), ['nieve', 'nieve', 'desconocido']);
  const pinta = regla => p.evaluate(regla => { const c = document.querySelector('#sobre'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data, f = eval(regla); let n = 0; for (let i = 0; i < d.length; i += 4) n += d[i + 3] > 200 && f(d[i], d[i + 1], d[i + 2]) ? 1 : 0; return n / (d.length / 4); }, regla);
  a.ok(await pinta('(r, g, b) => r > 225 && g > 235') > .004, 'nieve pintada'); a.ok(await pinta('(r, g, b) => Math.abs(r - 169) < 8 && Math.abs(g - 182) < 8') > .004, 'fuera de la malla o del perfil, aspas');
  // Un punto libre no hereda avisos ni gráfico de otro
  await p.evaluate(() => VNext.estado.cambiar({foco: {lon: 1.95, lat: 42.45}})); a.match(await texto(p, '#oficial'), /Elige un punto con nombre/); a.match(await texto(p, '#inspector'), /cerca de[\s\S]*solo está en los puntos con nombre/i); a.equal(await p.locator('#inspector svg').count(), 0);
  // Viento solo donde hay dirección; la transición y el 3D funcionan igual con datos reales
  await p.selectOption('#punto', 'font_romeu'); await p.click('[data-v=prevision]'); a.match(await texto(p, '#leyenda'), /solo en puntos con nombre/); const flechas = await p.evaluate(() => { let n = 0; const f = VNext.campos().flechas; return [f.length, f.every(x => x.v === 40 && x.a === 270)]; }); a.deepEqual(flechas, [9, true]);
  await p.click('[data-v=nieve]'); await p.click('#tres'); await p.waitForFunction(() => VNext.motor.tresD && VNext.motor.quieto()); a.match(await texto(p, '#leyenda'), /mezcla; aspa, no se sabe/);
  await p.click('#idioma'); a.doesNotMatch(await texto(p, 'body'), /Pronóstico|Desconocido|Observado|cálculo|aviso|publica|perfil/i); await cerrar(p);

  // Viejo: el mapa deja de pintar el cálculo y lo dice; los valores del panel siguen con su antigüedad. También si caduca con la página abierta
  p = await abrir(conMalla(paquete(nieve), {lluvia}), {hora: z(5.8)}); await p.click('[data-v=nieve]'); a.equal(await p.locator('#a-antiguo').count(), 0); await p.clock.fastForward(30 * 60e3); a.match(await texto(p, '#avisos-estado'), /El último cálculo es de hace 6 h: demasiado antiguo/); a.deepEqual(await p.evaluate(() => { const c = VNext.campos(); return [c.precip, c.cota, c.racha].map(f => f.every(v => v === null)); }), [true, true, true]); a.match(await texto(p, '#leyenda'), /Lluvia y nieve en 3 h\s+Sin dato/); a.match(await texto(p, '#inspector'), /dato antiguo/); a.match(await texto(p, '#oficial'), /No hay una consulta reciente/); await cerrar(p);
  // Fallo de una sola parte o generaciones mezcladas: ni mapa a medias ni ejemplo
  for (const [datos, falla, dice] of [[conMalla(paquete(nieve)), true, /No se han podido cargar los datos publicados\. No se muestra nada en su lugar/], [conMalla(paquete(nieve)), 'grid', /No se han podido cargar/], [(() => { const q = conMalla(paquete(nieve)); q.grid.time = q.grid.time.map((_, i) => et(3 * i + 3)); return q; })(), false, /generaciones distintas/]]) {
   p = await abrir(datos, {falla}); a.match(await texto(p, '#avisos-estado'), dice); a.equal(await p.locator('.m').count(), 0); a.equal(await p.locator('#oficial .oficial').count(), 0); a.doesNotMatch(await texto(p, 'body'), /inventad|fictici|°C/i); a.ok(!p.locales.some(f => /core\.json|grid\.json|extras\.json/.test(f))); await cerrar(p); }
  // Sin consulta de avisos, sin perfiles y sin estaciones: desconocido, nunca calma
  let q = conMalla(paquete({cobertura: [], lluvia: {arome: bloques(15, {2: 4})}}), {lluvia: [0, 0, 4]}); q.core.perfil = {}; p = await abrir(q); a.match(await texto(p, '#oficial'), /No hay una consulta reciente[\s\S]*no significa que no haya riesgo/); await p.click('[data-v=nieve]'); a.match(await texto(p, '#leyenda'), /Terreno sobre la cota de nieve\s+Sin dato/); a.deepEqual(await p.locator('.p u').evaluateAll(l => l.map(e => e.className)), ['desconocido', 'desconocido']); await cerrar(p);
  // Texto hostil
  const malo = '<img src=x onerror=window.mal=1>'; q = conMalla(paquete({...nieve, avisos: [{...aviso('france', 'Pyrénées-Orientales', -1, 9, malo), nivel: malo}]}), {lluvia}); q.core.atribuciones = [malo]; q.core.modelo_nombre.meteofrance_arome_france_hd = malo; q.core.obs[0].nombre = q.core.obs[0].red = malo; q.core.avisos_cobertura[1].fuente = malo; q.core.pois.forEach(x => { x.nombre += malo; }); p = await abrir(q); for (const v of ['prevision', 'nieve', 'atmosfera', 'ahora']) await p.click(`[data-v=${v}]`); a.deepEqual(await p.evaluate(() => [window.mal, document.querySelectorAll('img').length]), [undefined, 0]); await p.context().close();
  // Móvil: abre con «Hoy» real, sin desbordes, y lleva al mapa en la hora que importa
  for (const width of [390, 320]) { p = await abrir(conMalla(paquete(nieve), {lluvia}), {width}); a.match(await texto(p, '#hoy'), /El modelo espera nieve en Font-Romeu desde el lunes a las 21:00[\s\S]*Font-Romeu está en la zona avisada/); for (const s of ['hoy', 'mapa', 'capas']) { await p.click(`#abajo [data-p=${s}]`); a.equal(await p.evaluate(() => document.documentElement.scrollWidth - innerWidth), 0, `${width} ${s}`); }
   await p.click('#abajo [data-p=hoy]'); await p.click('#ver-mapa'); a.deepEqual(await p.evaluate(() => [VNext.estado.valor.tiempo.valido_utc, VNext.estado.valor.vista]), ['2026-12-28T21:00:00Z', 'nieve']); await cerrar(p); }
 } finally { await b.close(); }
})().catch(e => { console.error(e); process.exit(1); });
'''


class MapaReal(unittest.TestCase):
    def node(self, code, *args):
        done = subprocess.run([NODE, "-e", code, *args], cwd=ROOT, capture_output=True, text=True, timeout=170)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    @unittest.skipUnless(NODE, "Node required")
    def test_adaptador_no_rellena_lo_que_falta(self):
        self.node(ADAPTADOR, str(ROOT))

    def test_mapa_en_navegador(self):
        require_browser(self)
        self.node(PANTALLA, CHROME, str(ROOT))

    def test_copia_real_sin_datos_inventados(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, out = Path(tmp) / "pub", Path(tmp) / "copia"
            source.mkdir()
            first = "2026-12-28T15:00"
            row = {"precipitation": [0], "temperature_2m": [1], "wind_gusts_10m": [2], "wind_direction_10m": [3], "cloud_cover": [4]}
            parts = {"core": {"issued": first, "pois": [], "perfil": {"sur": [{"t": first}]}, "obs": [], "avisos": [], "aemet": {"texto": "sobra"}},
                     "series": {"a": {"time": [first], "m": {"x": row}}},
                     "grid": {"time": [first], "fields": {k: [[0]] for k in ("precipitation", "temperature_2m", "wind_gusts_10m", "snowfall")}}}
            for name, data in parts.items():
                (source / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
            command = [sys.executable, "scripts/build_vnext_preview.py", "--out", str(out), "--mapa", str(source)]
            subprocess.run(command, cwd=ROOT, check=True, capture_output=True)
            self.assertEqual({p.name for p in (out / "datos/api").iterdir()}, {"dem.json"})
            self.assertFalse((out / "datos/extras.json").exists())
            self.assertNotIn("aemet", json.loads((out / "datos/reales/core.json").read_text(encoding="utf-8")))
            self.assertNotIn("cloud_cover", json.loads((out / "datos/reales/series.json").read_text(encoding="utf-8"))["a"]["m"]["x"])
            page = (out / "index.html").read_text(encoding="utf-8")
            self.assertIn('name="vnext-modo" content="reales"', page)
            self.assertNotIn("github.io", page)


if __name__ == "__main__":
    unittest.main()
