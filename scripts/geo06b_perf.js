/* GEO-06b · Medida de rendimiento EN EL PROPIO DISPOSITIVO (solo en la vista previa construida con --perf).
 *
 * Se inyecta después de MapLibre y antes del código de la aplicación. Envuelve el constructor del mapa para
 * medir sin tocar el código de lab/terrain/:
 *   - carga_hasta_mapa_listo_ms: desde el inicio de la navegación hasta el primer evento 'idle' del mapa
 *     (estilo cargado y teselas visibles completas);
 *   - fps_giro_3d: fotogramas por segundo durante un giro 3D guionizado de 8 s (inclinación 60°, 180° de rumbo);
 *   - fotograma_lento_ms: percentil 95 de la duración de fotograma durante el giro;
 *   - contexto: GPU declarada por WebGL, núcleos, memoria declarada, densidad de píxeles y tamaño de ventana.
 * Nada se envía a ningún sitio: el resultado se muestra en un panel y se puede copiar. Así el titular puede
 * medir en su Android o en su iPhone. El resultado queda también en window.__geo06Perf para el benchmark
 * automatizado (scripts/geo06b_bench.mjs).
 */
(function () {
  'use strict';
  if (!window.maplibregl) return;
  const t0 = 0;                      // performance.now() ya cuenta desde el inicio de la navegación
  const state = window.__geo06Perf = { version: 1, listo: false, carga_hasta_mapa_listo_ms: null,
                                       fps_giro_3d: null, fotograma_lento_ms: null, errores: [] };
  window.addEventListener('error', e => state.errores.push(String(e.message || e).slice(0, 160)));

  function gpu() {
    try {
      const gl = document.createElement('canvas').getContext('webgl2') || document.createElement('canvas').getContext('webgl');
      if (!gl) return null;
      const ext = gl.getExtension('WEBGL_debug_renderer_info');
      return ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
    } catch (e) { return null; }
  }
  state.contexto = { gpu: gpu(), nucleos: navigator.hardwareConcurrency || null,
                     memoria_gb_declarada: navigator.deviceMemory || null, dpr: window.devicePixelRatio,
                     ventana: [window.innerWidth, window.innerHeight] };

  const Orig = window.maplibregl.Map;
  window.maplibregl.Map = function (opts) {
    const map = new Orig(opts);
    state._map = map;
    map.once('idle', () => {
      state.carga_hasta_mapa_listo_ms = Math.round(performance.now() - t0);
      state.listo = true;
      panel();
    });
    return map;
  };
  window.maplibregl.Map.prototype = Orig.prototype;

  state.giro = function (ms) {
    const map = state._map;
    if (!map) return Promise.resolve(null);
    ms = ms || 8000;
    return new Promise(resolve => {
      const frames = [];
      let last = performance.now(), running = true;
      function tick(now) { frames.push(now - last); last = now; if (running) requestAnimationFrame(tick); }
      map.jumpTo({ pitch: 60, bearing: 0 });
      requestAnimationFrame(tick);
      map.easeTo({ bearing: 180, duration: ms, easing: x => x });
      setTimeout(() => {
        running = false;
        const f = frames.slice(1).sort((a, b) => a - b);
        state.fps_giro_3d = f.length ? Math.round(1000 * f.length / f.reduce((a, b) => a + b, 0) * 10) / 10 : null;
        state.fotograma_lento_ms = f.length ? Math.round(f[Math.floor(0.95 * (f.length - 1))]) : null;
        if (performance.memory) state.heap_mb = Math.round(performance.memory.usedJSHeapSize / 1048576);
        panel();
        resolve(state);
      }, ms + 200);
    });
  };

  function result() {
    const out = {};
    for (const k of Object.keys(state)) if (typeof state[k] !== 'function' && k[0] !== '_') out[k] = state[k];
    out.medido = new Date().toISOString();
    return out;
  }
  state.resultado = result;

  function panel() {
    let p = document.getElementById('perf-panel');
    if (!p) {
      p = document.createElement('section');
      p.id = 'perf-panel';
      p.setAttribute('aria-label', 'Medida de rendimiento de la vista previa');
      p.style.cssText = 'position:fixed;left:8px;bottom:8px;z-index:9999;max-width:min(92vw,420px);background:#fff;' +
        'color:#111;border:2px solid #1f5fbf;border-radius:6px;padding:8px;font:12px/1.4 system-ui,sans-serif';
      p.innerHTML = '<strong>Medida de rendimiento (laboratorio)</strong> ' +
        '<button type="button" id="perf-run">Medir giro 3D (8 s)</button> ' +
        '<button type="button" id="perf-copy">Copiar resultado</button>' +
        '<pre id="perf-out" style="white-space:pre-wrap;max-height:30vh;overflow:auto;margin:6px 0 0"></pre>' +
        '<small>Nada se envía. Copia el resultado y pégalo en el seguimiento.</small>';
      document.body.appendChild(p);
      p.querySelector('#perf-run').addEventListener('click', () => state.giro());
      p.querySelector('#perf-copy').addEventListener('click', () => {
        const txt = JSON.stringify(result(), null, 1);
        (navigator.clipboard ? navigator.clipboard.writeText(txt) : Promise.reject()).catch(() => {});
      });
    }
    p.querySelector('#perf-out').textContent = JSON.stringify(result(), null, 1);
  }
})();
