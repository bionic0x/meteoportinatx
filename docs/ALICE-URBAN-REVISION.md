# ALICE-URBAN · Revisión independiente del sprint

Estado a 26 de diciembre de 2026. **Investigación experimental.** No es un aviso, no es un estudio de inundabilidad y no
sirve para atribuir responsabilidades ni para dimensionar obras. Marcas: OBSERVADO, SUPUESTO, UNKNOWN.

## Conclusión

**Los escenarios de obra y de urbanización sirven para estudiar el riesgo futuro, no para explicar el socavón de Alice.**
No hay indicio de desbroce amplio antes del episodio.

El sprint propone tratar la urbanización como «variable causal potencial de primer orden». Redacción recomendada: «La
urbanización puede agravar episodios futuros; no hay indicio de que influyera en el socavón de Alice».

## Qué se ha revisado

- El informe del sprint, sus gráficas de rutas y caudales y el texto extraído de la memoria del proyecto (octubre de 2021).
- **No revisado:** código, mallas, hidrogramas y resultados de `ALICE_URBAN.zip` (46 MB, por encima del límite de descarga
  disponible). Las observaciones sobre el modelo salen de sus cifras publicadas, no de su código.

## Cronología de la obra (OBSERVADO)

Vegetación perdida en el recuadro de la obra, con Sentinel-2:

| Fecha | Pérdida |
|---|---|
| 18-10-2025, seis días después de Alice | 0,00 ha |
| 23-10-2025 | 0,02 ha |
| 09-11-2025 | 0,00 ha |
| 22-11-2025 | 0,20 ha |
| 09-12-2025 | 0,58 ha |
| 31-01-2026 | 1,41 ha |
| 17-03-2026 | 2,02 ha |

Es una caída del índice de vegetación NDVI mayor de 0,10 respecto a la mediana de nueve escenas del 01-08 al 18-09-2025.
Las cifras no llevan ajuste estacional. Una segunda comprobación, con ese ajuste, mantiene la cronología: 3 de 180 píxeles
alterados el 18-10, ninguno el 23-10, 12 el 09-11 (no concluyente) y 92 el 22-11.

A 10 m de resolución no se descartan zanjas, trabajos bajo las copas ni cambios pequeños del drenaje.

## Hallazgos

| ID | Sev. | Afirmación del sprint | Revisión | Acción | Esfuerzo |
|---|---|---|---|---|---|
| U1 | P0 | La urbanización es una causa potencial de primer orden en el estudio de Alice | Los escenarios son contrafactuales: la pérdida de vegetación es clara desde el 22-11-2025 | Separar la reconstrucción de Alice del riesgo actual y futuro | S |
| U2 | P1 | Las obras pueden ser peores que la urbanización terminada | No es robusto. Con la cuenca original son 259 y 264 l/s, casi un empate | Repetir con desplazamientos de 5–10 m en todas las direcciones | M |
| U3 | P1 | El tope de 0,4 m/s obliga a validar velocidad y erosión | También puede sesgar calados y tiempos | Repetir con otro esquema, sin tope | L |
| U4 | P1 | Los caudales pueden usarse para comparar depósitos | 186 l/s está en la parte baja del rango previo de 150–1.000 l/s | Conciliar lluvia, pérdidas y humedad previa | M |
| U5 | P2 | La concentración persiste sin captación, luego puede mandar la geometría | El ensayo no separa embalse, tope de velocidad y posición de los imbornales | Buscar huecos del relieve y seguir el volumen embalsado | S |
| U6 | P2 | Evaluar depósitos de 250 a 1.250 m³ | El máximo calculado es 226 m³; no se justifica el margen superior | Aplazar hasta resolver U3 y U4 | S |

### U2 · El orden depende del desvío

La diferencia publicada (255,6 frente a 200,5 l/s) se debe a que la cuenca pasa de 45.128 a 30.729 m². El propio sprint indica
que mover el proyecto 5 m al norte la devuelve a 45.151 m². La precisión estimada del plano es de 5–10 m. El caudal con ese
desplazamiento no consta: UNKNOWN.

### U3 · El tope de velocidad

Con la sección del sprint (3 m de ancho, pendiente del 10 %, rugosidad 0,045), Manning da 1,04 m/s y 5,9 cm para la referencia,
y 1,18 m/s y 7,2 cm para las obras. Con 0,4 m/s, el mismo caudal necesitaría 15,5 y 21,3 cm.

Eso vale para flujo uniforme en esa sección. **No demuestra** que los calados de 39,4, 40,4 y 50,2 cm del segundo vertido estén
inflados: si el agua está embalsada, el tope puede no actuar ahí. Magnitud y signo del efecto en cada punto: UNKNOWN.

### U4 · Los caudales

El cálculo de referencia previo para la misma ladera es de 500–800 l/s, entre 2,7 y 4,3 veces mayor. Los dos son compatibles con
el rango amplio, y el previo supone que el suelo no recupera nada entre chubascos, lo que empuja al alza. Causa probable de la
diferencia (SUPUESTO): IMERG Late no recoge la hora de 57,4 mm de Sant Joan, y una corrección parcial puede no recuperar esa
punta. La lluvia real en la ladera es UNKNOWN.

### U5 · La obstrucción

Captar 612 m³ o nada cambia el calado máximo de 50,2 a 50,7 cm. Un hueco del relieve también es geometría, así que la lectura
del sprint es posible, pero el ensayo no la distingue de un efecto numérico.

## Lo que sí se sostiene

- Las sumas de superficies (14.589 m²), los incrementos porcentuales, las velocidades y las tensiones de arrastre se reproducen.
- Los caudales de los vertidos (80 y 40 l/s), los colectores de 315 mm y el tubo de 1.500 mm figuran en la memoria.
- La urbanización puede aumentar la escorrentía y cambiar las divisorias: es una hipótesis razonable para episodios futuros.
- Que la laminación pase de 226 m³ (T100) a 225 m³ (T500) es posible si el límite de descarga sube con cada periodo de
  retorno. Conviene comprobarlo con los hidrogramas.
- Los 16 balances de masa cerrados indican que el modelo conserva el agua. No validan calados ni caudales.

## Orden propuesto para ALICE-URBAN-02

1. Separar Alice, con la ladera arbolada, del riesgo actual y futuro, con la obra.
2. Cambiar el esquema hidráulico antes de afinar la malla. Ver la corrección de abajo.
3. Conciliar la lluvia con la estación y publicar los caudales como rango.
4. Repetir el desvío con desplazamientos de 5–10 m en todas las direcciones.
5. Conseguir planos de ejecución y cotas reales antes de acoplar colectores o comparar depósitos.

### Corrección del 27-12-2026

La primera versión recomendaba repetir a 1 m con pasos de 0,5 y 0,25 s. Era insuficiente. El modelo base de ALICE-66 tiene un
limitador cuyo efecto depende de malla² / paso: afinar la malla sin reducir mucho más el paso empeora el resultado. Si
ALICE-URBAN usa el mismo tipo de limitador (SUPUESTO, por su tope de 0,4 m/s), aquella prueba no resolvería U3. Detalle en
[ALICE-66](ALICE-66-REVISION.md).

## Reproducir y verificar

El programa `scripts/alice31_sentinel2.py` y los documentos ALICE-31, ALICE-37 y ALICE-54, de donde salen el rango de caudal, la
precisión del plano y el contraste de lluvia, están en el PR 894, **sin fusionar** en esta fecha. Con ese programa:

```bash
python scripts/alice31_sentinel2.py --execute \
  --antes S2A_20250801 S2B_20250804 S2C_20250809 S2A_20250811 S2B_20250814 S2A_20250821 S2A_20250831 S2A_20250910 S2C_20250918 \
  --despues S2C_20251018
```

Cambiando `--despues` se obtiene cada fecha: `S2B_20251023`, `S2A_20251109`, `S2B_20251122`, `S2A_20251209`, `S2B_20260131` y
`S2C_20260317`.

Un agente independiente intentó refutar seis conclusiones: confirmó U2 y la cronología, y obligó a matizar el resto. Este
documento incorpora esos matices; su redacción final no se ha vuelto a verificar.

## Fuentes

- Contiene datos Copernicus Sentinel modificados (2025-2026).
- Proyecto de urbanización de la UA-06PO, memoria, actualización de octubre de 2021.
- Informe y gráficas ALICE-URBAN del 26-12-2026, aportados por el responsable del proyecto.
