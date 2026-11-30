# GEO-06 · Carga progresiva del explorador de relieve (laboratorio, sin publicar)

**Fecha:** 30-11-2026. **Ámbito:** `lab/terrain/index.html`, la página aislada. La página **no se publica** ni
cambia la interfaz operativa. Sin verificación independiente; Ante/NEXUS revisará el diseño final.

## 1. Qué cambia

| Técnica | Antes | Ahora |
|---|---|---|
| **Primer mapa** | Pedía a la vez el relieve, las curvas de nivel (`contours.geojson`, **3,3 MB**) y los puntos | Solo relieve sombreado y puntos. Las curvas se cargan **después** del primer mapa listo, o al acercarse a z ≥ 10 o activarlas |
| **3D bajo demanda** | La fuente de terreno 3D se declaraba desde el inicio | Se añade al pulsar «3D» (`ensureDem`) |
| **LOD** | Sombreado siempre hasta el zoom máximo del paquete | Con red lenta (`saveData`, 2G o 3G) o con ≤ 2 GB de memoria declarada, un nivel menos. Además, en red lenta las curvas no se cargan solas |
| **Agrupación de puntos** | 129 círculos a la vez | Agrupados hasta z 9 (radio de 36 px). El tamaño del grupo crece con el número de puntos; un clic acerca hasta separarlos |

El estado queda en `window.__terrainLoad` (contornos pendiente → cargando → cargadas, y terreno 3D cargado o no)
para las pruebas y la medida.

## 2. Medida (emulada; mismo banco y mismos perfiles que el #102)

Datos: [`datos/geo06b/carga-progresiva.json`](datos/geo06b/carga-progresiva.json). Hay 2 ejecuciones por
perfil; se da la mediana tomada como la menor de las dos.

| Perfil | Antes: hasta el mapa listo | Ahora | Mejora |
|---|---|---|---|
| Escritorio | 5,2 s | **3,9 s** | −25 % |
| Móvil medio (CPU 4×, 9 Mbit/s) | 8,2 s | **5,5 s** | −33 % |
| Móvil bajo (CPU 6×, 1,6 Mbit/s) | 29,1 s | **9,5 s** | **−67 %** |

**Comprobación funcional** (Chrome sin interfaz):
- grupos y puntos visibles: 35 grupos y 26 puntos sueltos en la vista inicial;
- las curvas se cargan después (4.133 elementos);
- el terreno 3D no existe hasta pulsar «3D» y después funciona, con inclinación de 60°;
- ningún error de JavaScript.

## 3. Límites

- Medida con WebGL por software y red emulada. La CDP **no** cambia `navigator.connection`, así que en el banco
  las curvas también se cargan tras el primer mapa: el LOD por red no está medido. Faltan medidas en móviles
  reales con el panel del #102.
- Los grupos de puntos no muestran el número: no hay tipografía de mapa (*glyphs*) sin un servicio externo. Se
  podría añadir con tipografía propia en el rediseño.
- El sombreado sigue llegando hasta z 10 en dispositivos normales. Un mapa 2D aún más ligero (imagen estática
  primero) queda para el diseño integral.
