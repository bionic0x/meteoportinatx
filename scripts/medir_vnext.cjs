/* Compara los dos motores de lab/vnext en igualdad de datos y capas (#144).
   Uso: node scripts/medir_vnext.cjs <carpeta dist de maplibre-gl 5.24.1> > docs/datos/vnext/motores.json
   Sin GPU: Chromium dibuja WebGL por software (SwiftShader), lo que perjudica a MapLibre. No sustituye a un móvil real. */
const {chromium} = require('playwright'), fs = require('node:fs'), path = require('node:path'), zlib = require('node:zlib');
const dist = process.argv[2], root = path.resolve(__dirname, '..'), REPETICIONES = 3, PASOS = 20;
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
  const v = root + '/lab/vnext/', propio = ['index.html', 'estilo.css', 'textos.js', 'estado.js', 'motores.js', 'capas.js', 'app.js'].reduce((s, f) => s + gz(v + f), 0);
  const datos = ['datos/api/core.json', 'datos/api/dem.json', 'datos/api/grid.json', 'datos/extras.json'].reduce((s, f) => s + gz(v + f), 0) + fs.statSync(v + 'datos/relieve.webp').size;
  console.log(JSON.stringify({generado_utc: new Date().toISOString(), navegador: 'Chromium ' + b.version(), repeticiones: REPETICIONES, pasos_por_repeticion: PASOS, webgl: 'software (SwiftShader)',
    bytes_gzip: {codigo_propio: propio, datos_y_relieve: datos, maplibre_adicional: gz(dist + '/maplibre-gl.js') + gz(dist + '/maplibre-gl.css')}, filas}, null, 1));
  await b.close();
})();
