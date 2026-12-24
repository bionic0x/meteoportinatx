/* Adaptador de los datos publicados por el motor del Pirineo a la pantalla «Hoy». Lógica pura, sin interfaz ni red.
   Regla general: lo que el motor no sabe se queda sin saber. No se mezclan modelos ni se rellenan huecos. */
(function (raiz, fabrica) {
  const m = fabrica(typeof require === 'function' ? require('./estado.js') : raiz.VNextEstado);
  if (typeof module === 'object' && module.exports) module.exports = m; else raiz.VNextReales = m;
})(typeof self !== 'undefined' ? self : this, function (E) {
  'use strict';
  const HORA = 36e5, MAX_H = 48;
  const CERCA_KM = 3, CERCA_M = 200, VIEJO_MIN = 90, ANTIGUO_MIN = 360;
  // Supuestos de este prototipo: cuándo una estación representa a un punto, y desde cuándo el cálculo se trata como antiguo
  // Zona del punto -> zona del aviso, solo donde la correspondencia es exacta. El resto se declara sin saber.
  const PO = ['france', 'Pyrénées-Orientales'], ZONA = {Capcir: PO, Cerdagne: PO, 'Ariège': ['france', 'Ariège'], Andorra: ['andorra', null],
    'Donezan / Pays de Sault': ['france', undefined], Puymorens: PO};
  const PAIS = z => (ZONA[z] || ['spain'])[0];

  /** Fase en una hora a una altitud, con las mismas cautelas que `sobre_cota_copo` en src/pirineo.py. */
  function faseHora(h, altitud) {
    if (!h || h.cota_copo_m == null || h.cota_condicion === 'GLACIACION_DUDOSA') return 'desconocido';
    if (altitud >= h.cota_copo_m) return 'nieve';
    return h.cota_estado === 'CENSURADA_SUPERFICIE' ? 'desconocido' : 'lluvia';   // la cota es «≤ superficie del modelo», no «= superficie»
  }

  /** Un solo modelo para todo el punto: el primero de la lista del motor con precipitación. */
  function modeloDe(core, serie) {
    return [...(core.modelos_esperados || []), ...(core.modelos || []), ...Object.keys(serie.m)].find(m => serie.m[m] && (serie.m[m].precipitation || []).some(v => v != null)) || null;
  }

  function punto(core, series, id, ahora) {
    const p = core.pois.find(q => q.id === id), s = series[id], fila = (core.puntos || []).find(q => q.id === id) || {}, altitud = p.alt_dem ?? p.alt_ref, t0 = E.ms(ahora);
    const nombrePerfil = fila.cotas && fila.cotas.perfil, perfil = new Map(((core.perfil || {})[nombrePerfil] || []).map(h => [E.ms(E.utc(h.t)), h]));
    const modelo = s ? modeloDe(core, s) : null, lluvia = modelo ? s.m[modelo].precipitation : [];
    let n = lluvia.length; while (n && lluvia[n - 1] == null) n--;                                      // el modelo termina aquí
    const serie = [];
    for (let i = 0; i < n; i++) {
      // Bloque del motor: suma de las horas t, t+1 y t+2, cada una con lo caído en la hora anterior
      const t = E.ms(E.utc(s.time[i])), ini = t - HORA, fin = t + 2 * HORA; if (fin <= t0 || ini >= t0 + MAX_H * HORA) continue;
      const horas = [t, t + HORA, fin].map(x => perfil.get(x)), f = horas.map(h => faseHora(h, altitud)), precip = lluvia[i];
      const fase = precip == null ? 'desconocido' : precip < E.SECO ? 'seco' : f.every(x => x === f[0]) ? f[0] : 'desconocido';
      serie.push({t: E.iso(t), ini: E.iso(ini), fin: E.iso(fin), precip, fase, motivo: fase !== 'desconocido' ? null : precip == null ? 'sin_dato' : 'fase',
        cuaja: fase === 'nieve' && horas.every(h => h.cota_acum_m != null && altitud >= h.cota_acum_m),
        engelante: precip >= E.SECO && horas.some(h => h && ['si_segun_modelo', 'posible'].includes(h.riesgo_engelante_estado))});
    }
    const hasta = serie.length ? E.ms(serie[serie.length - 1].fin) : t0;
    const cotas = [...perfil].filter(([t]) => t >= t0 - HORA && t <= hasta).sort((a, b) => a[0] - b[0]).map(([t, h]) => ({t: E.iso(t), cota: h.cota_condicion === 'GLACIACION_DUDOSA' ? null : h.cota_copo_m, tope: h.cota_estado === 'CENSURADA_SUPERFICIE'}));
    const edad = Math.max(0, Math.round((t0 - E.ms(core.issued)) / 6e4)), antiguo = edad > ANTIGUO_MIN;
    const m = modelo && fila.modelos && fila.modelos[modelo], cob = m && m.coverage && m.coverage['wind_gusts_10m:0-24h'];
    return {p, altitud, serie, cotas, modelo, modeloNombre: (core.modelo_nombre || {})[modelo] || modelo, perfil: nombrePerfil || null, edad, antiguo,
      racha: !antiguo && m && m.racha24 != null ? {valor: m.racha24, parcial: !(cob && cob.complete)} : null, medido: medido(core, p, altitud, ahora), avisos: avisos(core, p, ahora)};
  }

  /** Estación que representa al punto: cercana y a altitud parecida. Si no la hay, no se toma prestada otra. */
  function medido(core, p, altitud, ahora) {
    const km = o => Math.hypot((o.lat - p.lat) * 111.2, (o.lon - p.lon) * 82);
    const o = (core.obs || []).filter(o => o.T != null && o.alt != null && o.t && km(o) <= CERCA_KM && Math.abs(o.alt - altitud) <= CERCA_M)
      .sort((a, b) => km(a) - km(b))[0];
    if (!o) return null;
    const edad = Math.max(0, Math.round((E.ms(ahora) - E.ms(o.t)) / 6e4));
    return {nombre: o.nombre, red: o.red, T: o.T, viento: o.viento, edad, viejo: edad > VIEJO_MIN, km: km(o), desnivel: Math.round(o.alt - altitud)};
  }

  /** Una consulta antigua no permite decir «sin avisos»; los avisos que trajo se siguen enseñando mientras duren. */
  function avisos(core, p, ahora) {
    const pais = PAIS(p.zona), area = ZONA[p.zona] ? ZONA[p.zona][1] : undefined, cob = (core.avisos_cobertura || []).find(c => c.pais === pais) || null;
    // El motor puede servir la consulta de avisos desde su caché: su edad se suma a la del cálculo
    const cache = (core.fuentes_edad_min || {})[pais === 'spain' ? 'aemet_cap' : 'avisos'] || 0, edad = Math.max(0, Math.round((E.ms(ahora) - E.ms(core.issued)) / 6e4)) + cache;
    const lista = (core.avisos || []).filter(a => a.pais === pais && (area == null || a.area === area) && E.vigencia(a, ahora) !== 'fin')
      .map(a => ({...a, estado: E.vigencia(a, ahora), afecta: area === undefined ? null : true}))
      .sort((a, b) => (a.estado === 'vigor' ? 0 : 1) - (b.estado === 'vigor' ? 0 : 1) || E.ms(a.desde) - E.ms(b.desde));
    return {pais, lista, edad, consultado: edad <= ANTIGUO_MIN && !!cob && cob.estado === 'ok', ambito: cob && cob.ambito, fuente: cob && cob.fuente};
  }

  /** Las partes se descargan por separado: si no empiezan a la misma hora, son de generaciones distintas y no se usan. */
  function coherente(core, series) {
    const a = Object.values(core.perfil || {}).map(v => v[0] && v[0].t).filter(Boolean), b = Object.values(series).map(s => s.time && s.time[0]).filter(Boolean);
    return !!core.issued && b.length > 0 && new Set([...a, ...b]).size === 1;
  }

  return {punto, faseHora, modeloDe, medido, avisos, coherente, CERCA_KM, CERCA_M};
});
