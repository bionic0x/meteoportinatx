/* Dibujo de las capas. La naturaleza se lee por la textura, no por el color:
   observado = relleno sólido · pronóstico = semitono de puntos · diagnóstico = rayado fino · desconocido = trama gris. */
(function () {
  'use strict';
  const LLUVIA = ['#23479f', '#2f6bea', '#5a9dff', '#8fd2ff'], NIEVE = '#eaf6ff';

  /* Pronóstico: precipitación en 3 h. Punto lleno = nieve, anillo = lluvia, aspa gris = no se sabe. Se lee también en grises. */
  function semitono(g, m, d, w, h) {
    const paso = 12; g.lineWidth = 1.8;
    for (let f = 0, y = 4; y < h; y += paso * .82, f++) for (let x = f % 2 ? paso / 2 : 0; x < w; x += paso) {
      const [lon, lat] = m.aCoordenadas(x, y), p = d.leer(d.precip, lon, lat);
      if (d.fase(p, null, 0) === 'seco') continue;         // sin lluvia no hace falta mirar altitud ni cota
      const r = Math.min(5.4, 1 + (p || 0) * .5), fase = d.fase(p, d.leer(d.cota, lon, lat), d.altitud(lon, lat), d.cuajado && d.leer(d.cuajado, lon, lat), d.tope && d.leer(d.tope, lon, lat)); g.beginPath();
      if (fase === 'nieve') { g.fillStyle = NIEVE; g.arc(x, y, r, 0, 6.283); g.fill(); }
      else if (fase === 'lluvia') { g.strokeStyle = LLUVIA[3]; g.arc(x, y, Math.max(2, r - .6), 0, 6.283); g.stroke(); }
      else if (fase === 'mixta') { const R = Math.max(3.4, r - .4); g.strokeStyle = LLUVIA[3]; g.arc(x, y, R, 0, 6.283); g.stroke(); g.beginPath(); g.fillStyle = NIEVE; g.arc(x, y, R * .42, 0, 6.283); g.fill(); }
      else { const l = p == null ? 3 : Math.min(5.5, 2.6 + p * .4); g.strokeStyle = p == null ? '#8a9aa1' : '#d3dde0'; g.moveTo(x + l, y - l); g.lineTo(x - l, y + l); if (p != null) { g.moveTo(x - l, y - l); g.lineTo(x + l, y + l); } g.stroke(); }   // raya: sin dato; aspa: llueve o nieva, no se sabe qué
    }
  }

  function cota(g, m, d, w, h, suave) {       // diagnóstico: terreno por encima de la cota de nieve; más tenue si encima va la precipitación
    g.lineWidth = 1.1; g.strokeStyle = NIEVE; g.globalAlpha = suave ? .26 : .5; g.beginPath();
    const p = 7, nose = [];
    for (let y = 0; y < h; y += p) for (let x = 0; x < w; x += p) {
      const [lon, lat] = m.aCoordenadas(x, y), c = d.leer(d.cota, lon, lat);
      const z = d.altitud(lon, lat); if (c != null && z >= c) { g.moveTo(x, y + p); g.lineTo(x + p, y); } else if (z === z && (c == null || d.tope && d.leer(d.tope, lon, lat) > 0) && (x + y) % 14 === 0) nose.push(x, y);
    }
    g.stroke(); g.strokeStyle = '#8a9aa1'; g.lineWidth = 3; g.globalAlpha = .5; g.beginPath();                       // donde no se sabe, trama y no terreno limpio
    for (let i = 0; i < nose.length; i += 2) { g.moveTo(nose[i], nose[i + 1] + p); g.lineTo(nose[i] + p, nose[i + 1]); } g.stroke(); g.globalAlpha = 1;
  }

  function radar(g, m, r, celdas) {           // observado: celdas macizas, sin suavizar
    for (let i = 0; i < r.nlat; i++) for (let j = 0; j < r.nlon; j++) {
      const v = celdas[i * r.nlon + j]; if (!v) continue;
      const [x, y] = m.proyectar(r.lon_w + j * r.step, r.lat_n - i * r.step);
      const [x2, y2] = m.proyectar(r.lon_w + (j + 1) * r.step, r.lat_n - (i + 1) * r.step);
      g.fillStyle = LLUVIA[v < 20 ? 0 : v < 30 ? 1 : v < 40 ? 2 : 3]; g.globalAlpha = .84;
      g.fillRect(Math.round(x), Math.round(y), Math.round(x2) - Math.round(x), Math.round(y2) - Math.round(y));
    }
    // Filo claro donde acaba el eco: el azul más débil no contrasta por sí solo con el relieve
    g.globalAlpha = 1; g.strokeStyle = '#d5e6ff'; g.lineWidth = 1.4; g.beginPath(); const hay = (i, j) => i >= 0 && j >= 0 && i < r.nlat && j < r.nlon && celdas[i * r.nlon + j] > 0;
    for (let i = 0; i < r.nlat; i++) for (let j = 0; j < r.nlon; j++) if (hay(i, j)) for (const [di, dj, a, b, c, d] of [[-1, 0, 0, 0, 1, 0], [1, 0, 0, 1, 1, 1], [0, -1, 0, 0, 0, 1], [0, 1, 1, 0, 1, 1]]) if (!hay(i + di, j + dj)) { g.moveTo(...m.proyectar(r.lon_w + (j + a) * r.step, r.lat_n - (i + b) * r.step)); g.lineTo(...m.proyectar(r.lon_w + (j + c) * r.step, r.lat_n - (i + d) * r.step)); }
    g.stroke();
    g.globalAlpha = 1;
  }

  function camino(g, m, puntos) { g.beginPath(); puntos.forEach((p, i) => g[i ? 'lineTo' : 'moveTo'](...m.proyectar(...p))); g.closePath(); }

  function trama(g, w, h, paso, color, ancho) {
    g.strokeStyle = color; g.lineWidth = ancho; g.beginPath();
    for (let x = -h; x < w; x += paso) { g.moveTo(x, h); g.lineTo(x + h, 0); }
    g.stroke();
  }

  function desconocido(g, m, puntos, w, h) {  // desconocido: nunca un hueco limpio
    g.save(); camino(g, m, puntos); g.clip();
    g.fillStyle = 'rgba(52,64,63,.72)'; g.fillRect(0, 0, w, h); trama(g, w, h, 11, 'rgba(138,154,161,.55)', 4); g.restore();
    camino(g, m, puntos); g.strokeStyle = '#a9b6bb'; g.lineWidth = 1.5; g.stroke();
  }

  /** Capa activa sin dato a esta hora: velo tramado sobre todo el mapa, para que el relieve limpio no parezca calma. */
  function velo(g, w, h) { trama(g, w, h, 16, 'rgba(10,17,19,.5)', 7); trama(g, w, h, 16, 'rgba(169,182,187,.55)', 3); }

  function aviso(g, m, puntos, color, vigente) {       // aviso oficial: marco doble, sin tapar el mapa
    camino(g, m, puntos); g.setLineDash(vigente ? [] : [16, 10]); g.strokeStyle = '#0a1113'; g.lineWidth = 9; g.stroke();
    g.strokeStyle = color; g.lineWidth = 6; g.stroke(); g.strokeStyle = '#0a1113'; g.lineWidth = 2; g.stroke(); g.setLineDash([]);
  }

  function flecha(g, m, lon, lat, v, a, sube = 0) {
    const [x, y] = m.proyectar(lon, lat), l = 9 + Math.min(v, 90) * .22, r = m.angulo ? m.angulo(lon, lat, a + 180) : (a + 90) * Math.PI / 180;
    g.save(); g.translate(x, y - sube); g.rotate(r);
    for (const [c, n] of [['rgba(8,14,16,.75)', 5], [v >= 60 ? '#e2b3ff' : v >= 35 ? '#b8a6ff' : '#98a5ff', 2.1]]) {
      g.strokeStyle = c; g.lineWidth = n; g.setLineDash([]); g.beginPath();
      g.moveTo(l, 0); g.lineTo(l - 7, -5); g.moveTo(l, 0); g.lineTo(l - 7, 5); g.stroke();
      g.setLineDash([5, 3]); g.beginPath(); g.moveTo(-l, 0); g.lineTo(l - 2, 0); g.stroke();
    }
    g.restore();
  }

  function viento(g, m, d, w, h) {            // pronóstico: flechas huecas en los nodos del modelo, o solo en los puntos que tienen dirección
    if (d.flechas) {
      const puestas = []; for (const f of [...d.flechas].sort((a, b) => (b.v ?? -1) - (a.v ?? -1))) {
        if (f.v == null || f.a == null) continue; const [x, y] = m.proyectar(f.lon, f.lat); if (x < 0 || y < 0 || x > w || y > h || m.visible && !m.visible(f.lon, f.lat) || puestas.some(q => Math.hypot(q[0] - x, q[1] - y) < 40)) continue;
        puestas.push([x, y]); flecha(g, m, f.lon, f.lat, f.v, f.a, 24);         // sobre el punto, para que su rótulo no la tape
        g.setLineDash([]); g.font = '600 13px "IBM Plex Mono", ui-monospace, monospace'; g.textAlign = 'left'; g.textBaseline = 'middle'; g.lineWidth = 4; g.strokeStyle = 'rgba(8,14,16,.85)'; g.strokeText(Math.round(f.v), x + 20, y - 24); g.fillStyle = '#e9e2ff'; g.fillText(Math.round(f.v), x + 20, y - 24);
      }
      g.setLineDash([]); return;
    }
    const {lats, lons} = d, celda = m.tresD ? m.escala() * 17.7 * (lons[1] - lons[0]) * 82 : m.proyectar(lons[1], lats[0])[0] - m.proyectar(lons[0], lats[0])[0];
    const salto = Math.max(1, Math.ceil(46 / celda));
    for (let i = 0; i < lats.length; i += salto) for (let j = 0; j < lons.length; j += salto) {
      const v = d.racha[i * lons.length + j], a = d.dir[i * lons.length + j]; if (v == null) continue;
      const [x, y] = m.proyectar(lons[j], lats[i]); if (x < -20 || y < -20 || x > w + 20 || y > h + 20 || m.visible && !m.visible(lons[j], lats[i])) continue;
      flecha(g, m, lons[j], lats[i], v, a);
    }
    g.setLineDash([]);
  }

  function isobaras(g, m, d) {                // pronóstico: línea discontinua, rotulada
    const {lats, lons, hpa} = d, n = lons.length;
    g.font = '600 12px "IBM Plex Mono", ui-monospace, monospace'; g.textAlign = 'center'; g.textBaseline = 'middle';
    for (let nivel = 1006; nivel <= 1026; nivel += 2) {
      const tramos = [];
      for (let i = 0; i < lats.length - 1; i++) for (let j = 0; j < n - 1; j++) {
        const q = [[j, i], [j + 1, i], [j + 1, i + 1], [j, i + 1]], v = q.map(([a, b]) => hpa[b * n + a]), s = [];
        for (let e = 0; e < 4; e++) {
          const a = v[e], b = v[(e + 1) % 4]; if ((a < nivel) === (b < nivel)) continue;
          const t = (nivel - a) / (b - a), A = q[e], B = q[(e + 1) % 4], x = A[0] + t * (B[0] - A[0]), y = A[1] + t * (B[1] - A[1]);
          s.push(m.proyectar(lons[0] + x * (lons[1] - lons[0]), lats[0] + y * (lats[1] - lats[0])));
        }
        if (s.length === 2) tramos.push(s);
      }
      if (!tramos.length) continue;
      const cadenas = unir(tramos);
      for (const [c, w] of [['rgba(8,14,16,.6)', 4], ['#e4ebe9', 1.5]]) {
        g.strokeStyle = c; g.lineWidth = w; g.setLineDash([9, 5]); g.beginPath();
        for (const k of cadenas) k.forEach((p, i) => g[i ? 'lineTo' : 'moveTo'](...p)); g.stroke();
      }
      g.setLineDash([]);
      for (const k of cadenas) if (k.length > 7) {
        const [x, y] = k[k.length >> 1]; g.fillStyle = 'rgba(8,14,16,.86)'; g.fillRect(x - 19, y - 9, 38, 18);
        g.fillStyle = '#e4ebe9'; g.fillText(nivel, x, y + 1);
      }
    }
  }
  function unir(tramos) {
    const clave = p => p[0].toFixed(1) + ',' + p[1].toFixed(1), out = [], libres = new Set(tramos), por = new Map();
    for (const t of tramos) for (const p of t) por.set(clave(p), [...(por.get(clave(p)) || []), t]);
    const crecer = (k, punta) => {
      for (;;) {
        const t = (por.get(clave(k[k.length - 1])) || []).find(x => libres.has(x)); if (!t) return;
        libres.delete(t); k.push(clave(t[0]) === clave(k[k.length - 1]) ? t[1] : t[0]);
      }
    };
    for (const t of tramos) if (libres.delete(t)) { const k = [...t]; crecer(k); k.reverse(); crecer(k); out.push(k); }
    return out;
  }

  /** Escenario esquemático: trazo de tiza con flechas. Lo que tapa el terreno se ve tenue, para no perder la línea. */
  function corrientes(g, m, lineas, avance) {
    g.lineCap = 'round'; g.lineJoin = 'round'; const e = Math.min(1, Math.max(.5, g.canvas.clientWidth / 800));       // en pantallas estrechas, trazo más fino
    for (const l of lineas) {
      const q = l.map(([lon, lat, alt]) => { const z = Math.max(alt, (m.altitud ? m.altitud(lon, lat) ?? 0 : 0) + 280); return [...m.proyectar(lon, lat, z).slice(0, 2), !m.visible || m.visible(lon, lat, z)]; });
      for (const [c, w, a] of [['#0b2a35', 7, .75], ['#ffffff', 3, 1]]) for (const ve of [false, true]) {
        g.strokeStyle = c; g.lineWidth = w * e; g.globalAlpha = ve ? a : a * .22; g.setLineDash([16 * e, 9 * e]); g.lineDashOffset = -avance; g.beginPath();
        for (let i = 1; i < q.length; i++) if (q[i][2] === ve) { g.moveTo(q[i - 1][0], q[i - 1][1]); g.lineTo(q[i][0], q[i][1]); } g.stroke();
      }
      g.setLineDash([]); g.globalAlpha = 1;
      for (const k of e < .8 ? [.4, 1] : [.36, .68, 1]) { const i = Math.min(Math.round(k * (q.length - 1)), q.length - 1), [x, y, ve] = q[i], [u, v] = q[Math.max(i - 2, 0)], r = Math.atan2(y - v, x - u); if (!ve || Math.hypot(x - u, y - v) < 1) continue;
        g.save(); g.translate(x, y); g.rotate(r); g.scale(e, e); g.beginPath(); g.moveTo(9, 0); g.lineTo(-6, -7); g.lineTo(-3, 0); g.lineTo(-6, 7); g.closePath(); g.fillStyle = '#fff'; g.strokeStyle = '#0b2a35'; g.lineWidth = 2; g.stroke(); g.fill(); g.restore(); }
    }
  }

  window.VNextCapas = {corrientes, velo, semitono, cota, radar, desconocido, aviso, viento, isobaras, camino};
})();
