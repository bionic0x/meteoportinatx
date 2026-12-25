/* EstadoVisual del prototipo vNext G2 (#144): lógica pura del contrato, sin DOM. */
(function (raiz, crear) {
  if (typeof module === 'object' && module.exports) module.exports = crear();
  else raiz.VNextEstado = crear();
})(typeof self === 'undefined' ? this : self, function () {
  'use strict';
  const ZONA = 'Europe/Madrid';
  const ms = t => Date.parse(t);
  const iso = m => new Date(m).toISOString().replace('.000Z', 'Z');
  // El contrato publica la hora de `grid` sin zona: es UTC.
  const utc = t => /Z$/.test(t) ? t : iso(ms(t + (t.length === 16 ? ':00Z' : 'Z')));

  /** Nunca salta en silencio: o hay dato exacto o se dice cuál es la hora más próxima y a cuánto está. */
  function datoEn(eje, t) {
    const i = eje.findIndex(x => ms(x) === ms(t));
    if (i >= 0) return {hay: true, indice: i};
    if (!eje.length) return {hay: false, proxima: null, minutos: null};
    let mejor = eje[0];
    for (const x of eje) if (Math.abs(ms(x) - ms(t)) < Math.abs(ms(mejor) - ms(t))) mejor = x;
    return {hay: false, proxima: mejor, minutos: Math.round(Math.abs(ms(mejor) - ms(t)) / 60000)};
  }

  /** Pasos de la línea de tiempo: observado (con sus huecos) y, tras la última observación, pronóstico. */
  function pasos(observadas, huecos, previstas) {
    const vistos = observadas.map(t => ({t, naturaleza: 'observado'}))
      .concat(huecos.map(t => ({t, naturaleza: 'desconocido'}))).sort((a, b) => ms(a.t) - ms(b.t));
    const ultima = observadas.length ? Math.max(...observadas.map(ms)) : -Infinity;
    return vistos.concat(previstas.filter(t => ms(t) > ultima).map(t => ({t, naturaleza: 'pronostico'})));
  }

  /** La reproducción recorre un solo tramo: nunca enlaza lo observado con lo previsto. */
  function siguiente(lista, i) {
    const previsto = p => p.naturaleza === 'pronostico';
    return i + 1 < lista.length && previsto(lista[i + 1]) === previsto(lista[i]) ? i + 1 : null;
  }

  const formatos = new Map();                              // crear un formateador cuesta mucho más que usarlo
  function local(t, idioma, opciones) {
    const k = idioma + JSON.stringify(opciones); if (!formatos.has(k)) formatos.set(k, new Intl.DateTimeFormat(idioma === 'en' ? 'en-GB' : 'es-ES', {timeZone: ZONA, ...opciones}));
    return formatos.get(k).format(new Date(t));
  }
  const hora = (t, idioma) => local(t, idioma, {hour: '2-digit', minute: '2-digit', hourCycle: 'h23'});
  function desfase(t) {
    const d = new Date(t), en = z => new Date(d.toLocaleString('en-US', {timeZone: z}));
    const h = Math.round((en(ZONA) - en('UTC')) / 3600000);
    return 'UTC' + (h < 0 ? '−' : '+') + Math.abs(h);
  }

  const CLAVES = ['territorio', 'foco', 'corte', 'tiempo', 'modelo', 'nivel', 'capas'];
  /** Enlace para compartir: solo claves del contrato. Ni rutas GPX ni datos personales. */
  function aEnlace(e) {
    const q = new URLSearchParams();
    q.set('territorio', e.territorio);
    q.set('foco', e.foco.id || e.foco.lon.toFixed(3) + ',' + e.foco.lat.toFixed(3));
    q.set('corte', e.corte.a + '~' + e.corte.b);
    q.set('tiempo', e.tiempo.valido_utc);
    q.set('capas', e.capas.filter(c => c.visible).map(c => c.id).join(','));
    return q.toString();
  }
  function deEnlace(texto) {
    const q = new URLSearchParams(texto), s = {};
    for (const k of CLAVES) if (q.has(k)) s[k] = q.get(k);
    if (/^-?\d{1,3}\.\d+,-?\d{1,2}\.\d+$/.test(s.foco || '')) { const [lon, lat] = s.foco.split(',').map(Number); s.punto = {lon, lat}; }
    if (s.tiempo && !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(s.tiempo)) delete s.tiempo;
    return s;
  }

  function almacen(inicial) {
    let e = inicial;
    const oyentes = new Set();
    return {
      get valor() { return e; },
      cambiar(parcial) { e = {...e, ...parcial}; oyentes.forEach(f => f(e, parcial)); },
      escuchar(f) { oyentes.add(f); }
    };
  }

  /** Interpolación espacial entre celdas del mismo campo y la misma hora. Un vértice sin dato deja el punto sin dato. */
  function enRejilla(lats, lons, campo, lon, lat) {
    const fx = (lon - lons[0]) / (lons[1] - lons[0]), fy = (lat - lats[0]) / (lats[1] - lats[0]);
    const x = Math.floor(fx), y = Math.floor(fy), n = lons.length;
    if (x < 0 || y < 0 || x >= n - 1 || y >= lats.length - 1) return null;
    const a = campo[y * n + x], b = campo[y * n + x + 1], c = campo[(y + 1) * n + x], d = campo[(y + 1) * n + x + 1];
    if (a == null || b == null || c == null || d == null) return null;
    const u = fx - x, v = fy - y;
    return (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v;
  }

  /** Única regla de fase del prototipo: la usan la frase, los totales, el gráfico, la línea de tiempo y el mapa. */
  const SECO = 0.3;                                       // mm en 3 h
  function fase(precip, cota, altitud) {
    if (precip == null) return 'desconocido';
    if (precip < SECO) return 'seco';
    return cota == null ? 'desconocido' : altitud >= cota ? 'nieve' : 'lluvia';
  }

  /** Resumen de una serie de bloques de 3 h. Con horas sin dato, los totales son mínimos y así se marcan.
      Cada bloque puede traer ya su fase y su intervalo real (`ini`, `fin`); si no, se calculan aquí. */
  function resumen(serie, altitud) {
    const f = serie.map(s => s.fase || fase(s.precip, s.cota, altitud)), i = f.indexOf('nieve'), extremo = (k, m) => {
      const v = serie.map(s => s[k]).filter(x => x != null); return v.length ? {valor: m(...v), parcial: v.length < serie.length} : null; };
    let j = i; while (j >= 0 && f[j + 1] === 'nieve') j++;
    const m = f.indexOf('mixta'); let n = m; while (n >= 0 && f[n + 1] === 'mixta') n++;
    const fin = k => serie[k].fin || iso(ms(serie[k].t) + 108e5), debil = s => s.faseDebil || (s.cota == null ? 'desconocido' : altitud >= s.cota ? 'nieve' : 'lluvia');
    const horasSinDato = 3 * f.filter(x => x === 'desconocido').length;
    return {fases: f, nieva: i >= 0, desde: i < 0 ? null : serie[i].ini || serie[i].t, hasta: i < 0 ? null : fin(j), mixta: m < 0 ? null : {desde: serie[m].ini || serie[m].t, hasta: fin(n), sigue: f.slice(n + 1).includes('mixta'), finIncierto: f[n + 1] === 'desconocido', horas: 3 * f.filter(x => x === 'mixta').length},
      // Precipitación medible (0,1 mm) por debajo del umbral que no consta como lluvia: ni «nieva» ni un cero
      trazas: serie.reduce((a, s, k) => a + (f[k] === 'seco' && s.precip >= 0.1 && debil(s) !== 'lluvia' ? s.precip : 0), 0),
      sigue: f.slice(j + 1).includes('nieve') && i >= 0, finIncierto: i >= 0 && f[j + 1] === 'desconocido',
      horasSinDato, horasFase: 3 * serie.filter(s => s.motivo === 'fase').length, horas: 3 * serie.length,
      nieve_mm: !serie.length || horasSinDato === 3 * serie.length ? null : {valor: serie.reduce((a, s, k) => a + (f[k] === 'nieve' ? s.precip : 0), 0), parcial: horasSinDato > 0 || m >= 0},
      racha: extremo('racha', Math.max), cota: extremo('cota', Math.min)};
  }

  function dentro(contorno, lon, lat) {
    let d = false;
    for (let i = 0, j = contorno.length - 1; i < contorno.length; j = i++) {
      const [x, y] = contorno[i], [u, v] = contorno[j];
      if ((y > lat) !== (v > lat) && lon < (u - x) * (lat - y) / (v - y) + x) d = !d;
    }
    return d;
  }
  const vigencia = (aviso, t) => ms(t) < ms(aviso.desde) ? 'antes' : ms(t) < ms(aviso.hasta) ? 'vigor' : 'fin';

  return {datoEn, pasos, siguiente, local, hora, desfase, aEnlace, deEnlace, almacen, enRejilla, fase, resumen, dentro, vigencia, SECO, utc, iso, ms, CLAVES};
});
