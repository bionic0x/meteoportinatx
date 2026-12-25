/* Escenarios esquemáticos de GEO-07b: dibujos hechos a mano sobre el relieve, no resultados de ningún cálculo.
   Sirven para explicar dos comportamientos del aire frente a una sierra. No llevan hora, modelo ni valores. */
(function (raiz, fabrica) { const m = fabrica(); if (typeof module === 'object' && module.exports) module.exports = m; else raiz.VNextEscenarios = m; })(typeof self !== 'undefined' ? self : this, function () {
  'use strict';
  const CRESTA = [[.9, 42.71], [1.2, 42.7], [1.45, 42.63], [1.73, 42.58], [1.93, 42.57], [2.1, 42.5], [2.4, 42.45]], NORTE = 42.855, SUR = 42.245;
  function cresta(lon) { for (let i = 1; i < CRESTA.length; i++) if (lon <= CRESTA[i][0]) { const [a, b] = [CRESTA[i - 1], CRESTA[i]], u = (lon - a[0]) / (b[0] - a[0]); return a[1] + u * (b[1] - a[1]); } return CRESTA[CRESTA.length - 1][1]; }
  /** Líneas [lon, lat, altitud en m]. La altitud es la del dibujo; quien pinta la sube si el terreno la tapa. */
  function lineas(cual) {
    const out = [];
    for (let i = 0; i < 9; i++) {
      const lon0 = 1.05 + i * .145, l = [];
      for (let k = 0; k <= 48; k++) {
        const s = k / 48;
        if (cual === 'paso') { const lat = NORTE + (SUR - NORTE) * s, d = (lat - cresta(lon0)) / .1; l.push([lon0, lat, 1500 + 1900 * Math.exp(-d * d) + (d < 0 ? 260 * Math.sin(d * 2.6) * Math.exp(d * .35) : 0)]); }
        else {                                             // el aire baja hasta la sierra, se frena y sigue a lo largo de ella hacia el este
          const u = Math.min(s / .45, 1), hueco = .055 + .016 * (8 - i), lon = lon0 + Math.max(s - .28, 0) * 1.05, tope = cresta(lon) + hueco, lat = NORTE + (tope - NORTE) * (1 - (1 - u) ** 2);
          if (lon > 2.3) break; l.push([lon, Math.max(lat, tope), 1250 + 90 * Math.sin(s * 9 + i)]);
        }
      }
      out.push(l);
    }
    return out;
  }
  return {lineas, cresta, IDS: ['bloqueo', 'paso']};
});
