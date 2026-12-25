/* Datos publicados por el motor para el mapa. Lógica pura: recibe core, grid y series, y devuelve la misma forma que el
   ejemplo. Lo que el motor no publica (radar, presión, contorno de los avisos) no se sustituye por nada. */
(function (raiz, fabrica) {
  const m = fabrica(typeof require === 'function' ? require('./estado.js') : raiz.VNextEstado, typeof require === 'function' ? require('./reales.js') : raiz.VNextReales);
  if (typeof module === 'object' && module.exports) module.exports = m; else raiz.VNextMapaReal = m;
})(typeof self !== 'undefined' ? self : this, function (E, R) {
  'use strict';
  // Supuestos de este prototipo: hasta dónde vale el perfil de un punto, y desde cuándo el mapa deja de pintar un cálculo
  const LEJOS_KM = 12, ANTIGUO_MIN = 360, PASO = .0125, DESNIVEL_M = 200, HORA = 36e5;
  const AUSENTES = ['radar', 'presion'], red = v => Math.round(v * 1e4) / 1e4, km = (a, b) => Math.hypot((a.lon - b.lon) * 82, (a.lat - b.lat) * 111.2);

  // Columnas de ARPEGE del motor (PROFILE_POINTS en src/pirineo.py): [lat, lon]. Solo para decir a qué distancia quedan
  const COLUMNA = {norte: [42.62, 1.8], sur: [42.4, 1.9], aran: [42.72, .85], pallars: [42.52, .95]};

  /** Cuenca de cada celda del relieve: inundación por prioridad desde los bordes; cada celda hereda la salida por la que desagua.
      Sirve para que el perfil de una vertiente no pase a la otra. Las laderas que salen del recuadro por su cuenta quedan sueltas. */
  function cuencas(z, w, h) {
    const l = new Int32Array(w * h).fill(-1), m = []; const baja = (a, b) => m[a][0] < m[b][0] ? a : b, cambia = (a, b) => { [m[a], m[b]] = [m[b], m[a]]; };
    const mete = (alt, i) => { m.push([alt, i]); for (let k = m.length - 1; k && m[k][0] < m[(k - 1) >> 1][0]; k = (k - 1) >> 1) cambia(k, (k - 1) >> 1); };
    const saca = () => { const x = m[0], u = m.pop(); if (m.length) { m[0] = u; for (let k = 0; ;) { let q = k; for (const c of [2 * k + 1, 2 * k + 2]) if (c < m.length) q = baja(c, q) === c && m[c][0] < m[q][0] ? c : q; if (q === k) break; cambia(k, q); k = q; } } return x; };
    for (let i = 0; i < h; i++) for (let j = 0; j < w; j++) if (!i || !j || i === h - 1 || j === w - 1) { l[i * w + j] = i * w + j; mete(z[i * w + j], i * w + j); }
    while (m.length) { const [alt, k] = saca(), i = Math.floor(k / w), j = k % w; for (let a = -1; a < 2; a++) for (let b = -1; b < 2; b++) { const y = i + a, x = j + b, q = y * w + x; if (y >= 0 && x >= 0 && y < h && x < w && l[q] < 0) { l[q] = l[k]; mete(Math.max(alt, z[q]), q); } } }
    return l;
  }

  /** Cotas de un bloque de 3 h para un grupo de perfiles: por encima de `cuajado`, nieve las tres horas; por debajo de `copo`, lluvia
      las tres; en medio, mezcla. Si una hora no se sabe, el bloque no se sabe. `tope`: el perfil no ve por debajo de `copo`. */
  function cotasBloque(perfil, t) {
    const h = [0, 1, 2].map(i => perfil.elegido.get(t + i * HORA)), nada = {copo: null, cuajado: null, tope: null};
    if (h.some(x => !x || x.cota_copo_m == null || x.cota_condicion === 'GLACIACION_DUDOSA')) return nada;
    const tope = h.some(x => x.cota_estado === 'CENSURADA_SUPERFICIE'), c = h.map(x => x.cota_copo_m), k = h.map(x => x.cota_cuajado_m);
    return {copo: tope ? Math.max(...c) : Math.min(...c), cuajado: k.some(x => x == null) ? null : Math.max(...k, ...c), tope: tope ? 1 : 0};
  }
  /** Fase con las cotas de arriba. Es la regla de `reales.js` escrita para un bloque. */
  function fase(precip, copo, alt, cuajado, tope) {
    if (precip == null || Number.isNaN(alt)) return 'desconocido'; if (precip < E.SECO) return 'seco'; if (copo == null) return 'desconocido';
    if (alt >= copo) return cuajado == null ? 'desconocido' : alt >= cuajado ? 'nieve' : 'mixta';
    return tope == null || tope > 0 ? 'desconocido' : 'lluvia';
  }

  /** Las tres partes empiezan a la misma hora, salvo que el motor declare que alguna venía de caché. */
  function coherente(core, grid, series) {
    if (!Number.isFinite(E.ms(core.issued)) || !R.coherente(core, series) || !grid || !(grid.time || []).length) return false;
    const c = core.fuentes_edad_min || {}, s = Object.values(series)[0].time[0], n = grid.lats.length * grid.lons.length;
    return (!!(c.malla || c.puntos) || grid.time[0] === s) && ['precipitation', 'wind_gusts_10m', 'temperature_2m'].every(k => (grid.fields[k] || []).length === grid.time.length && grid.fields[k].every(f => f.length === n));
  }

  function fuente({core, grid, series}, caja, ahora, dem) {
    const eje = grid.time.map(E.utc), pois = core.pois.filter(p => p.lon > caja.lon_w && p.lon < caja.lon_e && p.lat > caja.lat_s && p.lat < caja.lat_n).map(p => ({...p, alt_dem: p.alt_dem ?? p.alt_ref}));
    const guardado = core.fuentes_edad_min || {}, cache = Math.max(guardado.malla || 0, guardado.puntos || 0, guardado.perfil || 0);      // manda la parte más vieja
    // Malla fina que contiene los nodos del modelo: los valores entre nodos son interpolación espacial, como en el ejemplo
    const lats = [], lons = []; for (let v = grid.lats[0]; v < grid.lats.at(-1) + 1e-6; v = red(v + PASO)) lats.push(red(v));
    for (let v = grid.lons[0]; v < grid.lons.at(-1) + 1e-6; v = red(v + PASO)) if (v > caja.lon_w - PASO && v < caja.lon_e + PASO) lons.push(red(v));
    const E9 = 1e-7, fino = f => lats.flatMap(la => lons.map(lo => E.enRejilla(grid.lats, grid.lons, f, Math.min(lo, grid.lons.at(-1) - E9), Math.min(la, grid.lats.at(-1) - E9))));
    // Las cuencas y las cotas de toda la malla son lo más caro: se calculan la primera vez que se enseña el mapa, no al abrir «Hoy»
    const W = lons.length; let deNodo = null, cotas = null;
    function prepara() {
    if (cotas) return;
    // Cada nodo toma el perfil del pueblo o estación más próximo de su misma cuenca; sin ninguno a LEJOS_KM, no se sabe.
    // Cimas y collados no cuentan: están en el límite. Donde cambia el perfil queda una franja sin dato: no hay cota intermedia
    const cuenca = cuencas(dem.alturas, dem.nlon, dem.nlat), en1 = (lon, lat) => { const y = Math.round((dem.lat_n - lat) / dem.step), x = Math.round((lon - dem.lon_w) / dem.step); return y < 0 || x < 0 || y >= dem.nlat || x >= dem.nlon ? -1 : cuenca[y * dem.nlon + x]; };
    const grupos = new Map(), guias = core.pois.filter(p => ['pueblo', 'estacion'].includes(p.tipo)).map(p => ({p, fila: (core.puntos || []).find(f => f.id === p.id) || {}, c: en1(p.lon, p.lat)})).filter(g => g.c >= 0 && g.fila.vertiente !== 'divisoria').map(g => ({...g, perfil: R.perfilesDe(core, g.fila)}));
    const nombre = lats.flatMap(lat => lons.map(lon => {
      const c = en1(lon, lat); let q = null, d = LEJOS_KM; if (c < 0) return null; for (const g of guias) if (g.c === c) { const x = km(g.p, {lon, lat}); if (x <= d) { d = x; q = g; } } if (!q) return null;
      const k = q.perfil.nombres.join('+'); if (!k) return null; if (!grupos.has(k)) grupos.set(k, q.perfil); return k; }));
    deNodo = nombre.map((k, i) => [i % W ? i - 1 : i, (i + 1) % W ? i + 1 : i, i - W, i + W].some(v => nombre[v] && nombre[v] !== k) ? null : k);
    cotas = eje.map(t => { const g = new Map([...grupos].map(([k, p]) => [k, cotasBloque(p, E.ms(t))])); return ['copo', 'cuajado', 'tope'].map(c => deNodo.map(k => k == null ? null : g.get(k)[c])); });
    }
    const cota = k => { prepara(); return cotas.map(c => c[k]); }, una = f => { let v; return () => v || (v = f()); };
    const campos = una(() => ({precipitation: grid.fields.precipitation.map(fino), wind_gusts_10m: grid.fields.wind_gusts_10m.map(fino), temperature_2m: grid.fields.temperature_2m.map(fino)})), copo = una(() => cota(0)), cuajado = una(() => cota(1)), tope = una(() => cota(2));
    const guarda = new Map(), en = (id, t = ahora()) => { const k = id + Math.floor(t / 6e4); if (!guarda.has(k)) { if (guarda.size > 80) guarda.clear(); guarda.set(k, R.punto(core, series, id, E.iso(t))); } return guarda.get(k); };
    const campo = (id, n) => { const m = en(id).modelo, s = series[id]; return m ? (s.m[m] || {})[n] || [] : []; };
    const flechas = una(() => eje.map(t => pois.map(p => { const s = series[p.id], i = s ? s.time.findIndex(x => E.utc(x) === t) : -1; return {lon: p.lon, lat: p.lat, v: i < 0 ? null : campo(p.id, 'wind_gusts_10m')[i] ?? null, a: i < 0 ? null : campo(p.id, 'wind_direction_10m')[i] ?? null}; })));
    const min = t => Math.max(0, Math.round((ahora() - E.ms(t)) / 6e4)), edad = () => min(core.issued) + cache;
    const columna = (nombres, p) => nombres.length ? Math.min(...nombres.filter(n => COLUMNA[n]).map(n => km(p, {lat: COLUMNA[n][0], lon: COLUMNA[n][1]}))) : null;
    return {
      real: true, sinPerfil: R.sinPerfil(core), respaldo: grid.respaldo === true, modeloPuntos: () => [...new Set(pois.map(p => en(p.id).modelo && en(p.id).modeloNombre).filter(Boolean))].join(', '), perfil: (lon, lat) => { prepara(); const x = Math.round((lon - lons[0]) / PASO), y = Math.round((lat - lats[0]) / PASO); return x < 0 || y < 0 || x >= W || y >= lats.length ? null : deNodo[y * W + x]; },
      /** La temperatura de la malla es la del terreno de cada nodo: solo vale si el sitio está a una altitud parecida. */
      altitudMalla: (lon, lat) => E.enRejilla(grid.lats, grid.lons, grid.elev || [], lon, lat), DESNIVEL_M, distancia: (id, p) => { const c = columna(id ? en(id).perfiles : [], p); return Number.isFinite(c) ? c : null; }, ausentes: AUSENTES, pois, eje, get flechas() { return flechas(); }, edad, caducado: () => edad() > ANTIGUO_MIN, fase, avisos: id => en(id).avisos, hoy: id => en(id),
      rejilla: {time: grid.time, lats, lons, get fields() { return campos(); }},
      get copo() { return copo(); }, get cuajado() { return cuajado(); }, get tope() { return tope(); },
      modelo: (core.modelo_nombre || {})[grid.modelo] || grid.modelo,
      /** Estación que representa a cada punto, con las reglas de «Hoy». */
      medidas: () => pois.map(p => { const o = en(p.id).medido; return o && {id: p.id, nombre: o.nombre, red: o.red, T: o.T, viento: o.viento, edad_min: o.edad, km: o.km, desnivel: o.desnivel, aproximada: o.aproximada}; }).filter(Boolean),
      /** Valores de un punto del motor a una hora: los suyos, no los de la malla. */
      punto(id, t) {
        const d = en(id), s = series[id], i = s ? s.time.findIndex(x => E.utc(x) === t) : -1, b = d.serie.find(x => x.t === t), c = d.cotas.find(x => x.t === t), v = n => i < 0 ? null : campo(id, n)[i] ?? null;
        return {precip: v('precipitation'), racha: v('wind_gusts_10m'), temp: v('temperature_2m'), dir: v('wind_direction_10m'), modelo: d.modeloNombre, cota: c ? c.cota : null, tope: !!(c && c.tope), fase: b ? b.fase : null};
      }
    };
  }
  return {fuente, coherente, cotasBloque, cuencas, fase, LEJOS_KM, ANTIGUO_MIN, AUSENTES};
});
