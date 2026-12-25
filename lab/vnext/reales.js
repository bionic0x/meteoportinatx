/* Adaptador de los datos publicados por el motor del Pirineo a la pantalla «Hoy». Lógica pura, sin interfaz ni red.
   Regla general: lo que el motor no sabe se queda sin saber. La precipitación de un punto sale de un solo modelo, sin
   rellenar huecos con otro; la cota sale siempre del perfil del motor, que es de ARPEGE. */
(function (raiz, fabrica) {
  const m = fabrica(typeof require === 'function' ? require('./estado.js') : raiz.VNextEstado);
  if (typeof module === 'object' && module.exports) module.exports = m; else raiz.VNextReales = m;
})(typeof self !== 'undefined' ? self : this, function (E) {
  'use strict';
  const HORA = 36e5, MAX_H = 48;
  // Supuestos de este prototipo: cuándo una estación representa a un punto, y desde cuándo un dato se trata como antiguo
  const CERCA_KM = 3, CERCA_M = 200, VIEJO_MIN = 90, ANTIGUO_MIN = 360;
  const minutos = (a, b) => Math.max(0, Math.round((E.ms(a) - E.ms(b)) / 6e4));

  // Zona de avisos de cada punto. Una zona que no esté aquí queda sin saber: nunca se le asigna un país por descarte.
  const PO = {pais: 'france', area: 'pyrenees orientales'}, ARIEGE = {pais: 'france', area: 'ariege'}, ES = {pais: 'spain', area: null};
  const ZONA = {Andorra: {pais: 'andorra', area: 'andorra'}, Capcir: PO, Cerdagne: PO, Puymorens: PO, 'Ariège': ARIEGE, Cerdanya: ES, Aran: {pais: 'spain', area: 'valle de aran'}, Ribagorza: ES, 'Alta Ribagorça': ES, 'Pallars Sobirà': ES};
  // El motor agrupa Bourg-Madame (Francia) con la Cerdanya, y Donezan con el Pays de Sault. Camurac está en el Aude, que el motor no consulta
  const PUNTO = {bourg_madame: PO, mijanes_esqui: ARIEGE, camurac_esqui: {pais: 'france', area: null, sinConsulta: 'Aude'}, puigmal: {...ES, frontera: PO}};   // la cima del Puigmal es frontera
  const AREAS = ['pyrenees orientales', 'ariege', 'valle de aran', 'andorra'], NIVEL = {rojo: 3, naranja: 2, amarillo: 1};
  const normal = t => String(t || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[\s\-\u2010-\u2015_]+/g, ' ').trim();

  /** Fase en una hora a una altitud. Entre la cota de copo y la de cuajado el motor da «mixta», no nieve. */
  function faseHora(h, altitud) {
    if (!h || h.cota_copo_m == null || h.cota_condicion === 'GLACIACION_DUDOSA') return 'desconocido';
    if (altitud >= h.cota_copo_m) return h.cota_cuajado_m == null ? 'desconocido' : altitud >= h.cota_cuajado_m ? 'nieve' : 'mixta';
    return h.cota_estado === 'CENSURADA_SUPERFICIE' ? 'desconocido' : 'lluvia';   // la cota es «≤ superficie del modelo», no «= superficie»
  }
  /** Fase de un bloque: una hora sin saber lo deja sin saber; horas distintas y conocidas son una mezcla. */
  function faseBloque(f) { return f.includes('desconocido') ? 'desconocido' : f.every(x => x === f[0]) ? f[0] : 'mixta'; }

  /** Perfiles horarios que tocan al punto. En la divisoria el motor mira los dos y toma, en cada hora, la cota más baja. */
  function perfilesDe(core, fila) {
    const n = fila.cotas && fila.cotas.perfil, nombres = fila.vertiente === 'divisoria' && [null, undefined, 'norte', 'sur'].includes(n) ? ['norte', 'sur'] : n ? [n] : [];
    const mapas = nombres.map(k => new Map(((core.perfil || {})[k] || []).map(h => [E.ms(E.utc(h.t)), h]))).filter(m => m.size), cota = h => h.cota_copo_m ?? 1e9;
    const elegido = new Map(); for (const m of mapas) for (const [t, h] of m) if (!elegido.has(t) || cota(h) < cota(elegido.get(t))) elegido.set(t, h);
    return {nombres: mapas.length ? nombres : [], elegido, todos: t => mapas.map(m => m.get(t)).filter(Boolean)};
  }

  /** El estado del motor depende de la lluvia de su perfil (ARPEGE), que puede estar seco cuando el modelo del punto da lluvia.
      Por eso basta la capa cálida, o que el motor no lo sepa, para no poder descartarla. */
  const engelante = h => !!h.capa_calida || h.riesgo_engelante_estado !== 'no_segun_modelo';
  const TEMPLADO_C = 2;                                    // supuesto: con más de 2 °C a la altitud del punto en todo el bloque se descarta

  /** El motor puede publicar sin ningún perfil (por ejemplo, si el proveedor corta por cuota): entonces no hay cota en ningún sitio. */
  const sinPerfil = core => !Object.values(core.perfil || {}).some(v => v && v.length);
  /** Un solo modelo para todo el punto: el primero de la lista del motor con precipitación. */
  function modeloDe(core, serie) {
    return [...(core.modelos_esperados || []), ...(core.modelos || []), ...Object.keys(serie.m)].find(m => serie.m[m] && (serie.m[m].precipitation || []).some(v => v != null)) || null;
  }

  function punto(core, series, id, ahora) {
    const templado = i => { const t = [temp[i], temp[i + 1]]; return t.every(v => v != null && v > TEMPLADO_C); };
    const p = core.pois.find(q => q.id === id), s = series[id], fila = (core.puntos || []).find(q => q.id === id) || {}, altitud = p.alt_dem ?? p.alt_ref, t0 = E.ms(ahora);
    const perfil = perfilesDe(core, fila), modelo = s ? modeloDe(core, s) : null, lluvia = modelo ? s.m[modelo].precipitation : [], temp = modelo && s.m[modelo].temperature_2m || [], cache = core.fuentes_edad_min || {};
    let n = lluvia.length; while (n && lluvia[n - 1] == null) n--;                                      // el modelo termina aquí
    const serie = [];
    for (let i = 0; i < n; i++) {
      // Bloque del motor: suma de las horas t, t+1 y t+2, cada una con lo caído en la hora anterior
      const t = E.ms(E.utc(s.time[i])), ini = t - HORA, fin = t + 2 * HORA; if (fin <= t0 || fin > t0 + MAX_H * HORA) continue;
      const horas = [t, t + HORA, fin], h = horas.map(x => perfil.elegido.get(x)), k = faseBloque(h.map(x => faseHora(x, altitud))), precip = lluvia[i];
      const fase = precip == null ? 'desconocido' : precip < E.SECO ? 'seco' : k;
      serie.push({t: E.iso(t), ini: E.iso(ini), fin: E.iso(fin), precip, fase, faseDebil: k, motivo: fase !== 'desconocido' ? null : precip == null ? 'sin_dato' : 'fase',
        cuaja: fase === 'nieve' && h.every(x => x.cota_acum_m != null && altitud >= x.cota_acum_m),
        engelante: precip >= E.SECO && !templado(i) && horas.some(x => perfil.todos(x).some(engelante))});
    }
    // Por día local: extremos de la temperatura cada 3 h y suma de lo previsto
    const dias = []; serie.forEach(b => { const k = E.local(E.iso((E.ms(b.ini) + E.ms(b.fin)) / 2), 'es', {day: 'numeric', month: 'numeric'}), T = temp[s.time.findIndex(x => E.utc(x) === b.t)]; let q = dias.at(-1); if (!q || q.k !== k) dias.push(q = {k, t: E.iso((E.ms(b.ini) + E.ms(b.fin)) / 2), ini: b.ini, min: null, max: null, mm: null, parcial: false}); q.fin = b.fin;
      if (T != null) { q.min = q.min == null ? T : Math.min(q.min, T); q.max = q.max == null ? T : Math.max(q.max, T); } if (b.precip == null) q.parcial = true; else q.mm = (q.mm || 0) + b.precip; });
    // Si el modelo del punto sale seco y otro da 1 mm o más (supuesto) en el mismo plazo, se dice
    const seco = serie.length > 0 && serie.every(b => b.precip != null && b.precip < E.SECO), discrepan = [];
    if (seco) for (const m of core.modelos_esperados || core.modelos || []) { if (m === modelo || !s.m[m]) continue; const pr = s.m[m].precipitation || [], l = serie.map(b => pr[s.time.findIndex(x => E.utc(x) === b.t)]).filter(v => v != null), mm = l.reduce((a, v) => a + v, 0); if (mm >= 1) discrepan.push({nombre: (core.modelo_nombre || {})[m] || m, mm}); }
    // Qué dan los demás modelos cuando el del punto se acaba, aunque discrepen. No se suma ni se le pone fase
    const despues = {fin: serie.length ? serie.at(-1).fin : null, otros: []}; if (serie.length) for (const m of core.modelos_esperados || core.modelos || []) {
      if (m === modelo || !s.m[m]) continue; const pr = s.m[m].precipitation || [], l = s.time.map((x, i) => [E.ms(E.utc(x)), pr[i]]).filter(([x, v]) => x - HORA >= E.ms(despues.fin) && v != null); if (!l.length) continue;
      despues.otros.push({nombre: (core.modelo_nombre || {})[m] || m, hasta: E.iso(l.at(-1)[0] + 2 * HORA), mm: l.reduce((a, [, v]) => a + v, 0), hay: l.some(([, v]) => v >= E.SECO)});
    }
    // El primer y el último día suelen estar a medias: sin decirlo, un «0,0 mm» parecería de todo el día
    const h = t => +E.local(t, 'es', {hour: '2-digit', hourCycle: 'h23'}); if (dias.length) { const a = dias[0], z = dias.at(-1); a.desde = h(a.ini) >= 2 && h(a.ini) < 22 ? a.ini : null; z.hasta = h(z.fin) >= 2 && h(z.fin) < 22 ? z.fin : null; }
    const hasta = serie.length ? E.ms(serie[serie.length - 1].fin) : t0;
    const cotas = [...perfil.elegido].filter(([t]) => t >= t0 - HORA && t <= hasta).sort((a, b) => a[0] - b[0]).map(([t, h]) => ({t: E.iso(t), cota: h.cota_condicion === 'GLACIACION_DUDOSA' ? null : h.cota_copo_m, tope: h.cota_estado === 'CENSURADA_SUPERFICIE'}));
    // El motor puede publicar con la previsión en caché: cuenta la parte más vieja, no la hora de publicación
    const edad = minutos(ahora, core.issued) + Math.max(cache.puntos || 0, cache.perfil || 0), antiguo = edad > ANTIGUO_MIN;
    const m = modelo && fila.modelos && fila.modelos[modelo], cob = m && m.coverage && m.coverage['wind_gusts_10m:0-24h'];
    return {p, altitud, serie, cotas, modelo, modeloNombre: (core.modelo_nombre || {})[modelo] || modelo, perfiles: perfil.nombres, sinPerfil: sinPerfil(core), dias, discrepan, despues, edad, antiguo,
      racha: !antiguo && m && m.racha24 != null ? {valor: m.racha24, parcial: !(cob && cob.complete)} : null, medido: medido(core, p, altitud, ahora), avisos: avisos(core, p, ahora)};
  }

  /** Estación que representa al punto: cercana, a altitud parecida y, si puede ser, reciente. Si no la hay, no se toma prestada otra.
      Meteociel no se usa: su posición es aproximada y en Targassonne se aparta casi 4 km de la oficial. */
  function medido(core, p, altitud, ahora) {
    const km = o => Math.hypot((o.lat - p.lat) * 111.2, (o.lon - p.lon) * 82), obs = core.obs || [];
    const vieja = o => minutos(ahora, o.t) > VIEJO_MIN;
    const o = obs.filter(o => o.T != null && o.alt != null && Number.isFinite(E.ms(o.t)) && km(o) <= CERCA_KM && Math.abs(o.alt - altitud) <= CERCA_M && o.red !== 'Meteociel')
      .sort((a, b) => vieja(a) - vieja(b) || km(a) - km(b))[0];
    if (!o) return null;
    return {nombre: o.nombre, red: o.red, T: o.T, viento: o.viento, edad: minutos(ahora, o.t), viejo: vieja(o), km: km(o), desnivel: Math.round(o.alt - altitud), aproximada: ['Meteoclimatic', 'ClimayNievePirineos'].includes(o.red)};
  }

  /** Vigencia con lo que declara el motor (`cap_window`): sin inicio u hora dudosa es «posible»; sin fin no es «terminado». */
  function estadoAviso(a, ahora) {
    const t = E.ms(ahora), desde = E.ms(a.desde), hasta = E.ms(a.hasta), dudoso = a.vigencia === 'SIN HORARIO VERIFICABLE' || !Number.isFinite(desde);
    if (Number.isFinite(hasta) && t >= hasta + (dudoso ? 3 * HORA : 0)) return 'fin';
    if (dudoso) return t < desde - 3 * HORA ? 'antesDudoso' : 'posible';
    if (t < desde) return 'antes';
    if (Number.isFinite(hasta)) return 'vigor';
    return t > E.ms(a.caduca_prudente) ? 'posible' : 'sinFin';            // pasado el margen prudente del motor ya no se afirma
  }

  function avisos(core, p, ahora) {
    const z = PUNTO[p.id] || ZONA[p.zona] || {pais: null, area: null}, a = avisosDe(core, z, ahora); if (!z.frontera) return a;
    const b = avisosDe(core, z.frontera, ahora);
    return {...a, zona: 'frontera', lista: [...a.lista, ...b.lista].sort(porNivel), edad: Math.max(a.edad, b.edad), consultado: a.consultado && b.consultado, fuente: [a.fuente, b.fuente].filter(Boolean).join(' + ')};
  }
  const ORDEN = {vigor: 0, sinFin: 0, posible: 1, antes: 2, antesDudoso: 2};
  const porNivel = (a, b) => (NIVEL[b.nivel] ?? 4) - (NIVEL[a.nivel] ?? 4) || ORDEN[a.estado] - ORDEN[b.estado] || (E.ms(a.desde) || 0) - (E.ms(b.desde) || 0);

  function avisosDe(core, z, ahora) {
    const cob = (core.avisos_cobertura || []).find(c => c.pais === z.pais) || null;
    // El motor puede servir la consulta de avisos desde su caché: su edad se suma a la del cálculo
    const cache = (core.fuentes_edad_min || {})[z.pais === 'spain' ? 'aemet_cap' : 'avisos'] || 0, edad = minutos(ahora, core.issued) + cache;
    const lista = z.sinConsulta ? [] : (core.avisos || []).filter(a => a.pais === z.pais && !a.error).map(a => {
      const area = AREAS.find(k => normal(a.area) === k) || null;                          // un nombre que no se reconoce se enseña y se dice que no se sabe
      return {...a, fuenteConsulta: cob && cob.fuente, estado: estadoAviso(a, ahora), afecta: area && z.area ? area === z.area : null};
    }).filter(a => a.afecta !== false && a.estado !== 'fin').sort(porNivel);
    return {pais: z.pais, zona: z.pais, sinConsulta: z.sinConsulta || null, lista, edad, consultado: !!z.pais && !z.sinConsulta && edad <= ANTIGUO_MIN && !!cob && cob.estado === 'ok', fuente: cob && cob.fuente};
  }

  /** Las partes se descargan por separado: si no empiezan a la misma hora y nada venía de caché, son de generaciones distintas.
      Dos generaciones de la misma hora no se pueden distinguir con lo que hoy se publica. */
  function coherente(core, series) {
    const a = Object.values(core.perfil || {}).map(v => v[0] && v[0].t).filter(Boolean), b = Object.values(series).map(s => s.time && s.time[0]).filter(Boolean), c = core.fuentes_edad_min || {};
    if (!core.issued || !(core.pois || []).length || !b.length || new Set(b).size !== 1) return false;
    return !!(c.puntos || c.perfil) || a.every(t => t === b[0]);
  }

  return {punto, sinPerfil, perfilesDe, faseHora, faseBloque, estadoAviso, coherente, CERCA_KM, CERCA_M};
});
