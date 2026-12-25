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
function paquete({temp = Array(16).fill(0), lluvia = {}, cota = () => ({cota_copo_m: 1500}), avisos = [], cobertura = ['andorra', 'france', 'spain'], obs = []} = {}) {
  const pois = [['font_romeu', 'Font-Romeu', 1773, 'Cerdagne', 42.5047, 2.0392], ['les_angles', 'Les Angles', 1653, 'Capcir', 42.577, 2.075], ['soldeu', 'Soldeu', 1828, 'Andorra', 42.576, 1.667],
    ['masella', 'Masella', 1620, 'Cerdanya', 42.352, 1.893], ['camurac_esqui', 'Camurac', 1216, 'Donezan / Pays de Sault', 42.79, 1.92], ['bourg_madame', 'Bourg-Madame', 1139, 'Cerdanya', 42.4328, 1.945], ['envalira', "Port d'Envalira", 2408, 'Andorra', 42.54, 1.719], ['col_puymorens', 'Col de Puymorens', 1915, 'Puymorens', 42.56, 1.81], ['puigmal', 'Puigmal', 2909, 'Cerdanya', 42.3833, 2.1167]].map(([id, nombre, alt_dem, zona, lat, lon]) => ({id, nombre, alt_dem, zona, lat, lon, tipo: 'estacion'}));
  const arome = lluvia.arome || Array(15).fill(0), icon = lluvia.icon || Array(24).fill(0);
  const series = Object.fromEntries(pois.map(p => [p.id, {time: [...Array(25)].map((_, i) => et(3 * i)), m: {meteofrance_arome_france_hd: {precipitation: arome, temperature_2m: temp}, icon_eu: {precipitation: icon}}}]));
  const horas = lado => [...Array(72)].map((_, i) => ({t: et(i), cota_estado: 'OK', cota_condicion: 'GLACIACION_SIN_VERIFICAR', riesgo_engelante_estado: 'no_segun_modelo', cota_acum_m: null, ...cota(i, lado)})).map(h => h.cota_copo_m == null || 'cota_cuajado_m' in h ? h : {...h, cota_cuajado_m: Math.max(h.cota_copo_m + (h.cota_estado === 'CENSURADA_SUPERFICIE' ? 0 : 200))});
  const core = {issued: z(.1), pois, modelos: ['meteofrance_arome_france_hd', 'icon_eu'], modelos_esperados: ['meteofrance_arome_france_hd', 'icon_eu'], modelo_nombre: {meteofrance_arome_france_hd: 'AROME HD 1,5 km', icon_eu: 'ICON-EU 7 km'},
    puntos: pois.map(p => ({id: p.id, vertiente: ['envalira', 'col_puymorens'].includes(p.id) ? 'divisoria' : null, cotas: {perfil: ['les_angles', 'camurac_esqui'].includes(p.id) ? 'norte' : 'sur'}, modelos: {meteofrance_arome_france_hd: {racha24: 54, coverage: {'wind_gusts_10m:0-24h': {complete: true}}}, icon_eu: {racha24: 33, coverage: {}}}})),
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
a.equal(pt(paquete({lluvia: {arome: Array(15).fill(null)}})).serie.length, 16); a.equal(pt(paquete({lluvia: {arome: Array(15).fill(null)}})).modelo, 'icon_eu');
// Un hueco interior sigue siendo desconocido, sin tomarlo de otro modelo
d = pt(paquete({lluvia: {arome: bloques(15, {}).map((v, i) => i === 3 ? null : v), icon: Array(24).fill(5)}})); a.deepEqual([d.serie[3].fase, d.serie[3].motivo, d.serie[4].fase], ['desconocido', 'sin_dato', 'seco']);
// Cota censurada por la superficie del modelo: por encima es nieve; por debajo no se sabe, y no es lluvia
const cens = {cota: (i, l) => l === 'norte' ? {cota_copo_m: 2282, cota_estado: 'CENSURADA_SUPERFICIE'} : {cota_copo_m: 1088, cota_estado: 'CENSURADA_SUPERFICIE'}, lluvia: {arome: bloques(15, {1: 3})}};
a.deepEqual([pt(paquete(cens), 'les_angles').serie[1].fase, pt(paquete(cens), 'les_angles').serie[1].motivo, pt(paquete(cens)).serie[1].fase], ['desconocido', 'fase', 'nieve']);
const con = (c, id) => pt(paquete({lluvia: {arome: bloques(15, {1: 3})}, cota: () => c}), id).serie[1];
a.equal(con({cota_copo_m: 2000}).fase, 'lluvia'); a.equal(con({cota_copo_m: null, cota_estado: 'CAPA_CALIDA'}).fase, 'desconocido'); a.equal(con({cota_copo_m: null, cota_estado: 'SIN_HIELO'}).fase, 'desconocido'); a.equal(con({cota_copo_m: 1000, cota_condicion: 'GLACIACION_DUDOSA'}).fase, 'desconocido');
// Entre la cota de copo y la de cuajado el motor da «mixta»: ni nieve ni su agua. Horas distintas en un bloque, también mezcla; una sin saber, desconocido
a.equal(con({cota_copo_m: 1700, cota_cuajado_m: 1900}).fase, 'mixta'); a.equal(con({cota_copo_m: 1700, cota_cuajado_m: null}).fase, 'desconocido');
a.equal(pt(paquete({lluvia: {arome: bloques(15, {1: 3})}, cota: i => ({cota_copo_m: i < 5 ? 2000 : 1500})})).serie[1].fase, 'mixta');
a.equal(pt(paquete({lluvia: {arome: bloques(15, {1: 3})}, cota: i => ({cota_copo_m: i < 5 ? null : 1500})})).serie[1].fase, 'desconocido');
d = pt(paquete({lluvia: {arome: bloques(15, {1: 3, 2: 5})}, cota: i => i < 6 ? {cota_copo_m: 1700} : {cota_copo_m: 1500}})); r = E.resumen(d.serie, d.altitud); a.deepEqual([r.nieve_mm, r.mixta.horas, E.ms(r.desde)], [{valor: 5, parcial: true}, 3, Date.parse(z(5))]);
// Divisoria: en cada hora, el perfil con la cota más baja, como el motor
d = pt(paquete({lluvia: {arome: bloques(15, {1: 3, 4: 3})}, cota: (i, l) => ({cota_copo_m: (i < 9) === (l === 'norte') ? 1400 : 3000})}), 'envalira'); a.deepEqual([d.serie[1].fase, d.serie[4].fase, d.perfiles], ['nieve', 'nieve', ['norte', 'sur']]);
// Precipitación bajo el umbral: ni «nieva» ni un cero redondo; si consta como lluvia, no cuenta
r = E.resumen(pt(paquete({lluvia: {arome: Array(15).fill(.2)}})).serie, 1773); a.deepEqual([r.nieva, r.trazas.toFixed(1)], [false, '3.0']); a.equal(E.resumen(pt(paquete({lluvia: {arome: Array(15).fill(.2)}, cota: () => ({cota_copo_m: 2500})})).serie, 1773).trazas, 0);
a.deepEqual([con({cota_copo_m: 1500, cota_acum_m: 2000}).cuaja, con({cota_copo_m: 1200, cota_acum_m: 1700}).cuaja], [false, true]); a.equal(pt(paquete({lluvia: {arome: bloques(15, {1: 3})}, cota: i => ({cota_copo_m: 1200, cota_acum_m: i === 4 ? 2000 : 1700})})).serie[1].cuaja, false);
// Engelante: basta la capa cálida aunque el perfil esté seco, o que el motor no lo sepa; en la divisoria, cualquiera de los dos perfiles
a.deepEqual([{}, {riesgo_engelante_estado: 'posible'}, {riesgo_engelante_estado: 'UNKNOWN'}, {capa_calida: {base_m: 2900}}].map(x => con({cota_copo_m: 1200, ...x}).engelante), [false, true, true, true]);
const frio = (i, l) => ({cota_copo_m: l === 'norte' ? null : 1200, capa_calida: l === 'norte' ? {} : null}); a.deepEqual(['envalira', 'soldeu'].map(k => pt(paquete({lluvia: {arome: bloques(15, {1: 3})}, cota: frio}), k).serie[1].engelante), [true, false]);
a.equal(pt(paquete({cota: () => ({cota_copo_m: null, capa_calida: {}})})).serie.some(x => x.engelante), false);
// Con el punto templado en todo el bloque se descarta; sin temperatura o si baja de 2 °C, no
const tibio = t => pt(paquete({temp: t, lluvia: {arome: bloques(15, {1: 3})}, cota: () => ({cota_copo_m: null, capa_calida: {}})})).serie[1].engelante; a.deepEqual([tibio(Array(16).fill(6)), tibio(bloques(16, {1: 6, 2: 1})), tibio([6, 6, null, 6]), tibio([])], [false, true, true, true]);
// Sin perfil o sin serie: desconocido, nunca un error ni un cero
let q = paquete({lluvia: {arome: bloques(15, {1: 3})}}); q.core.perfil = {}; d = pt(q); a.deepEqual([d.serie[1].fase, d.cotas], ['desconocido', []]); q.series = {}; d = pt(q); a.deepEqual([d.serie, d.modelo, d.racha], [[], null, null]); a.equal(E.resumen([], 1).nieve_mm, null);
// Estación: cercana y a altitud parecida; la antigüedad se cuenta hasta ahora, no hasta el cálculo
const est = (nombre, lat, alt, h = 0, T = 1) => ({nombre, red: 'Red', lat, lon: 2.0392, alt, T, t: z(h)}), base = {obs: [est('Lejos', 42.56, 1773), est('Alta', 42.505, 2100), est('Sin dato', 42.5047, 1773, 0, null), est('Buena', 42.512, 1650, -2)]};
a.deepEqual([(d = pt(paquete(base))).medido.nombre, d.medido.edad, d.medido.viejo, d.medido.desnivel], ['Buena', 132, true, -123]); a.equal(pt(paquete({obs: base.obs.slice(0, 3)})).medido, null);
a.equal(pt(paquete({obs: [{...est('Vieja', 42.505, 1773, -23)}, est('Reciente', 42.515, 1773)]})).medido.nombre, 'Reciente'); a.equal(pt(paquete({obs: [est('Lejana', 42.52, 1773), est('Próxima', 42.506, 1773)]})).medido.nombre, 'Próxima');
// Meteociel da posiciones aproximadas: no representa a ningún punto
a.equal(pt(paquete({obs: [{...est('Targassonne', 42.502, 1600), red: 'Meteociel'}]})).medido, null);
// Avisos: departamento exacto, primero lo vigente, lo terminado fuera; si no se sabe la zona, se dice; consulta fallida no es «sin avisos»
const av = {avisos: [aviso('france', 'Pyrénées-Orientales', 9, 20), aviso('france', 'Ariège', -1, 5), aviso('france', 'Pyrénées-Orientales', -3, 9), aviso('france', 'Pyrénées-Orientales', -9, -1), aviso('spain', 'Pirineo de Girona', -1, 5)]};
a.deepEqual(pt(paquete(av)).avisos.lista.map(x => [x.estado, x.afecta]), [['vigor', true], ['antes', true]]); a.deepEqual(pt(paquete(av), 'masella').avisos.lista.map(x => [x.area, x.afecta]), [['Pirineo de Girona', null]]);
// Bourg-Madame es Francia aunque el motor la agrupe con la Cerdanya; Camurac es Aude, que no se consulta; una zona nueva no hereda país
a.deepEqual(pt(paquete(av), 'bourg_madame').avisos.lista.map(x => [x.area, x.afecta]), [['Pyrénées-Orientales', true], ['Pyrénées-Orientales', true]]); a.deepEqual(pt(paquete(av), 'col_puymorens').avisos.lista.length, 2);
let c = pt(paquete(av), 'camurac_esqui').avisos; a.deepEqual([c.sinConsulta, c.lista, c.consultado], ['Aude', [], false]); q = paquete(av); q.core.pois[0].zona = 'Zona nueva'; c = pt(q).avisos; a.deepEqual([c.pais, c.lista, c.consultado], [null, [], false]);
// Sin acentos es la misma zona; un nombre que no se reconoce se enseña sin afirmar
const po = o => pt(paquete({avisos: [].concat(o).map(x => ({...aviso('france', 'Pyrénées-Orientales', -1, 9), ...x}))})).avisos.lista;
a.deepEqual([po({area: 'PYRENEES ORIENTALES'})[0].afecta, po({area: 'Zone 66'})[0].afecta], [true, null]);
// Sin fin, sin inicio u hora dudosa: el aviso no desaparece. Primero el nivel más alto, también si aún no ha empezado
a.deepEqual([po({hasta: '', vigencia: 'SIN FIN DECLARADO'}), po({desde: '', vigencia: 'SIN HORARIO VERIFICABLE'}), po({desde: '', hasta: '', vigencia: 'SIN HORARIO VERIFICABLE'}), po({hasta: z(-1), vigencia: 'SIN HORARIO VERIFICABLE'}), po({hasta: z(-4), vigencia: 'SIN HORARIO VERIFICABLE'}), po({hasta: z(-1)})].map(l => l.map(x => x.estado)[0]), ['sinFin', 'posible', 'posible', 'posible', undefined, undefined]);
a.deepEqual(po([{desde: z(-9)}, {nivel: 'naranja'}, {nivel: 'rojo', desde: z(3)}]).map(x => x.nivel), ['rojo', 'naranja', 'amarillo']);
a.deepEqual([po({desde: z(30), vigencia: 'SIN HORARIO VERIFICABLE'})[0].estado, po({hasta: '', caduca_prudente: z(-.5)})[0].estado, po({evento: ''}).length, po({error: 'URLError'}).length], ['antesDudoso', 'posible', 1, 0]);
// La cima del Puigmal es frontera: cuentan los dos lados, y basta que falte una consulta para no afirmar
c = pt(paquete(av), 'puigmal').avisos; a.deepEqual([c.lista.map(x => x.area).sort(), c.consultado, pt(paquete({cobertura: ['spain']}), 'puigmal').avisos.consultado], [['Pirineo de Girona', 'Pyrénées-Orientales', 'Pyrénées-Orientales'], true, false]);
q = paquete(); q.core.avisos_cobertura.forEach(x => { x.estado = 'error'; }); a.equal(pt(q).avisos.consultado, false);
a.deepEqual([pt(paquete(av), 'soldeu').avisos.lista.length, pt(paquete({cobertura: ['france']}), 'soldeu').avisos.consultado], [0, false]);
q = paquete(); q.core.fuentes_edad_min = {aemet_cap: 400}; a.deepEqual([pt(q, 'masella').avisos.consultado, pt(q, 'soldeu').avisos.consultado], [false, true]);
// La edad es la de la previsión, no la de la publicación
q = paquete(); q.core.fuentes_edad_min = {puntos: 380}; a.deepEqual([pt(q).edad, pt(q).antiguo, pt(q).racha], [386, true, null]);
// Generaciones distintas no se mezclan; un perfil en caché sí puede empezar a otra hora; sin puntos no hay nada que enseñar
q = paquete(); q.core.pois = []; a.equal(R.coherente(q.core, q.series), false); q = paquete(); q.core.perfil.sur = q.core.perfil.sur.slice(1); a.equal(R.coherente(q.core, q.series), false); q.core.fuentes_edad_min = {perfil: 60}; a.equal(R.coherente(q.core, q.series), true);
q = paquete(); a.equal(R.coherente(q.core, q.series), true); q.core.perfil.sur[0].t = et(1); a.equal(R.coherente(q.core, q.series), false); a.equal(R.coherente(q.core, {}), false);
'''

PANTALLA = "const [chrome, root] = process.argv.slice(1);" + DATOS + r'''
const {chromium} = require('playwright'), fs = require('node:fs'), path = require('node:path'), tipos = {html: 'text/html', js: 'text/javascript', css: 'text/css'};
(async () => {
 const b = await chromium.launch({executablePath: chrome, headless: true, args: ['--no-sandbox']});
 async function abrir(datos, {width = 390, hora = ahora, falla = false} = {}) {
  const x = await b.newContext({viewport: {width, height: 800}, timezoneId: 'America/New_York'}), p = await x.newPage(); p.setDefaultTimeout(8000); p.fallos = []; p.on('pageerror', e => p.fallos.push(e.message)); p.falla = falla;
  await p.clock.install({time: new Date(hora)}); await p.clock.pauseAt(new Date(Date.parse(hora) + 1000));
  await p.route('**/*', r => { const u = new URL(r.request().url()), n = path.basename(u.pathname, '.json');
   if (u.host === 'bionic0x.github.io') return p.falla ? r.abort() : r.fulfill({json: datos[n], headers: {'access-control-allow-origin': '*'}});
   const f = path.join(root, u.pathname); return u.host === 'vnext.test' && fs.existsSync(f) ? r.fulfill({body: fs.readFileSync(f), contentType: tipos[f.split('.').pop()]}) : r.abort(); });
  await p.goto('http://vnext.test/lab/vnext/hoy.html'); await p.waitForSelector('html[data-listo]'); return p;
 }
 const ver = p => p.locator('#hoy').innerText(), cerrar = async p => { a.deepEqual(p.fallos, []); a.ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth)); await p.context().close(); };
 try {
  const nieve = {lluvia: {arome: bloques(15, {2: 4, 3: 2.5})}, avisos: [aviso('france', 'Pyrénées-Orientales', -1, 9)], obs: [{nombre: 'Buena', red: 'AEMET', lat: 42.512, lon: 2.0392, alt: 1650, T: -1.5, viento: 12, t: z(0)}]};
  let p = await abrir(paquete(nieve)), t = await ver(p);
  a.match(await p.locator('#ejemplo').innerText(), /datos reales[\s\S]*no es un aviso oficial/); a.doesNotMatch(t, /inventad.*previsión|fictici/);
  a.match(t, /El modelo espera nieve en Font-Romeu desde el lunes a las 21:00 hasta el martes a las 03:00\./); a.match(t, /Previsto en 45 horas/); a.match(t, /Nieve prevista, en agua\s+6,5 mm/); a.match(t, /Racha más alta en 24 h\s+54 km\/h/);
  a.match(t, /Datos calculados hace 6 min/); a.match(t, /Aviso por nieve o hielo[\s\S]*Font-Romeu está en la zona avisada: Pyrénées-Orientales[\s\S]*En vigor ahora[\s\S]*Moderate snow-ice warning/);
  a.match(t, /−1,5 °C[\s\S]*Buena \(AEMET\), a 0,8 km y 123 m más abajo/); a.match(t, /Precipitación y viento: AROME HD 1,5 km[\s\S]*otro modelo, ARPEGE, perfil de la vertiente sur/); a.doesNotMatch(t, /engelante/); a.match(t, /Open-Meteo\.com \(CC BY 4\.0\)[\s\S]*Fuente de prueba/); a.match(t, /No sustituye a AEMET/); a.match(t, /pueden no cuajar/);
  a.deepEqual(await p.locator('svg.cota circle').evaluateAll(l => l.map(c => c.getAttribute('class'))), ['nieve', 'nieve']);
  await p.focus('#punto-hoy'); await p.selectOption('#punto-hoy', 'soldeu'); a.equal(await p.evaluate(() => document.activeElement.id), 'punto-hoy'); t = await ver(p); a.match(t, /Ningún aviso vigente ni próximo para Andorra en la consulta a MeteoAlarm de hace 6 min\. Eso no significa que no haya riesgo/); a.match(t, /No hay una estación cercana/);
  await p.click('#idioma'); t = await ver(p); a.match(t, /The model expects snow in Soldeu/); a.doesNotMatch(t, /Nieve|Desconocido|Ningún|Pronóstico|previsión|vertiente|calculados/i); await cerrar(p);

  // Nieve y después una fase que no se puede aclarar: el final queda abierto y el total es un mínimo
  p = await abrir(paquete({...nieve, cota: i => i < 9 ? {cota_copo_m: 1500} : {cota_copo_m: null, cota_estado: 'CAPA_CALIDA'}})); t = await ver(p); a.match(t, /desde el lunes a las 21:00, al menos hasta el martes a las 00:00\. Después no se sabe si lluvia o nieve/); a.match(t, /4,0 mm o más: hay horas sin aclarar/); a.match(t, /En 3 de 45 horas/); await cerrar(p);

  // Precipitación por debajo de una cota censurada: ni «nieva» ni «no nieva»
  p = await abrir(paquete({lluvia: nieve.lluvia, cota: () => ({cota_copo_m: 2282, cota_estado: 'CENSURADA_SUPERFICIE'})}), {width: 320}); t = await ver(p);
  a.match(t, /El modelo da 6,5 mm de precipitación en Font-Romeu entre el lunes a las 21:00 y el martes a las 03:00, pero no se puede decir si sería lluvia o nieve/); a.doesNotMatch(t, /no da nieve/); a.match(t, /Nieve prevista, en agua\s+Desconocido/); a.match(t, /2282 m o menos/); a.match(t, /La trama marca/);
  a.equal(await p.locator('svg.cota .nose').count(), 2); a.ok(await p.locator('svg.cota .hueco').count() > 20); await cerrar(p);

  // Sin perfil, sin serie y sin consulta de avisos: todo desconocido y nada a cero
  let q = paquete({cobertura: []}); q.core.perfil = {}; q.series.font_romeu.m = {}; p = await abrir(q); t = await ver(p);
  a.match(t, /No se puede valorar la nieve en Font-Romeu: no hay ningún dato/); a.match(t, /No hay una consulta reciente de los avisos oficiales/); a.doesNotMatch(t, /\b0 (mm|km|m)\b|NaN|undefined|null/); await cerrar(p);

  // Bourg-Madame no hereda los avisos de España, y un rojo no se esconde tras un amarillo. Camurac: no se consulta
  const varios = [aviso('france', 'Pyrénées-Orientales', -9, 9), {...aviso('france', 'Pyrénées-Orientales', -1, 9, 'Severe wind warning'), nivel: 'rojo', hasta: '', vigencia: 'SIN FIN DECLARADO', emitido: z(-3)}, {...aviso('france', 'Pyrénées-Orientales', -1, 9), nivel: 'naranja', desde: ''}];
  p = await abrir(paquete({avisos: varios})); await p.selectOption('#punto-hoy', 'bourg_madame'); t = await ver(p); a.doesNotMatch(t, /Ningún aviso/);
  a.match(await p.locator('#hoy .oficial').first().innerText(), /Nivel rojo\. Aviso por viento[\s\S]*Emitido: lun 28 13:00[\s\S]*Bourg-Madame está en la zona avisada[\s\S]*sin fin declarado[\s\S]*En vigor ahora/); a.match(t, /Otros avisos: 2 \(hasta nivel naranja\)/);
  const marco = await p.locator('#hoy .oficial').evaluateAll(l => l.map(e => getComputedStyle(e).borderTopColor)); a.equal(new Set(marco).size, 3, 'cada nivel, su color');
  // El minutero actualiza las edades sin cerrar lo abierto, sin mover el foco y sin volver a anunciar
  await p.locator('#hoy summary').click(); a.match(await ver(p), /Puede estar en vigor: el horario no se puede verificar/); await p.focus('#punto-hoy'); await p.evaluate(() => { window.anuncios = 0; new MutationObserver(() => window.anuncios++).observe(document.querySelector('#anuncio'), {childList: true, characterData: true, subtree: true}); });
  await p.clock.runFor(30 * 60e3); a.match(await ver(p), /calculados hace 36 min/); a.deepEqual(await p.evaluate(() => [document.querySelector('#hoy details').open, document.activeElement.id, window.anuncios]), [true, 'punto-hoy', 0]);
  await p.clock.runFor(8 * 36e5); t = await ver(p); a.match(t, /hace 9 h\. Son antiguos/); a.match(t, /No hay una consulta reciente/); a.deepEqual(await p.evaluate(() => [document.querySelector('#hoy details').open, document.activeElement.id, window.anuncios]), [true, 'punto-hoy', 0]);
  await p.selectOption('#punto-hoy', 'camurac_esqui'); a.match(await ver(p), /no consulta los avisos oficiales de Aude/); a.match(await p.locator('#anuncio').textContent(), /Camurac/); await cerrar(p);

  // Mezcla, trazas, engelante y divisoria
  p = await abrir(paquete({lluvia: nieve.lluvia, cota: () => ({cota_copo_m: 1700, capa_calida: {}})})); t = await ver(p); a.match(t, /espera mezcla de lluvia y nieve en Font-Romeu desde el lunes a las 21:00 hasta el martes a las 03:00/); a.match(t, /en agua\s+Desconocido/); a.match(t, /No se puede descartar lluvia engelante/); a.equal(await p.locator('svg.cota circle.mixta').count(), 2);
  await p.selectOption('#punto-hoy', 'envalira'); a.match(await ver(p), /norte o sur, el de cota más baja en cada hora/); await cerrar(p);
  p = await abrir(paquete({lluvia: {arome: Array(15).fill(.2)}})); t = await ver(p); a.match(t, /no da nieve apreciable/); a.match(t, /3,0 mm en total/); a.match(t, /en agua\s+Inapreciable/); await cerrar(p);
  // «Inapreciable» no puede tapar una mezcla, una fase sin aclarar ni un hueco
  const flojo = otro => Array(15).fill(.2).map((v, i) => i === 4 ? otro : v);
  for (const [mm, cota, titular] of [[10, () => ({cota_copo_m: 1700}), /espera mezcla de lluvia y nieve en Font-Romeu desde el martes a las 03:00 hasta las 06:00\./], [10, () => ({cota_copo_m: null}), /no se puede decir si sería lluvia o nieve/], [null, () => ({cota_copo_m: 1500}), /No se sabe si nevará/]]) {
   p = await abrir(paquete({lluvia: {arome: flojo(mm)}, cota})); t = await ver(p); a.match(t, titular); a.match(t, /en agua\s+Desconocido/); a.doesNotMatch(t, /Inapreciable|muy débil|nieve apreciable/); await cerrar(p);
  }
  // La mezcla también dice si después sigue algo que no se sabe, o si vuelve
  p = await abrir(paquete({lluvia: {arome: bloques(15, {2: 4, 3: 4})}, cota: i => i < 9 ? {cota_copo_m: 1700} : {cota_copo_m: null}})); t = await ver(p); a.match(t, /mezcla[\s\S]*al menos hasta el martes a las 00:00\. Después no se sabe/); a.match(t, /En 3 de 45 horas/); await cerrar(p);
  q = paquete({lluvia: {arome: bloques(15, {2: 4, 5: 4})}, cota: () => ({cota_copo_m: 1700})}); q.core.modelos_esperados = ['metno']; for (const k in q.series) { q.series[k].m.metno = q.series[k].m.meteofrance_arome_france_hd; } p = await abrir(q); t = await ver(p); a.match(t, /Más tarde vuelve la mezcla/); a.match(t, /MET Norway \(CC BY 4\.0\)/); await cerrar(p);

  // Datos viejos: siguen a la vista con su edad, y el plazo se recorta a lo que queda
  p = await abrir(paquete(nieve), {hora: z(20)}); t = await ver(p); a.match(t, /hace 20 h\. Son antiguos/); a.match(t, /Previsto en 24 horas/); a.match(t, /no da nieve en Font-Romeu en las próximas 24 horas/); a.match(t, /Desconocido No hay una consulta reciente de los avisos/); a.match(t, /24 h\s+Desconocido/); a.match(t, /Última medida[\s\S]*hace 20 h, dato antiguo/); a.doesNotMatch(t, /Medido ahora/); await cerrar(p);
  p = await abrir(paquete(nieve), {hora: z(60)}); t = await ver(p); a.match(t, /no hay ningún dato/); a.doesNotMatch(t, /espera nieve|no da nieve/); await cerrar(p);

  // Fallo de red: se dice, no se pinta ejemplo, y se puede reintentar. Generaciones mezcladas: tampoco se usan
  p = await abrir(paquete(nieve), {falla: true}); t = await ver(p); a.match(t, /No se han podido cargar[\s\S]*Reintentar/); a.doesNotMatch(t, /Font-Romeu|mm|°C/); p.falla = false; await p.click('#otra'); await p.waitForSelector('.respuesta'); await cerrar(p);
  q = paquete(); q.core.pois = []; p = await abrir(q); a.match(await ver(p), /Reintentar/); await cerrar(p);
  q = paquete(); q.core.perfil.sur[0].t = et(1); p = await abrir(q); a.match(await ver(p), /generaciones distintas/); a.equal(await p.locator('.respuesta').count(), 0); await cerrar(p);

  // Texto hostil en los datos publicados
  const malo = '<img src=x onerror=window.mal=1>'; q = paquete({...nieve, avisos: [aviso('france', 'Pyrénées-Orientales', -1, 9, malo)]}); q.core.atribuciones = [malo]; q.core.modelo_nombre.meteofrance_arome_france_hd = malo; q.core.obs[0].nombre = q.core.obs[0].red = malo; q.core.avisos[0].area = malo; q.core.avisos_cobertura[1].fuente = malo; q.core.avisos[0].nivel = malo; q.core.pois.forEach(x => { x.nombre += malo; });
  p = await abrir(q, {width: 1200}); a.deepEqual(await p.evaluate(() => [window.mal, document.querySelectorAll('img').length]), [undefined, 0]); await p.context().close();
 } finally { await b.close(); }
})().catch(e => { console.error(e); process.exit(1); });
'''


PUBLICADA = "const root = process.argv[2], sitio = process.argv[3];" + DATOS + r'''
const {chromium} = require('playwright'), fs = require('node:fs'), path = require('node:path'), tipos = {html: 'text/html', js: 'text/javascript', css: 'text/css', woff2: 'font/woff2', json: 'application/json'};
(async () => { const b = await chromium.launch({executablePath: process.argv[1] || undefined, args: ['--no-sandbox']}); try {
 // Tal como sale en la web: misma generación que la consola, política estricta, sin terceros y sin enlace al mapa
 const datos = paquete({lluvia: {arome: bloques(15, {2: 4, 3: 2.5})}, avisos: [aviso('france', 'Pyrénées-Orientales', -1, 9)]});
 for (const [width, lang] of [[390, ''], [320, '?lang=en'], [1280, '']]) {
  const x = await b.newContext({viewport: {width, height: 800}}), p = await x.newPage(), fuera = [], fallos = [], pedidos = []; p.setDefaultTimeout(9000); p.on('pageerror', e => fallos.push(e.message)); p.on('console', m => m.type() === 'error' && fallos.push(m.text()));
  await p.clock.install({time: new Date(ahora)});
  await p.route('**/*', r => { const u = new URL(r.request().url()); if (u.host !== 'sitio.test') { fuera.push(u.host); return r.abort(); } pedidos.push(u.pathname);
   if (u.pathname.startsWith('/m/pirineo/api/')) return r.fulfill({json: datos[path.basename(u.pathname, '.json')]});
   const f = path.join(sitio, u.pathname.replace('/m/pirineo/hoy/', '') || 'index.html'); return u.pathname.startsWith('/m/pirineo/hoy/') && fs.existsSync(f) ? r.fulfill({body: fs.readFileSync(f), contentType: tipos[f.split('.').pop()]}) : r.fulfill({status: 404}); });
  await p.goto('http://sitio.test/m/pirineo/hoy/' + lang); await p.waitForSelector('.respuesta'); await p.waitForFunction(() => document.fonts.size === 4 && document.fonts.check('600 20px "Saira Condensed"') && document.fonts.check('16px "Public Sans"'));
  a.match(await p.locator('.respuesta').innerText(), lang ? /snow in Font-Romeu/ : /El modelo espera nieve en Font-Romeu/); a.match(await p.locator('#ejemplo').innerText(), lang ? /not an official warning/ : /no es un aviso oficial/i);
  const enlaces = await p.evaluate(() => [...document.querySelectorAll('#hoy a')].map(e => e.href)); a.ok(enlaces.includes('http://sitio.test/m/pirineo/'), String(enlaces)); a.ok(!enlaces.some(e => /reales|lab/.test(e)));
  a.doesNotMatch(await p.locator('#hoy').innerText(), /Copia guardada|Saved copy/); a.deepEqual([fuera, fallos], [[], []]); a.ok(pedidos.includes('/m/pirineo/api/core.json') && pedidos.includes('/m/pirineo/hoy/tipos/public-sans.woff2'));
  a.deepEqual(await p.evaluate(() => [document.documentElement.scrollWidth <= innerWidth, document.cookie, localStorage.length]), [true, '', 0]); await x.close(); }
 // Los enlaces dentro del recuadro oscuro se leen: contraste de 4,5 a 1 o más
 { const x = await b.newContext({viewport: {width: 390, height: 800}}), p = await x.newPage(); p.setDefaultTimeout(9000); await p.clock.install({time: new Date(ahora)});
  await p.route('**/*', r => { const u = new URL(r.request().url()), f = path.join(sitio, u.pathname.replace('/m/pirineo/hoy/', '') || 'index.html'); return u.pathname.startsWith('/m/pirineo/api/') ? r.fulfill({json: datos[path.basename(u.pathname, '.json')]}) : fs.existsSync(f) ? r.fulfill({body: fs.readFileSync(f), contentType: tipos[f.split('.').pop()]}) : r.fulfill({status: 404}); });
  await p.goto('http://sitio.test/m/pirineo/hoy/#foco=camurac_esqui'); await p.waitForSelector('.vacio a'); const k = await p.evaluate(() => { const L = c => c.match(/[\d.]+/g).slice(0, 3).map(v => (v /= 255) <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4).reduce((a, v, i) => a + v * [.2126, .7152, .0722][i], 0), e = document.querySelector('.vacio a'), [m, n] = [L(getComputedStyle(e).color), L(getComputedStyle(e.closest('.vacio')).backgroundColor)].sort((a, b) => b - a); return (m + .05) / (n + .05); }); a.ok(k >= 4.5, `contraste ${k}`); await x.close(); }
 // Si faltan los datos, siguen a mano la consola y las fuentes oficiales
 { const x = await b.newContext({viewport: {width: 390, height: 800}}), p = await x.newPage(); p.setDefaultTimeout(9000);
  await p.route('**/*', r => { const u = new URL(r.request().url()), f = path.join(sitio, u.pathname.replace('/m/pirineo/hoy/', '') || 'index.html'); return u.pathname.startsWith('/m/pirineo/hoy/') && fs.existsSync(f) ? r.fulfill({body: fs.readFileSync(f), contentType: tipos[f.split('.').pop()]}) : r.fulfill({status: 404}); });
  await p.goto('http://sitio.test/m/pirineo/hoy/'); await p.waitForSelector('#otra'); const e = await p.evaluate(() => [...document.querySelectorAll('#hoy a')].map(l => l.href)); for (const h of ['aemet.es', 'vigilance.meteofrance.fr', 'meteo.ad', 'sitio.test/m/pirineo/']) a.ok(e.some(l => l.includes(h)), h); await x.close(); }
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

    def test_pagina_publicada_sin_terceros_ni_mapa(self):
        require_browser(self)
        sys.path.insert(0, str(ROOT / "scripts"))
        from build_vnext_preview import stage_today
        with tempfile.TemporaryDirectory() as tmp:
            stage_today(Path(tmp) / "hoy")
            self.node(PUBLICADA, CHROME, str(ROOT), str(Path(tmp) / "hoy"))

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
            self.assertNotIn("pirineo/api/", page)


if __name__ == "__main__":
    unittest.main()
