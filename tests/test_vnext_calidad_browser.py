"""Prototipo vNext G5 (#147): lo que encontró la revisión de accesibilidad y acabado, en navegador real y sin red."""
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from browser_support import CHROME, NODE, ROOT, require_browser  # noqa: E402
from test_vnext_hoy_browser import DATOS  # noqa: E402
from test_vnext_mapa_real_browser import MALLA  # noqa: E402

COMUN = "const [chrome, root] = process.argv.slice(1);" + DATOS + MALLA + r'''
const {chromium} = require('playwright'), fs = require('node:fs'), path = require('node:path'), tipos = {html: 'text/html', js: 'text/javascript', css: 'text/css', json: 'application/json', webp: 'image/webp', png: 'image/png'};
let b; async function abrir(q = '', {width = 1280, height = 800, datos, hora = ahora, ...op} = {}) {
 const x = await b.newContext({viewport: {width, height}, reducedMotion: 'no-preference', ...op}), p = await x.newPage(); p.setDefaultTimeout(9000); p.fallos = []; p.on('pageerror', e => p.fallos.push(e.message)); if (datos) await p.clock.install({time: new Date(hora)});
 await p.route('**/*', r => { const u = new URL(r.request().url()); if (u.host === 'bionic0x.github.io') return r.fulfill({json: datos[path.basename(u.pathname, '.json')], headers: {'access-control-allow-origin': '*'}}); const f = path.join(root, u.pathname); return u.host === 'vnext.test' && fs.existsSync(f) ? r.fulfill({body: fs.readFileSync(f), contentType: tipos[f.split('.').pop()]}) : r.abort(); });
 await p.goto('http://vnext.test/lab/vnext/index.html' + q); await p.waitForSelector('html[data-listo]'); return p; }
const texto = (p, s) => p.locator(s).innerText(), paso = (p, i) => p.click(`.p[data-i="${i}"]`), cerrar = async p => { a.deepEqual(p.fallos, []); await p.context().close(); };
(async () => { b = await chromium.launch({executablePath: chrome, headless: true, args: ['--no-sandbox', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']});
 try { /*PRUEBA*/ } finally { await b.close(); } })().catch(e => { console.error(e); process.exit(1); });
'''

ACCESO = r'''
  // Zoom del 200 y 400 % y móvil en horizontal: el mapa conserva un alto útil y se llega a todo desplazando la página
  for (const [width, height] of [[640, 360], [683, 384], [640, 400], [720, 450], [320, 256], [667, 375], [740, 360], [844, 390], [320, 568], [375, 580], [360, 600], [360, 640]]) { const p = await abrir('', {width, height}); await p.click('#abajo [data-p=mapa]');
   a.ok(await p.evaluate(() => document.querySelector('#mapa').clientHeight) >= 200, `${width}x${height}`); await p.locator('#reproducir').scrollIntoViewIfNeeded(); a.ok(await p.evaluate(() => { const e = document.querySelector('#reproducir'), r = e.getBoundingClientRect(), t = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2); return e.contains(t); }), `mandos ${width}x${height}`); a.equal(await p.evaluate(() => document.documentElement.scrollWidth - innerWidth), 0); await cerrar(p); }
  // Móvil: el mapa se ve. La tarjeta y la leyenda se pliegan a una línea que ya dice nivel y vigencia
  for (const [width, height] of [[390, 844], [360, 640]]) { const p = await abrir('', {width, height}); await p.click('#abajo [data-p=mapa]'); a.match(await texto(p, '#oficial'), /Nivel naranja\. Nevadas\s+Aún no ha empezado/); const libre = await p.evaluate(() => { const m = document.querySelector('#mapa').getBoundingClientRect(); let n = 0, k = 0; for (let x = m.left + 4; x < m.right; x += 12) for (let y = m.top + 4; y < m.bottom; y += 12) { k++; n += document.elementFromPoint(x, y).closest('.suelto') ? 0 : 1; } return n / k; }); a.ok(libre > .5, `${width}: ${libre}`);
   await p.click('#oficial summary'); a.match(await texto(p, '#oficial'), /Organismo X \(ficticio\)/); await p.click('#oficial summary'); await p.click('#leyenda summary'); a.match(await texto(p, '#leyenda'), /Radar\s+Observado/); await paso(p, 4); a.equal(await p.evaluate(() => document.querySelector('#leyenda details').open), true, 'sigue abierta'); await cerrar(p); }
  // El foco del mapa se ve de verdad: cambian los píxeles del borde. La tarjeta nunca tapa la leyenda, tampoco con el texto espaciado
  let q = await abrir(); const borde = async () => (await q.locator('#mapa').screenshot({clip: undefined})).toString('base64'), sin = await borde(); await q.focus('#mapa'); await q.keyboard.press('Tab'); await q.keyboard.press('Shift+Tab'); a.equal(await q.evaluate(() => document.activeElement.id), 'mapa');
  const cambia = await q.evaluate(async ([x, y]) => { const lee = async f => { const i = new Image(); i.src = 'data:image/png;base64,' + f; await i.decode(); const c = document.createElement('canvas'); c.width = i.width; c.height = i.height; const g = c.getContext('2d'); g.drawImage(i, 0, 0); return g.getImageData(0, 0, c.width, 2).data; }, [m, n] = [await lee(x), await lee(y)]; let k = 0; for (let i = 0; i < m.length; i += 4) k += Math.abs(m[i] - n[i]) + Math.abs(m[i + 1] - n[i + 1]) > 60; return k / (m.length / 4); }, [sin, await borde()]); a.ok(cambia > .8, `anillo ${cambia}`); await cerrar(q);
  for (const [width, height] of [[1280, 800], [1024, 768], [844, 390], [390, 844], [320, 568]]) { q = await abrir('', {width, height}); if (await q.locator('#abajo').isVisible()) await q.click('#abajo [data-p=mapa]'); await q.addStyleTag({content: '*{letter-spacing:.12em!important;word-spacing:.16em!important;line-height:1.5!important}'}); if (await q.locator('#oficial summary').count()) await q.click('#oficial summary');
   const m = await q.evaluate(() => { const r = s => document.querySelector(s).getBoundingClientRect(), o = r('#oficial'), l = r('#leyenda'), c = r('#mapa'); return [o.bottom <= l.top + 1, o.bottom <= c.bottom && l.bottom <= c.bottom + 1, o.height > 40]; }); a.deepEqual(m, [true, true, true], `${width}x${height}`); await cerrar(q); }
  // Con poca altura, la línea de tiempo queda justo bajo el mapa. En «Hoy» se anuncia la respuesta, no lo que está oculto
  q = await abrir('', {width: 960, height: 540}); await q.click('#abajo [data-p=mapa]'); a.ok(await q.evaluate(() => document.querySelector('#tiempo').getBoundingClientRect().top - document.querySelector('#mapa').getBoundingClientRect().bottom) < 40); await cerrar(q);
  q = await abrir('', {width: 390, height: 844}); await q.selectOption('#punto-hoy', 'ax'); await q.waitForFunction(() => /no da nieve en Ax-les-Thermes/.test(document.querySelector('#anuncio').textContent)); a.doesNotMatch(await q.locator('#anuncio').textContent(), /Se ve/); await cerrar(q);
  // Las líneas de los escenarios se pueden parar y volver a mover; con movimiento reducido empiezan quietas
  const quieta = async p => { const f = () => p.locator('#sobre').evaluate(c => c.toDataURL()), x = await f(); await p.waitForTimeout(260); return x === await f(); };
  let p = await abrir(); await p.click('[data-v=escenarios]'); a.equal(await quieta(p), false); await p.click('#esc-mueve'); a.equal(await quieta(p), true); a.match(await texto(p, '#esc-mueve'), /Mover/); a.equal(await p.evaluate(() => document.activeElement.id), 'esc-mueve'); await cerrar(p);
  // Un solo puntero basta para mover el mapa: elegir un punto lo centra, y hay un botón para volver a él
  p = await abrir('', {width: 390, height: 844}); await p.click('#abajo [data-p=capas]'); await p.selectOption('#punto', 'andorra_vella'); await p.click('#abajo [data-p=mapa]'); const centro = () => p.evaluate(() => { const f = VNext.estado.valor.foco.id, m = document.querySelector('#mapa'), [x, y] = VNext.motor.proyectar(1.5211, 42.5078); return Math.hypot(x - m.clientWidth / 2, y - m.clientHeight / 2); }); a.ok(await centro() < 60); await p.evaluate(() => VNext.motor.desplazar(200, 0)); a.ok(await centro() > 60); await p.click('#centra'); a.ok(await centro() < 60);
  // Foco: visible sobre blanco y nunca tapado por lo que está fijo
  await p.click('#abajo [data-p=hoy]'); await p.focus('#punto-hoy'); a.equal(await p.locator('#punto-hoy').evaluate(e => getComputedStyle(e).outlineColor), 'rgb(15, 95, 87)'); await cerrar(p);
  for (const letra of ['0', '.08em', '.16em']) { p = await abrir('', {width: 390, height: 664}); await p.addStyleTag({content: `*{letter-spacing:${letra}!important}`}); await p.click('#abajo [data-p=capas]'); const tapados = async tecla => { const l = []; for (let i = 0; i < 40; i++) { await p.keyboard.press(tecla); const r = await p.evaluate(() => { const e = document.activeElement, r = e.getBoundingClientRect(); if (e === document.body || !r.width || e.closest('.ejemplo,#abajo') || r.width < 3) return null; let n = 0; for (const f of [.2, .5, .8]) { const t = document.elementFromPoint(r.x + r.width / 2, r.y + r.height * f); n += t && (e.contains(t) || t.contains(e)) ? 1 : 0; } return n ? null : e.id || e.textContent.slice(0, 20); }); if (r) l.push(r); } return l; }; a.deepEqual(await tapados('Tab'), []); a.deepEqual(await tapados('Shift+Tab'), []); await cerrar(p); }
  // Pulsar una pestaña con el ratón o el dedo cambia de vista aunque la fila no quepa: no se desplaza bajo el puntero
  for (const [width, letra] of [[390, '.16em'], [900, '.3em'], [390, '0']]) { q = await abrir('', {width, height: 800}); await q.addStyleTag({content: `*{letter-spacing:${letra}!important}`}); if (width < 820) await q.click('#abajo [data-p=mapa]'); for (const v of ['terreno', 'nieve', 'ahora', 'escenarios', 'prevision']) { await q.locator(`[data-v=${v}]`).scrollIntoViewIfNeeded(); const c = await q.locator(`[data-v=${v}]`).boundingBox(); await q.mouse.move(c.x + 6, c.y + c.height / 2); await q.mouse.down(); await q.waitForTimeout(40); await q.mouse.up(); a.equal(await q.evaluate(() => VNext.estado.valor.vista), v, `${width} ${letra}`); } await cerrar(q); }
  // Repintar no quita el foco: ni en la reproducción ni al salir una marca del mapa
  p = await abrir(); await p.focus('#v-ahora'); await p.evaluate(() => VNext.estado.cambiar({tiempo: {valido_utc: VNext.pasos[3].t}})); a.equal(await p.evaluate(() => document.activeElement.id), 'v-ahora'); await paso(p, 5); await p.focus('.m.est'); await p.evaluate(() => { VNext.motor.zoom(3); VNext.motor.desplazar(900, 500); }); await p.waitForTimeout(120); a.ok(['mapa'].includes(await p.evaluate(() => document.activeElement.id)) || await p.evaluate(() => document.activeElement.classList.contains('m')));
  // Anuncios: hora con su naturaleza, punto, vista y 3D; nombre fijo con estado en el botón
  const dice = async re => { await p.waitForFunction(r => new RegExp(r).test(document.querySelector('#anuncio').textContent), re); }; await p.click('#antes'); await dice('17:50.*Observado'); await p.selectOption('#punto', 'soldeu'); await dice('^Soldeu'); await p.click('[data-v=nieve]'); await dice('^Nieve.*Pronóstico'); a.equal(await p.getAttribute('#tres', 'aria-label'), 'Relieve en 3D'); await p.click('#tres'); await p.waitForFunction(() => VNext.motor.tresD); await dice('Relieve en 3D listo'); a.equal(await p.getAttribute('#tres', 'aria-pressed'), 'true');
  a.equal(await p.locator('.m[aria-pressed=true]').count() <= 1, true); await p.click('#tres'); await p.waitForFunction(() => !VNext.motor.tresD); a.equal(await p.getAttribute('#m-soldeu', 'aria-pressed'), 'true');
  // Lo que solo estaba en el dibujo también está en texto
  a.match(await texto(p, '#inspector'), /Viento del (norte|noroeste|noreste|sur|suroeste|sureste|este|oeste)/); a.match(await texto(p, '#inspector'), /Presión\s+\d{3,4}\s+hPa/); await p.click('[data-v=ahora]'); a.match(await texto(p, '#inspector'), /Radar\s+/); await cerrar(p);
'''

CARGA = r'''
  // Con el relieve colgado se responde igual: los datos no esperan a la imagen
  const datos = conMalla(paquete({lluvia: {arome: bloques(15, {2: 4})}}), {lluvia: [0, 0, 4]}), monta = async (pagina, cuelga, op = {}) => { const x = await b.newContext({viewport: {width: 390, height: 800}, ...op}), p = await x.newPage(); p.setDefaultTimeout(9000); p.fuera = []; p.fallos = []; p.on('pageerror', e => p.fallos.push(e.message)); await p.clock.install({time: new Date(ahora)});
   await p.route('**/*', r => { const u = new URL(r.request().url()); if (cuelga.test(u.href)) return; if (u.host === 'bionic0x.github.io') return r.fulfill({json: datos[path.basename(u.pathname, '.json')], headers: {'access-control-allow-origin': '*'}}); if (u.host !== 'vnext.test') { p.fuera.push(u.host); return r.abort(); } const f = path.join(root, u.pathname); return fs.existsSync(f) ? r.fulfill({body: fs.readFileSync(f), contentType: tipos[f.split('.').pop()]}) : r.fulfill({status: 404}); });
   await p.goto('http://vnext.test/lab/vnext/' + pagina, {waitUntil: 'commit'}); return p; };
  let p = await monta('index.html?reales', /relieve\.webp/); await p.waitForSelector('.respuesta'); a.match(await texto(p, '#hoy'), /El modelo espera nieve en Font-Romeu/); await cerrar(p);
  // Tipografías colgadas: la página se pinta y funciona. Ningún tercero en ningún caso; cuando llegan, son las de la propia web
  for (const pagina of ['index.html?reales', 'hoy.html']) { p = await monta(pagina, /tipos\.css/); await p.waitForSelector('.respuesta'); a.deepEqual(p.fuera, []); a.equal(await p.evaluate(() => document.fonts.size), 0); await cerrar(p); p = await monta(pagina, /nada-cuelga/); await p.waitForSelector('.respuesta'); await p.waitForFunction(() => document.fonts.size === 4 && document.fonts.check('600 20px "Saira Condensed"') && document.fonts.check('16px "Public Sans"')); a.deepEqual(p.fuera, []); a.deepEqual(await p.evaluate(() => [document.cookie, localStorage.length, sessionStorage.length]), ['', 0, 0]); await cerrar(p); }
  // Datos colgados: desde el principio se advierte y se dice que carga; pasado el plazo, fallo y «Reintentar»
  for (const pagina of ['index.html?reales', 'hoy.html']) { p = await monta(pagina, /core\.json/); await p.waitForSelector('#ejemplo'); a.match(await texto(p, 'body'), /No es un aviso oficial[\s\S]*Descargando/i); a.equal(await p.evaluate(() => [...document.querySelectorAll('button')].filter(e => e.offsetParent && getComputedStyle(e).visibility === 'visible' && !e.textContent.trim() && !e.getAttribute('aria-label')).length), 0, 'sin botones mudos'); await p.waitForTimeout(150); await p.clock.fastForward(26000); await p.waitForSelector('html[data-listo]'); a.match(await texto(p, 'body'), /No se han podido cargar los datos publicados[\s\S]*Reintentar/); await cerrar(p); }
  // El relieve no compite con los datos, y si llega con el 3D abierto se ve
  { const x = await b.newContext({viewport: {width: 1280, height: 800}}), h = await x.newPage(), orden = []; h.setDefaultTimeout(9000); let suelta; const llega = new Promise(r => { suelta = r; }); await h.route('**/*', async r => { const u = new URL(r.request().url()), f = path.join(root, u.pathname); if (u.host !== 'vnext.test') return r.abort(); orden.push(path.basename(f)); if (/relieve\.webp/.test(f)) await llega; return r.fulfill({body: fs.readFileSync(f), contentType: tipos[f.split('.').pop()]}); });
   await h.goto('http://vnext.test/lab/vnext/index.html'); await h.waitForSelector('html[data-listo]'); a.ok(orden.indexOf('relieve.webp') > orden.indexOf('grid.json') && orden.includes('extras.json')); await h.click('[data-v=terreno]'); await h.click('#tres'); await h.waitForFunction(() => VNext.motor.tresD && VNext.motor.quieto()); const liso = (await h.locator('#mapa').screenshot()).length; suelta(); await h.waitForTimeout(700); await h.waitForFunction(() => VNext.motor.quieto()); a.ok((await h.locator('#mapa').screenshot()).length > liso * 1.15, 'el relieve llega al 3D'); await x.close(); }
  // Sin JavaScript: se explica, en los dos idiomas y con salida a los servicios oficiales
  for (const pagina of ['index.html', 'hoy.html']) { p = await monta(pagina, /nada/, {javaScriptEnabled: false}); await p.waitForSelector('noscript >> visible=true', {timeout: 3000}).catch(() => {}); const t = await p.locator('body').innerText(); a.doesNotMatch(t, /Descargando/); a.match(t, /necesita JavaScript[\s\S]*AEMET[\s\S]*needs JavaScript/); await p.context().close(); }
  // Idioma y punto se conservan al recargar y al pasar de una página a otra, sin guardar nada
  p = await monta('hoy.html', /nada/); await p.waitForSelector('.respuesta'); await p.click('#idioma'); await p.selectOption('#punto-hoy', 'soldeu'); await p.click('#hoy a[href^="index.html"]'); await p.waitForSelector('html[lang=en] .respuesta'); a.match(await texto(p, '.respuesta'), /Soldeu/); a.equal(await p.getAttribute('html', 'lang'), 'en'); await p.goBack(); await p.waitForSelector('.respuesta'); a.match(await texto(p, '.respuesta'), /Soldeu/); await p.goForward(); await p.waitForSelector('.respuesta'); await p.reload(); await p.waitForSelector('.respuesta'); a.equal(await p.getAttribute('html', 'lang'), 'en'); await cerrar(p);
  // Contenido estricto: con una política sin estilos ni guiones en línea no se bloquea nada
  p = await monta('index.html?reales', /nada/); await p.waitForSelector('.respuesta'); a.equal(await p.evaluate(() => fetch('app.js').then(r => r.text()).then(t => /style="/.test(t))), false); await cerrar(p);
'''

CLARIDAD = r'''
  const lluvia = [0, 0, 4, 2.5], base = {lluvia: {arome: bloques(15, {2: 4, 3: 2.5}), icon: bloques(24, {2: 1, 17: 3, 18: 5})}, avisos: [aviso('france', 'Pyrénées-Orientales', -1, 9)]};
  // El motor publica sin perfiles y con una malla de respaldo: se dice qué falta, por qué, y que el mapa y el punto usan modelos distintos
  let q = conMalla(paquete(base), {lluvia}); q.core.perfil = {}; q.grid.modelo = 'icon_eu'; q.grid.respaldo = true; q.core.enlaces = {aludes_meteofrance: 'https://meteofrance.com/meteo-montagne', aludes_andorra: 'javascript:alert(1)'};
  let p = await abrir('?reales', {datos: q}); await p.click('[data-v=nieve]'); await p.evaluate(() => VNext.estado.cambiar({tiempo: {valido_utc: '2026-12-28T21:00:00Z'}}));
  a.match(await texto(p, '#leyenda'), /ICON-EU 7 km \(modelo de respaldo\)[\s\S]*falta en este cálculo/); let t = await texto(p, '#inspector'); a.match(t, /No se sabe si lluvia o nieve, de 21:00 a 00:00/); a.match(t, /no llegaron los datos de la atmósfera en altura/); a.match(t, /El mapa usa ahora ICON-EU 7 km, un modelo de respaldo; este punto, AROME HD 1,5 km/); a.doesNotMatch(t, /ARPEGE|¿Nevará/); a.equal(await p.locator('#inspector svg').count(), 0); await cerrar(p);
  p = await abrir('?reales', {datos: q, width: 390, height: 844}); t = await texto(p, '#hoy'); a.match(t, /El modelo da 6,5 mm de precipitación en Font-Romeu entre el lunes a las 21:00 y el martes a las 03:00/); a.match(t, /Precipitación prevista\s+6,5 mm/); a.match(t, /En este cálculo falta la cota de nieve/); a.equal(await p.locator('#hoy svg.cota').count(), 0); a.equal(await p.getAttribute('#hoy li a', 'href'), 'https://meteofrance.com/meteo-montagne'); await p.selectOption('#punto-hoy', 'soldeu'); a.equal(await p.locator('#hoy li a').count(), 0, 'solo enlaces https'); await cerrar(p);
  // El plazo de un modelo se acaba y otro da precipitación después: «no da nieve» no se queda solo
  q = conMalla(paquete({lluvia: {arome: Array(15).fill(0), icon: bloques(24, {17: 3, 18: 5})}})); p = await abrir('?reales', {datos: q, width: 390, height: 844}); t = await texto(p, '#hoy'); a.match(t, /no da nieve en Font-Romeu en las próximas 45 horas[\s\S]*La previsión detallada \(AROME HD 1,5 km\) termina el miércoles a las 12:00\. Después, y hasta el jueves a las 15:00, otros modelos menos detallados dan: ICON-EU 7 km, 8,0 mm\. No se sabe si lluvia o nieve/); await cerrar(p);
  q = conMalla(paquete({lluvia: {arome: Array(15).fill(0), icon: bloques(24, {3: 9})}})); p = await abrir('?reales', {datos: q, width: 390, height: 844}); t = await texto(p, '#hoy'); a.match(t, /termina el miércoles a las 12:00\. Después, y hasta el jueves a las 15:00, los otros modelos no dan precipitación apreciable/); a.match(t, /Por días[\s\S]*lun 28\s+desde las 15:00\s+0 °C\s+0,0 mm[\s\S]*mar 29\s+0 °C[\s\S]*mié 30\s+solo hasta las 12:00/); a.doesNotMatch(t, /mar 29\s+(desde|solo)/); await cerrar(p);
  // Dos modelos que discrepan después del plazo: se nombran los dos. Sin cota y sin precipitación no se habla de «lluvia o nieve»
  q = conMalla(paquete({lluvia: {arome: Array(15).fill(0), icon: bloques(24, {17: .1})}})); q.core.modelos_esperados.push('ecmwf_ifs'); q.core.modelo_nombre.ecmwf_ifs = 'ECMWF IFS 9 km'; for (const s of Object.values(q.series)) s.m.ecmwf_ifs = {precipitation: bloques(24, {18: 1.5})}; q.core.perfil = {};
  p = await abrir('?reales', {datos: q, width: 390, height: 844}); t = await texto(p, '#hoy'); a.match(t, /ICON-EU 7 km, nada apreciable; ECMWF IFS 9 km, 1,5 mm/); a.match(t, /En este plazo el modelo no da precipitación apreciable/); a.doesNotMatch(t, /Sin ella no se puede decir/); await cerrar(p);
  // «Hoy» sola enlaza a la consola, y se puede publicar sin enlace al mapa
  for (const sola of [false, true]) { const x = await b.newContext({viewport: {width: 390, height: 844}}), h = await x.newPage(), d = conMalla(paquete(base), {lluvia}); await h.clock.install({time: new Date(ahora)}); await h.route('**/*', r => { const u = new URL(r.request().url()), f = path.join(root, u.pathname); if (u.host === 'bionic0x.github.io') return r.fulfill({json: d[path.basename(u.pathname, '.json')], headers: {'access-control-allow-origin': '*'}}); if (u.host !== 'vnext.test' || !fs.existsSync(f)) return r.abort(); let body = fs.readFileSync(f); if (sola && f.endsWith('hoy.html')) body = body.toString().replace('content="index.html?reales"', 'content=""'); return r.fulfill({body, contentType: tipos[f.split('.').pop()]}); });
   await h.goto('http://vnext.test/lab/vnext/hoy.html'); await h.waitForSelector('.respuesta'); a.deepEqual(await h.locator('#hoy > p > a').evaluateAll(l => l.map(e => e.getAttribute('href'))), [...(sola ? [] : ['index.html?reales#foco=font_romeu']), 'https://bionic0x.github.io/meteoportinatx/pirineo/']); await x.close(); }
  // Caducado: ninguna vista da error y no quedan flechas ni rótulos de antes
  p = await abrir('?reales', {datos: conMalla(paquete(base), {lluvia}), hora: z(7)}); for (const v of ['prevision', 'nieve', 'terreno', 'ahora', 'prevision']) await p.click(`[data-v=${v}]`); const donde = () => p.evaluate(() => document.querySelector('.m').style.transform), x0 = await donde(); await p.evaluate(() => VNext.motor.zoom(1.3)); await p.waitForTimeout(80); a.notEqual(await donde(), x0, 'los rótulos siguen al mapa'); a.equal(await p.locator('#vistas button').count(), 5, 'sin vistas vacías'); await cerrar(p);
  // Inglés: decimales y frases
  p = await abrir('?reales', {datos: conMalla(paquete(base), {lluvia})}); await p.click('#idioma'); await p.click('[data-v=nieve]'); t = await texto(p, 'body'); a.match(t, /AROME HD 1\.5 km/); a.doesNotMatch(t, /AROME HD 1,5/); await cerrar(p);
'''


class Calidad(unittest.TestCase):
    def browser(self, body):
        require_browser(self)
        done = subprocess.run([NODE, "-e", COMUN.replace("/*PRUEBA*/", body), CHROME, str(ROOT)], cwd=ROOT, capture_output=True, text=True, timeout=170)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_accesible_con_zoom_teclado_y_sin_arrastrar(self):
        self.browser(ACCESO)

    def test_carga_sin_esperas_ni_terceros_que_bloqueen(self):
        self.browser(CARGA)

    def test_dice_que_falta_y_por_que(self):
        self.browser(CLARIDAD)


if __name__ == "__main__":
    unittest.main()
