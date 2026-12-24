(async function () {
  'use strict';
  const E = window.VNextEstado, D = window.VNextCapas, $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
  const caso = new URLSearchParams(location.search).get('caso'), quiere = new URLSearchParams(location.search).get('motor');
  const quieto = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const esc = s => String(s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  let idioma = 'es';
  const T = () => window.VNextTextos[idioma];
  const di = (clave, v = {}) => clave.split('.').reduce((o, k) => o[k], T()).replace(/\{(\w+)\}/g, (_, k) => v[k] ?? '');
  const num = (v, d = 0) => new Intl.NumberFormat(idioma === 'en' ? 'en-GB' : 'es-ES', {minimumFractionDigits: d, maximumFractionDigits: d}).format(v).replace('-', '−');
  const hora = t => E.hora(t, idioma), dia = (t, largo) => E.local(t, idioma, {weekday: largo ? 'long' : 'short', day: 'numeric'});
  const lapso = m => m < 120 ? di('min', {n: m}) : di('horas', {n: num(Math.round(m / 60))});

  // ── Datos: una sola generación, con el cargador del producto ────────────────────────────────────────────────
  const imagen = await new Promise(ok => {
    const i = new Image(); i.onload = () => ok(i); i.src = caso === 'relieve' ? 'datos/no-existe.webp' : 'datos/relieve.webp';
    i.onerror = () => { const c = document.createElement('canvas'); c.width = 1952; c.height = 1226; const x = c.getContext('2d'); x.fillStyle = '#22312f'; x.fillRect(0, 0, 1952, 1226); ok(Object.assign(c, {naturalWidth: 1952, naturalHeight: 1226, falta: true, src: c.toDataURL()})); };
  });
  const BOX = {lat_s: 42.24, lat_n: 42.86, lon_w: .98, lon_e: 2.32};
  let core = null, grid = null, extra = null, dem = null, alturas = null;
  try {
    if (caso === 'error') throw new Error('caso de prueba');
    const paquete = await window.meteoLoadDomain('pirineo', ['core', 'dem', 'grid'], 'datos/api/');
    ({core, dem, grid} = paquete.parts);
    const r = await fetch('datos/extras.json'); if (!r.ok) throw new Error('HTTP ' + r.status); extra = await r.json();
    alturas = new Uint16Array(Uint8Array.from(atob(dem.data), c => c.charCodeAt(0)).buffer);
  } catch (_) { core = null; }
  if (core && caso === 'desconocido') {
    for (const k in grid.fields) grid.fields[k] = grid.fields[k].map(f => f.map(() => null));
    core.obs.forEach(o => { o.T = o.HR = o.viento = null; }); core.avisos = []; extra.cota.m = extra.cota.m.map(f => f.map(() => null));
    extra.radar.frames = []; extra.radar.huecos = []; extra.presion.hpa = extra.presion.hpa.map(f => f.map(() => null));
  }
  const ejeModelo = core ? grid.time.map(E.utc) : [], ejeCota = core ? extra.cota.time.map(E.utc) : [];
  const ejeRadar = core ? extra.radar.frames.map(f => f.t) : [];
  const AHORA = core ? core.issued : '2026-11-29T17:00:00Z', RUN = core ? extra.ejecucion_utc.slice(11, 13) : '', MODELO = core ? core.modelo_nombre[core.modelos[0]] : '';
  const PASOS = E.pasos(caso === 'desconocido' ? [AHORA] : ejeRadar, core ? extra.radar.huecos : [], ejeModelo);
  const POI = new Map((core ? core.pois : []).map(p => [p.id, p])), OBS = new Map((core ? core.obs : []).map(o => [o.id, o]));

  const CAPAS = {
    aviso: {naturaleza: 'aviso_oficial'}, estaciones: {naturaleza: 'observado', eje: [AHORA]}, radar: {naturaleza: 'observado', eje: ejeRadar},
    sin_cobertura: {naturaleza: 'desconocido'}, precipitacion: {naturaleza: 'pronostico', eje: ejeModelo},
    viento: {naturaleza: 'pronostico', eje: ejeModelo}, presion: {naturaleza: 'pronostico', eje: ejeModelo}, cota: {naturaleza: 'diagnostico', eje: ejeCota}
  };
  const DE_AREA = ['radar', 'precipitacion', 'viento', 'presion', 'cota'], PREVISTAS = ['precipitacion', 'viento', 'presion', 'cota'];
  const VISTAS = {ahora: ['aviso', 'estaciones', 'radar', 'sin_cobertura'], prevision: ['aviso', 'precipitacion', 'viento'], atmosfera: ['viento', 'presion'],
    terreno: ['estaciones'], nieve: ['aviso', 'cota', 'precipitacion'], forense: null, sepi: null};
  const conVista = v => Object.keys(CAPAS).map(id => ({id, visible: VISTAS[v].includes(id)}));

  const enlace = E.deEnlace(location.hash.slice(1));
  const enCaja = q => q && q.lon > BOX.lon_w && q.lon < BOX.lon_e && q.lat > BOX.lat_s && q.lat < BOX.lat_n;
  const inicio = {version: '0.1', territorio: 'pirineo', vista: 'ahora', foco: POI.has(enlace.foco) ? {id: enlace.foco} : enCaja(enlace.punto) ? enlace.punto : {id: 'font_romeu'},
    corte: {a: 'andorra_vella', b: 'font_romeu'}, tiempo: {valido_utc: AHORA}, capas: conVista('ahora')};
  if (PASOS.some(p => p.t === enlace.tiempo)) inicio.tiempo.valido_utc = enlace.tiempo;
  const pedidas = (enlace.capas || '').split(',').filter(id => CAPAS[id]);
  if (pedidas.length) inicio.capas = Object.keys(CAPAS).map(id => ({id, visible: pedidas.includes(id)}));
  if (enlace.corte) { const [a, b] = enlace.corte.split('~'); if (POI.has(a) && POI.has(b)) inicio.corte = {a, b}; }
  const S = E.almacen(inicio);
  const paso = () => Math.max(0, PASOS.findIndex(p => p.t === S.valor.tiempo.valido_utc));
  const activa = id => S.valor.capas.some(c => c.id === id && c.visible);
  const irA = i => S.cambiar({tiempo: {valido_utc: PASOS[i].t}});

  function altitud(lon, lat) {
    const i = Math.round((dem.lat_n - lat) / dem.step), j = Math.round((lon - dem.lon_w) / dem.step);
    return i < 0 || j < 0 || i >= dem.nlat || j >= dem.nlon ? NaN : alturas[i * dem.nlon + j];
  }
  const leer = (campo, lon, lat) => campo ? E.enRejilla(grid.lats, grid.lons, campo, lon, lat) : null;
  function campos(t) {
    const m = E.datoEn(ejeModelo, t), c = E.datoEn(ejeCota, t), f = n => m.hay ? grid.fields[n][m.indice] : null;
    return {lats: grid.lats, lons: grid.lons, leer, altitud, fase: E.fase, precip: f('precipitation'), racha: f('wind_gusts_10m'), temp: f('temperature_2m'),
      dir: m.hay ? extra.viento_dir.grados[m.indice] : null, hpa: m.hay ? extra.presion.hpa[m.indice] : null, cota: c.hay ? extra.cota.m[c.indice] : null};
  }
  const seriePunto = p => ejeModelo.filter(t => E.ms(t) >= E.ms(AHORA)).map(t => {
    const d = campos(t); return {t, precip: leer(d.precip, p.lon, p.lat), racha: leer(d.racha, p.lon, p.lat), cota: leer(d.cota, p.lon, p.lat)};
  });
  const foco = () => {
    const f = S.valor.foco; if (f.id && POI.has(f.id)) return POI.get(f.id);
    let cerca = null, mejor = 9; for (const p of POI.values()) { const x = Math.hypot((p.lon - f.lon) * .74, p.lat - f.lat); if (x < mejor) { mejor = x; cerca = p; } }
    return {lon: f.lon, lat: f.lat, nombre: di('cerca', {p: cerca.nombre}), alt_dem: altitud(f.lon, f.lat)};
  };

  // ── Mapa ────────────────────────────────────────────────────────────────────────────────────────────────────
  const caja = $('#mapa'), sobre = $('#sobre'), g = sobre.getContext('2d');
  let ancho = 1, alto = 1, motor = null, tMotor = performance.now();
  const opciones = {caja, imagen, box: BOX, alMover: pintarSobre, alPulsar: (lon, lat) => core && !Number.isNaN(altitud(lon, lat)) && S.cambiar({foco: {lon, lat}})};
  if (quiere === 'maplibre') await window.VNextMotores.cargarMaplibre().catch(() => {});
  if (quiere === 'maplibre' && window.maplibregl) try { motor = window.VNextMotores.maplibre(opciones); } catch (_) { motor = null; }
  if (!motor) { motor = window.VNextMotores.lienzo(opciones); if (quiere === 'maplibre') avisar('webgl', 'sinWebgl'); }

  function pintarSobre() {
    if (!motor) return;
    const d = Math.min(devicePixelRatio || 1, 2);
    if (sobre.width !== Math.round(ancho * d) || sobre.height !== Math.round(alto * d)) { sobre.width = Math.round(ancho * d); sobre.height = Math.round(alto * d); }
    g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, ancho, alto);
    if (core) {
      const t = S.valor.tiempo.valido_utc, f = campos(t);
      if (activa('cota') && f.cota) D.cota(g, motor, f, ancho, alto);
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

  /** Rótulos en HTML, nunca dentro del lienzo: tamaño legible, foco de teclado y sin solaparse. */
  let nodos = new Map();
  function marcas() {
    if (!core) return;
    const t = S.valor.tiempo.valido_utc, est = activa('estaciones'), obs = E.datoEn(CAPAS.estaciones.eje, t).hay, k = motor.escala(), puestos = [];
    const orden = [...POI.values()].map(p => ({p, o: est && OBS.get(p.id), f: S.valor.foco.id === p.id}))
      .map(x => ({...x, n: x.f ? 0 : x.o ? 1 : x.p.tipo === 'estacion' ? 2 : x.p.tipo === 'pueblo' ? 3 : 4}))
      .filter(x => x.n < 3 || k > (x.n === 3 ? .62 : .9)).sort((a, b) => a.n - b.n);
    const vivos = new Set(), estorban = $$('#mapa .suelto').filter(e => e.offsetWidth).map(e => [e.offsetLeft, e.offsetTop, e.offsetLeft + e.offsetWidth, e.offsetTop + e.offsetHeight]);
    for (const {p, o, f} of orden) {
      const [x, y] = motor.proyectar(p.lon, p.lat); if (x < 6 || y < 6 || x > ancho - 6 || y > alto - 6) continue;
      const w = Math.max(p.nombre.length * 7.2, o ? 62 : 0) + 8, a = [x - w / 2, y - (o ? 17 : 9), x + w / 2, y + (o ? 34 : 26)];
      if (!f && (a[0] < 0 || a[2] > ancho || a[3] > alto)) continue;
      if ([...puestos, ...estorban].some(b => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1])) { if (!f) continue; }
      puestos.push(a); vivos.add(p.id);
      let b = nodos.get(p.id);
      if (!b) { b = document.createElement('button'); b.type = 'button'; b.onclick = () => S.cambiar({foco: {id: p.id}}); $('#marcas').append(b); nodos.set(p.id, b); }
      const clase = ['m', p.tipo, o && 'est', o && (!obs || o.T == null) && 'fuera', o && obs && o.edad_min > 90 && 'viejo', f && 'foco'].filter(Boolean).join(' ');
      const valor = o ? (obs && o.T != null ? num(o.T, 1) + '°' : '?') : '', firma = clase + valor + idioma;
      if (b.dataset.f !== firma) {
        b.dataset.f = firma; b.className = clase; b.innerHTML = (o ? `<b>${valor}</b>` : '<i></i>') + `<span>${esc(p.nombre)}</span>`;
        b.setAttribute('aria-label', `${p.nombre}, ${num(p.alt_dem)} m` + (o ? `. ${T().n[obs && o.T != null ? 'observado' : 'desconocido']}${obs && o.T != null ? ': ' + num(o.T, 1) + ' °C, ' + di('hace', {x: lapso(o.edad_min)}) : ''}` : ''));
      }
      b.style.transform = `translate(${Math.round(x)}px,${Math.round(y)}px) translate(-50%,-${o ? 17 : 6}px)`;
    }
    for (const [id, b] of nodos) if (!vivos.has(id)) { b.remove(); nodos.delete(id); }
    let r = $('#reticula'); const f = S.valor.foco;
    if (!f.id) { if (!r) { r = document.createElement('i'); r.id = 'reticula'; $('#marcas').append(r); } const [x, y] = motor.proyectar(f.lon, f.lat); r.style.transform = `translate(${x}px,${y}px)`; } else if (r) r.remove();
  }

  // ── Paneles ─────────────────────────────────────────────────────────────────────────────────────────────────
  const sello = n => `<em class="sello ${n}"><i></i>${T().n[n]}</em>`;
  const frase = (r, vacio) => r.hay ? di('exacto', {h: hora(S.valor.tiempo.valido_utc)}) : r.proxima ? di('faltaHora', {h: hora(r.proxima), m: lapso(r.minutos)}) : di(vacio || 'sinEje');
  function lectura(id) {                       // {hay, proxima, minutos} contando como ausente un campo entero sin valores
    if (id === 'aviso') return {hay: !!core.avisos.length}; if (id === 'sin_cobertura') return {hay: true};
    const t = S.valor.tiempo.valido_utc, x = E.datoEn(CAPAS[id].eje, t), f = campos(t);
    const v = {precipitacion: f.precip, viento: f.racha, presion: f.hpa, cota: f.cota, estaciones: core.obs.map(o => o.T)}[id];
    return x.hay && v && v.every(q => q == null) ? {hay: false, proxima: null} : x;
  }
  const conDato = id => lectura(id).hay;
  function situacion(id) {
    if (id === 'aviso') { const a = core.avisos[0]; return a ? di('siempre', {a: hora(a.desde), b: hora(a.hasta)}) : di('sinEje'); }
    return id === 'sin_cobertura' ? di('estatico') : frase(lectura(id));
  }

  function pintarCapas() {
    $('#capas ul').innerHTML = !core ? '' : Object.keys(CAPAS).map(id => `<li class="${conDato(id) ? '' : 'sin'}"><label><input type="checkbox" id="c-${id}" ${activa(id) ? 'checked' : ''}>
      <i class="muestra ${CAPAS[id].naturaleza} ${id}"></i><span><b>${T().c[id]}</b><small>${T().n[CAPAS[id].naturaleza]} · ${situacion(id)}</small></span></label></li>`).join('');
    const l = S.valor.capas.filter(c => c.visible && c.id !== 'aviso' && c.id !== 'estaciones').map(c => c.id);
    $('#leyenda').innerHTML = !core ? '' : l.map(id => `<p><i class="muestra ${conDato(id) ? CAPAS[id].naturaleza + ' ' + id : 'desconocido'}"></i><span>${T().c[id]}<small>${conDato(id) ? T().n[CAPAS[id].naturaleza] + (T().escala[id] ? ' · ' + T().escala[id] : '') : situacion(id)}</small></span></p>`).join('');
    $('#leyenda').hidden = !core || !l.length;
  }

  function avisoHtml(lugar) {
    const a = core && core.avisos[0], trad = x => T().ej[x] || x;
    if (!a) return `<p class="vacio">${sello('desconocido')} ${di('avisoNo')}</p>`;
    const estado = lugar ? di('vigHoy.' + E.vigencia(a, AHORA)) : di('vig.' + E.vigencia(a, S.valor.tiempo.valido_utc));
    return `<div class="oficial">${sello('aviso_oficial')}<strong>${esc(T().nivel[a.nivel] || a.nivel)}. ${esc(T().evento[a.evento] || a.evento)}</strong><p>${di('emitidoPor', {o: esc(trad(a.organismo)), z: esc(trad(a.area))})}</p>
      ${lugar ? `<p class="vigor">${di(E.dentro(a.contorno, lugar.lon, lugar.lat) ? 'dentro' : 'fuera', {p: esc(lugar.nombre)})}</p>` : ''}<p>${di('vigencia', {a: dia(a.desde) + ' ' + hora(a.desde), b: dia(a.hasta) + ' ' + hora(a.hasta)})}</p><p class="vigor">${estado}</p></div>`;
  }

  const fila = (nombre, valor, n, nota = '') => `<tr class="${n}"><th scope="row">${nombre}</th><td>${valor == null ? `<span class="nada">${di('desc')}</span>` : valor}</td><td>${sello(valor == null ? 'desconocido' : n)}${nota ? `<small>${nota}</small>` : ''}</td></tr>`;
  const u = (v, d, un) => v == null || Number.isNaN(v) ? null : `${num(v, d)} <small>${un}</small>`;
  const opcionesPoi = sel => [...POI.values()].sort((a, b) => a.nombre.localeCompare(b.nombre)).map(p => `<option value="${esc(p.id)}" ${p.id === sel ? 'selected' : ''}>${esc(p.nombre)}</option>`).join('');

  function pintarInspector() {
    if (!core) { $('#inspector').innerHTML = ''; return; }
    const p = foco(), t = S.valor.tiempo.valido_utc, f = campos(t), o = OBS.get(p.id), v = c => leer(c, p.lon, p.lat);
    const m = E.datoEn(ejeModelo, t), c = E.datoEn(ejeCota, t), run = di('ejecucion', {m: esc(MODELO), h: RUN});
    const notaM = m.hay ? run : frase(m), pre = v(f.precip);
    $('#inspector').innerHTML = `<div class="cab"><h2>${esc(p.nombre)}</h2><span>${num(p.alt_dem)} m</span></div>
      <label class="oculto" for="punto">${di('cambiarPunto')}</label><select id="punto">${S.valor.foco.id ? '' : `<option selected>${esc(p.nombre)}</option>`}${opcionesPoi(S.valor.foco.id)}</select>
      <table><tbody>${fila(di('temperatura'), o && t === AHORA ? u(o.T, 1, '°C') : null, 'observado', !o ? di('sinEstacion') : t !== AHORA ? frase(E.datoEn([o.t], t)) : o.T == null ? di('estNoDa') : di('hace', {x: lapso(o.edad_min)}) + (o.edad_min > 90 ? ', ' + di('viejo') : ''))}
      ${fila(di('temperatura'), u(v(f.temp), 1, '°C'), 'pronostico', notaM)}${fila(di('precipitacion'), u(pre, 1, 'mm'), 'pronostico', notaM)}${fila(di('racha'), u(v(f.racha), 0, 'km/h'), 'pronostico', notaM)}
      ${fila(di('cota'), u(v(f.cota), 0, 'm'), 'diagnostico', c.hay ? '' : frase(c))}</tbody></table>
      <h3>${di('cotaPunto', {p: esc(p.nombre)})}</h3>${graficoCota(p)}<p class="pie">${di('cotaPie', {a: num(p.alt_dem)})}</p>`;
    $('#punto').onchange = e => S.cambiar({foco: {id: e.target.value}});
  }

  /** Cota de nieve prevista frente a la altitud del punto, con la precipitación en semitono arriba. */
  function graficoCota(p) {
    const s = seriePunto(p), W = 320, H = 168, an = (W - 46) / (s.length - 1), x = i => 36 + i * (W - 46) / (s.length - 1), z0 = 600, z1 = 2600, y = z => 34 + (z1 - Math.min(Math.max(z, z0), z1)) / (z1 - z0) * (H - 56);
    const t = S.valor.tiempo.valido_utc, i = s.findIndex(q => q.t === t); let linea = '', abierta = false;
    s.forEach((q, j) => { if (q.cota == null) { abierta = false; return; } linea += (abierta ? 'L' : 'M') + x(j).toFixed(1) + ' ' + y(q.cota).toFixed(1); abierta = true; });
    const huecos = s.map((q, j) => q.cota == null && q.t !== AHORA ? `<rect x="${x(j) - 9}" y="28" width="18" height="${H - 50}" class="hueco"/>` : '').join('');
    const puntos = s.map((q, j) => E.fase(q.precip, q.cota, p.alt_dem) === 'desconocido' ? `<path d="M${x(j) - 5} 11l10 10m0-10l-10 10" class="nose"/>` : q.precip >= E.SECO ? `<circle cx="${x(j).toFixed(1)}" cy="16" r="${Math.min(8, 1.4 + Math.sqrt(q.precip) * 2).toFixed(1)}" class="${E.fase(q.precip, q.cota, p.alt_dem)}"/>` : '').join('');
    const banda = s.map((q, j) => q.cota != null && p.alt_dem >= q.cota ? `<rect x="${x(j) - an / 2}" y="${y(p.alt_dem)}" width="${an}" height="${Math.max(0, y(q.cota) - y(p.alt_dem))}" class="frio"/>` : '').join('');
    const dias = s.map((q, j) => j && hora(q.t) < hora(s[j - 1].t) ? `<text x="${x(j)}" y="${H - 5}">${dia(q.t)}</text><line x1="${x(j)}" x2="${x(j)}" y1="28" y2="${H - 20}" class="dia"/>` : '').join('');
    return `<svg class="cota" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(resumenNieve(p))}">${[1000, 1500, 2000, 2500].map(z => `<text x="31" y="${y(z) + 4}" class="eje">${z}</text><line x1="36" x2="${W - 8}" y1="${y(z)}" y2="${y(z)}" class="rejilla"/>`).join('')}${dias}${huecos}${banda}
      <line x1="36" x2="${W - 8}" y1="${y(p.alt_dem)}" y2="${y(p.alt_dem)}" class="altura"/><path d="${linea}" class="linea"/>${puntos}
      ${i >= 0 ? `<line x1="${x(i)}" x2="${x(i)}" y1="4" y2="${H - 20}" class="hora"/>` : ''}<text x="${W - 9}" y="${y(p.alt_dem) + (p.alt_dem > 2100 ? 15 : -6)}" class="rot">${num(p.alt_dem)} m</text></svg>`;
  }

  function resumenNieve(p) {
    const r = E.resumen(seriePunto(p), p.alt_dem), q = t => di('el', {d: E.local(t, idioma, {weekday: 'long'}), h: hora(t)}), v = {p: p.nombre, n: r.horasSinDato, t: r.horas};
    if (r.nieva) return di(r.finIncierto ? 'hoyNievaMin' : 'hoyNieva', {...v, a: q(r.desde), b: dia(r.hasta) === dia(r.desde) ? di('las', {h: hora(r.hasta)}) : q(r.hasta)}) + (r.sigue ? ' ' + di('hoySigue') : '');
    return di(r.horasSinDato === r.horas ? 'hoyDesc' : r.horasSinDato ? 'hoyNoParcial' : 'hoyNo', v);
  }

  function pintarCorte() {
    if (!core) { $('#corte').innerHTML = ''; return; }
    const {a, b} = S.valor.corte, A = POI.get(a), B = POI.get(b), f = campos(S.valor.tiempo.valido_utc), n = 160, W = 320, H = 130;
    const km = Math.hypot((B.lon - A.lon) * 82, (B.lat - A.lat) * 111.2), q = [...Array(n)].map((_, i) => { const u = i / (n - 1), lon = A.lon + (B.lon - A.lon) * u, lat = A.lat + (B.lat - A.lat) * u; return [altitud(lon, lat), leer(f.cota, lon, lat)]; });
    const lo = Math.floor(Math.min(...q.map(v => Math.min(v[0], v[1] ?? 9999))) / 500) * 500, hi = Math.max(3000, ...q.map(v => v[0])), x = i => 36 + i / (n - 1) * (W - 44), y = z => 8 + (hi - z) / (hi - lo) * (H - 28);
    const suelo = q.map((v, i) => `${x(i).toFixed(1)} ${y(v[0]).toFixed(1)}`).join('L'), hay = q.every(v => v[1] != null);
    const nieve = hay ? `<path d="M${q.map((v, i) => `${x(i).toFixed(1)} ${y(Math.max(v[0], v[1])).toFixed(1)}`).join('L')}L${q.map((v, i) => `${x(i).toFixed(1)} ${y(v[1]).toFixed(1)}`).reverse().join('L')}Z" fill="url(#ry)"/><path d="M${q.map((v, i) => `${x(i).toFixed(1)} ${y(v[1]).toFixed(1)}`).join('L')}" class="linea"/>` : '';
    $('#corte').innerHTML = `<h2>${di('corte')}</h2><div class="dos"><label>${di('de')} <select id="ca">${opcionesPoi(a)}</select></label><label>${di('a')} <select id="cb">${opcionesPoi(b)}</select></label></div>
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(`${A.nombre} – ${B.nombre}, ${num(km)} km, ${num(Math.min(...q.map(v => v[0])))}–${num(Math.max(...q.map(v => v[0])))} m`)}">
      ${[1000, 2000, 3000].filter(z => z >= lo && z <= hi).map(z => `<text x="31" y="${y(z) + 4}" class="eje">${z}</text><line x1="36" x2="${W - 8}" y1="${y(z)}" y2="${y(z)}" class="rejilla"/>`).join('')}
      <path d="M36 ${H - 20}L${suelo}L${W - 8} ${H - 20}Z" class="suelo"/>${nieve}<text x="36" y="${H - 4}" class="izq">${esc(A.nombre)}</text><text x="${W - 8}" y="${H - 4}" class="rot">${esc(B.nombre)}, ${num(km)} km</text></svg>
      <p class="pie">${di(hay ? 'cortePie' : 'corteSin')}</p>`;
    $('#ca').onchange = e => S.cambiar({corte: {a: e.target.value, b}}); $('#cb').onchange = e => S.cambiar({corte: {a, b: e.target.value}});
  }

  function pintarTexto() {
    const l = [], t = S.valor.tiempo.valido_utc;
    if (core) {
      const f = campos(t), a = core.avisos[0], est = E.datoEn(CAPAS.estaciones.eje, t).hay;
      if (activa('aviso')) l.push(a ? di('textoAviso', {n: (T().nivel[a.nivel] || a.nivel).toLowerCase(), e: (T().evento[a.evento] || a.evento).toLowerCase(), z: T().ej[a.area] || a.area, v: di('siempre', {a: hora(a.desde), b: hora(a.hasta)})}) : di('avisoNo'));
      if (activa('estaciones')) l.push(di('textoEst', {l: est ? core.obs.map(o => `${o.nombre} ${o.T == null ? di('desc').toLowerCase() : num(o.T, 1) + ' °C'}${o.edad_min > 90 ? ` (${di('viejo')}, ${di('hace', {x: lapso(o.edad_min)})})` : ''}`).join('; ') : di('sinEje').toLowerCase()}));
      for (const [id, campo, un, d] of [['precipitacion', f.precip, 'mm', 1], ['viento', f.racha, 'km/h', 0], ['presion', f.hpa, 'hPa', 0], ['cota', f.cota, 'm', 0]]) if (activa(id)) {
        const v = (campo || []).filter(x => x != null); l.push(di('textoCapa', {c: T().c[id], x: v.length ? di('maxCampo', {v: num(Math.max(...v), d), w: num(v.reduce((s, x) => s + x, 0) / v.length, d), u: un}) : situacion(id)}));
      }
      if (activa('radar')) { const r = E.datoEn(ejeRadar, t); l.push(di('textoCapa', {c: T().c.radar, x: r.hay ? di('maxCampo', {v: Math.max(...extra.radar.frames[r.indice].dbz), w: num(extra.radar.frames[r.indice].dbz.reduce((s, v) => s + v, 0) / extra.radar.frames[r.indice].dbz.length), u: 'dBZ'}) : frase(r)})); }
      if (activa('sin_cobertura')) l.push(di('textoSin'));
    }
    $('#texto div').innerHTML = `<ul>${l.map(x => `<li>${esc(x)}</li>`).join('')}</ul>`;
  }

  function pintarHoy() {
    if (!core) { $('#hoy').innerHTML = ''; return; }
    const p = S.valor.foco.id ? foco() : POI.get('font_romeu'), o = OBS.get(p.id), r = E.resumen(seriePunto(p), p.alt_dem);
    const cifra = (x, un) => x ? `${num(x.valor)} <small>${un}${x.parcial ? ` ${di('alMenos')}` : ''}</small>` : `<span class="nada">${di('desc')}</span>`;
    $('#hoy').innerHTML = `<select id="punto-hoy" aria-label="${di('cambiarPunto')}">${opcionesPoi(p.id)}</select>
      <p class="respuesta">${esc(resumenNieve(p))}</p>${r.horasSinDato && r.nieva ? `<p class="duda">${sello('desconocido')} ${di('hoyDuda', {n: r.horasSinDato, t: r.horas})}</p>` : ''}
      ${avisoHtml(p)}
      <h2>${di('hoyPrevisto', {t: r.horas})}</h2><dl class="tres"><div><dt>${di('nieveNueva')}</dt><dd>${cifra(r.nieve_cm, 'cm')}</dd></div><div><dt>${di('rachaMax')}</dt><dd>${cifra(r.racha, 'km/h')}</dd></div><div><dt>${di('cotaMin')}</dt><dd>${r.cota ? u(r.cota.valor, 0, 'm') : cifra(null)}</dd></div></dl>
      ${sello('pronostico')} <small>${di('ejecucion', {m: esc(MODELO), h: RUN})}. ${di('suma')}</small>
      <div class="lamina"><h3>${di('cotaPunto', {p: esc(p.nombre)})}</h3>${graficoCota(p)}<p class="pie">${di('cotaPie', {a: num(p.alt_dem)})}</p></div>
      <h2>${di('hoyMedido')}</h2>${o && o.T != null ? `<p class="medido"><b>${num(o.T, 1)} °C</b> ${o.viento == null ? '' : num(o.viento) + ' km/h'} <small>${di('hace', {x: lapso(o.edad_min)})}${o.edad_min > 90 ? ', ' + di('viejo') : ''}</small></p>${sello('observado')}` : `<p>${sello('desconocido')} ${di(o ? 'estNoDa' : 'sinEstacion')}</p>`}
      <h2>${di('hoyNoSabe')}</h2><ul>${T().noSabe.map(x => `<li>${x}</li>`).join('')}</ul>
      <button class="principal" id="ver-mapa">${di('verMapa')}</button><p class="fuentes"><b>${di('sustituye')}</b> ${di('fuentes')}</p>`;
    $('#punto-hoy').onchange = e => S.cambiar({foco: {id: e.target.value}});
    $('#ver-mapa').onclick = () => { pantalla('mapa'); S.cambiar({vista: 'nieve', capas: conVista('nieve'), ...(r.nieva ? {tiempo: {valido_utc: r.desde}} : {})}); const q = foco(); motor.centrar(q.lon, q.lat, .8); caja.focus(); };
  }

  // ── Línea de tiempo ─────────────────────────────────────────────────────────────────────────────────────────
  let reloj = 0;
  function pintarTiempo() {
    const i = paso(), p = PASOS[i], q = core && foco(), corteEn = PASOS.findIndex(x => x.naturaleza === 'pronostico'), b = $('#barra');
    if (!p) return;
    b.innerHTML = PASOS.map((x, j) => {
      const h = hora(x.t), cambia = k => k > corteEn && PASOS[k] && hora(PASOS[k].t) < hora(PASOS[k - 1].t), nuevo = j === corteEn ? !cambia(j + 1) : cambia(j); let marca = '';
      if (q && x.naturaleza === 'pronostico') { const f = campos(x.t), v = leer(f.precip, q.lon, q.lat), k = E.fase(v, leer(f.cota, q.lon, q.lat), q.alt_dem); marca = k === 'seco' ? '' : `<u class="${k}" style="--r:${Math.min(16, 5 + Math.sqrt(v || 0) * 4).toFixed(0)}px"></u>`; }
      return `<span class="p ${x.naturaleza} ${j === i ? 'es' : ''} ${j === corteEn ? 'corte' : ''}" data-i="${j}">${nuevo ? `<s>${dia(x.t)}</s>` : ''}${marca}<time>${x.naturaleza === 'pronostico' ? h.slice(0, 2) : h}</time></span>`;
    }).join('');
    const cual = {d: dia(p.t, true), h: hora(p.t), m: MODELO, z: E.desfase(p.t)};
    const mixto = core && PREVISTAS.some(id => activa(id) && conDato(id)), hayMedida = core && (conDato('radar') || conDato('estaciones'));
    const hayPrevision = core && PREVISTAS.some(conDato), vacio = p.naturaleza === 'observado' ? !hayMedida : p.naturaleza === 'pronostico' && !hayPrevision;
    const dice = p.naturaleza === 'observado' ? di(!hayMedida ? 'leeNada' : mixto ? 'leeMixto' : 'leeAhora', cual) : p.naturaleza === 'pronostico' ? di(hayPrevision ? 'leePro' : 'leeNada', cual) : di('leeHueco', cual);
    $('#ahora-dice').innerHTML = `<b class="reloj">${hora(p.t)}</b><span>${vacio ? sello('desconocido') : sello(p.naturaleza) + (p.naturaleza === 'observado' && mixto ? ' ' + sello('pronostico') : '')}<small class="solo-ancho">${esc(dice)} (${cual.z})</small><small class="solo-movil">${dia(p.t)}, ${cual.z}${p.naturaleza === 'pronostico' ? ', ' + di('ejecucion', {m: esc(cual.m), h: RUN}) : ''}</small></span>`;
    b.setAttribute('aria-valuemax', PASOS.length - 1); b.setAttribute('aria-valuenow', i);
    b.setAttribute('aria-valuetext', `${E.local(p.t, idioma, {day: 'numeric', month: 'long'})}, ${hora(p.t)}, ${cual.z}. ${dice}` + (p.naturaleza === 'pronostico' ? `, ${di('ejecucion', {m: cual.m, h: RUN})}` : ''));
    const es = b.querySelector('.es'); if (es && b.scrollWidth > b.clientWidth) b.scrollLeft = es.offsetLeft - b.clientWidth / 2;
    $('#antes').disabled = i === 0; $('#despues').disabled = i === PASOS.length - 1;
    $('#reproducir').innerHTML = `<span class="solo-ancho">${di(reloj ? 'pausa' : 'reproducir')}</span><span class="solo-movil" aria-hidden="true">${reloj ? '❚❚' : '▶'}</span>`; $('#reproducir').setAttribute('aria-label', di(reloj ? 'pausa' : 'reproducir'));
  }
  const parar = () => { clearInterval(reloj); reloj = 0; pintarTiempo(); };
  function reproducir() {
    if (reloj) return parar();
    if (E.siguiente(PASOS, paso()) == null) irA(PASOS.findIndex(p => (p.naturaleza === 'pronostico') === (PASOS[paso()].naturaleza === 'pronostico')));
    reloj = setInterval(() => { const n = E.siguiente(PASOS, paso()); n == null ? parar() : irA(n); }, 800); pintarTiempo();
  }

  // ── Controles ───────────────────────────────────────────────────────────────────────────────────────────────
  function avisar(id, clave, v = {}, boton) {
    let n = document.getElementById('a-' + id); if (!n) { n = document.createElement('p'); n.id = 'a-' + id; $('#avisos-estado').append(n); }
    n.textContent = di(clave, v); if (boton) { const b = document.createElement('button'); b.textContent = di('reintentar'); b.onclick = boton; n.append(' ', b); }
  }
  function pantalla(p) { document.body.dataset.pantalla = p; $$('#abajo button').forEach(b => b.setAttribute('aria-current', b.dataset.p === p)); medir(); scrollTo(0, 0); }
  function rotulos() {
    document.documentElement.lang = idioma;
    $$('[data-t]').forEach(e => { e.textContent = di(e.dataset.t); }); $$('[data-ta]').forEach(e => e.setAttribute('aria-label', di(e.dataset.ta)));
    $('#idioma').textContent = idioma === 'es' ? 'EN' : 'ES'; $('#idioma').lang = idioma === 'es' ? 'en' : 'es'; $('#idioma').setAttribute('aria-label', idioma === 'es' ? 'Switch to English' : 'Cambiar a español');
    $('#vistas').innerHTML = Object.keys(VISTAS).map(v => `<button data-v="${v}" aria-pressed="${S.valor.vista === v}" ${VISTAS[v] && core ? '' : `disabled title="${di('pendiente')}"`}>${di(v)}</button>`).join('');
    if (!core) avisar('carga', 'errorCarga', {}, () => location.reload());
    if (imagen.falta) avisar('relieve', 'errorRelieve');
    if (caso === 'ejecucion') avisar('ejecucion', 'masReciente', {h: '12', v: RUN});
  }
  /** Repintar no puede quitar el foco del teclado: si el control se ha rehecho, vuelve a él. */
  function todo() {
    const con = document.activeElement && document.activeElement.id;
    rotulos(); pintarCapas(); pintarInspector(); pintarCorte(); pintarTexto(); pintarHoy(); pintarTiempo();
    $('#oficial').innerHTML = core && activa('aviso') ? avisoHtml() : ''; pintarSobre();
    if (con && document.activeElement.id !== con) { const e = document.getElementById(con); if (e) e.focus({preventScroll: true}); }
  }
  function medir() { const r = caja.getBoundingClientRect(); if (!r.width) return; ancho = r.width; alto = r.height; motor.medir(ancho, alto); pintarSobre(); }

  $('#vistas').onclick = e => { const v = e.target.closest('[data-v]:not(:disabled)'); if (v) { const n = v.dataset.v, prevista = VISTAS[n].some(id => PREVISTAS.includes(id)) && PASOS[paso()].naturaleza !== 'pronostico'; S.cambiar({vista: n, capas: conVista(n), ...(prevista ? {tiempo: {valido_utc: PASOS.find(p => p.naturaleza === 'pronostico').t}} : n === 'ahora' && PASOS[paso()].naturaleza === 'pronostico' ? {tiempo: {valido_utc: AHORA}} : {})}); $(`[data-v=${v.dataset.v}]`).focus(); } };
  $('#capas').onchange = e => { const id = e.target.id.slice(2); S.cambiar({capas: S.valor.capas.map(c => c.id === id ? {...c, visible: e.target.checked} : c)}); $('#c-' + id).focus(); };
  $('#idioma').onclick = () => { idioma = idioma === 'es' ? 'en' : 'es'; todo(); };
  $('#enlace').onclick = async e => { const u = location.href.split('#')[0] + '#' + E.aEnlace(S.valor); try { await navigator.clipboard.writeText(u); e.target.textContent = di('copiado'); } catch (_) { location.hash = E.aEnlace(S.valor); } };
  $('#zoom').onclick = e => e.target.dataset.z && motor.zoom(+e.target.dataset.z);
  $('#barra').onclick = e => { const p = e.target.closest('.p'); if (p) { if (reloj) parar(); irA(+p.dataset.i); } };
  $('#antes').onclick = () => irA(Math.max(0, paso() - 1)); $('#despues').onclick = () => irA(Math.min(PASOS.length - 1, paso() + 1)); $('#reproducir').onclick = reproducir;
  $('#barra').onkeydown = e => { const n = {ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1}[e.key]; if (n) irA(Math.min(PASOS.length - 1, Math.max(0, paso() + n))); else if (e.key === 'Home') irA(0); else if (e.key === 'End') irA(PASOS.length - 1); else if (e.key === ' ') reproducir(); else return; e.preventDefault(); };
  caja.onkeydown = e => { if (e.target !== caja) return; const d = {ArrowLeft: [-70, 0], ArrowRight: [70, 0], ArrowUp: [0, -70], ArrowDown: [0, 70]}[e.key]; if (d) motor.desplazar(...d); else if (e.key === '+') motor.zoom(1.4); else if (e.key === '-') motor.zoom(.714); else return; e.preventDefault(); };
  $('#abajo').onclick = e => e.target.dataset.p && pantalla(e.target.dataset.p);
  S.escuchar(() => todo());

  const angosto = matchMedia('(max-width: 820px)'), estrecho = angosto.matches; document.body.classList.toggle('sin-datos', !core);
  angosto.addEventListener('change', e => { if (!e.matches) pantalla('mapa'); });
  todo(); pantalla(estrecho && core ? 'hoy' : 'mapa'); new ResizeObserver(medir).observe(caja);
  if (estrecho && core) { const p = foco(); motor.centrar(p.lon, p.lat, .8); }
  await motor.listo; pintarSobre();
  window.VNext = {estado: S, motor, pasos: PASOS, quieto, get reproduciendo() { return !!reloj; }, base_ms: Math.round(performance.now() - tMotor)};
  document.documentElement.dataset.listo = motor.nombre;
})();
