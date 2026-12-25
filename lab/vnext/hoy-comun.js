/* Partes de la pantalla «Hoy» con datos reales que comparten hoy.html y el mapa: avisos oficiales y contenido. */
window.VNextHoyReal = function (X, H) {
  'use strict';
  const E = window.VNextEstado, {T, esc, di, num, hora, dia, vivo, sello, nombreModelo} = X;
  const nivel = a => T().nivel[a.nivel] || a.nivel || di('desc'), momento = t => dia(t) + ' ' + hora(t), hay = t => Number.isFinite(E.ms(t));
  const plazo = a => hay(a.desde) && hay(a.hasta) ? di('vigencia', {a: momento(a.desde), b: momento(a.hasta)}) : hay(a.desde) ? di('real.desde', {a: momento(a.desde)}) : hay(a.hasta) ? di('real.hastaSolo', {b: momento(a.hasta)}) : di('real.sinHoras');
  const tipoDe = a => { const m = String(a.evento || '').trim().match(/^(?:minor|moderate|severe|extreme)\s+([a-z-]+?)\s+warning$/i); return m && T().tipoAviso[m[1].toLowerCase()]; };
  const clase = a => ({amarillo: 'n-amarillo', naranja: '', rojo: 'n-rojo'}[a.nivel] ?? 'n-otro'), titulo = a => { const t = tipoDe(a); return `${esc(nivel(a))}. ${t ? di('avisoPor', {t}) : esc(a.evento || di('real.sinTipo'))}`; };
  const zona = (a, p) => a.afecta ? di('real.todaZona', {p: esc(p.nombre), z: esc(a.area)}) : di('real.noZona', {p: esc(p.nombre)});
  function tarjeta(a, d) {
    const tipo = tipoDe(a);
    return `<div class="oficial ${clase(a)}">${sello('aviso_oficial')}<strong>${titulo(a)}</strong><p>${esc(a.fuenteConsulta || '')} · ${esc(a.area)}${hay(a.emitido) ? '. ' + di('real.emitido', {t: momento(a.emitido)}) : ''}</p>
      <p class="vigor">${zona(a, d.p)}</p><p>${plazo(a)}</p>
      <p class="vigor">${di('real.horas.' + a.estado)}</p>${tipo ? `<p><small>${di('real.original', {t: `<span lang="en">${esc(a.evento)}</span>`})}</small></p>` : ''}</div>`;
  }
  const caja = t => `<p class="vacio">${sello('desconocido')} ${t}</p>`;
  function vacio(v) {                                      // lo que se dice antes de la lista: zona sin consulta, consulta vieja o ningún aviso
    if (!v.pais || v.sinConsulta) return caja(di('real.sinZona', {z: v.sinConsulta || di('real.estaZona')}));
    const z = di('real.zona.' + v.zona); if (!v.consultado) return caja(di('real.noConsulta', {z}));
    return v.lista.length ? '' : `<p class="vacio">${di('real.sinAvisos', {z, f: esc(v.fuente), x: vivo(v.edad)})}</p>`;
  }
  function avisosHtml(d) {
    const l = d.avisos.lista; if (!d.avisos.pais || d.avisos.sinConsulta) return vacio(d.avisos);
    return vacio(d.avisos) + (l.length ? tarjeta(l[0], d) : '') + (l.length > 1 ? `<details><summary>${di('real.hasta', {n: l.length - 1, v: esc(nivel(l[1]).toLowerCase())})}</summary>${l.slice(1).map(a => tarjeta(a, d)).join('')}</details>` : '');
  }
  /** Tarjeta breve sobre el mapa. Siempre dice «ahora»: el motor no sabe qué avisos habrá a la hora elegida. */
  function avisoMapa(d) {
    const v = d.avisos, a = v.lista[0]; if (!a) return vacio(v);
    return (v.consultado ? '' : vacio(v)) + `<div class="oficial ${clase(a)}">${sello('aviso_oficial')}<strong>${titulo(a)}</strong><p>${esc(a.fuenteConsulta || '')} · ${esc(a.area)}</p><p>${a.afecta ? '' : zona(a, d.p) + ' '}${plazo(a)}</p><p class="vigor">${di('real.horas.' + a.estado)}${v.lista.length > 1 ? `. ${di('real.otros', {n: v.lista.length - 1})}` : ''}</p></div>`;
  }
  const avisoLinea = d => { const v = d.avisos, a = v.lista[0]; if (a) return `<b class="linea-aviso ${clase(a)}">${titulo(a)}</b> <span class="vigor">${v.consultado ? di('real.horas.' + a.estado) : di('real.sinConsultaCorto')}</span>`; return `${sello('desconocido')} ${di(v.consultado ? 'real.ningunoCorto' : 'real.sinConsultaCorto')}`; };
  const donde = o => di(o.aproximada ? 'real.dondeAprox' : 'real.donde', {n: esc(String(o.nombre).replace(` (${o.red})`, '')), r: esc(o.red), k: o.aproximada ? num(Math.max(1, o.km)) : num(o.km, 1), d: num(Math.abs(o.desnivel)), s: di('real.' + (o.desnivel < 0 ? 'menos' : 'mas'))});
  const fuentes = (core, modelo) => `${di('real.fuentes')} ${modelo === 'metno' ? di('real.metno') + ' ' : ''}${(core.atribuciones || []).map(t => `<span lang="${/dades|Generalitat/.test(t) ? 'ca' : /données/.test(t) ? 'fr' : 'es'}">${esc(t)}</span>`).join('. ')}`;
  const perfil = d => d.perfiles.length > 1 ? di('real.divisoria') : d.perfiles.length ? T().real.perfil[d.perfiles[0]] || esc(d.perfiles[0]) : '';
  /** Por días: temperatura y precipitación del mismo modelo, en el plazo que cubre. */
  const dias = d => d.dias.length ? `<div class="tabla"><table><caption>${di('porDias')}</caption><thead><tr><th scope="col">${di('diaCol')}</th><th scope="col">${di('tempCol')}</th><th scope="col">${di('precipCol')}</th></tr></thead><tbody>${d.dias.map(q => `<tr><th scope="row">${dia(q.t)}</th><td>${q.min == null ? di('desc') : Math.round(q.min) === Math.round(q.max) ? num(q.max) + ' °C' : di('entreTemp', {a: num(q.min), b: num(q.max)})}</td><td>${q.mm == null ? di('desc') : num(q.mm, 1) + ' mm' + (q.parcial ? ' ' + di('alMenos') : '')}</td></tr>`).join('')}</tbody></table></div>` : '';
  const despues = d => d.despues ? di('real.despues', {m: esc(nombreModelo(d.modeloNombre)), a: momento(d.despues.fin), o: esc(nombreModelo(d.despues.nombre)), n: num(d.despues.mm, d.despues.mm < 10 ? 1 : 0), b: momento(d.despues.hasta)}) : '';
  const ALUDES = {andorra: 'aludes_andorra', spain: 'aludes_meteocat', france: 'aludes_meteofrance'};
  const aludes = (core, d) => { const u = d.p.zona === 'Ribagorza' ? '' : (core.enlaces || {})[ALUDES[d.avisos.pais]]; return /^https:\/\//.test(u || '') ? u : ''; };
  function html(core, d, {opciones, copia, acciones}) {
    const o = d.medido, nieve = d.serie.filter(s => s.fase === 'nieve'), llueve = d.serie.some(s => s.precip >= E.SECO), pf = perfil(d);
    return H.html({...d, opciones,
      antes: `<p class="edad">${di('real.calculado', {x: di('hace', {x: vivo(d.edad)})})} ${d.antiguo ? `<b>${di('real.antiguo')}</b>` : ''} ${copia ? di('real.captura') : ''}</p>`,
      notas: [...(nieve.some(s => !s.cuaja) ? [di('real.cuaja')] : []), ...(d.serie.some(s => s.engelante) ? [di('real.engelante')] : [])],
      avisos: avisosHtml(d), dias: dias(d), despues: despues(d), aludes: aludes(core, d), sinCota: d.sinPerfil ? di('real.faltaCotaLarga') : '', origen: d.modelo ? di(pf ? 'real.origen' : 'real.sinPerfil', {m: esc(nombreModelo(d.modeloNombre)), v: pf}) : '',
      medido: o && {...o, donde: donde(o)}, sinMedida: 'real.sinEstacion', noSabe: llueve ? [di('real.hielo')] : [], acciones, fuentes: fuentes(core, d.modelo)});
  }
  return {html, avisosHtml, avisoMapa, avisoLinea, titulo: a => { const t = tipoDe(a); return `${nivel(a)}. ${t ? di('avisoPor', {t}) : a.evento || di('real.sinTipo')}`; }, donde, fuentes, perfil};
};
