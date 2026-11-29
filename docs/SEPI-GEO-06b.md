# GEO-06b · Vista previa aislada del explorador de relieve

**Fecha:** 29-11-2026. **Estado:** preparada y **no publicada**. No toca GitHub Pages ni las consolas de producción.
La decisión de dónde alojarla es del titular (§3).

## 1. Qué hay

- **`scripts/build_terrain_preview.py`:** construye una carpeta autocontenida a partir de `lab/terrain/`.
  - Añade una franja visible: «Vista previa de laboratorio (GEO-06): relieve real Copernicus GLO-30, sin datos
    meteorológicos. No es un producto, una previsión ni un aviso».
  - Añade `noindex,nofollow` y un manifiesto `PREVIEW.json` con el SHA-256 de cada fichero y el commit.
  - **Falla** si aparece un recurso externo fuera de `cdn.jsdelivr.net`, si falta la integridad SRI o
    `crossorigin`, o si se cuela un fichero prohibido (`.env`, `.key`, `state.json`…).
  - Con `--css-local`, descarga la hoja de estilos de MapLibre 5.24.1 y **comprueba que su SHA-384 coincide con
    la integridad ya fijada en `index.html`** antes de usarla, e incluye su licencia BSD-3. Hace falta para
    alojamientos cuya política de contenido no admite hojas de estilo externas.
  - Nada de terceros se copia al repositorio, solo a la carpeta de salida.
  - Pruebas en `tests/test_build_terrain_preview.py` (7).
- **`.github/workflows/lab-preview.yml`:** **manual**. Construye la carpeta y la sube como artefacto de Actions
  que caduca a los 14 días. No despliega nada.
- **Paquete:** 151 ficheros y 13,4 MB (z ≤ 10, unos 113 m/píxel). El paquete completo de 28 m (z 12) no está
  versionado y no entra en esta vista previa.

## 2. Primera medida de rendimiento (OBSERVADO, con una limitación grave)

`docs/datos/geo06b/rendimiento.json`: 3 ejecuciones por perfil, servidor local, MapLibre desde jsDelivr.

| Perfil | Hasta «mapa listo» (cargado y teselas completas) | Peticiones | Memoria JS |
|---|---|---|---|
| Escritorio 1440 × 900 | 3,7 / 4,2 / 3,7 s | 44–47 | ≈ 60 MB |
| Móvil emulado 390 × 844, CPU 4× más lenta, red ≈ 16 Mbit/s y 150 ms | 5,7 / 5,7 / 5,7 s | 31–34 | ≈ 26 MB |

**Limitación:** el navegador sin interfaz dibuja WebGL **por software** (SwiftShader). Los 3–4 fotogramas por
segundo medidos al girar en 3D reflejan ese dibujo por software, **no una GPU móvil**, y no deben citarse como
rendimiento. Los tiempos de carga sí son orientativos, porque dependen sobre todo de la red y de la CPU.
**El benchmark que decide** si se mantiene MapLibre o se prueba CesiumJS necesita **dispositivos reales**: al
menos un Android de gama media y un iPhone. Es trabajo del equipo G.

**Observaciones de diseño en móvil** (captura `movil-emulado-390.png`):
- La atribución de Copernicus ocupa cerca de un cuarto del mapa a 390 px; conviene usar el modo compacto de
  MapLibre.
- Los 129 puntos saturan la vista a zoom de cuenca; conviene agruparlos o mostrarlos según el zoom.

## 3. Dónde alojarla (decide el titular)

| Opción | Aislamiento respecto a producción | Coste | Notas |
|---|---|---|---|
| **Artefacto privado de Claude** | Total; solo lo ve el titular hasta que lo comparta | Gratis | Cabe: 151 ficheros, menos de 256. Necesita `--css-local`. Ideal para probarlo **en el propio móvil**. **Pendiente de permiso:** el intento de publicarlo en esta sesión fue denegado por el control de permisos |
| Repositorio aparte con su propio GitHub Pages (por ejemplo `meteoportinatx-lab`) | Total; otro dominio de ruta y otro despliegue | Gratis | Público. Admite el paquete de 28 m si se convierte a PMTiles (un único fichero con lecturas por rango) |
| Subruta `/lab/terrain/` del sitio actual | **No aislado:** comparte despliegue con producción | Gratis | Desaconsejado mientras sea laboratorio |
| Alojamiento externo (Cloudflare Pages, Netlify) | Total | Capa gratuita con alta en un proveedor | Requiere consentimiento expreso |

**Antes de cualquier publicación:**
- La franja de laboratorio y `noindex` ya van incluidas.
- La atribución de Copernicus DEM y la licencia BSD-3 de MapLibre (con `--css-local`) también.
- **Falta** una revisión de accesibilidad: teclado en el corte y en el inspector, y contraste de los puntos.
- **Falta** el benchmark en dispositivos reales.

## 4. Límites

- Sin superposición meteorológica ni volumen atmosférico: siguen pendientes, como en `SEPI-GEO-06.md`.
- Sin verificación independiente; está prevista a partir del 2-12, con `academic-geographer` y el equipo G.
