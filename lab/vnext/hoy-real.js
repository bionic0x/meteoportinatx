/* «Hoy» con los datos publicados por el motor. Solo lee; nunca pinta ejemplo cuando falta lo real. */
(async function () {
  'use strict';
  const E = window.VNextEstado, R = window.VNextReales, $ = s => document.querySelector(s);
  let idioma = 'es', partes = null, fallo = null, id = 'font_romeu';
  const X = window.VNextTextoHtml(() => idioma), {T, esc, di, num, hora, dia, lapso, sello} = X, H = window.VNextHoy(X, () => idioma);
  const base = $('meta[name=vnext-datos]').content, copia = !/^https?:/.test(base);

  function tarjeta(a, d) {
    const m = String(a.evento).trim().match(/^(?:minor|moderate|severe|extreme)\s+([a-z-]+?)\s+warning$/i), tipo = m && T().tipoAviso[m[1].toLowerCase()];
    return `<div class="oficial">${sello('aviso_oficial')}<strong>${esc(T().nivel[a.nivel] || a.nivel)}. ${tipo ? di('avisoPor', {t: tipo}) : esc(a.evento)}</strong><p>${esc(d.avisos.fuente || '')} · ${esc(a.area)}</p>
      <p class="vigor">${a.afecta ? di('real.todaZona', {p: esc(d.p.nombre), z: esc(a.area)}) : di('real.noZona', {p: esc(d.p.nombre)})}</p><p>${di('vigencia', {a: dia(a.desde) + ' ' + hora(a.desde), b: dia(a.hasta) + ' ' + hora(a.hasta)})}</p>
      <p class="vigor">${di('vigHoy.' + a.estado)}</p>${tipo ? `<p><small>${di('real.original', {t: esc(a.evento)})}</small></p>` : ''}</div>`;
  }
  function avisosHtml(d) {
    const v = d.avisos, z = di('real.zona.' + v.pais), l = v.lista, falta = v.consultado ? '' : `<p class="vacio">${sello('desconocido')} ${di('real.noConsulta', {z})}</p>`;
    if (!l.length) return falta || `<p class="vacio">${di('real.sinAvisos', {z, f: esc(v.fuente), x: lapso(v.edad)})}</p>`;
    return falta + tarjeta(l[0], d) + (l.length > 1 ? `<details><summary>${di('real.otros', {n: l.length - 1})}</summary>${l.slice(1).map(a => tarjeta(a, d)).join('')}</details>` : '');
  }

  function pintar() {
    const con = document.activeElement && document.activeElement.id;
    document.documentElement.lang = idioma; $('#ejemplo').textContent = di('real.cartel');
    $('#idioma').textContent = idioma === 'es' ? 'EN' : 'ES'; $('#idioma').lang = idioma === 'es' ? 'en' : 'es'; $('#idioma').setAttribute('aria-label', idioma === 'es' ? 'Switch to English' : 'Cambiar a español');
    if (!partes) {
      $('#hoy').innerHTML = `<h2>${di('real.titulo')}</h2><p class="${fallo ? 'vacio' : ''}">${fallo ? sello('desconocido') + ' ' : ''}${di('real.' + (fallo || 'cargando'))}</p>${fallo ? `<button class="principal" id="otra">${di('reintentar')}</button>` : ''}`;
      if (fallo) $('#otra').onclick = cargar; return;
    }
    const {core, series} = partes, ahora = new Date().toISOString(), d = R.punto(core, series, id, ahora), o = d.medido;
    const lluvia = d.serie.some(s => s.precip >= E.SECO), nieve = d.serie.filter(s => s.fase === 'nieve');
    $('#hoy').innerHTML = H.html({...d, porFase: d.serie.some(s => s.motivo === 'fase'),
      opciones: core.pois.slice().sort((a, b) => a.nombre.localeCompare(b.nombre)).map(p => `<option value="${esc(p.id)}" ${p.id === id ? 'selected' : ''}>${esc(p.nombre)}</option>`).join(''),
      antes: `<p class="edad">${di('real.calculado', {x: di('hace', {x: lapso(d.edad)})})} ${d.antiguo ? `<b>${di('real.antiguo')}</b>` : ''} ${copia ? di('real.captura') : ''}</p>`,
      notas: [...(nieve.some(s => !s.cuaja) ? [di('real.cuaja')] : []), ...(d.serie.some(s => s.engelante) ? [di('real.engelante')] : [])],
      avisos: avisosHtml(d), origen: d.modelo ? di(d.perfil ? 'real.origen' : 'real.sinPerfil', {m: esc(d.modeloNombre), v: d.perfil ? di('real.perfil.' + d.perfil) : ''}) : '',
      medido: o && {...o, donde: di('real.donde', {n: esc(o.nombre), r: esc(o.red), k: num(o.km, 1), d: num(Math.abs(o.desnivel)), s: di('real.' + (o.desnivel < 0 ? 'menos' : 'mas'))})}, sinMedida: 'real.sinEstacion',
      noSabe: lluvia ? [di('real.hielo')] : [], acciones: copia ? '' : `<p><a href="index.html">${di('real.aEjemplo')}</a></p>`,
      fuentes: `${di('real.fuentes')} ${(core.atribuciones || []).map(esc).join('. ')}`});
    $('#punto-hoy').onchange = e => { id = e.target.value; pintar(); };
    if (con && document.getElementById(con)) document.getElementById(con).focus({preventScroll: true});
  }

  async function cargar() {
    fallo = null; pintar();
    try {
      const {parts} = await window.meteoLoadDomain('pirineo', ['core', 'series'], base);
      if (!R.coherente(parts.core, parts.series)) fallo = 'mezcla'; else { partes = parts; if (!parts.core.pois.some(p => p.id === id)) id = parts.core.pois[0].id; }
    } catch (_) { fallo = 'error'; }
    pintar(); document.documentElement.dataset.listo = fallo || 'reales';
  }
  $('#idioma').onclick = () => { idioma = idioma === 'es' ? 'en' : 'es'; pintar(); };
  setInterval(() => partes && document.activeElement?.id !== 'punto-hoy' && pintar(), 6e4);          // la antigüedad y la vigencia avanzan solas
  await cargar();
})();
