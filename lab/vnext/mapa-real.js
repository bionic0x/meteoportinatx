/* Datos publicados por el motor para el mapa. Lógica pura: recibe core, grid y series, y devuelve la misma forma que el
   ejemplo. Lo que el motor no publica (radar, presión, contorno de los avisos) no se sustituye por nada. */
(function (raiz, fabrica) {
  const m = fabrica(typeof require === 'function' ? require('./estado.js') : raiz.VNextEstado, typeof require === 'function' ? require('./reales.js') : raiz.VNextReales);
  if (typeof module === 'object' && module.exports) module.exports = m; else raiz.VNextMapaReal = m;
})(typeof self !== 'undefined' ? self : this, function (E, R) {
  'use strict';
  // Supuestos de este prototipo: hasta dónde vale el perfil de un punto, y desde cuándo el mapa deja de pintar un cálculo
  const LEJOS_KM = 12, ANTIGUO_MIN = 360, PASO = .025, HORA = 36e5;
  const AUSENTES = ['radar', 'presion'], red = v => Math.round(v * 1000) / 1000, km = (a, b) => Math.hypot((a.lon - b.lon) * 82, (a.lat - b.lat) * 111.2);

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
    if (!R.coherente(core, series) || !grid || !(grid.time || []).length) return false;
    const c = core.fuentes_edad_min || {}, s = Object.values(series)[0].time[0], n = grid.lats.length * grid.lons.length;
    return (!!(c.malla || c.puntos) || grid.time[0] === s) && ['precipitation', 'wind_gusts_10m', 'temperature_2m'].every(k => (grid.fields[k] || []).length === grid.time.length && grid.fields[k].every(f => f.length === n));
  }

  function fuente({core, grid, series}, caja, ahora) {
    const eje = grid.time.map(E.utc), pois = core.pois.filter(p => p.lon > caja.lon_w && p.lon < caja.lon_e && p.lat > caja.lat_s && p.lat < caja.lat_n).map(p => ({...p, alt_dem: p.alt_dem ?? p.alt_ref}));
    const desdeMalla = (core.fuentes_edad_min || {}).malla || 0;
    // Malla fina que contiene los nodos del modelo: los valores entre nodos son interpolación espacial, como en el ejemplo
    const lats = [], lons = []; for (let v = grid.lats[0]; v < grid.lats.at(-1) + 1e-6; v = red(v + PASO)) lats.push(red(v));
    for (let v = grid.lons[0]; v < grid.lons.at(-1) + 1e-6; v = red(v + PASO)) if (v > caja.lon_w - PASO && v < caja.lon_e + PASO) lons.push(red(v));
    const E9 = 1e-7, fino = f => lats.flatMap(la => lons.map(lo => E.enRejilla(grid.lats, grid.lons, f, Math.min(lo, grid.lons.at(-1) - E9), Math.min(la, grid.lats.at(-1) - E9))));
    // Cada nodo toma el perfil del punto del motor más próximo; más lejos de LEJOS_KM no se sabe
    const grupos = new Map(), deNodo = lats.flatMap(lat => lons.map(lon => {
      let q = null, d = LEJOS_KM; for (const p of core.pois) { const x = km(p, {lon, lat}); if (x <= d) { d = x; q = p; } } if (!q) return null;
      const perfil = R.perfilesDe(core, (core.puntos || []).find(f => f.id === q.id) || {}), k = perfil.nombres.join('+'); if (!perfil.nombres.length) return null; if (!grupos.has(k)) grupos.set(k, perfil); return k; }));
    const cotas = eje.map(t => { const g = new Map([...grupos].map(([k, p]) => [k, cotasBloque(p, E.ms(t))])); return ['copo', 'cuajado', 'tope'].map(c => deNodo.map(k => k == null ? null : g.get(k)[c])); });
    const guarda = new Map(), en = (id, t = ahora()) => { const k = id + Math.floor(t / 6e4); if (!guarda.has(k)) { if (guarda.size > 80) guarda.clear(); guarda.set(k, R.punto(core, series, id, E.iso(t))); } return guarda.get(k); };
    const campo = (id, n) => { const m = en(id).modelo, s = series[id]; return m ? (s.m[m] || {})[n] || [] : []; };
    const flechas = eje.map(t => pois.map(p => { const s = series[p.id], i = s ? s.time.findIndex(x => E.utc(x) === t) : -1; return {lon: p.lon, lat: p.lat, v: i < 0 ? null : campo(p.id, 'wind_gusts_10m')[i] ?? null, a: i < 0 ? null : campo(p.id, 'wind_direction_10m')[i] ?? null}; }));
    const min = t => Math.max(0, Math.round((ahora() - E.ms(t)) / 6e4)), edad = () => min(core.issued) + desdeMalla;
    return {
      real: true, ausentes: AUSENTES, pois, eje, flechas, edad, caducado: () => edad() > ANTIGUO_MIN, fase, avisos: id => en(id).avisos, hoy: id => en(id),
      rejilla: {time: grid.time, lats, lons, fields: {precipitation: grid.fields.precipitation.map(fino), wind_gusts_10m: grid.fields.wind_gusts_10m.map(fino), temperature_2m: grid.fields.temperature_2m.map(fino)}},
      copo: cotas.map(c => c[0]), cuajado: cotas.map(c => c[1]), tope: cotas.map(c => c[2]),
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
  return {fuente, coherente, cotasBloque, fase, LEJOS_KM, ANTIGUO_MIN, AUSENTES};
});
