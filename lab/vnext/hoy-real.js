/* «Hoy» con los datos publicados por el motor. Solo lee; nunca pinta ejemplo cuando falta lo real. */
(async function () {
  'use strict';
  const E = window.VNextEstado, R = window.VNextReales, $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
  let idioma = window.VNextIdioma(), partes = null, fallo = null, id = (location.hash.match(/foco=(\w+)/) || [])[1] || 'font_romeu', pintado = 0, firma = '';
  const X = window.VNextTextoHtml(() => idioma), {esc, di, lapso, sello} = X, H = window.VNextHoy(X, () => idioma);
  const base = $('meta[name=vnext-datos]').content, copia = !/^(https?:|\.\.\/api\/)/.test(base), mapa = $('meta[name=vnext-mapa]').content;      // vacío si se publica «Hoy» sola

  const comun = window.VNextHoyReal(X, H, () => idioma);
  const calcular = () => R.punto(partes.core, partes.series, id, new Date().toISOString());
  /** Lo que obliga a repintar. La antigüedad avanza sola sin tocar el resto de la página. */
  const huella = d => JSON.stringify([d.serie[0] && d.serie[0].t, d.antiguo, d.medido && [d.medido.nombre, d.medido.viejo], d.avisos.consultado, d.avisos.lista.map(a => [a.area, a.desde, a.estado])]);

  function pintar(anunciar) {
    const con = document.activeElement && document.activeElement.id, abiertos = $$('#hoy details').map(e => e.open);
    document.documentElement.lang = idioma; $('#ejemplo').textContent = di('real.cartel');
    $('#idioma').textContent = idioma === 'es' ? 'EN' : 'ES'; $('#idioma').lang = idioma === 'es' ? 'en' : 'es'; $('#idioma').setAttribute('aria-label', idioma === 'es' ? 'Switch to English' : 'Cambiar a español');
    if (!partes) {
      $('#hoy').innerHTML = `<h2>${di('real.titulo')}</h2><p class="${fallo ? 'vacio' : ''}">${fallo ? sello('desconocido') + ' ' : ''}${di('real.' + (fallo || 'cargando'))}</p>${fallo ? `<button class="principal" id="otra">${di('reintentar')}</button><p>${comun.oficiales()}</p>${copia ? '' : `<p><a href="${esc(base.replace(/api\/$/, ''))}">${di('real.consola')}</a></p>`}` : ''}`;
      if (fallo) { $('#otra').onclick = cargar; $('#anuncio').textContent = di('real.' + fallo); } return;
    }
    const {core} = partes, d = calcular();
    $('#hoy').innerHTML = comun.html(core, d, {copia, acciones: copia ? '' : `${mapa ? `<p><a href="${esc(mapa)}${idioma === 'en' ? '&lang=en' : ''}#foco=${esc(id)}">${di('real.aMapa')}</a></p>` : ''}<p><a href="${esc(base.replace(/api\/$/, ''))}">${di('real.consola')}</a></p>`,
      opciones: core.pois.slice().sort((a, b) => a.nombre.localeCompare(b.nombre)).map(p => `<option value="${esc(p.id)}" ${p.id === id ? 'selected' : ''}>${esc(p.nombre)}</option>`).join('')});
    $('#punto-hoy').onchange = e => { id = e.target.value; try { history.replaceState(null, '', '#foco=' + id); } catch (_) { /* página incrustada */ } pintar(true); };
    $$('#hoy details').forEach((e, i) => { e.open = !!abiertos[i] && !anunciar; });
    if (con && document.activeElement.id !== con && document.getElementById(con)) document.getElementById(con).focus({preventScroll: true});
    if (anunciar) $('#anuncio').textContent = $('.respuesta').textContent;
    pintado = Date.now(); firma = huella(d);
  }

  async function cargar() {
    fallo = null; pintar();
    try {
      const {parts} = await window.VNextPlazo(window.meteoLoadDomain('pirineo', ['core', 'series'], base));
      if (!R.coherente(parts.core, parts.series)) fallo = 'mezcla';
      else { partes = parts; if (!parts.core.pois.some(p => p.id === id)) id = parts.core.pois[0].id; pintar(true); }
    } catch (_) { partes = null; fallo = 'error'; }
    if (fallo) pintar();
    document.documentElement.dataset.listo = fallo || 'reales';
  }
  $('#idioma').onclick = () => { idioma = idioma === 'es' ? 'en' : 'es'; window.VNextIdioma(idioma); pintar(true); };
  window.VNextTipos();
  addEventListener('hashchange', () => { const q = (location.hash.match(/foco=(\w+)/) || [])[1]; if (partes && partes.core.pois.some(p => p.id === q)) { id = q; pintar(true); } });
  setInterval(() => {
    if (!partes) return;
    if (huella(calcular()) !== firma) return pintar();
    const pasados = Math.round((Date.now() - pintado) / 6e4); $$('#hoy [data-min]').forEach(e => { e.textContent = lapso(+e.dataset.min + pasados); });
  }, 6e4);
  await cargar();
})();
