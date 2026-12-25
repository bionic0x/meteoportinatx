/* Dos motores de mapa con la misma interfaz, para compararlos en igualdad (#144).
   lienzo: canvas propio, sin dependencias. maplibre: MapLibre GL JS 5.24.1 (WebGL). */
(function () {
  'use strict';
  const merc = lat => (1 - Math.asinh(Math.tan(lat * Math.PI / 180)) / Math.PI) / 2;
  const deMerc = y => Math.atan(Math.sinh(Math.PI * (1 - 2 * y))) * 180 / Math.PI;

  function lienzo({caja, imagen, box, alMover, alPulsar}) {
    const c = document.createElement('canvas'), g = c.getContext('2d', {alpha: false});
    c.className = 'base'; caja.prepend(c);
    const fin = new AbortController(), signal = fin.signal;
    const iw = imagen.naturalWidth, ih = imagen.naturalHeight, arriba = merc(box.lat_n), abajo = merc(box.lat_s);
    let w = 1, h = 1, k = 1, x0 = 0, y0 = 0, espera = 0, puesto = false;      // k: px de pantalla por px de imagen
    const aImagen = (lon, lat) => [(lon - box.lon_w) / (box.lon_e - box.lon_w) * iw, (merc(lat) - arriba) / (abajo - arriba) * ih];
    const minimo = () => Math.max(w / iw, h / ih);
    function pintar() {
      espera = 0;
      const d = Math.min(devicePixelRatio || 1, 2);
      if (c.width !== Math.round(w * d) || c.height !== Math.round(h * d)) { c.width = Math.round(w * d); c.height = Math.round(h * d); }
      g.setTransform(d, 0, 0, d, 0, 0);
      g.imageSmoothingQuality = 'high';
      g.drawImage(imagen, x0, y0, w / k, h / k, 0, 0, w, h);
      alMover();
    }
    function mover() {
      k = Math.min(Math.max(k, minimo()), 3);
      x0 = Math.min(Math.max(x0, 0), iw - w / k); y0 = Math.min(Math.max(y0, 0), ih - h / k);
      if (!espera) espera = requestAnimationFrame(pintar);
    }
    function zoom(f, px = w / 2, py = h / 2) {
      const antes = k; k = Math.min(Math.max(k * f, minimo()), 3);
      x0 += px / antes - px / k; y0 += py / antes - py / k; mover();
    }
    const dedos = new Map(); let recorrido = 0;
    caja.addEventListener('pointerdown', e => {
      if (e.target.closest('button,a,select,.suelto')) return;
      caja.setPointerCapture(e.pointerId); dedos.set(e.pointerId, [e.offsetX, e.offsetY]); if (dedos.size === 1) recorrido = 0;
    }, {signal});
    caja.addEventListener('pointermove', e => {
      const p = dedos.get(e.pointerId); if (!p) return;
      const q = [e.offsetX, e.offsetY];
      if (dedos.size === 1) { x0 -= (q[0] - p[0]) / k; y0 -= (q[1] - p[1]) / k; recorrido += Math.hypot(q[0] - p[0], q[1] - p[1]); mover(); }
      else {
        const otro = [...dedos].find(([id]) => id !== e.pointerId)[1];
        const a = Math.hypot(p[0] - otro[0], p[1] - otro[1]), b = Math.hypot(q[0] - otro[0], q[1] - otro[1]);
        recorrido = 99; if (a > 0) zoom(b / a, (q[0] + otro[0]) / 2, (q[1] + otro[1]) / 2);
      }
      dedos.set(e.pointerId, q);
    }, {signal});
    const soltar = e => {
      if (!dedos.delete(e.pointerId) || recorrido > 6 || e.type === 'pointercancel') return;
      alPulsar(...api.aCoordenadas(e.offsetX, e.offsetY));
    };
    caja.addEventListener('pointerup', soltar, {signal}); caja.addEventListener('pointercancel', soltar, {signal});
    caja.addEventListener('wheel', e => { e.preventDefault(); zoom(Math.exp(-e.deltaY * .0016), e.offsetX, e.offsetY); }, {passive: false, signal});
    const api = {
      nombre: 'lienzo', zoom, listo: Promise.resolve(),
      destruir() { fin.abort(); cancelAnimationFrame(espera); c.remove(); },
      desplazar(dx, dy) { x0 += dx / k; y0 += dy / k; mover(); },
      escala: () => k,
      proyectar(lon, lat) { const [x, y] = aImagen(lon, lat); return [(x - x0) * k, (y - y0) * k]; },
      aCoordenadas(px, py) {
        const x = x0 + px / k, y = y0 + py / k;
        return [box.lon_w + x / iw * (box.lon_e - box.lon_w), deMerc(arriba + y / ih * (abajo - arriba))];
      },
      medir(nw, nh) {
        const primera = w === 1 && !puesto, cx = x0 + w / k / 2, cy = y0 + h / k / 2; w = nw; h = nh;
        if (primera) { k = minimo(); x0 = (iw - w / k) / 2; y0 = (ih - h / k) / 2; } else { k = Math.max(k, minimo()); x0 = cx - w / k / 2; y0 = cy - h / k / 2; }
        mover();
      },
      centrar(lon, lat, escala) { puesto = true; if (escala) k = Math.max(escala, minimo()); const [x, y] = aImagen(lon, lat); x0 = x - w / k / 2; y0 = y - h / k / 2; mover(); }
    };
    return api;
  }

  function maplibre({caja, imagen, box, alMover, alPulsar}) {
    const d = document.createElement('div'); d.className = 'base'; caja.prepend(d);
    const tamano = 512, k0 = imagen.naturalWidth / ((box.lon_e - box.lon_w) / 360 * tamano);
    const limites = [[box.lon_w, box.lat_s], [box.lon_e, box.lat_n]];
    const mapa = new window.maplibregl.Map({
      container: d, attributionControl: false, dragRotate: false, pitchWithRotate: false, touchPitch: false, keyboard: false,
      maxBounds: limites, bounds: limites, fadeDuration: 0, maxZoom: Math.log2(k0 * 3),
      style: {version: 8, sources: {relieve: {type: 'image', url: imagen.src, coordinates: [
        [box.lon_w, box.lat_n], [box.lon_e, box.lat_n], [box.lon_e, box.lat_s], [box.lon_w, box.lat_s]]}},
      layers: [{id: 'relieve', type: 'raster', source: 'relieve', paint: {'raster-fade-duration': 0}}]}
    });
    mapa.touchZoomRotate.disableRotation(); mapa.getCanvas().tabIndex = -1; mapa.getCanvas().setAttribute('aria-hidden', 'true');
    mapa.on('render', alMover); mapa.on('click', e => alPulsar(e.lngLat.lng, e.lngLat.lat));
    const escala = () => Math.pow(2, mapa.getZoom()) / k0;
    return {
      nombre: 'maplibre', mapa, escala, destruir() { mapa.remove(); d.remove(); }, listo: new Promise(r => mapa.once('idle', r)),
      zoom: f => mapa.jumpTo({zoom: mapa.getZoom() + Math.log2(f)}),
      desplazar: (dx, dy) => mapa.panBy([dx, dy], {animate: false}),
      proyectar(lon, lat) { const p = mapa.project([lon, lat]); return [p.x, p.y]; },
      aCoordenadas(px, py) { const p = mapa.unproject([px, py]); return [p.lng, p.lat]; },
      medir: () => mapa.resize(),
      centrar: (lon, lat, s) => mapa.jumpTo({center: [lon, lat], ...(s ? {zoom: Math.log2(s * k0)} : {})})
    };
  }

  /** Solo se pide con ?motor=maplibre. Misma versión y misma huella SRI que lab/terrain. */
  function cargarMaplibre() {
    const cdn = 'https://cdn.jsdelivr.net/npm/maplibre-gl@5.24.1/dist/maplibre-gl.';
    return Promise.all([['link', {rel: 'stylesheet', href: cdn + 'css', integrity: 'sha384-uTttxo/aOKbdE5RlD/SPzSDoDmNvGlUYPjONi2MN/b7c9HPSvW07OIuyP7uL6jxK'}],
      ['script', {src: cdn + 'js', integrity: 'sha384-nXMl9YiLoSG5KBPTFgvxVuIqQQcqIvo0bFrvoEaGJC6r7IibIzF1S36Zbf/sKBtL'}]].map(([tag, a]) => new Promise((ok, mal) => {
      const e = Object.assign(document.createElement(tag), {crossOrigin: 'anonymous', onload: ok, onerror: mal}, a); document.head.append(e);
    })));
  }

  window.VNextMotores = {lienzo, maplibre, cargarMaplibre};
})();
