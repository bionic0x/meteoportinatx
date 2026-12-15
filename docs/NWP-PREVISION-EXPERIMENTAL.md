# Previsión experimental a 10 días: ventanas de producción de nieve por estación de esquí y cota

**Clase: EXPERIMENTAL (sombra).**
- No es un pronóstico de MeteoPortinatx ni un aviso, y no sustituye a Meteocat, Météo-France, AEMET ni al SMA.
- No entra en el motor ni en la web.
- Son fracciones crudas de miembros, sin calibrar.
- Sin verificación independiente.

**Emisión:** 30-11-2026, unos 12 UTC (Open-Meteo, ciclo de las 00 UTC según meta.json).
**Datos:** [`datos/nwp-experimental/ventanas-2026-11-30.json`](datos/nwp-experimental/ventanas-2026-11-30.json).
**Reproducción:** `python scripts/nwp_experimental_10d.py --out docs/datos/nwp-experimental`.

## 1. Qué se calcula

Para 9 estaciones de esquí y 4 cotas (1.600, 1.900, 2.200 y 2.500 m) y para cada noche de 17 a 09 UTC (18–10 h
CET), del 30-11 al 09-12:
- **por modelo:** fracción de miembros, incluido el control, con **≥ 4 h seguidas** de Tw ≤ −2, −4 y −6 °C. Tw
  sale de la ecuación psicrométrica con la presión estándar de la cota;
- **por familia:** ECMWF = IFS ENS + AIFS ENS; NCEP = GEFS; CMC = GEPS; UKMO = MOGREPS-G;
- **conjunto:** media **uniforme** de las familias presentes (4, y 3 la noche del 09-12, ya sin UKMO).

ICON-EU-EPS y AIGEFS **no traen punto de rocío** en Open-Meteo: no aportan Tw (ausentes, no 0).

## 2. Resultado

**Tw ≤ −4 °C («eficiente»), conjunto uniforme, cotas representativas** (fracción de miembros):

| Zona (celda del modelo) | Cota | 30-11 | 01 | 02 | 03 | 04 | 05 | 06 | 07 | 08 | 09-12 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Masella / La Molina | 1.600 | 0,23 | 0,21 | 0,21 | 0,24 | 0,25 | 0,36 | 0,59 | 0,70 | 0,59 | 0,60 |
| Masella / La Molina | 1.900 | 0,57 | 0,51 | 0,53 | 0,53 | 0,56 | 0,73 | 0,89 | 0,93 | 0,84 | 0,86 |
| Masella / La Molina | 2.200 | 0,95 | 0,86 | 0,84 | 0,93 | 0,92 | 0,96 | 0,98 | 0,99 | 0,94 | 0,92 |
| Font-Romeu, Les Angles, Formiguères | 1.900 | 0,56 | 0,53 | 0,38 | 0,36 | 0,47 | 0,58 | 0,76 | 0,79 | 0,76 | 0,69 |
| Font-Romeu, Les Angles, Formiguères | 2.200 | 0,82 | 0,78 | 0,62 | 0,72 | 0,71 | 0,88 | 0,95 | 0,98 | 0,91 | 0,84 |
| Pas de la Casa / Grau Roig, Soldeu | 2.200 | 0,82 | 0,73 | 0,55 | 0,69 | 0,72 | 0,85 | 0,95 | 0,98 | 0,91 | 0,85 |
| Ordino-Arcalís | 2.200 | 0,95 | 0,86 | 0,65 | 0,83 | 0,88 | 0,87 | 0,99 | 1,00 | 0,91 | 0,85 |

**Tw ≤ −6 °C («muy favorable»):**

| Zona | Cota | 30-11 | 01 | 02 | 03 | 04 | 05 | 06 | 07 | 08 | 09-12 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Masella / La Molina | 1.900 | 0,23 | 0,19 | 0,18 | 0,19 | 0,23 | 0,35 | 0,48 | 0,63 | 0,56 | 0,59 |
| Masella / La Molina | 2.200 | 0,56 | 0,44 | 0,44 | 0,42 | 0,48 | 0,67 | 0,85 | 0,88 | 0,81 | 0,82 |
| Font-Romeu y Capcir | 2.200 | 0,52 | 0,47 | 0,35 | 0,36 | 0,45 | 0,57 | 0,72 | 0,76 | 0,75 | 0,67 |
| Pas de la Casa / Grau Roig | 2.200 | 0,44 | 0,35 | 0,23 | 0,29 | 0,35 | 0,46 | 0,68 | 0,77 | 0,72 | 0,62 |

Con Tw ≤ −2 °C («marginal»), a 2.200 m y más arriba, la fracción es de 0,95 o más casi todas las noches. A 1.600
m baja a 0,55–0,60 hasta el 04-12 y sube a 0,9 desde el 06-12.

**Lectura (de los ensembles, no de la observación):**
1. **Patrón:** las noches más frías están entre el **06 y el 08-12**, en todas las zonas y cotas. Del 02 al 04-12
   hay un mínimo relativo, más marcado en Andorra y la Cerdagne francesa.
2. **Cota:** por encima de unos 2.200 m, la condición eficiente es muy frecuente en los miembros casi todas las
   noches. A 1.600–1.900 m depende de la noche y de la familia.
3. **Las familias discrepan mucho a 1.900 m.** En Font-Romeu, la noche del 03-12 da GEFS 0,00, IFS+AIFS 0,16,
   UKMO 0,44 y CMC 0,86. En Pas de la Casa a 1.900 m, GEFS da 0,00 entre el 30-11 y el 04-12, mientras CMC da
   0,48–1,00. Es una diferencia **sistemática entre modelos**, no ruido. La media uniforme oculta ese desacuerdo,
   y decidir cuál acierta es justo lo que debe medir la verificación (`MODELOS-PIRINEO-PROTOCOLO.md` §6.9).

## 3. Limitaciones que pesan en estas cifras

- **Mismo resultado en estaciones vecinas.** Los ensembles tienen celdas de unos 25 km: Masella y La Molina, el
  grupo Font-Romeu, Les Angles y Formiguères, y Pas de la Casa con Soldeu caen en la misma celda y solo difieren
  por la cota pedida. Las diferencias entre estaciones cercanas **no son información**.
- **Gradiente fijo.** Open-Meteo baja la temperatura a la cota con un gradiente estándar: **no hay inversiones ni
  cubeta fría**. En noches despejadas y en calma, el fondo de valle puede estar mucho más frío y la ladera media
  más templada de lo que indican estas cifras. Es el fallo que documentan el estudio de Formigal y la cubeta de
  Das.
- **Humedad:** Tw depende del Td del modelo, poco fiable en capas límite secas. Sin observación no se puede
  corregir.
- **Sin calibrar:** una fracción de 0,8 **no** significa un 80 % de probabilidad.
- **Viento:** no se ha tenido en cuenta, y puede impedir producir aunque haya frío.

## 4. Siguiente paso

Contrastar cada noche con la Tw observada (Météo-France, XEMA y Clima y Nieve Pirineos con su control de calidad,
NWP-04) por familia y franja de plazo. Hasta entonces, esta tabla solo describe lo que dicen los modelos.

## Actualización 15-12-2026: perfil vertical en lugar de gradiente fijo

`scripts/nwp_experimental_10d.py` interpola ahora T y Td en el perfil 850/700 hPa de cada miembro, en la superficie real del modelo, como F3. El gradiente fijo de Open-Meteo queda como referencia opcional (`--referencia-gradiente-fijo`). Con aire templado en altura, el gradiente fijo daba ventana en casi todos los miembros: en Masella a 1.900 m, las noches del 15 y el 16-12 salían con un 100 %, frente a un 2 % y un 28 % con el perfil (emisión congelada `20261215T0840Z`). La causa es que la celda de Masella tiene la superficie a 1.250 m, en el fondo frío de la Cerdanya, y el gradiente fijo proyecta ese frío hacia arriba.

Solo IFS ENS, AIFS ENS y GEFS sirven el perfil completo. GEM y MOGREPS quedan SIN_PERFIL y no cuentan como «sin ventana». Detalle en `docs/RELIEVE-PREVISION.md`.
