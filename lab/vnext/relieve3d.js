/* Relieve 3D del prototipo (#145): una maqueta del Pirineo en WebGL 2, sin dependencias.
   Cumple la misma interfaz que los motores 2D, así que comparte estado, rótulos, línea de tiempo y capas.
   El terreno se carga por teselas y niveles de detalle (z 8 a 10 de lab/terrain). La exageración vertical es solo
   visual: toda altitud que se lee, se compara o se muestra es la real. */
(function () {
  'use strict';
  const merc = lat => (1 - Math.asinh(Math.tan(lat * Math.PI / 180)) / Math.PI) / 2, deMerc = y => Math.atan(Math.sinh(Math.PI * (1 - 2 * y))) * 180 / Math.PI;
  const Z0 = 8, Z1 = 10, N = 96, FALTA = -9999, FOV = 34 * Math.PI / 180, TECHO_M = 4500;

  // ── Sombreadores ────────────────────────────────────────────────────────────────────────────────────────────
  const COMUN = `#version 300 es
  precision highp float; precision highp sampler2D;`;
  const VS = COMUN + `
  in vec3 aUV; uniform mat4 uVP; uniform sampler2D uAltura; uniform vec4 uLon; uniform vec3 uLat; uniform vec4 uRel; uniform vec4 uGeo; uniform float uExag;
  out vec3 vPos; out float vAlt; out vec2 vRel; out vec2 vUV;
  float altura(vec2 uv) { vec2 p = clamp(uv * 256. - .5, 0., 254.999); ivec2 i = ivec2(p); vec2 f = p - vec2(i);
    return mix(mix(texelFetch(uAltura, i, 0).r, texelFetch(uAltura, i + ivec2(1, 0), 0).r, f.x), mix(texelFetch(uAltura, i + ivec2(0, 1), 0).r, texelFetch(uAltura, i + ivec2(1, 1), 0).r, f.x), f.y); }
  void main() {
    vec2 uv = aUV.xy; float v = uv.y;
    float lat = uLat.x * (1. - v) * (1. - 2. * v) + uLat.y * 4. * v * (1. - v) + uLat.z * v * (2. * v - 1.), lon = mix(uLon.x, uLon.y, uv.x);
    vAlt = altura(uv); vUV = uv; vRel = uRel.xy + uv * uRel.zw;
    vPos = vec3((lon - uGeo.x) * uGeo.z, vAlt * .001 * uExag, (uGeo.y - lat) * uGeo.w);
    gl_Position = uVP * vec4(vPos - vec3(0., aUV.z * .9, 0.), 1.);
  }`;
  const FS = COMUN + `
  in vec3 vPos; in float vAlt; in vec2 vRel; in vec2 vUV; out vec4 color;
  uniform sampler2D uRelieve, uAltura, uCampo, uRadar; uniform vec4 uGeo, uLon; uniform vec3 uLat, uOjo; uniform vec4 uMalla; uniform vec2 uMallaN; uniform vec4 uRad; uniform vec2 uRadN;
  uniform bool uPrecip, uCota, uVelo, uHayRadar, uPlano, uVigente; uniform float uPaso, uLejos; uniform vec3 uCorte; uniform bool uHayCorte;
  uniform vec2 uAviso[16], uSin[16]; uniform int uNAviso, uNSin;
  const float FALTA = -9000.;
  vec2 geo(vec2 xz) { return vec2(xz.x / uGeo.z + uGeo.x, uGeo.y - xz.y / uGeo.w); }
  vec4 campo(vec2 ll) {                                    // precipitación y cota; si falta un vértice, falta el valor
    vec2 p = (ll - uMalla.xy) / uMalla.zw; if (p.x < 0. || p.y < 0. || p.x >= uMallaN.x - 1. || p.y >= uMallaN.y - 1.) return vec4(-9999.);
    ivec2 i = ivec2(p); vec2 f = p - vec2(i); vec4 a = texelFetch(uCampo, i, 0), b = texelFetch(uCampo, i + ivec2(1, 0), 0), c = texelFetch(uCampo, i + ivec2(0, 1), 0), d = texelFetch(uCampo, i + ivec2(1, 1), 0);
    vec4 m = min(min(a, b), min(c, d)), r = mix(mix(a, b, f.x), mix(c, d, f.x), f.y); return mix(r, vec4(-9999.), vec4(lessThan(m, vec4(FALTA)))); }
  float alturaEn(vec2 uv) { vec2 p = clamp(uv * 256. - .5, 0., 254.999); ivec2 i = ivec2(p); vec2 f = p - vec2(i);
    return mix(mix(texelFetch(uAltura, i, 0).r, texelFetch(uAltura, i + ivec2(1, 0), 0).r, f.x), mix(texelFetch(uAltura, i + ivec2(0, 1), 0).r, texelFetch(uAltura, i + ivec2(1, 1), 0).r, f.x), f.y); }
  vec3 poligono(vec2 p, vec2 v[16], int n) {               // dentro, distancia al borde, avance por el borde
    bool d = false; float m = 1e9, s = 0., largo = 0.;
    for (int i = 0, j = n - 1; i < n; j = i++) { vec2 a = v[j], b = v[i], e = b - a; float t = clamp(dot(p - a, e) / dot(e, e), 0., 1.), q = distance(p, a + t * e);
      if (q < m) { m = q; s = largo + t * length(e); } largo += length(e);
      if ((b.y > p.y) != (a.y > p.y) && p.x < (a.x - b.x) * (p.y - b.y) / (a.y - b.y) + b.x) d = !d; }
    return vec3(d ? 1. : 0., m, s); }
  float trama(float paso, float ancho) { return smoothstep(0., 1., ancho - abs(mod(gl_FragCoord.x + gl_FragCoord.y, paso) - paso * .5)); }
  void main() {
    if (vRel.x < 0. || vRel.y < 0. || vRel.x > 1. || vRel.y > 1.) discard;
    if (uHayCorte && dot(vPos.xz, uCorte.xy) + uCorte.z > 0.) discard;
    vec3 c = texture(uRelieve, vRel).rgb, n = normalize(cross(dFdx(vPos), dFdy(vPos))); if (n.y < 0.) n = -n;
    c *= .86 + .3 * dot(n, normalize(vec3(-.55, .7, -.45))); vec2 ll = geo(vPos.xz);
    if (uPlano) { float l = dot(c, vec3(.3, .55, .15)); c = mix(vec3(.05, .15, .2), vec3(.72, .84, .88), smoothstep(.05, .75, l)); }
    if (uCota) { vec4 qc = campo(ll); float q = qc.y; if (q > FALTA && !(vAlt < q && qc.w > 0.)) { float e = vAlt - q, px = e / max(fwidth(e), 1e-3);
      if (e >= 0.) c = mix(c, vec3(.92, .97, 1.), (uPrecip ? .26 : .5) * (1. - smoothstep(.35, 1.2, abs(mod(gl_FragCoord.x - gl_FragCoord.y, 7.) - 3.5))));
      c = mix(c, vec3(.95, .99, 1.), 1. - smoothstep(.8, 1.9, abs(px))); } else c = mix(c, vec3(.4, .46, .49), .75 * trama(14., 3.)); }
    if (uHayRadar) { ivec2 i = ivec2(floor(vec2((ll.x - uRad.x) / uRad.z, (uRad.y - ll.y) / uRad.z))); if (i.x >= 0 && i.y >= 0 && i.x < int(uRadN.x) && i.y < int(uRadN.y)) { float v = texelFetch(uRadar, i, 0).r;
      if (v > 0.) c = mix(c, v < 20. ? vec3(.137, .278, .624) : v < 30. ? vec3(.184, .42, .918) : v < 40. ? vec3(.353, .616, 1.) : vec3(.561, .824, 1.), .84); } }
    if (uVelo) c = mix(mix(c, vec3(.04, .07, .075), .5 * trama(16., 7.)), vec3(.66, .71, .73), .55 * trama(16., 3.));
    if (uNSin > 2) { vec3 q = poligono(vPos.xz, uSin, uNSin); if (q.x > .5) c = mix(mix(c, vec3(.2, .25, .247), .72), vec3(.54, .6, .63), .55 * trama(11., 4.)); c = mix(c, vec3(.66, .71, .73), 1. - smoothstep(.6, 1.6, q.y / max(fwidth(q.y), 1e-5))); }
    if (uPrecip) {                                         // semitono apoyado en el terreno: lleno nieve, anillo lluvia, aspa si no se sabe
      float fila = round(vPos.z / (uPaso * .866)), des = .5 * mod(fila, 2.), col = round(vPos.x / uPaso - des); vec2 o = vec2((col + des) * uPaso, fila * uPaso * .866), r = (vPos.xz - o) / uPaso, lo = geo(o); vec4 q = campo(lo);
      vec2 uvc = clamp(vUV + vec2((lo.x - ll.x) / (uLon.y - uLon.x), (ll.y - lo.y) / (uLat.x - uLat.z)), 0., 1.); float alt = alturaEn(uvc), l = length(r), w = max(fwidth(l), .004), k = 0.;
      if (q.x < FALTA || (q.x >= .3 && (q.y < FALTA || (alt >= q.y ? q.z < FALTA : q.w > 0.)))) { bool nada = q.x < FALTA; float x = (nada ? abs(r.x + r.y) : min(abs(r.x - r.y), abs(r.x + r.y))) * .707, L = nada ? .28 : min(.42, .24 + q.x * .02); k = (1. - smoothstep(.05, .05 + w, x)) * (1. - smoothstep(L, L + w, l)); c = mix(c, nada ? vec3(.54, .6, .63) : vec3(.83, .87, .88), k); }
      else if (q.x >= .3) { float R = min(.44, .13 + q.x * .034); if (alt >= q.z) c = mix(c, vec3(.945, .985, 1.), 1. - smoothstep(R - w, R + w, l)); else { if (alt >= q.y) c = mix(c, vec3(.945, .985, 1.), 1. - smoothstep(.07, .07 + w, l)); c = mix(c, vec3(.56, .824, 1.), 1. - smoothstep(.055, .055 + w, abs(l - max(alt >= q.y ? .2 : .15, R - .05)))); } } }
    if (uNAviso > 2) { vec3 q = poligono(vPos.xz, uAviso, uNAviso); float px = q.y / max(fwidth(q.y), 1e-5); if (uVigente || fract(q.z / (uPaso * 3.4)) < .6) c = px < 1. ? vec3(.04, .067, .075) : px < 3.4 ? vec3(1., .58, .28) : px < 5. ? vec3(.04, .067, .075) : c; }
    float niebla = smoothstep(uLejos * .9, uLejos * 2.6, distance(vPos, uOjo)); color = vec4(mix(c, vec3(.075, .115, .13), niebla * .55), 1.);
  }`;
  const VM = COMUN + `
  in vec4 aP; in float aCota; uniform mat4 uVP; uniform float uExag; out float vAlt; out float vCota; out float vS;
  void main() { vAlt = aP.y; vCota = aCota; vS = aP.w; gl_Position = uVP * vec4(aP.x, aP.y * .001 * uExag, aP.z, 1.); }`;
  const FM = COMUN + `
  in float vAlt; in float vCota; in float vS; uniform int uTipo; uniform bool uPlano; out vec4 color;
  float linea(float v, float paso, float g) { float f = abs(fract(v / paso - .5) - .5) * paso; return 1. - smoothstep(g, g + 1., f / max(fwidth(v), 1e-3)); }
  void main() {
    if (uTipo < 2) { vec3 c = mix(vec3(.13, .125, .11), uTipo == 1 ? vec3(.47, .43, .345) : vec3(.27, .265, .235), clamp(vAlt / 2600., 0., 1.)); if (uPlano) c = vec3(.08, .2, .26);
      c = mix(c, c * 1.55 + .05, .75 * linea(vAlt, 500., .4)); color = vec4(c, 1.); return; }
    vec4 c = vec4(.07, .16, .2, .72); c = mix(c, vec4(.62, .75, .8, .9), .8 * linea(vAlt, 1000., .3));          // cortina de atmósfera sobre el corte
    if (vCota > -9000.) { float e = vAlt - vCota; if (e > 0.) c = mix(c, vec4(.92, .97, 1., .9), .6 * (1. - smoothstep(.3, 1.2, abs(mod(gl_FragCoord.x - gl_FragCoord.y, 7.) - 3.5))));
      if (abs(e) / max(fwidth(vAlt), 1e-3) < 1.7 && fract(vS / 2.) < .68) c = vec4(.95, .99, 1., 1.); }
    else c = mix(c, vec4(.55, .6, .63, .75), smoothstep(0., 1., 3. - abs(mod(gl_FragCoord.x + gl_FragCoord.y, 14.) - 7.)));
    color = vec4(c.rgb * c.a, c.a);
  }`;

  // ── Álgebra mínima (columnas) ───────────────────────────────────────────────────────────────────────────────
  const resta = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], punto = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], cruz = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const unidad = a => { const l = Math.hypot(...a) || 1; return a.map(v => v / l); };
  function por(a, b) { const o = new Float32Array(16); for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) for (let k = 0; k < 4; k++) o[j * 4 + i] += a[k * 4 + i] * b[j * 4 + k]; return o; }

  function disponible() {
    try { const g = document.createElement('canvas').getContext('webgl2'); if (!g) return false; const e = g.getExtension('WEBGL_lose_context'); if (e) e.loseContext(); return true; } catch (_) { return false; }
  }

  function escena({caja, imagen, box, alMover, alPulsar, alPerder, teselas, rebaja = true}) {
    const c = document.createElement('canvas'), gl = c.getContext('webgl2', {antialias: true, alpha: false}); if (!gl) throw new Error('sin WebGL 2');
    c.className = 'base'; caja.prepend(c);
    const fin = new AbortController(), oye = (e, t, f, o = {}) => e.addEventListener(t, f, {...o, signal: fin.signal});
    const lonC = (box.lon_w + box.lon_e) / 2, latC = (box.lat_s + box.lat_n) / 2, KX = 111.32 * Math.cos(latC * Math.PI / 180), KZ = 111.1, GEO = [lonC, latC, KX, KZ];
    const plano = (lon, lat) => [(lon - lonC) * KX, (latC - lat) * KZ], aGeo = (x, z) => [x / KX + lonC, latC - z / KZ], lados = [...plano(box.lon_w, box.lat_n), ...plano(box.lon_e, box.lat_s)];
    const cam = {x: 0, z: 0, d: 120, rumbo: 0, inclinacion: 52, exag: 1.5}, arriba = merc(box.lat_n), abajo = merc(box.lat_s);
    let w = 1, h = 1, espera = 0, VP = new Float32Array(16), ojo = [0, 0, 0], datos = {}, corte = null, muros = null, pedidas = 0, vivo = true, previo = 0, lenta = false, nitido = 0;

    function programa(v, f) {
      const p = gl.createProgram(); for (const [t, s] of [[gl.VERTEX_SHADER, v], [gl.FRAGMENT_SHADER, f]]) { const o = gl.createShader(t); gl.shaderSource(o, s); gl.compileShader(o); if (!gl.getShaderParameter(o, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(o)); gl.attachShader(p, o); }
      gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
      const u = {}; for (let i = 0; i < gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i++) { const n = gl.getActiveUniform(p, i).name.replace('[0]', ''); u[n] = gl.getUniformLocation(p, n); } return {p, u};
    }
    const T = programa(VS, FS), M = programa(VM, FM);
    function textura(unidadGl, interno, ancho, alto, formato, tipo, pix) {
      const t = gl.createTexture(); gl.activeTexture(gl.TEXTURE0 + unidadGl); gl.bindTexture(gl.TEXTURE_2D, t); gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
      if (ancho) gl.texImage2D(gl.TEXTURE_2D, 0, interno, ancho, alto, 0, formato, tipo, pix); else gl.texImage2D(gl.TEXTURE_2D, 0, interno, formato, tipo, pix);
      for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.NEAREST], [gl.TEXTURE_MAG_FILTER, gl.NEAREST], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v); return t;
    }
    const relieve = textura(0, gl.RGBA8, 0, 0, gl.RGBA, gl.UNSIGNED_BYTE, imagen); gl.generateMipmap(gl.TEXTURE_2D); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    const aniso = gl.getExtension('EXT_texture_filter_anisotropic'); if (aniso) gl.texParameterf(gl.TEXTURE_2D, aniso.TEXTURE_MAX_ANISOTROPY_EXT, 4);
    let tCampo = textura(2, gl.R32F, 1, 1, gl.RED, gl.FLOAT, new Float32Array([FALTA])), tRadar = textura(3, gl.R32F, 1, 1, gl.RED, gl.FLOAT, new Float32Array([0]));

    // Una malla para todas las teselas, con falda en los bordes para que no se vean grietas entre niveles
    const vert = [], ind = [], L = N + 3; for (let i = 0; i < L; i++) for (let j = 0; j < L; j++) { const k = v => Math.min(Math.max(v - 1, 0), N) / N; vert.push(k(j), k(i), i === 0 || j === 0 || i === L - 1 || j === L - 1 ? 1 : 0); }
    for (let i = 0; i < L - 1; i++) for (let j = 0; j < L - 1; j++) { const a = i * L + j; ind.push(a, a + L, a + 1, a + 1, a + L, a + L + 1); }
    const vao = gl.createVertexArray(); gl.bindVertexArray(vao); gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(vert), gl.STATIC_DRAW);
    { const a = gl.getAttribLocation(T.p, 'aUV'); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 3, gl.FLOAT, false, 0, 0); } gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(ind), gl.STATIC_DRAW);
    const vaoM = gl.createVertexArray(), bufM = gl.createBuffer(); gl.bindVertexArray(vaoM); gl.bindBuffer(gl.ARRAY_BUFFER, bufM);
    for (const [n, k, o] of [['aP', 4, 0], ['aCota', 1, 16]]) { const a = gl.getAttribLocation(M.p, n); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, k, gl.FLOAT, false, 20, o); } gl.bindVertexArray(null);

    // ── Teselas ───────────────────────────────────────────────────────────────────────────────────────────────
    const todas = new Map(), clave = (z, x, y) => z + '/' + x + '/' + y;
    const toca = (z, x, y) => { const n = 2 ** z; return (x + 1) / n > (box.lon_w + 180) / 360 && x / n < (box.lon_e + 180) / 360 && (y + 1) / n > arriba && y / n < abajo; };
    function tesela(z, x, y) {
      const k = clave(z, x, y); if (todas.has(k)) return todas.get(k);
      const n = 2 ** z, t = {z, x, y, lista: false, lon: [x / n * 360 - 180, (x + 1) / n * 360 - 180], lat: [y, y + .5, y + 1].map(v => deMerc(v / n)),
        rel: [((x / n) * 360 - 180 - box.lon_w) / (box.lon_e - box.lon_w), (y / n - arriba) / (abajo - arriba), 360 / n / (box.lon_e - box.lon_w), 1 / n / (abajo - arriba)]};
      const a = plano(t.lon[0], t.lat[0]), b = plano(t.lon[1], t.lat[2]); t.centro = [(Math.max(a[0], lados[0]) + Math.min(b[0], lados[2])) / 2, (Math.max(a[1], lados[1]) + Math.min(b[1], lados[3])) / 2]; t.lado = b[0] - a[0];
      todas.set(k, t); pedidas++;
      t.espera = (async () => {
        const r = await fetch(teselas + k + '.png', {signal: fin.signal}); if (!r.ok) throw new Error('HTTP ' + r.status);
        const m = await createImageBitmap(await r.blob(), {colorSpaceConversion: 'none', premultiplyAlpha: 'none'}), o = document.createElement('canvas'); o.width = o.height = 256;
        const q = o.getContext('2d', {willReadFrequently: true}); q.drawImage(m, 0, 0); const p = q.getImageData(0, 0, 256, 256).data, v = new Float32Array(65536);
        for (let i = 0; i < 65536; i++) v[i] = p[i * 4 + 3] === 0 ? NaN : p[i * 4] * 256 + p[i * 4 + 1] + p[i * 4 + 2] / 256 - 32768;
        if (!vivo) return; t.alturas = v; t.tex = textura(1, gl.R32F, 256, 256, gl.RED, gl.FLOAT, v.map(x => Number.isNaN(x) ? 0 : x)); t.lista = true; muros = null; pide();
      })().catch(() => { t.fallo = true; }).finally(() => { pedidas--; });
      return t;
    }
    const raices = []; { const n = 2 ** Z0; for (let x = 0; x < n; x++) for (let y = 0; y < n; y++) if (toca(Z0, x, y)) raices.push(tesela(Z0, x, y)); }
    /** Altitud real (m) con el mejor nivel cargado; null si no hay. */
    function altitud(lon, lat) {
      for (let z = Z1; z >= Z0; z--) {
        const n = 2 ** z, fx = (lon + 180) / 360 * n, fy = merc(lat) * n, t = todas.get(clave(z, Math.floor(fx), Math.floor(fy))); if (!t || !t.lista) continue;
        const px = Math.min(Math.max((fx - t.x) * 256 - .5, 0), 254.999), py = Math.min(Math.max((fy - t.y) * 256 - .5, 0), 254.999), i = Math.floor(px), j = Math.floor(py), u = px - i, v = py - j, a = t.alturas;
        const r = (a[j * 256 + i] * (1 - u) + a[j * 256 + i + 1] * u) * (1 - v) + (a[(j + 1) * 256 + i] * (1 - u) + a[(j + 1) * 256 + i + 1] * u) * v; return Number.isNaN(r) ? null : r;
      }
      return null;
    }
    function elegir() {                                    // se parte una tesela cuando ocupa demasiado en pantalla y sus hijas ya están
      const f = h / 2 / Math.tan(FOV / 2), out = [];
      const baja = t => {
        const d = Math.hypot(t.centro[0] - ojo[0], ojo[1], t.centro[1] - ojo[2]) - t.lado * .35;
        if (t.z < Z1 && t.lado / Math.max(d, 1) * f > 760) {
          const hijas = [[0, 0], [1, 0], [0, 1], [1, 1]].map(([a, b]) => [t.z + 1, t.x * 2 + a, t.y * 2 + b]).filter(k => toca(...k)).map(k => tesela(...k));
          if (hijas.every(k => k.lista)) return hijas.forEach(baja);
        }
        if (t.lista) out.push(t);
      };
      raices.forEach(baja); return out;
    }

    // ── Muros de la maqueta, corte y cortina de atmósfera ─────────────────────────────────────────────────────
    const lateral = () => {                                // recta del corte prolongada hasta los bordes del bloque
      if (!corte) return null; const [ax, az] = plano(corte.a.lon, corte.a.lat), [bx, bz] = plano(corte.b.lon, corte.b.lat), dx = bx - ax, dz = bz - az, l = Math.hypot(dx, dz); if (l < 1) return null;
      let t0 = -1e9, t1 = 1e9; for (const [p, d, m, M_] of [[ax, dx / l, lados[0], lados[2]], [az, dz / l, lados[1], lados[3]]]) { if (Math.abs(d) < 1e-9) continue; const u = (m - p) / d, v = (M_ - p) / d; t0 = Math.max(t0, Math.min(u, v)); t1 = Math.min(t1, Math.max(u, v)); }
      let nx = -dz / l, nz = dx / l, k = -(nx * ax + nz * az); if (nx * ojo[0] + nz * ojo[2] + k < 0) { nx = -nx; nz = -nz; k = -k; }          // se quita el lado del que mira
      return {ax, az, ux: dx / l, uz: dz / l, t0, t1, n: [nx, nz, k], largo: l};
    };
    function levantar(q) {
      const v = [], tramos = [], cotaEn = (lon, lat) => { const f = datos.campos, x = f && f.cota ? f.leer(f.cota, lon, lat) : null; return x == null || f.tope && f.leer(f.tope, lon, lat) > 0 ? FALTA : x; };
      const tira = (tipo, x0, z0, x1, z1, desde, n) => {
        const ini = v.length / 5, largo = Math.hypot(x1 - x0, z1 - z0);
        for (let i = 0; i <= n; i++) { const u = i / n, x = x0 + (x1 - x0) * u, z = z0 + (z1 - z0) * u, g = aGeo(x, z), a = altitud(Math.min(Math.max(g[0], box.lon_w + 1e-5), box.lon_e - 1e-5), Math.min(Math.max(g[1], box.lat_s + 1e-5), box.lat_n - 1e-5)) ?? 0, s = desde + largo * u, co = tipo === 2 ? cotaEn(...g) : 0;
          if (tipo < 2 && q && tipo === 0 && q.n[0] * x + q.n[1] * z + q.n[2] > 1e-6) { v.push(x, a, z, s, 0, x, a, z, s, 0); continue; }
          v.push(x, tipo === 2 ? a : 0, z, s, co, x, tipo === 2 ? Math.max(a, TECHO_M) : a, z, s, co); }
        tramos.push([tipo, ini, (n + 1) * 2]);
      };
      const [x0, z0, x1, z1] = lados; for (const l of [[x0, z0, x1, z0], [x1, z0, x1, z1], [x1, z1, x0, z1], [x0, z1, x0, z0]]) tira(0, ...l, 0, 320);
      if (q) for (const tipo of [1, 2]) tira(tipo, q.ax + q.ux * q.t0, q.az + q.uz * q.t0, q.ax + q.ux * q.t1, q.az + q.uz * q.t1, q.t0, 420);
      gl.bindBuffer(gl.ARRAY_BUFFER, bufM); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(v), gl.DYNAMIC_DRAW); muros = {tramos, lado: q ? q.n.map(k => k.toFixed(3)).join() : ''};
    }

    // ── Dibujo ────────────────────────────────────────────────────────────────────────────────────────────────
    function mirar() {
      const a = cam.rumbo * Math.PI / 180, i = cam.inclinacion * Math.PI / 180, hs = Math.sin(i) * cam.d, y0 = (altitud(...aGeo(cam.x, cam.z)) ?? 1500) * .001 * cam.exag;
      ojo = [cam.x - Math.sin(a) * hs, y0 + Math.cos(i) * cam.d, cam.z + Math.cos(a) * hs];
      const g = altitud(...aGeo(ojo[0], ojo[2])); if (g != null) ojo[1] = Math.max(ojo[1], g * .001 * cam.exag + .6);          // no meterse bajo el terreno
      const z = unidad(resta(ojo, [cam.x, y0, cam.z])), x = unidad(cruz([0, 1, 0], z)), y = cruz(z, x), f = 1 / Math.tan(FOV / 2), cerca = Math.max(cam.d * .02, .2), lejos = cam.d + 260;
      VP = por(new Float32Array([f * h / w, 0, 0, 0, 0, f, 0, 0, 0, 0, (lejos + cerca) / (cerca - lejos), -1, 0, 0, 2 * lejos * cerca / (cerca - lejos), 0]),
        new Float32Array([x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -punto(x, ojo), -punto(y, ojo), -punto(z, ojo), 1]));
    }
    function dibuja() {
      espera = 0; if (!vivo || gl.isContextLost()) return;
      // Si el equipo no llega a unos 15 fotogramas por segundo, mientras se mueve dibuja a media resolución; al parar, entera
      const ya = performance.now(), hueco = ya - previo; previo = ya; if (hueco > 66 && hueco < 1200) lenta = true; clearTimeout(nitido); nitido = 0;
      const media = rebaja && lenta && hueco < 1200; if (media) nitido = setTimeout(() => { nitido = 0; previo = 0; pide(); }, 220);
      const d = Math.min(devicePixelRatio || 1, 2) * (media ? .5 : 1), W = Math.round(w * d), H = Math.round(h * d); if (c.width !== W || c.height !== H) { c.width = W; c.height = H; }
      mirar(); const q = lateral(), lado = q ? q.n.map(k => k.toFixed(3)).join() : ''; if (!muros || muros.lado !== lado) levantar(q);
      gl.viewport(0, 0, W, H); gl.clearColor(.051, .078, .09, 1); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); gl.enable(gl.DEPTH_TEST); gl.disable(gl.BLEND);
      const u = T.u, f = datos.campos, r = datos.radar, poli = (n, p) => { const v = new Float32Array(32), l = (p || []).slice(0, 16); l.forEach((k, i) => v.set(plano(...k), i * 2)); gl.uniform2fv(u[n], v); return l.length; };
      gl.useProgram(T.p); gl.bindVertexArray(vao); gl.uniformMatrix4fv(u.uVP, false, VP); gl.uniform4fv(u.uGeo, GEO); gl.uniform1f(u.uExag, cam.exag); gl.uniform3fv(u.uOjo, ojo); gl.uniform1f(u.uLejos, cam.d);
      gl.uniform1i(u.uRelieve, 0); gl.uniform1i(u.uAltura, 1); gl.uniform1i(u.uCampo, 2); gl.uniform1i(u.uRadar, 3);
      for (const [i, t] of [[0, relieve], [2, tCampo], [3, tRadar]]) { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, t); }
      gl.uniform1i(u.uPrecip, !!datos.precipitacion); gl.uniform1i(u.uCota, !!datos.cota); gl.uniform1i(u.uVelo, !!datos.velo); gl.uniform1i(u.uPlano, !!datos.escenario); gl.uniform1i(u.uHayRadar, !!r); gl.uniform1i(u.uVigente, !!(datos.aviso && datos.aviso.vigente));
      if (f) { gl.uniform4f(u.uMalla, f.lons[0], f.lats[0], f.lons[1] - f.lons[0], f.lats[1] - f.lats[0]); gl.uniform2f(u.uMallaN, f.lons.length, f.lats.length); }
      if (r) { gl.uniform4f(u.uRad, r.lon_w, r.lat_n, r.step, 0); gl.uniform2f(u.uRadN, r.nlon, r.nlat); }
      gl.uniform1i(u.uNAviso, poli('uAviso', datos.aviso && datos.aviso.contorno)); gl.uniform1i(u.uNSin, poli('uSin', datos.sinCobertura));
      gl.uniform1f(u.uPaso, 2.1 * 2 ** Math.round(Math.log2(cam.d / 95 * (700 / Math.max(h, 300))))); gl.uniform1i(u.uHayCorte, !!q); if (q) gl.uniform3fv(u.uCorte, q.n);
      const eleg = elegir(); gl.activeTexture(gl.TEXTURE1);
      for (const t of eleg) { gl.bindTexture(gl.TEXTURE_2D, t.tex); gl.uniform4f(u.uLon, t.lon[0], t.lon[1], 0, 0); gl.uniform3fv(u.uLat, t.lat); gl.uniform4fv(u.uRel, t.rel); gl.drawElements(gl.TRIANGLES, ind.length, gl.UNSIGNED_SHORT, 0); }
      gl.useProgram(M.p); gl.bindVertexArray(vaoM); gl.uniformMatrix4fv(M.u.uVP, false, VP); gl.uniform1f(M.u.uExag, cam.exag); gl.uniform1i(M.u.uPlano, !!datos.escenario);
      for (const [tipo, ini, n] of muros.tramos) { gl.uniform1i(M.u.uTipo, tipo); if (tipo === 2) { gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false); } gl.drawArrays(gl.TRIANGLE_STRIP, ini, n); gl.depthMask(true); }
      gl.bindVertexArray(null); api.detalle = eleg.map(t => t.z).sort(); alMover();
    }
    function pide() { if (!espera && vivo) espera = requestAnimationFrame(dibuja); }
    const ajusta = () => { cam.x = Math.min(Math.max(cam.x, lados[0]), lados[2]); cam.z = Math.min(Math.max(cam.z, lados[1]), lados[3]); cam.d = Math.min(Math.max(cam.d, 9), 260); cam.inclinacion = Math.min(Math.max(cam.inclinacion, 3), 80); cam.rumbo = (cam.rumbo % 360 + 360) % 360; pide(); };
    const porKm = () => h / 2 / Math.tan(FOV / 2) / cam.d;
    function mueve(dx, dy) { const a = cam.rumbo * Math.PI / 180, k = 1 / porKm(), x = dx * k, y = dy * k / Math.max(Math.cos(cam.inclinacion * Math.PI / 180), .35); cam.x += Math.cos(a) * x - Math.sin(a) * y; cam.z += Math.sin(a) * x + Math.cos(a) * y; ajusta(); }
    const alPlano = (x, y, z) => { const k = VP[3] * x + VP[7] * y + VP[11] * z + VP[15]; return [((VP[0] * x + VP[4] * y + VP[8] * z + VP[12]) / k + 1) * w / 2, (1 - (VP[1] * x + VP[5] * y + VP[9] * z + VP[13]) / k) * h / 2, k]; };
    /** Primer punto del terreno bajo un píxel, o null si el rayo sale al vacío. */
    function rayo(px, py) {
      const fz = unidad(resta([cam.x, (altitud(...aGeo(cam.x, cam.z)) ?? 1500) * .001 * cam.exag, cam.z], ojo)), fx = unidad(cruz(fz, [0, 1, 0])), fy = cruz(fx, fz), t = Math.tan(FOV / 2), a = (px / w * 2 - 1) * t * w / h, b = (1 - py / h * 2) * t, v = unidad(fz.map((k, i) => k + fx[i] * a + fy[i] * b)), q = lateral();
      const bajo = s => { const p = ojo.map((o, i) => o + v[i] * s), g = aGeo(p[0], p[2]); if (p[0] < lados[0] || p[0] > lados[2] || p[2] < lados[1] || p[2] > lados[3] || q && q.n[0] * p[0] + q.n[1] * p[2] + q.n[2] > 0) return null; const m = altitud(...g); return m != null && p[1] <= m * .001 * cam.exag ? g : null; };
      const salto = Math.max(cam.d / 260, .05); for (let s = 0; s < cam.d + 200; s += salto) if (bajo(s)) { let lo = Math.max(s - salto, 0), hi = s; for (let i = 0; i < 12; i++) { const m = (lo + hi) / 2; bajo(m) ? hi = m : lo = m; } return bajo(hi); } return null;
    }
    function visible(lon, lat, alt) {
      const [x, z] = plano(lon, lat), q = lateral(); if (q && q.n[0] * x + q.n[1] * z + q.n[2] > .4) return false; const y = (alt ?? altitud(lon, lat) ?? 0) * .001 * cam.exag + .05 + cam.d * .0012, v = resta(ojo, [x, y, z]), l = Math.hypot(...v);
      for (let i = 1; i < 44; i++) { const s = (i / 44) ** 1.7 * Math.min(l, 60) / l, p = [x + v[0] * s, y + v[1] * s, z + v[2] * s]; if (p[1] > 3.3 * cam.exag) return true; if (q && q.n[0] * p[0] + q.n[1] * p[2] + q.n[2] > 0) continue; const a = altitud(...aGeo(p[0], p[2])); if (a != null && a * .001 * cam.exag > p[1]) return false; } return true;
    }

    // ── Ratón, dedos y tacto: arrastrar desplaza; con botón derecho, Ctrl o Mayús gira e inclina; dos dedos hacen las tres cosas ──
    const dedos = new Map(); let recorrido = 0;
    oye(caja, 'contextmenu', e => { if (!e.target.closest('.suelto')) e.preventDefault(); });
    oye(caja, 'pointerdown', e => { if (e.target.closest('button,a,select,input,.suelto')) return; caja.setPointerCapture(e.pointerId); dedos.set(e.pointerId, {x: e.offsetX, y: e.offsetY, gira: e.button === 2 || e.ctrlKey || e.shiftKey}); if (dedos.size === 1) recorrido = 0; });
    oye(caja, 'pointermove', e => {
      const p = dedos.get(e.pointerId); if (!p) return; const q = {...p, x: e.offsetX, y: e.offsetY}, dx = q.x - p.x, dy = q.y - p.y; recorrido += Math.hypot(dx, dy);
      if (dedos.size === 1) { if (p.gira) { cam.rumbo += dx * .35; cam.inclinacion -= dy * .3; ajusta(); } else mueve(-dx, -dy); }
      else { const o = [...dedos].find(([i]) => i !== e.pointerId)[1], a = [p.x - o.x, p.y - o.y], b = [q.x - o.x, q.y - o.y]; recorrido = 99; if (Math.hypot(...a) > 0) cam.d *= Math.hypot(...a) / Math.max(Math.hypot(...b), 1); cam.rumbo -= (Math.atan2(b[1], b[0]) - Math.atan2(a[1], a[0])) * 180 / Math.PI; cam.inclinacion -= dy * .12; ajusta(); }
      dedos.set(e.pointerId, q);
    });
    const soltar = e => { const p = dedos.get(e.pointerId); if (!dedos.delete(e.pointerId) || recorrido > 6 || e.type === 'pointercancel' || p.gira) return; const g = rayo(e.offsetX, e.offsetY); if (g) alPulsar(...g); };
    oye(caja, 'pointerup', soltar); oye(caja, 'pointercancel', soltar); oye(caja, 'wheel', e => { e.preventDefault(); cam.d *= Math.exp(e.deltaY * .0014); ajusta(); }, {passive: false});
    oye(c, 'webglcontextlost', e => { e.preventDefault(); if (vivo) alPerder(); });

    const api = {
      nombre: 'relieve3d', tresD: true, detalle: [], camara: cam, altitud, visible, rayo,
      listo: Promise.all(raices.map(t => t.espera)).then(() => { if (vivo && !raices.some(t => t.lista)) throw new Error('sin teselas'); }),
      quieto: () => !pedidas && !espera && !nitido,
      zoom(f) { cam.d /= f; ajusta(); }, desplazar: mueve, girar(r, i = 0) { cam.rumbo += r; cam.inclinacion += i; ajusta(); }, exagerar(v) { cam.exag = v; pide(); }, escala: () => porKm() / 17.7,
      proyectar(lon, lat, alt) { const [x, z] = plano(lon, lat), p = alPlano(x, (alt ?? altitud(lon, lat) ?? 0) * .001 * cam.exag, z); return p[2] > 0 ? p : [-999, -999]; },
      aCoordenadas(px, py) { return rayo(px, py) || [NaN, NaN]; },
      /** Ángulo en pantalla de quien se mueve hacia `grados` (rumbo geográfico) en ese punto. */
      angulo(lon, lat, grados) { const r = grados * Math.PI / 180, a = altitud(lon, lat) ?? 0, k = cam.d * .02, p = api.proyectar(lon, lat, a), q = api.proyectar(lon + Math.sin(r) * k / KX, lat + Math.cos(r) * k / KZ, a); return Math.atan2(q[1] - p[1], q[0] - p[0]); },
      relieveNuevo() { gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, relieve); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, imagen); gl.generateMipmap(gl.TEXTURE_2D); pide(); },
      medir(a, b) { const primera = w === 1; w = a; h = b; if (primera) { cam.d = (lados[2] - lados[0]) / 2 / Math.tan(FOV / 2) / Math.min(w / h, 1.75) * (w < 700 ? .55 : .9); cam.z = 2; } ajusta(); },
      centrar(lon, lat, s) { [cam.x, cam.z] = plano(lon, lat); if (s) cam.d = h / 2 / Math.tan(FOV / 2) / (s * 17.7); ajusta(); },
      /** Cámara de frente a un tramo, desde el lado sur salvo que el corte vaya de norte a sur. */
      encuadrar(a, b, inclinacion = 66) {
        const [ax, az] = plano(a.lon, a.lat), [bx, bz] = plano(b.lon, b.lat), l = Math.hypot(bx - ax, bz - az); let r = Math.atan2(bz - az, bx - ax) * 180 / Math.PI; if (r > 90) r -= 180; if (r <= -90) r += 180;
        cam.x = (ax + bx) / 2; cam.z = (az + bz) / 2; cam.rumbo = r; cam.inclinacion = inclinacion; cam.d = Math.max(l * 1.36 / (w / h), 16) / 2 / Math.tan(FOV / 2); cam.x += Math.sin(r * Math.PI / 180) * cam.d * .16; cam.z -= Math.cos(r * Math.PI / 180) * cam.d * .16; ajusta();
      },
      mirarA(lon, lat, d, rumbo, inclinacion) { [cam.x, cam.z] = plano(lon, lat); Object.assign(cam, {d: d / Math.min(w / h, 1.6) * 1.6, rumbo, inclinacion}); ajusta(); },
      cortar(q) { corte = q; muros = null; pide(); },
      /** Capas del instante: ya calculadas y con sus huecos. `campos` puede venir interpolado; el motor no lo sabe ni lo decide. */
      datos(q) {
        datos = q; const f = q.campos;
        if (f && (f.precip || f.cota)) { const n = f.lats.length * f.lons.length, v = new Float32Array(n * 4), pon = (k, a, falta) => { for (let i = 0; i < n; i++) v[i * 4 + k] = a ? a[i] ?? falta : falta; };
          pon(0, f.precip, FALTA); pon(1, f.cota, FALTA); pon(2, f.cuajado || f.cota, FALTA); pon(3, f.tope, f.tope ? FALTA : 0); /* sin cuajado propio, la cota hace de frontera única */ gl.deleteTexture(tCampo); tCampo = textura(2, gl.RGBA32F, f.lons.length, f.lats.length, gl.RGBA, gl.FLOAT, v); }
        if (q.radar) { gl.deleteTexture(tRadar); tRadar = textura(3, gl.R32F, q.radar.nlon, q.radar.nlat, gl.RED, gl.FLOAT, Float32Array.from(q.radar.celdas, x => x || 0)); }
        muros = null; pide();
      },
      destruir() { vivo = false; fin.abort(); clearTimeout(nitido); cancelAnimationFrame(espera); const e = gl.getExtension('WEBGL_lose_context'); if (e) e.loseContext(); c.remove(); }
    };
    return api;
  }
  window.VNext3D = {disponible, escena};
})();
