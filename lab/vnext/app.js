(async function () {
  'use strict';
  const E = window.VNextEstado, D = window.VNextCapas, $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
  const caso = new URLSearchParams(location.search).get('caso'), quiere = new URLSearchParams(location.search).get('motor');
  const angosto = matchMedia('(max-width: 820px), (max-height: 560px)');
  const quieto = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let idioma = window.VNextIdioma();
  const X = window.VNextTextoHtml(() => idioma), {T, esc, di, num, hora, dia, lapso, sello, nombreModelo} = X, H = window.VNextHoy(X, () => idioma), C = window.VNextHoyReal(X, H, () => idioma);

  // ── Datos: una sola generación, con el cargador del producto ────────────────────────────────────────────────
  // El relieve pesa más que los datos y no hace falta para responder: se pinta un fondo liso y se completa cuando llega
  const imagen = document.createElement('canvas'); imagen.width = imagen.naturalWidth = 1952; imagen.height = imagen.naturalHeight = 1226;
  const fondo = imagen.getContext('2d'); fondo.fillStyle = '#22312f'; fondo.fillRect(0, 0, 1952, 1226);
  // Se pide después de los datos, para no quitarles sitio en una conexión lenta
  let pideRelieve; const relieveListo = new Promise(ok => { pideRelieve = () => {
    const i = new Image(); i.src = caso === 'relieve' ? 'datos/no-existe.webp' : 'datos/relieve.webp';
    i.onload = () => { fondo.drawImage(i, 0, 0, 1952, 1226); imagen.src = i.src; ok(true); }; i.onerror = () => { imagen.src = imagen.toDataURL(); ok(false); };
  }; });
  const BOX = {lat_s: 42.24, lat_n: 42.86, lon_w: .98, lon_e: 2.32};
  // Datos reales con ?reales o con la marca de la página. Si fallan no se enseña el ejemplo en su lugar
  const real = new URLSearchParams(location.search).has('reales') || $('meta[name=vnext-modo]').content === 'reales', base = $('meta[name=vnext-datos]').content;
  let F = null, falloReal = null, core = null, grid = null, extra = null, dem = null, alturas = null;
  try {
    if (caso === 'error') throw new Error('caso de prueba');
    if (real) {
      const [{parts}, r] = await window.VNextPlazo(Promise.all([window.meteoLoadDomain('pirineo', ['core', 'grid', 'series'], base), fetch('datos/api/dem.json')])); if (!r.ok) throw new Error('HTTP ' + r.status);
      if (!window.VNextMapaReal.coherente(parts.core, parts.grid, parts.series)) { falloReal = 'real.mezcla'; throw new Error('generaciones'); }
      dem = await r.json(); F = window.VNextMapaReal.fuente(parts, BOX, () => Date.now(), {...dem, alturas: new Uint16Array(Uint8Array.from(atob(dem.data), c => c.charCodeAt(0)).buffer)}); core = {...parts.core, pois: F.pois, obs: F.medidas(), avisos: []}; grid = F.rejilla;
      extra = {cota: {time: grid.time}, radar: {frames: [], huecos: []}};
    } else {
      const paquete = await window.meteoLoadDomain('pirineo', ['core', 'dem', 'grid'], 'datos/api/');
      ({core, dem, grid} = paquete.parts);
      const r = await fetch('datos/extras.json'); if (!r.ok) throw new Error('HTTP ' + r.status); extra = await r.json();
    }
    alturas = new Uint16Array(Uint8Array.from(atob(dem.data), c => c.charCodeAt(0)).buffer);
  } catch (_) { core = null; if (real) falloReal = falloReal || 'real.error'; }
  pideRelieve();
  if (core && caso === 'desconocido') {
    for (const k in grid.fields) grid.fields[k] = grid.fields[k].map(f => f.map(() => null));
    core.obs.forEach(o => { o.T = o.HR = o.viento = null; }); core.avisos = []; extra.cota.m = extra.cota.m.map(f => f.map(() => null));
    extra.radar.frames = []; extra.radar.huecos = []; extra.presion.hpa = extra.presion.hpa.map(f => f.map(() => null));
  }
  const ejeModelo = core ? grid.time.map(E.utc) : [], ejeCota = core ? extra.cota.time.map(E.utc) : [];
  const ejeRadar = core ? extra.radar.frames.map(f => f.t) : [];
  const AHORA = core ? E.utc(new Date(core.issued).toISOString().slice(0, 19) + 'Z') : '2026-11-29T17:00:00Z', RUN = core && !real ? extra.ejecucion_utc.slice(11, 13) : '', MODELO = F ? F.modelo : core ? core.modelo_nombre[core.modelos[0]] : '';
  const origen = () => F ? di('real.ejecucion', {m: esc(nombreModelo(MODELO)), h: hora(AHORA)}) : di('ejecucion', {m: esc(MODELO), h: RUN});
  const ejeVisto = F ? ejeModelo.filter(t => t > AHORA && E.ms(t) + 2 * 36e5 > Date.now()) : ejeModelo;      // bloques que aún no han terminado
  const PASOS = E.pasos(caso === 'desconocido' || F ? [AHORA] : ejeRadar, core ? extra.radar.huecos : [], ejeVisto);
  const POI = new Map((core ? core.pois : []).map(p => [p.id, p])), OBS = new Map((core ? core.obs : []).map(o => [o.id, o]));

  const CAPAS = {
    aviso: {naturaleza: 'aviso_oficial'}, estaciones: {naturaleza: 'observado', eje: [AHORA]}, radar: {naturaleza: 'observado', eje: ejeRadar},
    sin_cobertura: {naturaleza: 'desconocido'}, precipitacion: {naturaleza: 'pronostico', eje: ejeVisto},
    viento: {naturaleza: 'pronostico', eje: ejeVisto}, presion: {naturaleza: 'pronostico', eje: ejeVisto}, cota: {naturaleza: 'diagnostico', eje: F ? ejeVisto : ejeCota}
  };
  // El motor no lo publica: no hay capa que activar, y se dice en la lista
  const ausentes = F ? F.ausentes : []; if (F) for (const id of [...ausentes, 'sin_cobertura']) delete CAPAS[id];
  const DE_AREA = ['radar', 'precipitacion', 'viento', 'presion', 'cota'], PREVISTAS = ['precipitacion', 'viento', 'presion', 'cota'];
  const VISTAS = {ahora: ['aviso', 'estaciones', 'radar', 'sin_cobertura'], prevision: ['aviso', 'precipitacion', 'viento'], atmosfera: ['viento', 'presion'],
    terreno: ['estaciones'], nieve: ['aviso', 'cota', 'precipitacion'], escenarios: [], forense: null, sepi: null};
  if (F) VISTAS.atmosfera = null;                          // sin presión ni niveles en altura sería una copia de «Previsión»
  const conVista = v => Object.keys(CAPAS).map(id => ({id, visible: VISTAS[v].includes(id)}));

  const enlace = E.deEnlace(location.hash.slice(1));
  const enCaja = q => q && q.lon > BOX.lon_w && q.lon < BOX.lon_e && q.lat > BOX.lat_s && q.lat < BOX.lat_n;
  const CASA = POI.has('font_romeu') || !POI.size ? 'font_romeu' : [...POI.keys()].at(-1);
  const inicio = {version: '0.1', territorio: 'pirineo', vista: 'ahora', foco: POI.has(enlace.foco) ? {id: enlace.foco} : enCaja(enlace.punto) ? enlace.punto : {id: CASA},
    corte: {a: POI.has('andorra_vella') ? 'andorra_vella' : [...POI.keys()][0], b: CASA}, tiempo: {valido_utc: AHORA}, capas: conVista('ahora'), camara3d: {inclinacion: 46, rumbo: 0, exageracion: 1.5}, cortar: false, escenario: 'bloqueo'};
  if (PASOS.some(p => p.t === enlace.tiempo)) inicio.tiempo.valido_utc = enlace.tiempo;
  const pedidas = (enlace.capas || '').split(',').filter(id => CAPAS[id]);
  if (pedidas.length) inicio.capas = Object.keys(CAPAS).map(id => ({id, visible: pedidas.includes(id)}));
  if (enlace.corte) { const [a, b] = enlace.corte.split('~'); if (POI.has(a) && POI.has(b)) inicio.corte = {a, b}; }
  const S = E.almacen(inicio);
  const paso = () => Math.max(0, PASOS.findIndex(p => p.t === S.valor.tiempo.valido_utc));
  const activa = id => S.valor.capas.some(c => c.id === id && c.visible);
  const avisos = new Map();
  const PLAZO_3D = 12000;                                  // supuesto: más espera sin relieve no aporta
  const irA = i => S.cambiar({tiempo: {valido_utc: PASOS[i].t}});

  function altitud(lon, lat) {
    const i = Math.round((dem.lat_n - lat) / dem.step), j = Math.round((lon - dem.lon_w) / dem.step);
    return i < 0 || j < 0 || i >= dem.nlat || j >= dem.nlon ? NaN : alturas[i * dem.nlon + j];
  }
  const caduco = () => !!F && F.caducado(), sinNada = F && grid.lats.length * grid.lons.length, NADA = F && Object.fromEntries(['precip', 'racha', 'temp', 'cota', 'cuajado', 'tope'].map(k => [k, Array(sinNada).fill(null)]));
  const leer = (campo, lon, lat) => campo ? E.enRejilla(grid.lats, grid.lons, campo, lon, lat) : null;
  function campos(t) {
    const m = E.datoEn(ejeModelo, t), c = E.datoEn(ejeCota, t), f = n => m.hay ? grid.fields[n][m.indice] : null;
    if (F) return caduco() ? {...NADA, lats: grid.lats, lons: grid.lons, leer, altitud, fase: F.fase, hpa: null, flechas: []} : {lats: grid.lats, lons: grid.lons, leer, altitud, fase: F.fase, precip: f('precipitation'), racha: f('wind_gusts_10m'), temp: f('temperature_2m'), dir: null, hpa: null,
      cota: m.hay ? F.copo[m.indice] : null, cuajado: m.hay ? F.cuajado[m.indice] : null, tope: m.hay ? F.tope[m.indice] : null, flechas: m.hay ? F.flechas[m.indice] : null};
    return {lats: grid.lats, lons: grid.lons, leer, altitud, fase: E.fase, precip: f('precipitation'), racha: f('wind_gusts_10m'), temp: f('temperature_2m'),
      dir: m.hay ? extra.viento_dir.grados[m.indice] : null, hpa: m.hay ? extra.presion.hpa[m.indice] : null, cota: c.hay ? extra.cota.m[c.indice] : null};
  }
  /** El motor suma la precipitación desde una hora antes de la etiqueta hasta dos después (`acumulado.semantica`). */
  const bloque = t => [-1, 2].map(h => E.iso(E.ms(t) + h * 36e5));
  const seriePunto = p => ejeModelo.filter(t => E.ms(t) >= E.ms(AHORA)).map(t => {
    const d = campos(t), [ini, fin] = bloque(t); return {t, ini, fin, precip: leer(d.precip, p.lon, p.lat), racha: leer(d.racha, p.lon, p.lat), cota: leer(d.cota, p.lon, p.lat)};
  });
  /** Valores y fase en un sitio. En un punto del motor, los suyos; en otro sitio, los de la malla con la altitud del relieve. */
  function valores(p, t) {
    if (F && p.id) { const v = F.punto(p.id, t); return {...v, fase: v.fase || F.fase(v.precip, null, p.alt_dem)}; }
    const d = campos(t), v = {precip: leer(d.precip, p.lon, p.lat), racha: leer(d.racha, p.lon, p.lat), temp: leer(d.temp, p.lon, p.lat), cota: leer(d.cota, p.lon, p.lat)};
    if (d.dir) { const i = Math.round((p.lat - grid.lats[0]) / (grid.lats[1] - grid.lats[0])), j = Math.round((p.lon - grid.lons[0]) / (grid.lons[1] - grid.lons[0])); v.dir = d.dir[i * grid.lons.length + j] ?? null; }
    if (F) { v.altMalla = F.altitudMalla(p.lon, p.lat); if (v.altMalla == null || !(Math.abs(v.altMalla - p.alt_dem) <= F.DESNIVEL_M)) { v.sinTemp = v.temp != null; v.temp = null; } v.cuajado = leer(d.cuajado, p.lon, p.lat); v.tope = leer(d.tope, p.lon, p.lat); }
    return {...v, fase: d.fase(v.precip, v.cota, p.alt_dem, v.cuajado, v.tope)};
  }
  /** «Hoy» solo sabe de puntos con nombre: en un sitio libre responde por el más próximo, y lo nombra. */
  const cercano = () => { const f = S.valor.foco; let cerca = POI.get(CASA), mejor = 9; for (const p of POI.values()) { const x = Math.hypot((p.lon - f.lon) * .74, p.lat - f.lat); if (x < mejor) { mejor = x; cerca = p; } } return cerca; };
  const foco = () => {
    const f = S.valor.foco; if (f.id && POI.has(f.id)) return POI.get(f.id);
    return {lon: f.lon, lat: f.lat, nombre: di('cerca', {p: cercano().nombre}), alt_dem: altitud(f.lon, f.lat)};
  };

  /** Transición de render entre dos horas previstas de la misma ejecución. No es un dato: no pasa por el estado ni por el panel.
      Donde falta un valor en cualquiera de las dos, falta también en medio. */
  let entre = null;
  function mezclar(A, B, f) {
    const m = (a, b) => a && b ? a.map((x, i) => x == null || b[i] == null ? null : x + (b[i] - x) * f) : null, giro = (a, b) => a && b ? a.map((x, i) => x == null || b[i] == null ? null : (x + ((b[i] - x + 540) % 360 - 180) * f + 360) % 360) : null;
    return {...A, precip: m(A.precip, B.precip), racha: m(A.racha, B.racha), hpa: m(A.hpa, B.hpa), cota: m(A.cota, B.cota), cuajado: m(A.cuajado, B.cuajado), tope: m(A.tope, B.tope), dir: giro(A.dir, B.dir),
      flechas: A.flechas && B.flechas ? A.flechas.map((q, i) => ({...q, v: m([q.v], [B.flechas[i].v])[0], a: giro([q.a], [B.flechas[i].a])[0]})) : null};
  }
  const camposVistos = () => entre ? mezclar(campos(entre.a), campos(entre.b), entre.f) : campos(S.valor.tiempo.valido_utc);
  const enEscenario = () => S.valor.vista === 'escenarios';

  // ── Mapa ────────────────────────────────────────────────────────────────────────────────────────────────────
  const caja = $('#mapa'), sobre = $('#sobre'), g = sobre.getContext('2d');
  let ancho = 1, alto = 1, motor = null, tMotor = performance.now(), avance = 0;
  const opciones = {caja, imagen, box: BOX, alMover: () => pintarSobre(), alPulsar: (lon, lat) => core && !enEscenario() && !Number.isNaN(altitud(lon, lat)) && S.cambiar({foco: {lon, lat}})};
  if (quiere === 'maplibre') await relieveListo.then(() => window.VNextMotores.cargarMaplibre()).catch(() => {});
  if (quiere === 'maplibre' && window.maplibregl) try { motor = window.VNextMotores.maplibre(opciones); } catch (_) { motor = null; }
  if (!motor) { motor = window.VNextMotores.lienzo(opciones); if (quiere === 'maplibre') avisar('webgl', 'sinWebgl'); }

  /** Cambia entre el mapa y la maqueta sin tocar el estado. Sin WebGL 2 o si faltan las teselas se queda el mapa, y se dice. */
  let cargando = false, camara = null;
  const vistaCamara = () => [enEscenario() && S.valor.escenario, S.valor.cortar, S.valor.corte.a, S.valor.corte.b].join();
  async function relieve(si) {
    if (cargando || si === !!motor.tresD) return true;
    let nuevo = null, perdido = false;
    if (si) {                                              // el mapa sigue delante hasta que hay relieve que enseñar
      cargando = true; avisar('tresd', 'cargando3d'); let error = 'sin3d'; if (window.VNext3D.disponible()) await Promise.race([relieveListo, new Promise(r => setTimeout(r, 4000))]);
      try {
        if (caso === 'sin3d' || !window.VNext3D.disponible()) throw 0;
        nuevo = window.VNext3D.escena({...opciones, alMover: () => motor === nuevo && pintarSobre(), alPulsar: (...x) => motor === nuevo && opciones.alPulsar(...x), teselas: $('meta[name=teselas]').content, alPerder: () => { perdido = true; if (motor === nuevo) { relieve(false); avisar('tresd', 'perdido3d'); } }});
        nuevo.medir(ancho, alto); error = 'sinTeselas'; await Promise.race([nuevo.listo, new Promise((_, no) => setTimeout(no, PLAZO_3D))]); if (perdido) { error = 'perdido3d'; throw 0; }
      } catch (_) { if (nuevo) nuevo.destruir(); cargando = false; avisar('tresd', error); pintar3d(); return false; }
      cargando = false;
    } else {
      camara = {...motor.camara, vista: vistaCamara()}; const conMapLibre = quiere === 'maplibre' && window.maplibregl;
      nuevo = window.VNextMotores[conMapLibre ? 'maplibre' : 'lienzo'](opciones);
    }
    const p = enEscenario() ? {lon: 1.65, lat: 42.55} : foco(); motor.destruir(); motor = nuevo; motor.medir(ancho, alto); quitarAviso('tresd');
    if (motor.tresD) {
      const c = S.valor.camara3d; motor.exagerar(c.exageracion); motor.camara.rumbo = c.rumbo; motor.camara.inclinacion = c.inclinacion;
      if (camara && camara.vista === vistaCamara()) { const {vista, exag, ...q} = camara; Object.assign(motor.camara, q); motor.girar(0); } else if (enEscenario() || S.valor.cortar) encuadrar();
    } else if (S.valor.foco.id !== 'font_romeu' || ancho < 700) motor.centrar(p.lon, p.lat);
    document.documentElement.dataset.motor = motor.nombre; todo(); anunciar(di(motor.tresD ? 'listo3d' : 'listo2d')); return true;
  }
  /** Encuadre por lo que se quiere enseñar: el corte de frente, el escenario desde donde se entiende; si no, la vista general. */
  function encuadrar() {
    if (!motor.tresD) return; const q = S.valor.corte;
    if (enEscenario()) S.valor.escenario === 'bloqueo' ? motor.mirarA(1.72, 42.62, 108, 165, 60) : motor.mirarA(1.66, 42.56, 104, 118, 66);
    else if (S.valor.cortar && core) motor.encuadrar(POI.get(q.a), POI.get(q.b));
    else motor.mirarA(1.65, 42.53, 158, 0, 46);
  }
  /** Lo que la maqueta pinta en el terreno. Las mismas reglas que en el mapa: una capa sin dato se vela, no se deja limpia. */
  function datosMapa() {
    if (!core || enEscenario()) return {escenario: enEscenario()};
    const t = S.valor.tiempo.valido_utc, r = E.datoEn(ejeRadar, t), a = core.avisos[0];
    return {campos: camposVistos(), precipitacion: activa('precipitacion') && conDato('precipitacion'), cota: activa('cota') && conDato('cota'),
      velo: S.valor.capas.some(c => c.visible && DE_AREA.includes(c.id) && !conDato(c.id)), radar: activa('radar') && r.hay ? {...extra.radar, celdas: extra.radar.frames[r.indice].dbz} : null,
      sinCobertura: activa('sin_cobertura') ? extra.radar.sin_cobertura : null, aviso: activa('aviso') && a ? {contorno: a.contorno, vigente: E.vigencia(a, t) === 'vigor'} : null};
  }

  function pintarSobre() {
    if (!motor || F && angosto.matches && document.body.dataset.pantalla === 'hoy') return; norte();
    const d = Math.min(devicePixelRatio || 1, 2);
    if (sobre.width !== Math.round(ancho * d) || sobre.height !== Math.round(alto * d)) { sobre.width = Math.round(ancho * d); sobre.height = Math.round(alto * d); }
    g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, ancho, alto);
    if (enEscenario()) D.corrientes(g, motor.tresD ? motor : {proyectar: motor.proyectar}, window.VNextEscenarios.lineas(S.valor.escenario), avance);
    else if (core && motor.tresD) {                        // las capas de área ya van en el terreno; aquí, lo que flota
      const f = camposVistos();
      if (activa('presion') && f.hpa && f.hpa[0] != null) D.isobaras(g, {proyectar: (lon, lat) => motor.proyectar(lon, lat, 3400).slice(0, 2)}, f);
      if (activa('viento') && f.racha) D.viento(g, motor, f, ancho, alto);
      if (S.valor.cortar) rotularCorte();
    } else if (core) {
      const t = S.valor.tiempo.valido_utc, f = camposVistos();
      if (activa('cota') && f.cota) D.cota(g, motor, f, ancho, alto, activa('precipitacion'));
      if (activa('radar')) { const r = E.datoEn(ejeRadar, t); if (r.hay) D.radar(g, motor, extra.radar, extra.radar.frames[r.indice].dbz); }
      if (S.valor.capas.some(c => c.visible && DE_AREA.includes(c.id) && !conDato(c.id))) D.velo(g, ancho, alto);
      if (activa('sin_cobertura')) D.desconocido(g, motor, extra.radar.sin_cobertura, ancho, alto);
      if (activa('precipitacion') && conDato('precipitacion')) D.semitono(g, motor, f, ancho, alto);
      if (activa('presion') && f.hpa && f.hpa[0] != null) D.isobaras(g, motor, f);
      if (activa('viento') && f.racha) D.viento(g, motor, f, ancho, alto);
      if (activa('aviso')) core.avisos.forEach(a => D.aviso(g, motor, a.contorno, '#ff9447', E.vigencia(a, t) === 'vigor'));
      const c = S.valor.corte, A = motor.proyectar(POI.get(c.a).lon, POI.get(c.a).lat), B = motor.proyectar(POI.get(c.b).lon, POI.get(c.b).lat);
      if (S.valor.vista === 'terreno' || S.valor.vista === 'atmosfera') {
        for (const [s, w] of [['#0a1113', 6], ['#5fd0c4', 2.5]]) { g.strokeStyle = s; g.lineWidth = w; g.beginPath(); g.moveTo(...A); g.lineTo(...B); g.stroke(); }
      }
    }
    marcas();
  }

  /** Extremos del corte y altitudes reales en su cara, para que la exageración no engañe. */
  function rotularCorte() {
    const {a, b} = S.valor.corte, A = POI.get(a), B = POI.get(b); g.font = '600 13px "Public Sans", system-ui, sans-serif'; g.textBaseline = 'middle';
    const cartel = (x, y, t, c) => { const n = g.measureText(t).width + 12; g.textAlign = 'center'; g.fillStyle = 'rgba(8,16,18,.86)'; g.fillRect(x - n / 2, y - 10, n, 20); g.fillStyle = c; g.fillText(t, x, y + 1); };
    for (const m of [1000, 2000, 3000, 4000]) { const [x, y] = motor.proyectar(A.lon - (B.lon - A.lon) * .06, A.lat - (B.lat - A.lat) * .06, m); cartel(Math.max(x, 34), y, num(m) + ' m', '#cfe0e0'); }
    for (const p of [A, B]) { const [x, y] = motor.proyectar(p.lon, p.lat, (motor.altitud(p.lon, p.lat) ?? p.alt_dem) + 60); g.fillStyle = '#5fd0c4'; g.strokeStyle = '#0a1113'; g.lineWidth = 2; g.beginPath(); g.arc(x, y, 5, 0, 7); g.fill(); g.stroke(); cartel(x, y + 20, p.nombre, '#5fd0c4'); }
  }

  /** Rótulos en HTML, nunca dentro del lienzo: tamaño legible, foco de teclado y sin solaparse. */
  let nodos = new Map();
  function marcas() {
    if (!core || enEscenario()) { for (const b of nodos.values()) b.remove(); nodos.clear(); $('#reticula')?.remove(); return; }
    const t = S.valor.tiempo.valido_utc, est = activa('estaciones'), obs = E.datoEn(CAPAS.estaciones.eje, t).hay, k = motor.escala(), puestos = [];
    const orden = [...POI.values()].map(p => ({p, o: est && obs && OBS.get(p.id), f: S.valor.foco.id === p.id}))
      .map(x => ({...x, n: x.f ? 0 : x.o ? 1 : x.p.tipo === 'estacion' ? 2 : x.p.tipo === 'pueblo' ? 3 : 4}))
      .filter(x => x.n < 3 || !(motor.tresD && S.valor.cortar) && k > (x.n === 3 ? .62 : .9)).sort((a, b) => a.n - b.n);
    const vivos = new Set(), estorban = $$('#mapa .suelto').filter(e => e.offsetWidth).map(e => { const r = e.getBoundingClientRect(), m = caja.getBoundingClientRect(); return [r.left - m.left, r.top - m.top, r.right - m.left, r.bottom - m.top]; });
    for (const {p, o, f} of orden) {
      const [x, y] = motor.proyectar(p.lon, p.lat); if (x < 6 || y < 6 || x > ancho - 6 || y > alto - 6 || motor.visible && !motor.visible(p.lon, p.lat) || motor.tresD && S.valor.cortar && [S.valor.corte.a, S.valor.corte.b].includes(p.id)) continue;
      const w = Math.max(p.nombre.length * 7.2, o ? 62 : 0) + 8, a = [x - w / 2, y - (o ? 17 : 9), x + w / 2, y + (o ? 34 : 26)];
      if (!f && (a[0] < 0 || a[2] > ancho || a[3] > alto)) continue;
      if ([...puestos, ...estorban].some(b => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1])) { if (!f) continue; }
      puestos.push(a); vivos.add(p.id);
      let b = nodos.get(p.id);
      if (!b) { b = document.createElement('button'); b.type = 'button'; b.id = 'm-' + p.id; b.onclick = () => S.cambiar({foco: {id: p.id}}); $('#marcas').append(b); nodos.set(p.id, b); }
      const clase = ['m', p.tipo, o && 'est', o && (!obs || o.T == null) && 'fuera', o && obs && o.edad_min > 90 && 'viejo', f && 'foco'].filter(Boolean).join(' ');
      const valor = o ? (obs && o.T != null ? num(o.T, 1) + '°' : '?') : '', firma = clase + valor + idioma;
      if (b.dataset.f !== firma) {
        b.dataset.f = firma; b.className = clase; b.innerHTML = (o ? `<b>${valor}</b>` : '<i></i>') + `<span>${esc(p.nombre)}</span>`;
        b.setAttribute('aria-label', `${p.nombre}, ${num(p.alt_dem)} m` + (o ? `. ${F ? esc(o.nombre) + '. ' : ''}${T().n[obs && o.T != null ? 'observado' : 'desconocido']}${obs && o.T != null ? ': ' + num(o.T, 1) + ' °C, ' + di('hace', {x: lapso(o.edad_min)}) : ''}` : ''));
      }
      b.setAttribute('aria-pressed', !!f); b.style.transform = `translate(${Math.round(x)}px,${Math.round(y)}px) translate(-50%,-${o ? 17 : 6}px)`;
    }
    for (const [id, b] of nodos) if (!vivos.has(id)) { const tenia = document.activeElement === b; b.remove(); nodos.delete(id); if (tenia) caja.focus({preventScroll: true}); }
    let r = $('#reticula'); const f = S.valor.foco;
    if (!f.id) { if (!r) { r = document.createElement('i'); r.id = 'reticula'; $('#marcas').append(r); } const [x, y] = motor.proyectar(f.lon, f.lat); r.style.transform = `translate(${x}px,${y}px)`; } else if (r) r.remove();
  }

  // ── Paneles ─────────────────────────────────────────────────────────────────────────────────────────────────
  const frase = (r, vacio) => r.hay ? di('exacto', {h: hora(S.valor.tiempo.valido_utc)}) : r.proxima ? di('faltaHora', {h: hora(r.proxima), m: lapso(r.minutos)}) : di(vacio || 'sinEje');
  function lectura(id) {                       // {hay, proxima, minutos} contando como ausente un campo entero sin valores
    if (!CAPAS[id]) return {hay: false, proxima: null};
    if (id === 'aviso') return {hay: F ? !!avisosPunto().length : !!core.avisos.length}; if (id === 'sin_cobertura') return {hay: true};
    const t = S.valor.tiempo.valido_utc, x = E.datoEn(CAPAS[id].eje, t), f = campos(t);
    const v = {precipitacion: f.precip, viento: f.racha, presion: f.hpa, cota: f.cota, estaciones: core.obs.map(o => o.T)}[id];
    return x.hay && v && v.every(q => q == null) ? {hay: false, proxima: null} : x;
  }
  const conDato = id => lectura(id).hay;
  const avisosPunto = () => { const p = foco(); return p.id ? F.avisos(p.id).lista : []; };
  function situacion(id) {
    if (id === 'precipitacion' && conDato(id)) { const [a, b] = bloque(S.valor.tiempo.valido_utc); return di('entreHoras', {a: hora(a), b: hora(b)}); }
    if (id === 'aviso' && F) { const p = foco(), v = p.id && F.avisos(p.id); return di(avisosPunto().length ? 'real.sinContorno' : v && v.consultado ? 'real.ningunAviso' : 'sinEje'); }
    if (id === 'estaciones' && F && conDato(id)) return di('real.ultima');
    if (id === 'cota' && F && F.sinPerfil) return di('real.faltaCota');
    if (id === 'aviso') { const a = core.avisos[0]; return a ? di('siempre', {a: hora(a.desde), b: hora(a.hasta)}) : di('sinEje'); }
    return id === 'sin_cobertura' ? di('estatico') : frase(lectura(id));
  }

  /** Con poco sitio, la tarjeta y la leyenda se pliegan a una línea que ya dice lo esencial. */
  const abierto = {};
  const plegable = (id, linea, html) => angosto.matches ? `<details data-pliega="${id}" ${abierto[id] ? 'open' : ''}><summary>${linea}</summary>${html}</details>` : html;
  /** Cada marca de la precipitación, dibujada: el nombre solo no dice cuál es. */
  const simbolos = () => ['nieve', 'lluvia', ...(F ? ['mixta'] : []), 'aspa', 'raya'].map(k => `<span class="simb"><i class="${k}"></i>${di('simb.' + k)}</span>`).join(' ') + ' ' + di('simb.minimo');
  const claseAviso = () => { const a = F && avisosPunto()[0]; return a ? {amarillo: 'n-amarillo', rojo: 'n-rojo', naranja: ''}[a.nivel] ?? 'n-otro' : ''; };
  /** Qué modelo pinta cada capa: el mapa puede ir con uno de respaldo y los puntos con otro. */
  const modeloDe = id => id === 'cota' ? '' : ' · ' + esc(nombreModelo(id === 'viento' ? F.modeloPuntos() : MODELO)) + (id !== 'viento' && F.respaldo ? ` (${di('real.respaldo')})` : '');
  /** Durante la transición, las capas que se están dibujando entre dos horas lo dicen también en la leyenda y en la lista. */
  const dibujada = id => activa(id) && PREVISTAS.includes(id) ? `<span class="con-entre">${T().n.interpolado}</span>` : '';
  function pintarCapas() {
    $('#capas').hidden = enEscenario(); if (enEscenario()) { pone('#leyenda', `<p><i class="muestra escenario"></i><span>${di('esc.leyenda')}<small>${T().n.escenario}</small></span></p>`); $('#leyenda').hidden = false; return; }
    pone('#capas ul', !core ? '' : Object.keys(CAPAS).map(id => `<li class="${conDato(id) ? '' : 'sin'}"><label><input type="checkbox" id="c-${id}" ${activa(id) ? 'checked' : ''}>
      <i class="muestra ${CAPAS[id].naturaleza} ${id} ${id === 'aviso' ? claseAviso() : ''}"></i><span><b>${T().c[id]}</b><small>${dibujada(id)}<span class="sin-entre">${T().n[CAPAS[id].naturaleza]} · ${situacion(id)}</span></small></span></label></li>`).join('') + ausentes.map(id => `<li class="sin ausente"><i class="muestra desconocido"></i><span><b>${T().c[id]}</b><small>${di('real.ausente')}</small></span></li>`).join(''));
    const l = S.valor.capas.filter(c => c.visible && c.id !== 'aviso' && c.id !== 'estaciones').map(c => c.id);
    const filas = !core ? '' : l.map(id => `<p><i class="muestra ${conDato(id) ? CAPAS[id].naturaleza + ' ' + id : 'desconocido'}"></i><span>${T().c[id]}<small>${dibujada(id)}<span class="sin-entre">${conDato(id) ? T().n[CAPAS[id].naturaleza] : situacion(id)}</span>${conDato(id) && id === 'precipitacion' ? '<br>' + simbolos() : conDato(id) && (F && T().real.escala[id] || T().escala[id]) ? ' · ' + (F && T().real.escala[id] || T().escala[id]) : ''}${F && conDato(id) ? modeloDe(id) : ''}</small></span></p>`).join('') + (F && activa('estaciones') && conDato('estaciones') ? `<p><i class="muestra observado estaciones"></i><span>${T().c.estaciones}<small>${di('real.estacionPie')}</small></span></p>` : '') + (F && S.valor.vista === 'ahora' ? `<p><i class="muestra desconocido"></i><span>${di('real.sinRadar')}<small>${di('real.sinRadarPie')}</small></span></p>` : '');
    pone('#leyenda', filas && plegable('leyenda', di('leyenda') + (F && S.valor.vista === 'ahora' ? '. ' + di('real.sinRadar') : ''), filas));
    $('#leyenda').hidden = !core || !$('#leyenda').innerHTML;
  }

  /** La línea plegada dice nivel, tipo y vigencia: lo que no puede quedar escondido. */
  function resumenAviso() {
    if (F) { const p = foco(); return p.id ? C.avisoLinea(F.hoy(p.id)) : `${sello('desconocido')} ${di('real.libreCorto')}`; }
    const a = core.avisos[0]; return a ? `<b class="linea-aviso">${esc(T().nivel[a.nivel] || a.nivel)}. ${esc(T().evento[a.evento] || a.evento)}</b> <span class="vigor">${di('vig.' + E.vigencia(a, S.valor.tiempo.valido_utc))}</span>` : `${sello('desconocido')} ${di('avisoCorto')}`;
  }
  function avisoHtml(lugar) {
    if (F) { const p = foco(); return p.id ? C.avisoMapa(F.hoy(p.id)) : `<p class="vacio">${sello('desconocido')} ${di('real.libre')}</p>`; }
    const a = core && core.avisos[0], trad = x => T().ej[x] || x;
    if (!a) return `<p class="vacio">${sello('desconocido')} ${di('avisoNo')}</p>`;
    const estado = lugar ? di('vigHoy.' + E.vigencia(a, AHORA)) : di('vig.' + E.vigencia(a, S.valor.tiempo.valido_utc));
    return `<div class="oficial">${sello('aviso_oficial')}<strong>${esc(T().nivel[a.nivel] || a.nivel)}. ${esc(T().evento[a.evento] || a.evento)}</strong><p>${di('emitidoPor', {o: esc(trad(a.organismo)), z: esc(trad(a.area))})}</p>
      ${lugar ? `<p class="vigor">${di(E.dentro(a.contorno, lugar.lon, lugar.lat) ? 'dentro' : 'fuera', {p: esc(lugar.nombre)})}</p>` : ''}<p>${di('vigencia', {a: dia(a.desde) + ' ' + hora(a.desde), b: dia(a.hasta) + ' ' + hora(a.hasta)})}</p><p class="vigor">${estado}</p></div>`;
  }

  const fila = (nombre, valor, n, nota = '') => `<tr class="${n}"><th scope="row">${nombre}</th><td>${valor == null ? `<span class="nada">${di('desc')}</span>` : valor}</td><td>${sello(valor == null ? 'desconocido' : n)}${nota ? `<small>${nota}</small>` : ''}</td></tr>`;
  const u = (v, d, un) => v == null || Number.isNaN(v) ? null : `${num(v, d)} <small>${un}</small>`;
  const opcionesPoi = sel => [...POI.values()].sort((a, b) => a.nombre.localeCompare(b.nombre)).map(p => `<option value="${esc(p.id)}" ${p.id === sel ? 'selected' : ''}>${esc(p.nombre)}</option>`).join('');

  /** Los dos esquemas también en alzado: es lo que queda si no hay 3D, y lo que lee un lector de pantalla. */
  function esquema(cual) {
    const monte = 'M0 120L60 116L110 96L150 44L165 34L182 48L215 92L262 112L320 118L320 132L0 132Z', filas = [0, 1, 2, 3].map(i => cual === 'paso' ? `M6 ${100 - i * 15}C70 ${100 - i * 15} 110 ${74 - i * 15} 165 ${26 - i * 6}S232 ${86 - i * 15} 262 ${84 - i * 15}S300 ${92 - i * 15} 314 ${88 - i * 15}` : i < 3 ? `M6 ${104 - i * 17}C50 ${104 - i * 17} ${74 + i * 6} ${102 - i * 17} ${92 + i * 8} ${96 - i * 17}` : 'M6 30C80 30 120 22 165 20S260 30 314 30');
    return `<svg viewBox="0 0 320 132" role="img" aria-label="${esc(di('esc.' + cual + '.dice'))}"><path d="${monte}" class="suelo"/>${filas.map((d, i) => `<path d="${d}" class="tiza"/>${cual === 'bloqueo' && i < 3 ? `<circle cx="${100 + i * 8}" cy="${96 - i * 17}" r="6" class="tiza lleno"/><path d="M${96 + i * 8} ${92 - i * 17}l8 8m0-8l-8 8" class="tiza fina"/>` : ''}`).join('')}<text x="8" y="14" class="izq">N</text><text x="312" y="14" class="rot">S</text></svg>`;
  }
  let moviendo = !quieto;                                  // con movimiento reducido empieza parado; siempre se puede parar
  function pintarEscenario() {
    pone('#inspector', `<h2>${di('esc.titulo')}</h2><p class="sello-largo">${sello('escenario')} ${di('esc.aviso')}</p><div class="dos-opciones" role="group" aria-label="${di('esc.titulo')}">${window.VNextEscenarios.IDS.map(k => `<button id="esc-${k}" aria-pressed="${S.valor.escenario === k}">${di('esc.' + k + '.nombre')}</button>`).join('')}</div>
      <p>${di('esc.' + S.valor.escenario + '.dice')}</p>${esquema(S.valor.escenario)}<p class="pie">${di('esc.' + S.valor.escenario + '.pie')}</p><button id="esc-mueve">${di(moviendo ? 'esc.para' : 'esc.mueve')}</button><h3>${di('esc.noDice')}</h3><p>${di('esc.limites')}</p>`);
    $('#esc-mueve').onclick = () => { moviendo = !moviendo; todo(); };
    for (const k of window.VNextEscenarios.IDS) $('#esc-' + k).onclick = () => { S.cambiar({escenario: k}); encuadrar(); $('#esc-' + k).focus(); };
  }
  const may = t => t ? t[0].toUpperCase() + t.slice(1) : '';
  function pintarInspector() {
    if (enEscenario()) return pintarEscenario();
    if (!core) { pone('#inspector', ''); return; }
    const p = foco(), t = S.valor.tiempo.valido_utc, f = campos(t), o = OBS.get(p.id), v = c => leer(c, p.lon, p.lat);
    const m = E.datoEn(ejeVisto, t), c = E.datoEn(CAPAS.cota.eje, t), run = origen(), x = valores(p, t), antiguo = caduco() ? '. ' + di('viejo') : '';
    const deModelo = F && p.id ? di('real.ejecucion', {m: esc(nombreModelo(x.modelo || MODELO)), h: hora(AHORA)}) : run, notaM = m.hay ? caduco() ? may(di('viejo')) : '' : frase(m), pre = x.precip;
    const conNota = (...l) => may(l.filter(Boolean).join('. ')), rumbo = g => T().rumbos[Math.round(g / 45) % 8], quePre = pre == null ? '' : di('fase.' + x.fase), rad = !F && E.datoEn(ejeRadar, t).hay ? radarEn(p, t) : undefined;
    pone('#inspector', `<div class="cab"><h2>${esc(p.nombre)}</h2><span>${num(p.alt_dem)} m</span></div>
      <label class="oculto" for="punto">${di('cambiarPunto')}</label><select id="punto">${S.valor.foco.id ? '' : `<option selected>${esc(p.nombre)}</option>`}${opcionesPoi(S.valor.foco.id)}</select>
      <table><thead class="oculto"><tr><th scope="col">${di('variable')}</th><th scope="col">${di('valor')}</th><th scope="col">${di('origen')}</th></tr></thead><tbody>${F && !o ? '' : fila(di('tempMedida'), o && t === AHORA ? u(o.T, 1, '°C') : null, 'observado', !o ? di('sinEstacion') : t !== AHORA ? frase(E.datoEn([o.t], t)) : o.T == null ? di('estNoDa') : di('hace', {x: lapso(o.edad_min)}) + (o.edad_min > 90 ? ', ' + di('viejo') : '') + (F ? '. ' + C.donde(o) : ''))}
      ${fila(di('tempPrevista'), u(x.temp, 1, '°C'), 'pronostico', x.sinTemp ? di(x.altMalla == null ? 'sinEje' : 'real.otraAltitud', {z: num(x.altMalla)}) : notaM)}${fila(di('precipitacion'), pre > 0 && pre < E.SECO && num(pre, 1) === num(E.SECO, 1) ? `&lt; ${u(E.SECO, 1, 'mm')}` : u(pre, 1, 'mm'), 'pronostico', m.hay ? conNota([quePre, di('entreHoras', {a: hora(bloque(t)[0]), b: hora(bloque(t)[1])})].filter(Boolean).join(', '), notaM) : notaM)}${fila(di('racha'), u(x.racha, 0, 'km/h'), 'pronostico', conNota(x.racha != null && x.dir != null && di('vientoDel', {r: rumbo(x.dir)}), notaM))}${!F && f.hpa ? fila(di('presion'), u(v(f.hpa), 0, 'hPa'), 'pronostico', notaM) : ''}${rad === undefined ? '' : fila('Radar', rad == null ? null : u(rad, 0, 'dBZ'), 'observado', rad == null ? di('radarFuera') : '')}
      ${fila(di('cota'), x.cota == null ? null : u(x.cota, 0, 'm') + (x.tope ? ` ${di('oMenos')}` : ''), 'diagnostico', (F && F.sinPerfil ? may(di('real.faltaCota')) : c.hay ? F ? di('real.cotaDe') + (p.id && F.distancia(p.id, p) != null ? di('real.columna', {k: num(F.distancia(p.id, p))}) : '') : '' : frase(c)) + (c.hay ? antiguo : ''))}</tbody></table>${m.hay ? `<p class="pie">${di('previsionDe', {o: deModelo})}</p>` : ''}${F && F.sinPerfil ? `<p class="pie">${di('real.faltaCotaLarga')}</p>` : ''}${F && F.respaldo && p.id && m.hay ? `<p class="pie">${di('real.otroModelo', {m: esc(nombreModelo(MODELO)), p: esc(nombreModelo(x.modelo || ''))})}</p>` : ''}
      ${F && F.sinPerfil ? '' : F && !p.id ? `<p class="pie">${di('real.libreCota')}</p>` : `<h3>${di('cotaPunto', {p: esc(p.nombre)})}</h3>${H.grafico(modeloHoy(p))}<p class="pie">${di('cotaPie', {a: num(p.alt_dem)})}${F && F.hoy(p.id).cotas.some(q => q.tope) ? ' ' + di('cotaTope') : ''}</p>`}${F && /^https:/.test(base) ? `<p><a href="${esc(base.replace(/api\/$/, ''))}">${di('real.consola')}</a></p>` : ''}`);
    $('#punto').onchange = e => { S.cambiar({foco: {id: e.target.value}}); centrarFoco(); };
  }

  function radarEn(p, t) {                               // eco de la celda; null si el radar no la ve
    const r = extra.radar, i = Math.floor((r.lat_n - p.lat) / r.step), j = Math.floor((p.lon - r.lon_w) / r.step); if (E.dentro(r.sin_cobertura, p.lon, p.lat) || i < 0 || j < 0 || i >= r.nlat || j >= r.nlon) return null;
    return r.frames[E.datoEn(ejeRadar, t).indice].dbz[i * r.nlon + j] || 0;
  }
  const centrarFoco = () => { const p = foco(); motor.centrar(p.lon, p.lat); pintarSobre(); };
  /** Lo mismo que recibe la pantalla con datos reales, aquí desde el ejemplo. */
  function modeloHoy(p) {
    if (F) return {...F.hoy(p.id), marca: E.ms(S.valor.tiempo.valido_utc)};
    const serie = seriePunto(p);
    return {p, altitud: p.alt_dem, serie, cotas: serie.map(q => ({t: q.t, cota: q.cota})), marca: E.ms(S.valor.tiempo.valido_utc)};
  }

  function pintarCorte() {
    if (!core || enEscenario()) { pone('#corte', ''); return; }
    const {a, b} = S.valor.corte, A = POI.get(a), B = POI.get(b), f = campos(S.valor.tiempo.valido_utc), n = 160, W = 320, H = 130;
    const km = Math.hypot((B.lon - A.lon) * 82, (B.lat - A.lat) * 111.2), q = [...Array(n)].map((_, i) => { const u = i / (n - 1), lon = A.lon + (B.lon - A.lon) * u, lat = A.lat + (B.lat - A.lat) * u; return [altitud(lon, lat), leer(f.cota, lon, lat)]; });
    const lo = Math.floor(Math.min(...q.map(v => Math.min(v[0], v[1] ?? 9999))) / 500) * 500, hi = Math.max(3000, ...q.map(v => v[0])), x = i => 36 + i / (n - 1) * (W - 44), y = z => 8 + (hi - z) / (hi - lo) * (H - 28);
    const suelo = q.map((v, i) => `${x(i).toFixed(1)} ${y(v[0]).toFixed(1)}`).join('L'), hay = q.every(v => v[1] != null) && !(f.tope && f.tope.some(v => v > 0));
    const nieve = hay ? `<path d="M${q.map((v, i) => `${x(i).toFixed(1)} ${y(Math.max(v[0], v[1])).toFixed(1)}`).join('L')}L${q.map((v, i) => `${x(i).toFixed(1)} ${y(v[1]).toFixed(1)}`).reverse().join('L')}Z" fill="url(#ry)"/><path d="M${q.map((v, i) => `${x(i).toFixed(1)} ${y(v[1]).toFixed(1)}`).join('L')}" class="linea"/>` : '';
    pone('#corte', `<h2>${di('corte')}</h2><div class="dos"><label>${di('de')} <select id="ca">${opcionesPoi(a)}</select></label><label>${di('a')} <select id="cb">${opcionesPoi(b)}</select></label></div>
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(`${A.nombre} – ${B.nombre}, ${num(km)} km, ${num(Math.min(...q.map(v => v[0])))}–${num(Math.max(...q.map(v => v[0])))} m`)}">
      ${[1000, 2000, 3000].filter(z => z >= lo && z <= hi).map(z => `<text x="31" y="${y(z) + 4}" class="eje">${z}</text><line x1="36" x2="${W - 8}" y1="${y(z)}" y2="${y(z)}" class="rejilla"/>`).join('')}
      <path d="M36 ${H - 20}L${suelo}L${W - 8} ${H - 20}Z" class="suelo"/>${nieve}<text x="36" y="${H - 4}" class="izq">${esc(A.nombre)}</text><text x="${W - 8}" y="${H - 4}" class="rot">${esc(B.nombre)}, ${num(km)} km</text></svg>
      <p class="pie">${di(hay ? 'cortePie' : 'corteSin')}</p>`);
    $('#ca').onchange = e => S.cambiar({corte: {a: e.target.value, b}}); $('#cb').onchange = e => S.cambiar({corte: {a, b: e.target.value}});
  }

  function pintarTexto() {
    const l = [], t = S.valor.tiempo.valido_utc;
    if (core) {
      const f = campos(t), a = core.avisos[0], est = E.datoEn(CAPAS.estaciones.eje, t).hay;
      if (activa('aviso') && F) { const p = foco(), v = p.id && F.avisos(p.id).lista[0]; l.push(v ? di('real.textoAviso', {n: C.titulo(v), z: v.area, p: p.nombre}) : di('avisoNo')); }
      else if (activa('aviso')) l.push(a ? di('textoAviso', {n: (T().nivel[a.nivel] || a.nivel).toLowerCase(), e: (T().evento[a.evento] || a.evento).toLowerCase(), z: T().ej[a.area] || a.area, v: di('siempre', {a: hora(a.desde), b: hora(a.hasta)})}) : di('avisoNo'));
      if (activa('estaciones')) l.push(di('textoEst', {l: est ? core.obs.map(o => `${o.nombre} ${o.T == null ? di('desc').toLowerCase() : num(o.T, 1) + ' °C'}${o.edad_min > 90 ? ` (${di('viejo')}, ${di('hace', {x: lapso(o.edad_min)})})` : ''}`).join('; ') : di('sinEje').toLowerCase()}));
      for (const [id, campo, un, d] of [['precipitacion', f.precip, 'mm', 1], ['viento', f.racha, 'km/h', 0], ['presion', f.hpa, 'hPa', 0], ['cota', f.cota, 'm', 0]]) if (activa(id)) {
        const v = (campo || []).filter(x => x != null); l.push(di('textoCapa', {c: T().c[id], x: v.length ? di('maxCampo', {v: num(Math.max(...v), d), w: num(v.reduce((s, x) => s + x, 0) / v.length, d), u: un}) + (id === 'precipitacion' ? ', ' + situacion(id) : '') : situacion(id)}));
      }
      if (activa('radar')) { const r = E.datoEn(ejeRadar, t); l.push(di('textoCapa', {c: T().c.radar, x: r.hay ? di('maxCampo', {v: Math.max(...extra.radar.frames[r.indice].dbz), w: num(extra.radar.frames[r.indice].dbz.reduce((s, v) => s + v, 0) / extra.radar.frames[r.indice].dbz.length), u: 'dBZ'}) : frase(r)})); }
      if (activa('sin_cobertura')) l.push(di('textoSin'));
    }
    $('#texto div').innerHTML = `<ul>${l.map(x => `<li>${esc(x)}</li>`).join('')}</ul>`;
  }

  function pintarHoy() {
    if (!core) { $('#hoy').innerHTML = ''; return; }
    if (F) {
      const p = S.valor.foco.id ? foco() : cercano(), d = F.hoy(p.id), abiertos = $$('#hoy details').map(e => e.open);
      pone('#hoy', C.html(core, d, {opciones: opcionesPoi(p.id), copia: !/^https?:/.test(base), acciones: `<button class="principal" id="ver-mapa">${di('verMapa')}</button>`}));
      $$('#hoy details').forEach((e, i) => { e.open = !!abiertos[i]; }); $('#punto-hoy').onchange = e => { S.cambiar({foco: {id: e.target.value}}); centrarFoco(); };
      const mal = d.serie.find(s => s.fase !== 'seco' && PASOS.some(q => q.t === s.t)) || {};
      $('#ver-mapa').onclick = () => { pantalla('mapa'); const t = mal.t || (PASOS.find(q => q.naturaleza === 'pronostico') || PASOS[0]).t; S.cambiar({foco: {id: p.id}, vista: 'nieve', capas: conVista('nieve'), tiempo: {valido_utc: t}}); motor.centrar(p.lon, p.lat, .8); caja.focus(); };
      return;
    }
    const p = S.valor.foco.id ? foco() : cercano(), o = OBS.get(p.id), m = modeloHoy(p), r = E.resumen(m.serie, p.alt_dem);
    $('#hoy').innerHTML = H.html({...m, opciones: opcionesPoi(p.id), avisos: avisoHtml(p), origen: di('ejecucion', {m: esc(MODELO), h: RUN}) + '.',
      medido: o && o.T != null ? {T: o.T, viento: o.viento, edad: o.edad_min, viejo: o.edad_min > 90} : null, sinMedida: o ? 'estNoDa' : 'sinEstacion',
      acciones: `<button class="principal" id="ver-mapa">${di('verMapa')}</button>`});
    $('#punto-hoy').onchange = e => { S.cambiar({foco: {id: e.target.value}}); centrarFoco(); };
    $('#ver-mapa').onclick = () => { pantalla('mapa'); S.cambiar({vista: 'nieve', capas: conVista('nieve'), ...(r.nieva ? {tiempo: {valido_utc: m.serie[r.fases.indexOf('nieve')].t}} : {})}); const q = foco(); motor.centrar(q.lon, q.lat, .8); caja.focus(); };
  }

  // ── Línea de tiempo ─────────────────────────────────────────────────────────────────────────────────────────
  let reloj = 0, leido = '', vistaVista = '';
  function pintarTiempo() {
    const i = paso(), p = PASOS[i], q = core && foco(), corteEn = PASOS.findIndex(x => x.naturaleza === 'pronostico'), b = $('#barra');
    if (!p) return;
    document.body.classList.toggle('en-escenario', enEscenario());
    b.innerHTML = PASOS.map((x, j) => {
      const h = hora(x.t), cambia = k => k > corteEn && PASOS[k] && hora(PASOS[k].t) < hora(PASOS[k - 1].t), nuevo = j === corteEn ? !cambia(j + 1) : cambia(j); let marca = '';
      if (q && x.naturaleza === 'pronostico') { const w = valores(q, x.t), v = w.precip, k = caduco() ? 'desconocido' : w.fase; marca = k === 'seco' ? '' : `<u class="${k}" data-r="${Math.min(16, 5 + Math.sqrt(v || 0) * 4).toFixed(0)}"></u>`; }
      return `<span class="p ${x.naturaleza} ${j === i ? 'es' : ''} ${j === corteEn ? 'corte' : ''}" data-i="${j}">${nuevo ? `<s>${dia(x.t)}</s>` : ''}${marca}<time>${x.naturaleza === 'pronostico' ? h.slice(0, 2) : h}</time></span>`;
    }).join('');
    $$('#barra u[data-r]').forEach(e => e.style.setProperty('--r', e.dataset.r + 'px'));        // por CSSOM: una política de contenido estricta no admite estilos en el HTML
    const cual = {d: dia(p.t, true), h: hora(p.t), m: nombreModelo(MODELO), z: E.desfase(p.t)};
    const mixto = core && PREVISTAS.some(id => activa(id) && conDato(id)), hayMedida = core && (!F && conDato('radar') || conDato('estaciones'));
    const hayPrevision = core && PREVISTAS.some(conDato), vacio = p.naturaleza === 'observado' ? !hayMedida : p.naturaleza === 'pronostico' && !hayPrevision;
    const dice = p.naturaleza === 'observado' ? di(!hayMedida ? 'leeNada' : F ? 'real.leeAhora' : mixto ? 'leeMixto' : 'leeAhora', cual) : p.naturaleza === 'pronostico' ? di(hayPrevision ? 'leePro' : 'leeNada', cual) : di('leeHueco', cual);
    $('#ahora-dice').innerHTML = `<b class="reloj">${hora(p.t)}</b><span>${vacio ? sello('desconocido') : sello(p.naturaleza) + (p.naturaleza === 'observado' && mixto ? ' ' + sello('pronostico') : '')}<small class="solo-ancho">${esc(dice)} (${cual.z})</small><small class="solo-movil">${dia(p.t)}, ${cual.z}${p.naturaleza === 'pronostico' ? ', ' + origen() : ''}</small></span>`;
    document.body.classList.toggle('en-transicion', !!entre); if (entre) pintarEntre(); else $('#cabezal')?.remove();
    b.setAttribute('aria-valuemax', PASOS.length - 1); b.setAttribute('aria-valuenow', i);
    leido = `${E.local(p.t, idioma, {day: 'numeric', month: 'long'})}, ${hora(p.t)}. ${T().n[vacio ? 'desconocido' : p.naturaleza]}`;
    b.setAttribute('aria-valuetext', `${E.local(p.t, idioma, {day: 'numeric', month: 'long'})}, ${hora(p.t)}, ${cual.z}. ${dice}` + (p.naturaleza === 'pronostico' ? `, ${F ? di('real.ejecucion', {m: cual.m, h: hora(AHORA)}) : di('ejecucion', {m: cual.m, h: RUN})}` : ''));
    const activo = $('#vistas [aria-pressed=true]'); if (activo && vistaVista !== S.valor.vista && $('#vistas').clientWidth) { vistaVista = S.valor.vista; $('#vistas').scrollLeft = activo.offsetLeft - $('#vistas').offsetLeft - ($('#vistas').clientWidth - activo.offsetWidth) / 2; }
    const es = b.querySelector('.es'); if (es && b.scrollWidth > b.clientWidth) b.scrollLeft = es.offsetLeft - b.clientWidth / 2;
    $('#antes').disabled = i === 0; $('#despues').disabled = i === PASOS.length - 1;
    $('#reproducir').innerHTML = `<span class="solo-ancho">${di(reloj ? 'pausa' : 'reproducir')}</span><span class="solo-movil" aria-hidden="true">${reloj ? '❚❚' : '▶'}</span>`; $('#reproducir').setAttribute('aria-label', di(reloj ? 'pausa' : 'reproducir'));
  }
  /** Mientras dura la transición: sello propio, las dos horas de las que sale y una aguja entre ellas. El panel sigue en la hora válida. */
  function pintarEntre() {
    document.body.classList.add('en-transicion');
    const v = {a: hora(entre.a), b: hora(entre.b)}, i = paso(), a = $(`.p[data-i="${i}"]`), b = $(`.p[data-i="${i + 1}"]`); let q = $('#cabezal');
    if (!q) { q = document.createElement('i'); q.id = 'cabezal'; $('#barra').append(q); } q.style.left = a.offsetLeft + a.offsetWidth / 2 + (b.offsetLeft - a.offsetLeft + (b.offsetWidth - a.offsetWidth) / 2) * entre.f + 'px';
    if (!$('#ahora-dice .interpolado')) $('#ahora-dice').innerHTML = `<b class="reloj entre">${v.a}</b><span>${sello('interpolado')}<small class="solo-ancho">${di('leeEntre', v)}</small><small class="solo-movil">${v.a} → ${v.b}. ${di('noDato')}</small></span>`;
  }
  const parar = () => { clearTimeout(reloj); cancelAnimationFrame(cuadro); reloj = cuadro = 0; const habia = entre; entre = null; if (habia) todo(); else pintarTiempo(); if (core && !enEscenario()) anunciar(`${di('pausa')}. ${leido}`); };
  let cuadro = 0, sigue = null, propio = false;
  const avanzar = n => { propio = true; irA(n); propio = false; };
  /** Si alguien toca la hora o la vista durante la reproducción, se para. Si toca las capas, la transición se corta y se vuelve a decidir con las nuevas. */
  let espera = 0;
  /** Un cambio hecho por la persona se anuncia una vez, con hora y naturaleza. Durante la reproducción no se lee cada paso. */
  function anunciar(t) { clearTimeout(espera); espera = setTimeout(() => { $('#anuncio').textContent = t; }, 250); }
  function alCambiar(_, parcial) {
    if (reloj && !propio && (parcial.tiempo || parcial.vista)) { clearTimeout(reloj); cancelAnimationFrame(cuadro); reloj = 0; entre = null; }
    else if (entre && parcial.capas) { cancelAnimationFrame(cuadro); entre = null; reloj = setTimeout(sigue, 700); }
    todo();
    const enHoy = document.body.dataset.pantalla === 'hoy' && angosto.matches;
    if (enHoy) { if (parcial.foco && $('.respuesta')) anunciar($('.respuesta').textContent); }          // solo lo que está en pantalla
    else if (!reloj && core && !enEscenario() && document.activeElement !== $('#barra') && (parcial.tiempo || parcial.foco || parcial.vista || parcial.cortar != null)) anunciar([parcial.vista && di(parcial.vista), parcial.foco && foco().nombre, parcial.cortar != null && di(parcial.cortar ? 'cortado' : 'sinCortar'), leido].filter(Boolean).join('. '));
    else if (parcial.vista || parcial.escenario) anunciar(di('esc.' + S.valor.escenario + '.nombre') + '. ' + T().n.escenario);
  }
  /** Observado: fotogramas medidos, uno tras otro y con sus huecos. Pronóstico: cada hora se detiene y entre dos horas hay una
      transición dibujada, solo si las capas a la vista tienen dato en las dos. Con movimiento reducido, sin transición. */
  function reproducir() {
    if (reloj) return parar();
    if (E.siguiente(PASOS, paso()) == null) irA(PASOS.findIndex(p => (p.naturaleza === 'pronostico') === (PASOS[paso()].naturaleza === 'pronostico')));
    sigue = () => {
      const i = paso(), n = E.siguiente(PASOS, i); if (n == null) return parar();
      const previstas = S.valor.capas.filter(c => c.visible && PREVISTAS.includes(c.id)).map(c => c.id), con = k => { const f = campos(PASOS[k].t); return previstas.every(id => { const v = {precipitacion: f.precip, viento: f.racha, presion: f.hpa, cota: f.cota}[id]; return v && v.some(x => x != null); }); };
      if (quieto || PASOS[i].naturaleza !== 'pronostico' || !previstas.length || !con(i) || !con(n)) { avanzar(n); reloj = setTimeout(sigue, 800); return; }
      const ini = performance.now(), paso1 = ya => {
        const f = (ya - ini) / 1400; if (!reloj) return;
        if (f >= 1) { entre = null; avanzar(n); reloj = setTimeout(sigue, 700); return; }
        if (caso === 'ejecucion_tarde') avisar('ejecucion', 'masReciente', {h: '12', v: RUN});      // se avisa y se sigue con la misma ejecución: no se empalman
        entre = {a: PASOS[i].t, b: PASOS[n].t, f: Math.max(f, 0)}; pintarEntre(); motor.tresD ? motor.datos(datosMapa()) : pintarSobre(); cuadro = requestAnimationFrame(paso1);
      };
      cuadro = requestAnimationFrame(paso1);
    };
    reloj = setTimeout(sigue, 500); pintarTiempo();
  }

  // ── Controles ───────────────────────────────────────────────────────────────────────────────────────────────
  function avisar(id, clave, v = {}, boton) {              // solo se escribe si cambia: es un role=alert
    avisos.set(id, [clave, v, boton]); const t = di(clave, v);
    let n = document.getElementById('a-' + id); if (!n) { n = document.createElement('p'); n.id = 'a-' + id; $('#avisos-estado').append(n); }
    if (n.dataset.dicho === t) return; n.dataset.dicho = t;
    n.textContent = t; if (boton) { const b = document.createElement('button'); b.textContent = di('reintentar'); b.onclick = boton; n.append(' ', b); }
  }
  const quitarAviso = id => { avisos.delete(id); document.getElementById('a-' + id)?.remove(); };
  function pantalla(p) { const antes = document.body.dataset.pantalla; document.body.dataset.pantalla = p; if (F && antes === 'hoy' && p !== 'hoy') todo(); $$('#abajo button').forEach(b => b.setAttribute('aria-current', b.dataset.p === p)); medir(); scrollTo(0, 0); }
  /** Mandos de la maqueta. La exageración se declara siempre como lo que es. */
  function norte() {
    const n = $('#norte'); if (!n || !motor.tresD) return; const g = Math.round(motor.camara.rumbo) % 360; if (n.dataset.g === String(g)) return; n.dataset.g = g;
    n.firstChild.style.transform = `rotate(${-g}deg)`; n.setAttribute('aria-label', di('miraAl', {r: T().rumbos[Math.round(g / 45) % 8]}));
  }
  function pintar3d() {
    const si = !!motor.tresD, c = S.valor.camara3d; $('#tres').setAttribute('aria-pressed', si); $('#tres').textContent = '3D'; $('#tres').setAttribute('aria-label', di('verMaqueta')); $('#mandos3d').hidden = $('#exagera-dice').hidden = !si; $('#mapa').classList.toggle('en-3d', si); if (!si) return;
    $('#exagera').value = String(c.exageracion); $('#exagera-dice').innerHTML = `<b id="norte" role="img"><i>↑</i> N</b> ${c.exageracion === 1 ? di('sinExagerar') : di('exageracion', {n: num(c.exageracion, c.exageracion % 1 ? 1 : 0)}).replace(/\)(\..*)$/, ')<span class="solo-ancho">$1</span>')}`; norte();
    $('#cortar').checked = !!S.valor.cortar; $('#cortar').closest('label').hidden = enEscenario();
  }
  /** Repinta solo si cambia: rehacer lo mismo quita el foco y la posición de lectura. */
  const puesto = new Map(), pone = (s, html) => { const e = $(s); if (puesto.get(s) === html && e.childNodes.length) return; puesto.set(s, html); e.innerHTML = html; };
  function rotulos() {
    document.documentElement.lang = idioma;
    $$('[data-t]').forEach(e => { e.textContent = di(real && e.dataset.t === 'ejemplo' ? enEscenario() ? 'real.cartelEsc' : 'real.cartelMapa' : e.dataset.t); }); $$('[data-ta]').forEach(e => e.setAttribute('aria-label', di(e.dataset.ta)));
    $('#idioma').textContent = idioma === 'es' ? 'EN' : 'ES'; $('#idioma').lang = idioma === 'es' ? 'en' : 'es'; $('#idioma').setAttribute('aria-label', idioma === 'es' ? 'Switch to English' : 'Cambiar a español');
    pone('#vistas', Object.keys(VISTAS).filter(v => VISTAS[v]).map(v => `<button id="v-${v}" data-v="${v}" aria-pressed="${S.valor.vista === v}" ${core ? '' : 'disabled'}>${di(v)}</button>`).join(''));
    for (const [id, x] of [...avisos]) avisar(id, ...x);
    if (F) {
      $('#calculo').innerHTML = enEscenario() ? '' : di('real.calculado', {x: di('hace', {x: lapso(F.edad())})}) + (/^https?:/.test(base) ? '' : ' ' + di('real.captura')); $('#atribuciones').innerHTML = C.fuentes(core); if (caduco()) avisar('antiguo', 'real.mapaAntiguo', {x: lapso(F.edad())}); else quitarAviso('antiguo');
    }
    if (!core) avisar('carga', falloReal || 'errorCarga', {}, () => location.reload());
    if (caso === 'ejecucion') avisar('ejecucion', 'masReciente', {h: '12', v: RUN});
  }
  /** Repintar no puede quitar el foco del teclado: si el control se ha rehecho, vuelve a él. */
  let animado = 0;
  /** El temporizador de las líneas solo existe mientras se mueven. */
  function animar() {
    const si = moviendo && enEscenario();
    if (si && !animado) animado = setInterval(() => { if (!document.hidden) { avance = (avance + 2) % 100; pintarSobre(); } }, 60);
    else if (!si && animado) { clearInterval(animado); animado = 0; }
  }
  function todo() {
    animar();
    const con = document.activeElement && document.activeElement.id;
    rotulos(); pintarHoy(); if (document.body.dataset.pantalla === 'hoy' && angosto.matches && F) return vuelve(con);     // en el móvil, «Hoy» no espera al mapa
    pintarCapas(); pintarInspector(); pintarCorte(); pintarTexto(); pintarTiempo();
    pone('#oficial', enEscenario() ? `<p class="esquema">${sello('escenario')} ${di('esc.aviso')}</p>` : core && activa('aviso') ? plegable('aviso', resumenAviso(), avisoHtml()) : ''); pintar3d();
    if (motor.tresD) { const q = S.valor.corte; motor.cortar(core && S.valor.cortar && !enEscenario() ? {a: POI.get(q.a), b: POI.get(q.b)} : null); motor.datos(datosMapa()); } pintarSobre();
    vuelve(con);
  }
  function vuelve(con) { if (con && document.activeElement.id !== con) { const e = document.getElementById(con); if (e) e.focus({preventScroll: true}); } }
  function medir() { const r = caja.getBoundingClientRect(); if (!r.width) return; ancho = r.width; alto = r.height; motor.medir(ancho, alto); pintarSobre(); }

  $('#vistas').onclick = e => { const v = e.target.closest('[data-v]:not(:disabled)'); if (v) { if (reloj) parar(); const n = v.dataset.v, antes = enEscenario(), prevista = VISTAS[n].some(id => PREVISTAS.includes(id)) && PASOS[paso()].naturaleza !== 'pronostico'; S.cambiar({vista: n, capas: conVista(n), ...(prevista ? {tiempo: {valido_utc: PASOS.find(p => p.naturaleza === 'pronostico').t}} : n === 'ahora' && PASOS[paso()].naturaleza === 'pronostico' ? {tiempo: {valido_utc: AHORA}} : {})}); $(`[data-v=${v.dataset.v}]`).focus(); if (antes || enEscenario()) encuadrar(); } };
  $('#capas').onchange = e => { const id = e.target.id.slice(2); S.cambiar({capas: S.valor.capas.map(c => c.id === id ? {...c, visible: e.target.checked} : c)}); $('#c-' + id).focus(); };
  $('#idioma').onclick = () => { idioma = idioma === 'es' ? 'en' : 'es'; window.VNextIdioma(idioma); clearTimeout(espera); $('#anuncio').textContent = ''; todo(); };
  for (const b of $$('.enlace')) b.onclick = async e => { const u = location.href.split('#')[0] + '#' + E.aEnlace(S.valor); try { await navigator.clipboard.writeText(u); e.target.textContent = di('copiado'); anunciar(di('copiado')); } catch (_) { location.hash = E.aEnlace(S.valor); anunciar(di('enBarra')); } };
  $('#mapa').addEventListener('toggle', e => { const k = e.target.dataset && e.target.dataset.pliega; if (k) { abierto[k] = e.target.open; if (e.target.open) $$('#mapa details[data-pliega]').forEach(d => { if (d !== e.target) d.open = false; }); pintarSobre(); } }, true);
  $('#centra').onclick = centrarFoco;
  $('#vistas').addEventListener('focusin', e => { const v = $('#vistas'), b = e.target; if (!b.matches(':focus-visible')) return; v.scrollLeft = b.offsetLeft - v.offsetLeft - (v.clientWidth - b.offsetWidth) / 2; });        // con el teclado, la pestaña enfocada entera a la vista; con el puntero no se mueve, o se perdería el clic
  const sigueBarra = () => { const b = $('#barra'); b.classList.toggle('sigue', b.scrollLeft + b.clientWidth < b.scrollWidth - 4); }; $('#barra').addEventListener('scroll', sigueBarra); new ResizeObserver(sigueBarra).observe($('#barra'));
  $('#zoom').onclick = e => e.target.dataset.z && motor.zoom(+e.target.dataset.z);
  $('#tres').onclick = () => { $('#mandos3d').open = !angosto.matches; return relieve(!motor.tresD); };
  $('#mandos3d').onclick = e => { const b = e.target.closest('[data-g]'); if (b) { const [r, i] = b.dataset.g.split(',').map(Number); motor.girar(r, i); S.valor.camara3d = {...S.valor.camara3d, rumbo: motor.camara.rumbo, inclinacion: motor.camara.inclinacion}; } };
  $('#exagera').onchange = e => { motor.exagerar(+e.target.value); S.cambiar({camara3d: {...S.valor.camara3d, exageracion: +e.target.value, rumbo: motor.camara.rumbo, inclinacion: motor.camara.inclinacion}}); };
  $('#cortar').onchange = e => { S.cambiar({cortar: e.target.checked}); encuadrar(); };
  // Las líneas del escenario avanzan solo si se admite movimiento; las flechas ya dicen el sentido
  $('#barra').onclick = e => { const p = e.target.closest('.p'); if (p) { if (reloj) parar(); irA(+p.dataset.i); } };
  $('#antes').onclick = () => irA(Math.max(0, paso() - 1)); $('#despues').onclick = () => irA(Math.min(PASOS.length - 1, paso() + 1)); $('#reproducir').onclick = reproducir;
  $('#barra').onkeydown = e => { const n = {ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1}[e.key]; if (n) irA(Math.min(PASOS.length - 1, Math.max(0, paso() + n))); else if (e.key === 'Home') irA(0); else if (e.key === 'End') irA(PASOS.length - 1); else if (e.key === ' ') reproducir(); else return; e.preventDefault(); };
  caja.onkeydown = e => { if (e.target !== caja) return; const d = {ArrowLeft: [-70, 0], ArrowRight: [70, 0], ArrowUp: [0, -70], ArrowDown: [0, 70]}[e.key]; if (d && e.shiftKey && motor.tresD) motor.girar(d[0] * .2, d[1] * -.08); else if (d) motor.desplazar(...d); else if (e.key === '+') motor.zoom(1.4); else if (e.key === '-') motor.zoom(.714); else return; e.preventDefault(); };
  $('#abajo').onclick = e => e.target.dataset.p && pantalla(e.target.dataset.p);
  S.escuchar(alCambiar);
  // Las edades avanzan solas, y al pasar el límite el mapa deja de pintar el cálculo
  if (F) setInterval(() => { if (reloj || document.hidden || !caduco() && document.activeElement?.tagName === 'SELECT') return; core.obs = F.medidas(); OBS.clear(); for (const o of core.obs) OBS.set(o.id, o); todo(); }, 6e4);

  const estrecho = angosto.matches; document.body.classList.toggle('sin-datos', !core);
  angosto.addEventListener('change', e => { if (!e.matches) pantalla('mapa'); todo(); });
  window.VNextTipos(); if (estrecho && core) document.body.dataset.pantalla = 'hoy'; todo(); pantalla(estrecho && core ? 'hoy' : 'mapa'); new ResizeObserver(medir).observe(caja);
  if (estrecho && core) { const p = foco(); motor.centrar(p.lon, p.lat, .8); }
  relieveListo.then(bien => { if (!bien) avisar('relieve', 'errorRelieve'); if (motor.tresD) motor.relieveNuevo(); motor.desplazar(0, 0); });
  await motor.listo; pintarSobre();
  // El mapa se prepara en un rato libre después de pintar «Hoy», para que abrirlo no cueste
  if (F && estrecho) (window.requestIdleCallback || (f => setTimeout(f, 600)))(() => { campos(PASOS.at(-1).t); });
  if (new URLSearchParams(location.search).has('3d')) await $('#tres').onclick();
  window.VNext = {estado: S, get motor() { return motor; }, relieve, campos: camposVistos, get entre() { return entre; }, pasos: PASOS, quieto, get reproduciendo() { return !!reloj; }, base_ms: Math.round(performance.now() - tMotor)};
  document.documentElement.dataset.motor = motor.nombre; document.documentElement.dataset.listo = quiere === 'maplibre' && motor.nombre === 'maplibre' ? 'maplibre' : 'lienzo';
})();
