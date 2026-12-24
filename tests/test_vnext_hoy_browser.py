"""«Hoy» del prototipo vNext con la forma de los datos publicados (#144): adaptador en Node y pantalla en navegador, sin red."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from browser_support import CHROME, NODE, ROOT, require_browser  # noqa: E402

DATOS = r'''
const a = require('node:assert/strict'), R = require(root + '/lab/vnext/reales.js'), E = require(root + '/lab/vnext/estado.js');
const T0 = Date.parse('2026-12-28T15:00:00Z'), H = 36e5, et = i => new Date(T0 + i * H).toISOString().slice(0, 16), z = i => new Date(T0 + i * H).toISOString();
/** Paquete fabricado: `lluvia` por bloques de 3 h y `cota(i)` por horas para cada perfil. */
function paquete({lluvia = {}, cota = () => ({cota_copo_m: 1500}), avisos = [], cobertura = ['andorra', 'france', 'spain'], obs = []} = {}) {
  const pois = [['font_romeu', 'Font-Romeu', 1773, 'Cerdagne', 42.5047, 2.0392], ['les_angles', 'Les Angles', 1653, 'Capcir', 42.577, 2.075], ['soldeu', 'Soldeu', 1828, 'Andorra', 42.576, 1.667],
    ['masella', 'Masella', 1620, 'Cerdanya', 42.352, 1.893], ['camurac_esqui', 'Camurac', 1216, 'Donezan / Pays de Sault', 42.79, 1.92]].map(([id, nombre, alt_dem, zona, lat, lon]) => ({id, nombre, alt_dem, zona, lat, lon, tipo: 'estacion'}));
  const arome = lluvia.arome || Array(15).fill(0), icon = lluvia.icon || Array(24).fill(0);
  const series = Object.fromEntries(pois.map(p => [p.id, {time: [...Array(25)].map((_, i) => et(3 * i)), m: {meteofrance_arome_france_hd: {precipitation: arome}, icon_eu: {precipitation: icon}}}]));
  const horas = lado => [...Array(72)].map((_, i) => ({t: et(i), cota_estado: 'OK', cota_condicion: 'GLACIACION_SIN_VERIFICAR', riesgo_engelante_estado: 'no_segun_modelo', cota_acum_m: null, ...cota(i, lado)}));
  const core = {issued: z(.1), pois, modelos: ['meteofrance_arome_france_hd', 'icon_eu'], modelos_esperados: ['meteofrance_arome_france_hd', 'icon_eu'], modelo_nombre: {meteofrance_arome_france_hd: 'AROME HD 1,5 km', icon_eu: 'ICON-EU 7 km'},
    puntos: pois.map(p => ({id: p.id, cotas: {perfil: ['les_angles', 'camurac_esqui'].includes(p.id) ? 'norte' : 'sur'}, modelos: {meteofrance_arome_france_hd: {racha24: 54, coverage: {'wind_gusts_10m:0-24h': {complete: true}}}, icon_eu: {racha24: 33, coverage: {}}}})),
    perfil: {norte: horas('norte'), sur: horas('sur')}, obs, avisos, avisos_cobertura: cobertura.map(pais => ({pais, estado: 'ok', fuente: pais === 'spain' ? 'AEMET CAP' : 'MeteoAlarm'})), atribuciones: ['Fuente de prueba']};
  return {core, series};
}
const ahora = z(.2), aviso = (pais, area, desde, hasta, evento = 'Moderate snow-ice warning') => ({pais, area, nivel: 'amarillo', evento, desde: z(desde), hasta: z(hasta)});
const bloques = (n, o) => Array(n).fill(0).map((_, i) => o[i] ?? 0);
'''

ADAPTADOR = "const root = process.argv[1];" + DATOS + r'''
const pt = (q, id = 'font_romeu', t = ahora) => R.punto(q.core, q.series, id, t);
// Bloque del motor: de una hora antes de la etiqueta a dos después; el plazo acaba donde acaba el modelo
let d = pt(paquete({lluvia: {arome: [...bloques(15, {2: 4}), null]}}));
a.deepEqual([d.serie.length, d.serie[2].ini, d.serie[2].fin, d.modelo], [15, '2026-12-28T20:00:00Z', '2026-12-28T23:00:00Z', 'meteofrance_arome_france_hd']);
let r = E.resumen(d.serie, d.altitud); a.deepEqual([r.nieva, r.desde, r.hasta, r.horas, r.nieve_mm], [true, '2026-12-28T20:00:00Z', '2026-12-28T23:00:00Z', 45, {valor: 4, parcial: false}]);
// Lo ya pasado no cuenta como previsto, y nunca más de 48 h
a.equal(pt(paquete({lluvia: {arome: bloques(15, {0: 9})}}), 'font_romeu', z(2)).serie[0].t, '2026-12-28T18:00:00Z');
a.equal(pt(paquete({lluvia: {arome: Array(15).fill(null)}})).serie.length, 17); a.equal(pt(paquete({lluvia: {arome: Array(15).fill(null)}})).modelo, 'icon_eu');
// Un hueco interior sigue siendo desconocido, sin tomarlo de otro modelo
d = pt(paquete({lluvia: {arome: bloques(15, {}).map((v, i) => i === 3 ? null : v), icon: Array(24).fill(5)}})); a.deepEqual([d.serie[3].fase, d.serie[3].motivo, d.serie[4].fase], ['desconocido', 'sin_dato', 'seco']);
// Cota censurada por la superficie del modelo: por encima es nieve; por debajo no se sabe, y no es lluvia
const cens = {cota: (i, l) => l === 'norte' ? {cota_copo_m: 2282, cota_estado: 'CENSURADA_SUPERFICIE'} : {cota_copo_m: 1088, cota_estado: 'CENSURADA_SUPERFICIE'}, lluvia: {arome: bloques(15, {1: 3})}};
a.deepEqual([pt(paquete(cens), 'les_angles').serie[1].fase, pt(paquete(cens), 'les_angles').serie[1].motivo, pt(paquete(cens)).serie[1].fase], ['desconocido', 'fase', 'nieve']);
const con = (c, id) => pt(paquete({lluvia: {arome: bloques(15, {1: 3})}, cota: () => c}), id).serie[1];
a.equal(con({cota_copo_m: 2000}).fase, 'lluvia'); a.equal(con({cota_copo_m: null, cota_estado: 'CAPA_CALIDA'}).fase, 'desconocido'); a.equal(con({cota_copo_m: null, cota_estado: 'SIN_HIELO'}).fase, 'desconocido'); a.equal(con({cota_copo_m: 1000, cota_condicion: 'GLACIACION_DUDOSA'}).fase, 'desconocido');
// Fase distinta dentro del mismo bloque: no se reparte la cantidad
a.equal(pt(paquete({lluvia: {arome: bloques(15, {1: 3})}, cota: i => ({cota_copo_m: i < 5 ? 2000 : 1500})})).serie[1].fase, 'desconocido');
a.deepEqual([con({cota_copo_m: 1500, cota_acum_m: 2000}).cuaja, con({cota_copo_m: 1200, cota_acum_m: 1700}).cuaja, con({cota_copo_m: 1500, riesgo_engelante_estado: 'posible'}).engelante], [false, true, true]);
// Sin perfil o sin serie: desconocido, nunca un error ni un cero
let q = paquete({lluvia: {arome: bloques(15, {1: 3})}}); q.core.perfil = {}; d = pt(q); a.deepEqual([d.serie[1].fase, d.cotas], ['desconocido', []]); q.series = {}; d = pt(q); a.deepEqual([d.serie, d.modelo, d.racha], [[], null, null]); a.equal(E.resumen([], 1).nieve_mm, null);
// Estación: cercana y a altitud parecida; la antigüedad se cuenta hasta ahora, no hasta el cálculo
const est = (nombre, lat, alt, h = 0, T = 1) => ({nombre, red: 'Red', lat, lon: 2.0392, alt, T, t: z(h)}), base = {obs: [est('Lejos', 42.56, 1773), est('Alta', 42.505, 2100), est('Sin dato', 42.5047, 1773, 0, null), est('Buena', 42.512, 1650, -2)]};
a.deepEqual([(d = pt(paquete(base))).medido.nombre, d.medido.edad, d.medido.viejo, d.medido.desnivel], ['Buena', 132, true, -123]); a.equal(pt(paquete({obs: base.obs.slice(0, 3)})).medido, null);
// Avisos: departamento exacto, primero lo vigente, lo terminado fuera; si no se sabe la zona, se dice; consulta fallida no es «sin avisos»
const av = {avisos: [aviso('france', 'Pyrénées-Orientales', 9, 20), aviso('france', 'Ariège', -1, 5), aviso('france', 'Pyrénées-Orientales', -3, 9), aviso('france', 'Pyrénées-Orientales', -9, -1), aviso('spain', 'Pirineo de Girona', -1, 5)]};
a.deepEqual(pt(paquete(av)).avisos.lista.map(x => [x.estado, x.afecta]), [['vigor', true], ['antes', true]]); a.deepEqual(pt(paquete(av), 'masella').avisos.lista.map(x => [x.area, x.afecta]), [['Pirineo de Girona', null]]);
a.equal(pt(paquete(av), 'camurac_esqui').avisos.lista.every(x => x.afecta === null), true); a.deepEqual([pt(paquete(av), 'soldeu').avisos.lista.length, pt(paquete({cobertura: ['france']}), 'soldeu').avisos.consultado], [0, false]);
q = paquete(); q.core.fuentes_edad_min = {aemet_cap: 400}; a.deepEqual([pt(q, 'masella').avisos.consultado, pt(q, 'soldeu').avisos.consultado], [false, true]);
// Generaciones distintas no se mezclan
q = paquete(); a.equal(R.coherente(q.core, q.series), true); q.core.perfil.sur[0].t = et(1); a.equal(R.coherente(q.core, q.series), false); a.equal(R.coherente(q.core, {}), false);
'''

PANTALLA = "const [chrome, root] = process.argv.slice(1);" + DATOS + r'''
const {chromium} = require('playwright'), fs = require('node:fs'), path = require('node:path'), tipos = {html: 'text/html', js: 'text/javascript', css: 'text/css'};
(async () => {
 const b = await chromium.launch({executablePath: chrome, headless: true, args: ['--no-sandbox']});
 async function abrir(datos, {width = 390, hora = ahora, falla = false} = {}) {
  const x = await b.newContext({viewport: {width, height: 800}, timezoneId: 'America/New_York'}), p = await x.newPage(); p.setDefaultTimeout(8000); p.fallos = []; p.on('pageerror', e => p.fallos.push(e.message)); p.falla = falla;
  await p.clock.setFixedTime(new Date(hora));
  await p.route('**/*', r => { const u = new URL(r.request().url()), n = path.basename(u.pathname, '.json');
   if (u.host === 'bionic0x.github.io') return p.falla ? r.abort() : r.fulfill({json: datos[n], headers: {'access-control-allow-origin': '*'}});
   const f = path.join(root, u.pathname); return u.host === 'vnext.test' && fs.existsSync(f) ? r.fulfill({body: fs.readFileSync(f), contentType: tipos[f.split('.').pop()]}) : r.abort(); });
  await p.goto('http://vnext.test/lab/vnext/hoy.html'); await p.waitForSelector('html[data-listo]'); return p;
 }
 const ver = p => p.locator('#hoy').innerText(), cerrar = async p => { a.deepEqual(p.fallos, []); a.ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth)); await p.context().close(); };
 try {
  const nieve = {lluvia: {arome: bloques(15, {2: 4, 3: 2.5})}, avisos: [aviso('france', 'Pyrénées-Orientales', -1, 9)], obs: [{nombre: 'Buena', red: 'Red', lat: 42.512, lon: 2.0392, alt: 1650, T: -1.5, viento: 12, t: z(0)}]};
  let p = await abrir(paquete(nieve)), t = await ver(p);
  a.match(await p.locator('#ejemplo').innerText(), /datos reales[\s\S]*no es un aviso oficial/); a.doesNotMatch(t, /inventad.*previsión|fictici/);
  a.match(t, /El modelo espera nieve en Font-Romeu desde el lunes a las 21:00 hasta el martes a las 03:00\./); a.match(t, /Previsto en 45 horas/); a.match(t, /Nieve, en agua\s+6,5 mm/); a.match(t, /Racha más alta en 24 h\s+54 km\/h/);
  a.match(t, /Datos calculados hace 6 min/); a.match(t, /Aviso por nieve o hielo[\s\S]*Font-Romeu está en la zona avisada: Pyrénées-Orientales[\s\S]*En vigor ahora[\s\S]*Moderate snow-ice warning/);
  a.match(t, /−1,5 °C[\s\S]*Buena \(Red\), a 0,8 km y 123 m más abajo/); a.match(t, /AROME HD 1,5 km[\s\S]*vertiente sur/); a.match(t, /Open-Meteo\.com \(CC BY 4\.0\)[\s\S]*Fuente de prueba/); a.match(t, /No sustituye a AEMET/); a.match(t, /pueden no cuajar/);
  a.deepEqual(await p.locator('svg.cota circle').evaluateAll(l => l.map(c => c.getAttribute('class'))), ['nieve', 'nieve']);
  await p.focus('#punto-hoy'); await p.selectOption('#punto-hoy', 'soldeu'); a.equal(await p.evaluate(() => document.activeElement.id), 'punto-hoy'); t = await ver(p); a.match(t, /Ningún aviso vigente ni próximo para Andorra en la consulta a MeteoAlarm de hace 6 min\. Eso no significa que no haya riesgo/); a.match(t, /No hay una estación cercana/);
  await p.click('#idioma'); t = await ver(p); a.match(t, /The model expects snow in Soldeu/); a.doesNotMatch(t, /Nieve|Desconocido|Ningún|Pronóstico|previsión|vertiente|calculados/i); await cerrar(p);

  // Nieve y después una fase que no se puede aclarar: el final queda abierto y el total es un mínimo
  p = await abrir(paquete({...nieve, cota: i => i < 9 ? {cota_copo_m: 1500} : {cota_copo_m: null, cota_estado: 'CAPA_CALIDA'}})); t = await ver(p); a.match(t, /desde el lunes a las 21:00, al menos hasta el martes a las 00:00\. Después no se sabe si lluvia o nieve/); a.match(t, /4,0 mm o más: hay horas sin aclarar/); a.match(t, /En 3 de 45 horas/); await cerrar(p);

  // Precipitación por debajo de una cota censurada: ni «nieva» ni «no nieva»
  p = await abrir(paquete({lluvia: nieve.lluvia, cota: () => ({cota_copo_m: 2282, cota_estado: 'CENSURADA_SUPERFICIE'})}), {width: 320}); t = await ver(p);
  a.match(t, /Hay precipitación prevista en Font-Romeu, pero no se puede decir si sería lluvia o nieve/); a.doesNotMatch(t, /no da nieve/); a.match(t, /Nieve, en agua\s+Desconocido/); a.match(t, /2282 m o menos/); a.match(t, /La trama marca/);
  a.equal(await p.locator('svg.cota .nose').count(), 2); a.ok(await p.locator('svg.cota .hueco').count() > 20); await cerrar(p);

  // Sin perfil, sin serie y sin consulta de avisos: todo desconocido y nada a cero
  let q = paquete({cobertura: []}); q.core.perfil = {}; q.series.font_romeu.m = {}; p = await abrir(q); t = await ver(p);
  a.match(t, /No se puede valorar la nieve en Font-Romeu: no hay ningún dato/); a.match(t, /No hay una consulta reciente de los avisos oficiales/); a.doesNotMatch(t, /\b0 (mm|km|m)\b|NaN|undefined|null/); await cerrar(p);

  // Datos viejos: siguen a la vista con su edad, y el plazo se recorta a lo que queda
  p = await abrir(paquete(nieve), {hora: z(20)}); t = await ver(p); a.match(t, /hace 20 h\. Son antiguos/); a.match(t, /Previsto en 24 horas/); a.match(t, /no da nieve en Font-Romeu en las próximas 24 horas/); a.match(t, /Desconocido No hay una consulta reciente de los avisos/); a.match(t, /24 h\s+Desconocido/); a.match(t, /Última medida[\s\S]*hace 20 h, dato antiguo/); a.doesNotMatch(t, /Medido ahora/); await cerrar(p);
  p = await abrir(paquete(nieve), {hora: z(60)}); t = await ver(p); a.match(t, /no hay ningún dato/); a.doesNotMatch(t, /espera nieve|no da nieve/); await cerrar(p);

  // Fallo de red: se dice, no se pinta ejemplo, y se puede reintentar. Generaciones mezcladas: tampoco se usan
  p = await abrir(paquete(nieve), {falla: true}); t = await ver(p); a.match(t, /No se han podido cargar[\s\S]*Reintentar/); a.doesNotMatch(t, /Font-Romeu|mm|°C/); p.falla = false; await p.click('#otra'); await p.waitForSelector('.respuesta'); await cerrar(p);
  q = paquete(); q.core.perfil.sur[0].t = et(1); p = await abrir(q); a.match(await ver(p), /generaciones distintas/); a.equal(await p.locator('.respuesta').count(), 0); await cerrar(p);

  // Texto hostil en los datos publicados
  const malo = '<img src=x onerror=window.mal=1>'; q = paquete({...nieve, avisos: [aviso('france', 'Pyrénées-Orientales', -1, 9, malo)]}); q.core.atribuciones = [malo]; q.core.modelo_nombre.meteofrance_arome_france_hd = malo; q.core.obs[0].nombre = q.core.obs[0].red = malo; q.core.avisos_cobertura[1].fuente = malo; q.core.avisos[0].nivel = malo; q.core.pois.forEach(x => { x.nombre += malo; });
  p = await abrir(q, {width: 1200}); a.deepEqual(await p.evaluate(() => [window.mal, document.querySelectorAll('img').length]), [undefined, 0]); await p.context().close();
 } finally { await b.close(); }
})().catch(e => { console.error(e); process.exit(1); });
'''


class HoyReal(unittest.TestCase):
    def node(self, code, *args):
        done = subprocess.run([NODE, "-e", code, *args], cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    @unittest.skipUnless(NODE, "Node required")
    def test_adaptador_no_afirma_lo_que_el_motor_no_sabe(self):
        self.node(ADAPTADOR, str(ROOT))

    def test_pantalla_en_navegador(self):
        require_browser(self)
        self.node(PANTALLA, CHROME, str(ROOT))

    def test_copia_para_ensenar_solo_lleva_lo_que_usa(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, out = Path(tmp) / "pub", Path(tmp) / "copia"
            source.mkdir()
            first = "2026-12-28T15:00"
            core = {"issued": "2026-12-28T15:05:00+00:00", "pois": [], "perfil": {"sur": [{"t": first, "cota_copo_m": 1, "nube": {}}]},
                    "obs": [], "avisos": [], "aemet": {"texto": "sobra"}}
            (source / "core.json").write_text(json.dumps(core), encoding="utf-8")
            series = {"a": {"time": [first], "m": {"x": {"precipitation": [0], "cloud_cover": [9]}}}}
            (source / "series.json").write_text(json.dumps(series), encoding="utf-8")
            command = [sys.executable, "scripts/build_vnext_preview.py", "--out", str(out), "--hoy", str(source)]
            subprocess.run(command, cwd=ROOT, check=True, capture_output=True)
            saved = json.loads((out / "datos/core.json").read_text(encoding="utf-8"))
            self.assertNotIn("aemet", saved)
            self.assertEqual(saved["perfil"]["sur"], [{"t": first, "cota_copo_m": 1}])
            self.assertEqual(json.loads((out / "datos/series.json").read_text(encoding="utf-8"))["a"]["m"], {"x": {"precipitation": [0]}})
            page = (out / "index.html").read_text(encoding="utf-8")
            self.assertIn('content="datos/"', page)
            self.assertNotIn("github.io", page)


if __name__ == "__main__":
    unittest.main()
