/* «Hoy» con los datos publicados por el motor. Solo lee; nunca pinta ejemplo cuando falta lo real. */
(async function () {
  'use strict';
  const E = window.VNextEstado, R = window.VNextReales, $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
  let idioma = 'es', partes = null, fallo = null, id = 'font_romeu', pintado = 0, firma = '';
  const X = window.VNextTextoHtml(() => idioma), {T, esc, di, num, hora, dia, lapso, vivo, sello} = X, H = window.VNextHoy(X, () => idioma);
  const base = $('meta[name=vnext-datos]').content, copia = !/^https?:/.test(base);

  const nivel = a => T().nivel[a.nivel] || a.nivel || di('desc'), momento = t => dia(t) + ' ' + hora(t), hay = t => Number.isFinite(E.ms(t));
  const plazo = a => hay(a.desde) && hay(a.hasta) ? di('vigencia', {a: momento(a.desde), b: momento(a.hasta)}) : hay(a.desde) ? di('real.desde', {a: momento(a.desde)}) : hay(a.hasta) ? di('real.hastaSolo', {b: momento(a.hasta)}) : di('real.sinHoras');
  function tarjeta(a, d) {
    const m = String(a.evento || '').trim().match(/^(?:minor|moderate|severe|extreme)\s+([a-z-]+?)\s+warning$/i), tipo = m && T().tipoAviso[m[1].toLowerCase()], clase = {amarillo: 'n-amarillo', naranja: '', rojo: 'n-rojo'}[a.nivel] ?? 'n-otro';
    return `<div class="oficial ${clase}">${sello('aviso_oficial')}<strong>${esc(nivel(a))}. ${tipo ? di('avisoPor', {t: tipo}) : esc(a.evento || di('real.sinTipo'))}</strong><p>${esc(a.fuenteConsulta || '')} · ${esc(a.area)}${hay(a.emitido) ? '. ' + di('real.emitido', {t: momento(a.emitido)}) : ''}</p>
      <p class="vigor">${a.afecta ? di('real.todaZona', {p: esc(d.p.nombre), z: esc(a.area)}) : di('real.noZona', {p: esc(d.p.nombre)})}</p><p>${plazo(a)}</p>
      <p class="vigor">${di('real.horas.' + a.estado)}</p>${tipo ? `<p><small>${di('real.original', {t: `<span lang="en">${esc(a.evento)}</span>`})}</small></p>` : ''}</div>`;
  }
  function avisosHtml(d) {
    const v = d.avisos, l = v.lista, caja = t => `<p class="vacio">${sello('desconocido')} ${t}</p>`;
    if (!v.pais || v.sinConsulta) return caja(di('real.sinZona', {z: v.sinConsulta || di('real.estaZona')}));
    const z = di('real.zona.' + v.zona), falta = v.consultado ? '' : caja(di('real.noConsulta', {z}));
    if (!l.length) return falta || `<p class="vacio">${di('real.sinAvisos', {z, f: esc(v.fuente), x: vivo(v.edad)})}</p>`;
    return falta + tarjeta(l[0], d) + (l.length > 1 ? `<details><summary>${di('real.hasta', {n: l.length - 1, v: esc(nivel(l[1]).toLowerCase())})}</summary>${l.slice(1).map(a => tarjeta(a, d)).join('')}</details>` : '');
  }

  const calcular = () => R.punto(partes.core, partes.series, id, new Date().toISOString());
  /** Lo que obliga a repintar. La antigüedad avanza sola sin tocar el resto de la página. */
  const huella = d => JSON.stringify([d.serie[0] && d.serie[0].t, d.antiguo, d.medido && [d.medido.nombre, d.medido.viejo], d.avisos.consultado, d.avisos.lista.map(a => [a.area, a.desde, a.estado])]);

  function pintar(anunciar) {
    const con = document.activeElement && document.activeElement.id, abiertos = $$('#hoy details').map(e => e.open);
    document.documentElement.lang = idioma; $('#ejemplo').textContent = di('real.cartel');
    $('#idioma').textContent = idioma === 'es' ? 'EN' : 'ES'; $('#idioma').lang = idioma === 'es' ? 'en' : 'es'; $('#idioma').setAttribute('aria-label', idioma === 'es' ? 'Switch to English' : 'Cambiar a español');
    if (!partes) {
      $('#hoy').innerHTML = `<h2>${di('real.titulo')}</h2><p class="${fallo ? 'vacio' : ''}">${fallo ? sello('desconocido') + ' ' : ''}${di('real.' + (fallo || 'cargando'))}</p>${fallo ? `<button class="principal" id="otra">${di('reintentar')}</button>` : ''}`;
      if (fallo) { $('#otra').onclick = cargar; $('#anuncio').textContent = di('real.' + fallo); } return;
    }
    const {core} = partes, d = calcular(), o = d.medido, nieve = d.serie.filter(s => s.fase === 'nieve'), llueve = d.serie.some(s => s.precip >= E.SECO);
    const perfil = d.perfiles.length > 1 ? di('real.divisoria') : d.perfiles.length ? T().real.perfil[d.perfiles[0]] || esc(d.perfiles[0]) : '';
    $('#hoy').innerHTML = H.html({...d,
      opciones: core.pois.slice().sort((a, b) => a.nombre.localeCompare(b.nombre)).map(p => `<option value="${esc(p.id)}" ${p.id === id ? 'selected' : ''}>${esc(p.nombre)}</option>`).join(''),
      antes: `<p class="edad">${di('real.calculado', {x: di('hace', {x: vivo(d.edad)})})} ${d.antiguo ? `<b>${di('real.antiguo')}</b>` : ''} ${copia ? di('real.captura') : ''}</p>`,
      notas: [...(nieve.some(s => !s.cuaja) ? [di('real.cuaja')] : []), ...(d.serie.some(s => s.engelante) ? [di('real.engelante')] : [])],
      avisos: avisosHtml(d), origen: d.modelo ? di(perfil ? 'real.origen' : 'real.sinPerfil', {m: esc(d.modeloNombre), v: perfil}) : '',
      medido: o && {...o, donde: di(o.aproximada ? 'real.dondeAprox' : 'real.donde', {n: esc(o.nombre), r: esc(o.red), k: o.aproximada ? num(Math.max(1, o.km)) : num(o.km, 1), d: num(Math.abs(o.desnivel)), s: di('real.' + (o.desnivel < 0 ? 'menos' : 'mas'))})}, sinMedida: 'real.sinEstacion',
      noSabe: llueve ? [di('real.hielo')] : [], acciones: copia ? '' : `<p><a href="index.html">${di('real.aEjemplo')}</a></p>`,
      fuentes: `${di('real.fuentes')} ${d.modelo === 'metno' ? di('real.metno') + ' ' : ''}${(core.atribuciones || []).map(esc).join('. ')}`});
    $('#punto-hoy').onchange = e => { id = e.target.value; pintar(true); };
    $$('#hoy details').forEach((e, i) => { e.open = !!abiertos[i] && !anunciar; });
    if (con && document.activeElement.id !== con && document.getElementById(con)) document.getElementById(con).focus({preventScroll: true});
    if (anunciar) $('#anuncio').textContent = $('.respuesta').textContent;
    pintado = Date.now(); firma = huella(d);
  }

  async function cargar() {
    fallo = null; pintar();
    try {
      const {parts} = await window.meteoLoadDomain('pirineo', ['core', 'series'], base);
      if (!R.coherente(parts.core, parts.series)) fallo = 'mezcla';
      else { partes = parts; if (!parts.core.pois.some(p => p.id === id)) id = parts.core.pois[0].id; pintar(true); }
    } catch (_) { partes = null; fallo = 'error'; }
    if (fallo) pintar();
    document.documentElement.dataset.listo = fallo || 'reales';
  }
  $('#idioma').onclick = () => { idioma = idioma === 'es' ? 'en' : 'es'; pintar(true); };
  setInterval(() => {
    if (!partes) return;
    if (huella(calcular()) !== firma) return pintar();
    const pasados = Math.round((Date.now() - pintado) / 6e4); $$('#hoy [data-min]').forEach(e => { e.textContent = lapso(+e.dataset.min + pasados); });
  }, 6e4);
  await cargar();
})();
