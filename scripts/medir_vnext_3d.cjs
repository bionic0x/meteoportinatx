/* Compara tres formas de dibujar el relieve 3D del prototipo (#145): motor propio, MapLibre GL terrain y Three.js.
   Uso: node scripts/medir_vnext_3d.cjs <dist de maplibre-gl 5.24.1> <build de three 0.180.0> [ordenador|movil_emulado] > docs/datos/vnext/motores3d.json
   Misma zona, teselas, textura, exageración y cámara. En MapLibre y Three.js la precipitación va en un lienzo pegado al terreno,
   que es como se haría allí; el motor propio la calcula en el sombreador. Sin GPU: WebGL por software (SwiftShader); no sustituye a un móvil real. */
const {chromium} = require('playwright'), fs = require('node:fs'), path = require('node:path'), zlib = require('node:zlib');
const [maplibre, three, solo] = process.argv.slice(2), root = path.resolve(__dirname, '..'), REPETICIONES = 3, MARCOS = 8, HORAS = 5;
const tipos = {html: 'text/html', js: 'text/javascript', css: 'text/css', json: 'application/json', webp: 'image/webp', png: 'image/png'};
const q = (v, f) => { const s = [...v].sort((a, b) => a - b); return Math.round(s[Math.floor(f * (s.length - 1))] * 10) / 10; }, gz = f => zlib.gzipSync(fs.readFileSync(f), {level: 9}).length;
const PAGINA = `<!doctype html><html><body style="margin:0"><div id="mapa" style="position:relative;width:100vw;height:100vh"></div><script src="/lab/vnext/estado.js"></script><script src="/lab/vnext/capas.js"></script><script src="/lab/vnext/relieve3d.js"></script></body></html>`;

/* Se ejecuta en la página: monta una escena y devuelve los tiempos. */
async function medir({pila, MARCOS, HORAS}) {
  const E = VNextEstado, caja = document.getElementById('mapa'), json = n => fetch('/lab/vnext/datos/' + n).then(r => r.json()), marco = () => new Promise(requestAnimationFrame);
  const [core, dem, grid, extra] = await Promise.all([json('api/core.json'), json('api/dem.json'), json('api/grid.json'), json('extras.json')]), box = core.box, alturas = new Uint16Array(Uint8Array.from(atob(dem.data), c => c.charCodeAt(0)).buffer);
  const imagen = new Image(); imagen.src = '/lab/vnext/datos/relieve.webp'; await imagen.decode();
  const altitud = (lon, lat) => { const i = Math.round((dem.lat_n - lat) / dem.step), j = Math.round((lon - dem.lon_w) / dem.step); return i < 0 || j < 0 || i >= dem.nlat || j >= dem.nlon ? NaN : alturas[i * dem.nlon + j]; };
  const horas = grid.time.filter(t => E.datoEn(extra.cota.time, t).hay), campos = t => ({lats: grid.lats, lons: grid.lons, leer: (c, lon, lat) => c ? E.enRejilla(grid.lats, grid.lons, c, lon, lat) : null, altitud, fase: E.fase, precip: grid.fields.precipitation[grid.time.indexOf(t)], cota: extra.cota.m[E.datoEn(extra.cota.time, t).indice]});
  const lienzo = document.createElement('canvas'); lienzo.width = 1300; lienzo.height = Math.round(1300 * imagen.naturalHeight / imagen.naturalWidth);
  const merc = lat => (1 - Math.asinh(Math.tan(lat * Math.PI / 180)) / Math.PI) / 2, ar = merc(box.lat_n), ab = merc(box.lat_s), g = lienzo.getContext('2d'), W = lienzo.width, H = lienzo.height;
  const pega = {aCoordenadas: (x, y) => [box.lon_w + x / W * (box.lon_e - box.lon_w), Math.atan(Math.sinh(Math.PI * (1 - 2 * (ar + y / H * (ab - ar))))) * 180 / Math.PI]};
  const pintar = t => { g.clearRect(0, 0, W, H); VNextCapas.semitono(g, pega, campos(t), W, H); };
  const w = caja.clientWidth, h = caja.clientHeight, ini = performance.now(); let girar, hora, fin;
  if (pila.startsWith('propio')) {
    const m = VNext3D.escena({caja, imagen, box, alMover() {}, alPulsar() {}, alPerder() {}, rebaja: pila === 'propio', teselas: '/lab/terrain/data/dem/'}); m.medir(w, h); m.mirarA(1.65, 42.53, 159, 0, 46); m.camara.d = 159; await m.listo; m.datos({campos: campos(horas[0]), precipitacion: true});
    fin = async () => { while (!m.quieto()) await marco(); }; girar = () => m.girar(3); hora = t => m.datos({campos: campos(t), precipitacion: true});
  } else if (pila === 'maplibre') {
    pintar(horas[0]); const esquinas = [[box.lon_w, box.lat_n], [box.lon_e, box.lat_n], [box.lon_e, box.lat_s], [box.lon_w, box.lat_s]];
    const m = new maplibregl.Map({container: caja, attributionControl: false, fadeDuration: 0, center: [1.65, 42.53], zoom: 8.6, pitch: 46, maxPitch: 80, style: {version: 8, sources: {
      dem: {type: 'raster-dem', tiles: [location.origin + '/lab/terrain/data/dem/{z}/{x}/{y}.png'], tileSize: 256, encoding: 'terrarium', minzoom: 8, maxzoom: 10, bounds: [box.lon_w, box.lat_s, box.lon_e, box.lat_n]},
      relieve: {type: 'image', url: imagen.src, coordinates: esquinas}, capa: {type: 'canvas', canvas: lienzo, animate: false, coordinates: esquinas}}, terrain: {source: 'dem', exaggeration: 1.5},
      layers: [{id: 'r', type: 'raster', source: 'relieve', paint: {'raster-fade-duration': 0}}, {id: 'c', type: 'raster', source: 'capa', paint: {'raster-fade-duration': 0}}]}});
    await new Promise(r => m.once('idle', r)); fin = async () => { m.getSource('capa').pause(); await Promise.race([new Promise(r => { m.once('idle', r); m.triggerRepaint(); }), new Promise(r => setTimeout(r, 4000))]); }; girar = () => m.setBearing(m.getBearing() + 3); hora = t => { pintar(t); const c = m.getSource('capa'); c.play(); c.setCoordinates(esquinas); m.setPaintProperty('c', 'raster-opacity', m.getPaintProperty('c', 'raster-opacity') === 1 ? .999 : 1); };
  } else {
    const T = await import('/three/three.module.min.js'), r = new T.WebGLRenderer({antialias: true}); r.setSize(w, h); r.setPixelRatio(Math.min(devicePixelRatio, 2)); caja.append(r.domElement);
    const e = new T.Scene(), c = new T.PerspectiveCamera(34, w / h, 1, 600), relieve = new T.Texture(imagen), capa = new T.CanvasTexture(lienzo); relieve.needsUpdate = true; relieve.colorSpace = capa.colorSpace = T.SRGBColorSpace; pintar(horas[0]);
    const KX = 111.32 * Math.cos(42.55 * Math.PI / 180), N = 96, n = 1024, cargas = [], lonC = (box.lon_w + box.lon_e) / 2, latC = 42.55;
    for (let x = Math.floor((box.lon_w + 180) / 360 * n); x <= Math.floor((box.lon_e + 180) / 360 * n); x++) for (let y = Math.floor(ar * n); y <= Math.floor(ab * n); y++) cargas.push((async () => {
      const b = await createImageBitmap(await (await fetch(`/lab/terrain/data/dem/10/${x}/${y}.png`)).blob(), {colorSpaceConversion: 'none'}), o = document.createElement('canvas'); o.width = o.height = 256; const z = o.getContext('2d', {willReadFrequently: true}); z.drawImage(b, 0, 0); const d = z.getImageData(0, 0, 256, 256).data;
      const geo = new T.PlaneGeometry(1, 1, N, N), P = geo.attributes.position, U = geo.attributes.uv;
      for (let i = 0; i <= N; i++) for (let j = 0; j <= N; j++) { const k = i * (N + 1) + j, a = (Math.min(Math.round(i / N * 255), 255) * 256 + Math.min(Math.round(j / N * 255), 255)) * 4, lon = Math.min(Math.max((x + j / N) / n * 360 - 180, box.lon_w), box.lon_e), my = Math.min(Math.max((y + i / N) / n, ar), ab), lat = Math.atan(Math.sinh(Math.PI * (1 - 2 * my))) * 180 / Math.PI;
        P.setXYZ(k, (lon - lonC) * KX, (d[a] * 256 + d[a + 1] + d[a + 2] / 256 - 32768) * .0015, (latC - lat) * 111.1); U.setXY(k, (lon - box.lon_w) / (box.lon_e - box.lon_w), 1 - (my - ar) / (ab - ar)); }
      e.add(new T.Mesh(geo, new T.MeshBasicMaterial({map: relieve}))); const sobre = new T.Mesh(geo, new T.MeshBasicMaterial({map: capa, transparent: true, depthFunc: T.LessEqualDepth})); sobre.renderOrder = 1; e.add(sobre);
    })()); await Promise.all(cargas);
    let a = 0; const pon = () => { c.position.set(-Math.sin(a) * 113, 112, Math.cos(a) * 113); c.lookAt(0, 0, 0); r.render(e, c); }; pon(); fin = async () => {}; girar = () => { a += .052; pon(); }; hora = t => { pintar(t); capa.needsUpdate = true; pon(); };
  }
  // Leer un píxel obliga a terminar el dibujo antes de parar el reloj
  const lee = () => { const c = caja.querySelector('canvas'), g = c.getContext('webgl2'); g.readPixels(0, 0, 1, 1, g.RGBA, g.UNSIGNED_BYTE, new Uint8Array(4)); };
  await fin(); await marco(); await marco(); const abrir = performance.now() - ini, giro = [], cambio = [];
  for (let i = 0; i < MARCOS; i++) { const t = performance.now(); girar(); await marco(); lee(); await marco(); giro.push(performance.now() - t); } await fin();
  for (let i = 0; i < HORAS; i++) { const t = performance.now(); hora(horas[(i + 1) % horas.length]); await marco(); lee(); await marco(); cambio.push(performance.now() - t); } await new Promise(r => setTimeout(r, 400)); await fin();
  return {abrir, giro, cambio};
}
(async () => {
  const b = await chromium.launch({args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']}), filas = [];
  for (const [perfil, vista, cpu] of [['ordenador', {viewport: {width: 1084, height: 690}}, 1], ['movil_emulado', {viewport: {width: 390, height: 400}, deviceScaleFactor: 3, isMobile: true, hasTouch: true}, 4]]) if (!solo || solo === perfil)
    for (const pila of ['propio', 'propio_entero', 'maplibre', 'three']) {
      const abrir = [], giro = [], cambio = []; let bytes = 0, foto;
      for (let i = 0; i < REPETICIONES; i++) {
        const x = await b.newContext(vista), p = await x.newPage(); bytes = 0; p.on('pageerror', e => console.error(pila, e.message));
        await p.route('**/*', r => { const u = new URL(r.request().url()).pathname, f = u === '/' ? null : u.startsWith('/three/') ? path.join(three, path.basename(u)) : u.startsWith('/ml/') ? path.join(maplibre, path.basename(u)) : path.join(root, u); if (!f) return r.fulfill({body: PAGINA, contentType: 'text/html'}); if (!fs.existsSync(f)) return r.fulfill({status: 404}); if (f.endsWith('.png')) bytes += fs.statSync(f).size; return r.fulfill({body: fs.readFileSync(f), contentType: tipos[f.split('.').pop()]}); });
        await p.goto('http://localhost:9/'); if (pila === 'maplibre') { await p.addStyleTag({url: '/ml/maplibre-gl.css'}); await p.addScriptTag({url: '/ml/maplibre-gl.js'}); }
        await (await x.newCDPSession(p)).send('Emulation.setCPUThrottlingRate', {rate: cpu});
        const m = await p.evaluate(medir, {pila, MARCOS, HORAS}); abrir.push(m.abrir); giro.push(...m.giro); cambio.push(...m.cambio); if (!i && process.env.FOTOS) await p.screenshot({path: `${process.env.FOTOS}/${perfil}-${pila}.png`}); await x.close();
      }
      console.error(perfil, pila, q(abrir, .5), q(giro, .5), q(cambio, .5));
      filas.push({perfil, pila, abrir_ms: {mediana: q(abrir, .5), max: q(abrir, 1)}, girar_ms: {mediana: q(giro, .5), p95: q(giro, .95)}, cambiar_hora_ms: {mediana: q(cambio, .5), p95: q(cambio, .95)}, teselas_bytes: bytes});
    }
  if (!filas.length) throw new Error('perfil desconocido');
  console.log(JSON.stringify({generado_utc: new Date().toISOString(), navegador: 'Chromium ' + b.version(), repeticiones: REPETICIONES, webgl: 'software (SwiftShader)',
    codigo_bytes_gzip: {propio: gz(root + '/lab/vnext/relieve3d.js'), maplibre: gz(maplibre + '/maplibre-gl.js') + gz(maplibre + '/maplibre-gl.css'), three: gz(three + '/three.module.min.js') + gz(three + '/three.core.min.js')}, filas}, null, 1)); await b.close();
})();
