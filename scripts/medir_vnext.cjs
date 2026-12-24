/* Compara los dos motores de lab/vnext en igualdad de datos y capas (#144).
   Uso: node scripts/medir_vnext.cjs <carpeta dist de maplibre-gl 5.24.1> [carpeta con core, dem, grid, series y extended.json publicados] > docs/datos/vnext/motores.json
   Con la segunda carpeta mide también el mapa de la consola actual (src/pirineo_app.html), que solo comparte una operación: cambiar de hora.
   Sin GPU: Chromium dibuja WebGL por software (SwiftShader), lo que perjudica a MapLibre. No sustituye a un móvil real. */
const {chromium} = require('playwright'), fs = require('node:fs'), path = require('node:path'), zlib = require('node:zlib');
const dist = process.argv[2], publicados = process.argv[3], root = path.resolve(__dirname, '..'), REPETICIONES = 3, PASOS = 20;
const tipos = {html: 'text/html', js: 'text/javascript', css: 'text/css', json: 'application/json', webp: 'image/webp'};
const q = (v, f) => { const s = [...v].sort((a, b) => a - b); return Math.round(s[Math.floor(f * (s.length - 1))] * 10) / 10; };
const gz = f => zlib.gzipSync(fs.readFileSync(f), {level: 9}).length;
(async () => {
  const b = await chromium.launch({args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader']}), filas = [];
  for (const [perfil, vista, cpu] of [['ordenador', {viewport: {width: 1440, height: 900}}, 1], ['movil_emulado', {viewport: {width: 390, height: 844}, deviceScaleFactor: 3, isMobile: true, hasTouch: true}, 4]])
    for (const motor of ['lienzo', 'maplibre']) for (const capas of ['ahora', 'prevision']) {
      const arranque = [], marcos = [];
      for (let i = 0; i < REPETICIONES; i++) {
        const x = await b.newContext(vista), p = await x.newPage();
        await p.route('**/*', r => {
          const u = new URL(r.request().url()), f = u.host === 'cdn.jsdelivr.net' ? path.join(dist, path.basename(u.pathname)) : u.host === 'vnext.test' ? path.join(root, u.pathname) : null;
          return f ? r.fulfill({body: fs.readFileSync(f), contentType: tipos[f.split('.').pop()], headers: {'access-control-allow-origin': '*'}}) : r.abort();
        });
        const c = await x.newCDPSession(p); await c.send('Emulation.setCPUThrottlingRate', {rate: cpu});
        await p.goto('http://vnext.test/lab/vnext/index.html' + (motor === 'maplibre' ? '?motor=maplibre' : ''));
        await p.waitForSelector(`html[data-listo=${motor}]`, {timeout: 30000});
        arranque.push(await p.evaluate(() => VNext.base_ms));
        if (perfil === 'movil_emulado') await p.click('#abajo [data-p=mapa]');
        await p.click(`[data-v=${capas}]`); await p.evaluate(() => VNext.motor.zoom(1.5));
        marcos.push(...await p.evaluate(async PASOS => {
          const t = [], marco = () => new Promise(requestAnimationFrame); await marco(); await marco(); let a = performance.now();
          for (let i = 0; i < PASOS; i++) { VNext.motor.desplazar(i < PASOS / 2 ? 6 : -6, i % 10 < 5 ? 3 : -3); await marco(); const n = performance.now(); t.push(n - a); a = n; }
          return t;
        }, PASOS));
        await x.close();
      }
      console.error(perfil, motor, capas);
      filas.push({perfil, motor, capas, arranque_ms: {mediana: q(arranque, .5), max: q(arranque, 1)}, marco_ms: {mediana: q(marcos, .5), p95: q(marcos, .95)}});
    }
  /* Cambiar de hora con la precipitación puesta, en las tres pilas. `mapa` es solo el dibujo del mapa; `pantalla`, todo lo que se repinta. */
  const cambio = [];
  if (publicados) for (const [perfil, vista, cpu] of [['ordenador', {viewport: {width: 1440, height: 900}}, 1], ['movil_emulado', {viewport: {width: 390, height: 844}, deviceScaleFactor: 3, isMobile: true, hasTouch: true}, 4]])
    for (const pila of ['consola', 'lienzo', 'maplibre']) {
      const x = await b.newContext(vista), p = await x.newPage();
      await p.route('**/*', r => {
        const u = new URL(r.request().url()), n = path.basename(u.pathname); let f = null;
        if (u.host === 'cdn.jsdelivr.net') f = path.join(dist, n);
        else if (u.host === 'vnext.test') f = u.pathname === '/pirineo/' ? root + '/src/pirineo_app.html' : u.pathname.startsWith('/pirineo/api/') ? path.join(publicados, n) : /^\/(pirineo\/)?[\w-]+\.js$/.test(u.pathname) ? root + '/src/' + n : path.join(root, u.pathname);
        return f && fs.existsSync(f) ? r.fulfill({body: fs.readFileSync(f), contentType: tipos[f.split('.').pop()], headers: {'access-control-allow-origin': '*'}}) : r.abort();
      });
      await (await x.newCDPSession(p)).send('Emulation.setCPUThrottlingRate', {rate: cpu});
      if (pila === 'consola') { await p.goto('http://vnext.test/pirineo/'); await p.waitForFunction('typeof D !== "undefined" && D.dem && D.grid && S.times.length > 4', null, {timeout: 40000}); await p.click('[data-ov=prec]'); }
      else { await p.goto('http://vnext.test/lab/vnext/index.html' + (pila === 'maplibre' ? '?motor=maplibre' : '')); await p.waitForSelector(`html[data-listo=${pila}]`, {timeout: 40000}); if (perfil === 'movil_emulado') await p.click('#abajo [data-p=mapa]'); await p.click('[data-v=prevision]'); }
      const medida = async (codigo, n) => p.evaluate(async ([codigo, n]) => { const f = eval(codigo), marco = () => new Promise(requestAnimationFrame), t = []; await marco(); await marco();
        for (let i = 0; i < n; i++) { const a = performance.now(); f(i); await marco(); await marco(); t.push(performance.now() - a); } return t; }, [codigo, n]);
      const mapa = await medida(pila === 'consola' ? '(i => { S.k = i % 8; drawMap(); })' : '(i => VNext.motor.desplazar(0, 0))', 12);
      const todo = await medida(pila === 'consola' ? '(i => { S.k = i % 8; renderAll(); })' : '(i => VNext.estado.cambiar({tiempo: {valido_utc: VNext.pasos.filter(p => p.naturaleza === "pronostico")[i % 8].t}}))', 12);
      const area = await p.evaluate(pila === 'consola' ? '(() => { const r = document.getElementById("map").getBoundingClientRect(); return Math.round(r.width) + "x" + Math.round(r.height); })()' : '(() => { const r = document.getElementById("mapa").getBoundingClientRect(); return Math.round(r.width) + "x" + Math.round(r.height); })()');
      console.error('cambio', perfil, pila, area);
      cambio.push({perfil, pila, mapa_px: area, ...(pila === 'consola' ? {mapa_ms: {mediana: q(mapa, .5), p95: q(mapa, .95)}} : {}), pantalla_ms: {mediana: q(todo, .5), p95: q(todo, .95)}}); await x.close();
    }
  const v = root + '/lab/vnext/', propio = ['index.html', 'estilo.css', 'textos.js', 'estado.js', 'motores.js', 'capas.js', 'hoy.js', 'app.js'].reduce((s, f) => s + gz(v + f), 0);
  const datos = ['datos/api/core.json', 'datos/api/dem.json', 'datos/api/grid.json', 'datos/extras.json'].reduce((s, f) => s + gz(v + f), 0) + fs.statSync(v + 'datos/relieve.webp').size;
  console.log(JSON.stringify({generado_utc: new Date().toISOString(), navegador: 'Chromium ' + b.version(), repeticiones: REPETICIONES, pasos_por_repeticion: PASOS, webgl: 'software (SwiftShader)',
    bytes_gzip: {codigo_propio: propio, datos_y_relieve: datos, maplibre_adicional: gz(dist + '/maplibre-gl.js') + gz(dist + '/maplibre-gl.css'),
      consola_completa: ['pirineo_app.html', 'pirineo_observatory.js', 'pirineo_atmos.js', 'public_fetch.js'].reduce((s, f) => s + gz(root + '/src/' + f), 0)}, filas, cambio_de_hora: cambio}, null, 1));
  await b.close();
})();
