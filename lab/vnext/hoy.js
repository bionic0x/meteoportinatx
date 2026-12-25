/* Pantalla «Hoy»: una sola implementación para el ejemplo (index.html) y para los datos reales (hoy.html).
   Recibe un modelo ya calculado y devuelve HTML. No descarga nada ni decide nada meteorológico. */
/** El idioma va en la dirección, no guardado en el navegador: se conserva al recargar, al compartir y entre las dos páginas. */
window.VNextIdioma = function (nuevo) {
  const u = new URL(location.href);
  if (nuevo) {
    if (nuevo === 'en') u.searchParams.set('lang', 'en'); else u.searchParams.delete('lang');
    try { history.replaceState(null, '', u.href.replace(/=(?=&|#|$)/g, '')); } catch (_) { /* página incrustada: el idioma vale hasta recargar */ }
  }
  return nuevo || (u.searchParams.get('lang') === 'en' ? 'en' : 'es');
};
/** Una descarga colgada no deja a nadie esperando: pasado el plazo se trata como fallo y se puede reintentar. */
window.VNextPlazo = (promesa, ms = 25000) => Promise.race([promesa, new Promise((_, no) => setTimeout(() => no(new Error('plazo')), ms))]);
/** Las tipografías se piden después de pintar: si no llegan, la página se lee igual con las del sistema. */
window.VNextTipos = function () {
  const l = document.createElement('link'); l.rel = 'stylesheet';
  l.href = 'https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@500;600&family=Public+Sans:wght@400;500;600;700&family=Saira+Condensed:wght@500;600;700&display=swap';
  document.head.append(l);
};
window.VNextTextoHtml = function (idioma) {
  'use strict';
  const E = window.VNextEstado, T = () => window.VNextTextos[idioma()];
  const esc = s => String(s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const di = (clave, v = {}) => clave.split('.').reduce((o, k) => o[k], T()).replace(/\{(\w+)\}/g, (_, k) => v[k] ?? '');
  const num = (w, d = 0) => { const v = Number((+w).toFixed(d)) === 0 ? 0 : w; return cifra(v, d); };                 // sin «−0»
  const cifra = (v, d) => new Intl.NumberFormat(idioma() === 'en' ? 'en-GB' : 'es-ES', {minimumFractionDigits: d, maximumFractionDigits: d}).format(v).replace('-', '−');
  const hora = t => E.hora(t, idioma()), dia = (t, largo) => E.local(t, idioma(), {weekday: largo ? 'long' : 'short', day: 'numeric'});
  const lapso = m => m < 120 ? di('min', {n: m}) : di('horas', {n: num(Math.round(m / 60))});
  const vivo = m => `<span data-min="${m}">${lapso(m)}</span>`;               // la página puede actualizarlo sin repintar
  const sello = n => `<em class="sello ${n}"><i></i>${T().n[n]}</em>`;
  const nombreModelo = n => idioma() === 'en' ? String(n).replace(/(\d),(\d)/g, '$1.$2') : String(n);
  return {T, esc, di, num, hora, dia, lapso, vivo, sello, nombreModelo};
};

window.VNextHoy = function (x, idioma) {
  'use strict';
  const E = window.VNextEstado, {T, esc, di, num, hora, dia, vivo, sello} = x;

  function frase(p, serie, altitud) {
    const r = E.resumen(serie, altitud), q = t => di('el', {d: E.local(t, idioma(), {weekday: 'long'}), h: hora(t)}), v = {p: p.nombre, n: r.horasSinDato, t: r.horas};
    if (r.nieva) return di(r.finIncierto ? r.horasFase ? 'hoyNievaFase' : 'hoyNievaMin' : 'hoyNieva', {...v, a: q(r.desde), b: dia(r.hasta) === dia(r.desde) ? di('las', {h: hora(r.hasta)}) : q(r.hasta)}) + (r.sigue ? ' ' + di('hoySigue') : '');
    if (r.mixta) return di(r.mixta.finIncierto ? 'hoyMixtaMin' : 'hoyMixta', {...v, a: q(r.mixta.desde), b: dia(r.mixta.hasta) === dia(r.mixta.desde) ? di('las', {h: hora(r.mixta.hasta)}) : q(r.mixta.hasta)}) + (r.mixta.sigue ? ' ' + di('hoySigueMixta') : '');
    // Hay precipitación y no se sabe la fase: se dice al menos cuándo y cuánta
    const dudosos = serie.filter((s, i) => r.fases[i] === 'desconocido' && s.precip != null);
    if (r.horasFase && dudosos.length) { const ini = dudosos[0].ini || dudosos[0].t, ult = dudosos.at(-1), fin = ult.fin || E.iso(E.ms(ult.t) + 108e5); return di('hoyFase', {...v, n: num(dudosos.reduce((a, s) => a + s.precip, 0), 1), a: q(ini), b: dia(fin) === dia(ini) ? di('las', {h: hora(fin)}) : q(fin)}); }
    return di(!r.horas || r.horasSinDato === r.horas && !r.horasFase ? 'hoyDesc' : r.horasFase ? 'hoyFase' : r.horasSinDato ? 'hoyNoParcial' : r.trazas ? 'hoyTrazas' : 'hoyNo', {...v, n: r.horasFase || v.n});
  }

  /** Cota de nieve frente a la altitud del punto, con la precipitación arriba. La trama tapa lo que no se sabe:
      toda la altura si falta la cota; solo por debajo si el perfil no ve más abajo (`tope`). */
  function grafico({p, altitud, serie, cotas, marca}) {
    if (!serie.length) return '';
    const W = 320, H = 168, medio = s => s.ini ? (E.ms(s.ini) + E.ms(s.fin)) / 2 : E.ms(s.t), zs = [altitud, ...cotas.map(c => c.cota).filter(c => c != null)];
    const t0 = Math.min(...serie.map(s => E.ms(s.ini || s.t)), ...cotas.map(c => E.ms(c.t))), t1 = Math.max(...serie.map(s => E.ms(s.fin || s.t)), ...cotas.map(c => E.ms(c.t)));
    let z0 = Math.floor((Math.min(...zs) - 100) / 500) * 500, z1 = Math.ceil((Math.max(...zs) + 100) / 500) * 500; if (z1 - z0 < 1500) z0 = Math.max(0, z1 - 1500);
    if (z1 - z0 < 1500) z1 = z0 + 1500;
    const X = t => 36 + (t - t0) / (t1 - t0) * (W - 44), y = z => 28 + (z1 - z) / (z1 - z0) * (H - 50), base = y(z0), lim = v => Math.min(W - 8, Math.max(36, v)).toFixed(1);
    const salto = z1 - z0 > 2500 ? 1000 : 500, ejes = []; for (let z = Math.ceil(z0 / salto) * salto; z <= z1; z += salto) ejes.push(z);
    const an = cotas.length > 1 ? E.ms(cotas[1].t) - E.ms(cotas[0].t) : 36e5, caja = (t, a, b, clase) => { const l = lim(X(t - an / 2)); return `<rect x="${l}" y="${a.toFixed(1)}" width="${(lim(X(t + an / 2)) - l).toFixed(1)}" height="${Math.max(0, b - a).toFixed(1)}" class="${clase}"/>`; };
    let linea = '', abierta = false, zonas = '';
    for (const c of cotas) {
      const t = E.ms(c.t); if (c.cota == null) { zonas += caja(t, 28, base, 'hueco'); abierta = false; continue; }
      if (altitud >= c.cota) zonas += caja(t, y(altitud), y(c.cota), 'frio');
      if (c.tope) zonas += caja(t, y(c.cota), base, 'hueco');
      linea += (abierta ? 'L' : 'M') + X(t).toFixed(1) + ' ' + y(c.cota).toFixed(1); abierta = true;
    }
    if (!cotas.length) zonas = `<rect x="36" y="28" width="${W - 44}" height="${base - 28}" class="hueco"/>`;
    const lluvia = serie.map(s => { const cx = X(medio(s)), k = s.fase || E.fase(s.precip, s.cota, altitud);
      return k === 'seco' ? '' : k === 'desconocido' ? `<path d="M${(cx - 5).toFixed(1)} 9l10 10m0-10l-10 10" class="nose"/>` : `<circle cx="${cx.toFixed(1)}" cy="14" r="${Math.min(8, 1.4 + Math.sqrt(s.precip) * 2).toFixed(1)}" class="${k}"/>`; }).join('');
    let dias = ''; for (let t = Math.ceil(t0 / 36e5) * 36e5, i = 0; t <= t1; t += 36e5) if (hora(t) === '00:00') { const cx = X(t); dias += `<line x1="${cx}" x2="${cx}" y1="28" y2="${base}" class="dia"/>${cx < W - 40 ? `<text x="${cx}" y="${H - 5}">${dia(t)}</text>` : ''}`; i++; }
    const rot = y(altitud) < 46 ? y(altitud) + 15 : y(altitud) - 6;
    return `<svg class="cota" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(frase(p, serie, altitud))}">${ejes.map(z => `<text x="31" y="${y(z) + 4}" class="eje">${z}</text><line x1="36" x2="${W - 8}" y1="${y(z)}" y2="${y(z)}" class="rejilla"/>`).join('')}${dias}${zonas}
      <line x1="36" x2="${W - 8}" y1="${y(altitud)}" y2="${y(altitud)}" class="bajo"/><line x1="36" x2="${W - 8}" y1="${y(altitud)}" y2="${y(altitud)}" class="altura"/><path d="${linea}" class="linea"/>${lluvia}
      ${marca != null && marca >= t0 && marca <= t1 ? `<line x1="${X(marca)}" x2="${X(marca)}" y1="4" y2="${base}" class="bajo"/><line x1="${X(marca)}" x2="${X(marca)}" y1="4" y2="${base}" class="hora"/>` : ''}<text x="${W - 9}" y="${rot}" class="rot halo">${num(altitud)} m</text></svg>`;
  }

  function html(m) {
    const r = E.resumen(m.serie, m.altitud), racha = m.racha === undefined ? r.racha : m.racha, o = m.medido;
    const mezcla = r.mixta && r.nieva ? `<p class="duda">${sello('pronostico')} ${di('hoyMezcla', {n: r.mixta.horas})}</p>` : '';
    const cifra = (v, un, d = 0) => v && !(v.parcial && v.valor === 0) ? `${num(v.valor, d)} <small>${un}${v.parcial ? ` ${di(v === total ? 'alMenos' : r.mixta ? 'alMenosMezcla' : r.horasFase ? 'alMenosFase' : 'alMenos')}` : ''}</small>` : `<span class="nada">${di('desc')}</span>`;
    const bajas = m.cotas.filter(c => c.cota != null).sort((a, b) => a.cota - b.cota || (b.tope ? 1 : 0) - (a.tope ? 1 : 0)), baja = bajas[0];
    const lluvia = m.serie.map(s => s.precip), total = lluvia.some(x => x != null) ? {valor: lluvia.reduce((a, x) => a + (x || 0), 0), parcial: lluvia.some(x => x == null)} : null;
    // «Inapreciable» solo si se conoce todo el plazo y nada pasa del umbral: con mezcla o huecos taparía lo que importa
    const debil = r.trazas && !r.nieva && !r.mixta && !r.horasSinDato;
    const duda = (r.nieva || r.mixta) && r.horasSinDato ? di(r.horasFase ? 'hoyDudaFase' : 'hoyDuda', {n: r.horasSinDato, t: r.horas}) : '';
    return `<select id="punto-hoy" aria-label="${di('cambiarPunto')}">${m.opciones}</select>
      ${m.antes || ''}<p class="respuesta">${esc(frase(m.p, m.serie, m.altitud))}</p>${duda ? `<p class="duda">${sello('desconocido')} ${duda}</p>` : ''}${mezcla}${debil ? `<p class="duda">${sello('pronostico')} ${di('hoyDebil', {n: num(r.trazas, 1)})}</p>` : ''}${m.despues ? `<p class="duda">${sello('pronostico')} ${m.despues}</p>` : ''}${(m.notas || []).map(n => `<p class="duda">${sello('diagnostico')} ${n}</p>`).join('')}
      ${m.avisos}
      <h2>${r.horas ? di('hoyPrevisto', {t: r.horas}) : di('hoySinPlazo')}</h2><dl class="tres"><div><dt>${di('nieveNueva')}</dt><dd>${debil ? `<span class="nada">${di('inapreciable')}</span>` : cifra(r.nieve_mm, 'mm', r.nieve_mm && r.nieve_mm.valor > 0 && r.nieve_mm.valor < 10 ? 1 : 0)}</dd></div><div><dt>${di('precipTotal')}</dt><dd>${cifra(total, 'mm', total && total.valor > 0 && total.valor < 10 ? 1 : 0)}</dd></div><div><dt>${di(m.racha === undefined ? 'rachaMax' : 'racha24')}</dt><dd>${racha ? `${num(racha.valor)} <small>km/h${racha.parcial ? ` ${di('alMenos')}` : ''}</small>` : cifra(null)}</dd></div><div><dt>${di('cotaMin')}</dt><dd>${baja ? `${num(baja.cota)} <small>m${baja.tope ? ` ${di('oMenos')}` : ''}</small>` : cifra(null)}</dd></div></dl>
      ${sello('pronostico')} <small>${m.origen} ${di('suma')}</small>${m.dias || ''}
      ${m.sinCota ? `<p class="duda">${sello('desconocido')} ${m.sinCota}</p>` : `<div class="lamina"><h3>${di('cotaPunto', {p: esc(m.p.nombre)})}</h3>${grafico(m)}<p class="pie">${di('cotaPie', {a: num(m.altitud)})}${r.mixta ? ' ' + di('cotaMixta') : ''}${m.cotas.some(c => c.tope) ? ' ' + di('cotaTope') : ''}</p></div>`}
      <h2>${di(o && o.viejo ? 'hoyMedidoAntes' : 'hoyMedido')}</h2>${o && o.T != null ? `<p class="medido"><b>${num(o.T, 1)} °C</b> ${o.viento == null ? '' : num(o.viento) + ' km/h'} <small>${di('hace', {x: vivo(o.edad)})}${o.viejo ? ', ' + di('viejo') : ''}</small></p>${sello('observado')}${o.donde ? ` <small>${o.donde}</small>` : ''}` : `<p>${sello('desconocido')} ${di(m.sinMedida)}</p>`}
      <h2>${di('hoyNoSabe')}</h2><ul>${[...(m.noSabe || []), ...T().noSabe.slice(0, -1), T().noSabe.at(-1) + (m.aludes ? ` <a href="${esc(m.aludes)}">${di('verBoletin')}</a>` : '')].map(t => `<li>${t}</li>`).join('')}</ul>
      ${m.acciones || ''}<p class="fuentes"><b>${di('sustituye')}</b> ${m.fuentes || di('fuentes')}</p>`;
  }
  return {frase, grafico, html};
};
