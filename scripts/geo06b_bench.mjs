// GEO-06b · Benchmark automatizado de la vista previa instrumentada (perf.js), con perfiles móviles emulados.
//
//   python scripts/build_terrain_preview.py --out dist/terrain-preview --perf
//   node scripts/geo06b_bench.mjs dist/terrain-preview docs/datos/geo06b/rendimiento-movil.json [ejecuciones]
//
// Requiere Playwright (npm install --no-save playwright) y Chrome del sistema. Sirve la carpeta con un servidor
// local, aplica la limitación de CPU y de red por CDP y lee window.__geo06Perf, la MISMA medida que ve el
// titular en su teléfono. Limitación declarada en la salida: sin GPU real, Chrome sin interfaz dibuja WebGL
// por software (SwiftShader). Los FPS no representan un móvil; la carga sí es orientativa (red y CPU).
import { chromium } from 'playwright';
import http from 'node:http';
import { readFile, writeFile, stat } from 'node:fs/promises';
import path from 'node:path';

const [dir, outFile, runsArg] = process.argv.slice(2);
if (!dir || !outFile) {
  console.error('uso: node scripts/geo06b_bench.mjs <carpeta> <salida.json> [ejecuciones]');
  process.exit(2);
}
const RUNS = Number(runsArg || 3);
// Red: bytes/s. «4G medio» ≈ 9 Mbit/s y 170 ms; «4G lento» ≈ 1,6 Mbit/s y 300 ms (perfiles habituales de Lighthouse/DevTools).
const PROFILES = [
  { id: 'escritorio', viewport: { width: 1440, height: 900 }, dpr: 1, mobile: false, cpu: 1, net: null },
  { id: 'movil_medio', viewport: { width: 390, height: 844 }, dpr: 3, mobile: true, cpu: 4,
    net: { latency: 170, down: 9e6 / 8, up: 1.5e6 / 8 } },
  { id: 'movil_bajo', viewport: { width: 360, height: 780 }, dpr: 2, mobile: true, cpu: 6,
    net: { latency: 300, down: 1.6e6 / 8, up: 0.75e6 / 8 } },
];
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.css': 'text/css',
                '.png': 'image/png', '.geojson': 'application/json', '.txt': 'text/plain' };

const root = path.resolve(dir);
const server = http.createServer(async (req, res) => {
  const p = path.join(root, decodeURIComponent(new URL(req.url, 'http://x').pathname));
  if (!p.startsWith(root)) { res.writeHead(403); return res.end(); }
  try {
    const f = (await stat(p)).isDirectory() ? path.join(p, 'index.html') : p;
    res.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' });
    res.end(await readFile(f));
  } catch { res.writeHead(404); res.end(); }
});
await new Promise(r => server.listen(0, '127.0.0.1', r));
const url = `http://127.0.0.1:${server.address().port}/index.html`;

const browser = await chromium.launch({ channel: 'chrome', args: ['--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
const results = [];
for (const prof of PROFILES) {
  for (let run = 1; run <= RUNS; run++) {
    const ctx = await browser.newContext({ viewport: prof.viewport, deviceScaleFactor: prof.dpr,
                                           isMobile: prof.mobile, hasTouch: prof.mobile });
    const page = await ctx.newPage();
    const cdp = await ctx.newCDPSession(page);
    await cdp.send('Network.enable');
    await cdp.send('Network.setCacheDisabled', { cacheDisabled: true });
    if (prof.cpu > 1) await cdp.send('Emulation.setCPUThrottlingRate', { rate: prof.cpu });
    if (prof.net) await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: prof.net.latency,
      downloadThroughput: prof.net.down, uploadThroughput: prof.net.up });
    let requests = 0, bytes = 0;
    cdp.on('Network.loadingFinished', e => { requests += 1; bytes += e.encodedDataLength || 0; });
    const errors = [];
    page.on('pageerror', e => errors.push(String(e.message).slice(0, 160)));
    try {
      await page.goto(url, { waitUntil: 'load', timeout: 120000 });
      await page.waitForFunction(() => window.__geo06Perf && window.__geo06Perf.listo, null, { timeout: 120000 });
      const r = await page.evaluate(async () => { await window.__geo06Perf.giro(8000); return window.__geo06Perf.resultado(); });
      results.push({ perfil: prof.id, ejecucion: run, cpu_x: prof.cpu, red: prof.net, ...r,
                     peticiones: requests, bytes_transferidos: bytes, errores_pagina: errors });
    } catch (e) {
      results.push({ perfil: prof.id, ejecucion: run, estado: 'UNKNOWN', motivo: String(e.message).slice(0, 200),
                     errores_pagina: errors });
    }
    await ctx.close();
  }
}
await browser.close();
server.close();
const summary = {};
for (const p of PROFILES) {
  const ok = results.filter(r => r.perfil === p.id && r.carga_hasta_mapa_listo_ms != null);
  const v = ok.map(r => r.carga_hasta_mapa_listo_ms).sort((a, b) => a - b);
  summary[p.id] = { ejecuciones_validas: ok.length, carga_mediana_ms: v.length ? v[Math.floor((v.length - 1) / 2)] : null,
                    carga_min_ms: v[0] ?? null, carga_max_ms: v[v.length - 1] ?? null };
}
const doc = { medido_utc: new Date().toISOString(), herramienta: 'scripts/geo06b_bench.mjs + perf.js',
  renderizado: 'Chrome sin interfaz con WebGL por software (SwiftShader): los FPS NO representan una GPU móvil real',
  perfiles: PROFILES.map(({ id, viewport, dpr, cpu, net }) => ({ id, viewport, dpr, cpu_x: cpu, red: net })),
  resumen: summary, resultados: results };
await writeFile(outFile, JSON.stringify(doc, null, 1) + '\n');
console.log(JSON.stringify(summary, null, 1));
