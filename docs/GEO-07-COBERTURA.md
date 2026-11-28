# GEO-07 · Fase 07-2a: auditoría de cobertura y universo de días elegibles

**Fecha:** 28-11-2026. **Estado:** resultado de auditoría y sin verificar. La revisión independiente
(`academic-geographer` y `testing-reality-checker`) está prevista a partir del 2-12-2026.
**Qué mide:** **solo la disponibilidad** de datos horarios, es decir, cuántas horas tienen dato. **No** lee, resume
ni guarda valores meteorológicos, firmas de föhn, realce o canalización, ni salidas del núcleo físico. Así lo permite
el protocolo antes de la congelación (`GEO-07-PROTOCOLO.md`, fase 07-2a).
**Qué no decide:** la lista de pares, el periodo y el tamaño de la muestra se fijan al congelar (07-2c). Las
estaciones de este informe son **candidatas por rol físico**, no una selección.

Reproducción:

```bash
python scripts/geo07_coverage.py --mf-dir DIR --cache-xema /tmp/xema.json
```

- `DIR` contiene los ficheros `H_09_*` y `H_66_*` de 2010–2019, `previous-2020-2024` y `latest-2025-2026`; ver el
  docstring del script.
- Datos en [`datos/geo07-cobertura/`](datos/geo07-cobertura/):
  - `estaciones.csv`
  - `resumen.csv`: completitud por estación y variable
  - `mensual_candidatas.csv`
  - `universo_pares.csv`: días elegibles por par y año
  - `metadatos.json`: SHA-256 de los ficheros de origen y licencias
- Cálculo en `scripts/geo07_coverage_core.py`, con pruebas en `tests/test_geo07_coverage_core.py`.

## 1. Definiciones (propuestas, sin congelar)

- **Periodo candidato:** 2015-01-01 a 2025-12-31 (UTC), es decir, 4.018 días.
- **Fuentes:**
  - Météo-France, ficheros horarios «BASE/HOR» de los departamentos 09 y 66 (Licence Ouverte 2.0).
  - Meteocat XEMA, lecturas semihorarias contadas por día mediante la API de datos abiertos.
- **Área:** lat. 42,2–43,0 y lon. 1,3–2,7, con 67 estaciones.
- **Día utilizable de una variable:** al menos 20 de 24 horas con dato.
- **Criterio de estación del §5:** completitud mensual ≥ 80 % en al menos el 75 % de los meses.
- **Par elegible un día:** las dos estaciones son utilizables ese día en **todas** las variables del rol:
  - föhn: T, HR y P;
  - realce: precipitación;
  - canalización: viento.

  Una variable ausente deja el día como no elegible: **no es cero ni calma**.

## 2. Hallazgos (OBSERVADO salvo indicación)

| ID | Sev. | Hallazgo | Evidencia |
|---|---|---|---|
| COB-01 | P0 | **Los puntos del §5 en la divisoria no tienen serie horaria utilizable en 2015–2025.** Porté-Puymorens (66147402), L'Hospitalet (09139400), Les Angles (66004401) y Font-Romeu-Galinera (66124402) tienen entre 300 y 1.250 filas horarias en 2015–2025, frente a unas 96.000 posibles; la completitud mensual es ≈ 0. El par «Porté-Puymorens → Puigcerdà» de la v0.1 **no se puede verificar con observaciones**. Los `FOEHN_PAIRS` del motor son puntos de modelo, no estaciones. | `resumen.csv`; recuento directo de filas en los ficheros brutos |
| COB-02 | P0 | **Ninguna estación de montaña de Météo-France tiene presión de estación**: la columna `PSTAT` está vacía en todas las candidatas. En toda el área, solo Sainte-Léocadie (Cerdagne, 1.320 m; no candidata) tiene `PSTAT`, unas 21.000 h y solo hasta 2017. Por tanto, **θ no se puede calcular con observaciones en el lado francés**, y la firma Δθ del föhn (R1) no se puede verificar en ningún par con una estación francesa. Las estaciones de la XEMA (Puigcerdà, Das, La Seu, Núria) sí tienen presión. | `resumen.csv` (variable P); recuento directo de `PSTAT` en los ficheros brutos |
| COB-03 | P1 | **Con solo T y HR**, varios pares de föhn tienen un universo amplio: Das → Cos 99 %, Das ↔ Aston 98 % (2015–2025), Puigcerdà ↔ Aston y Cos 87–88 % (desde 2016), Targasonne 78–79 % (desde 2017). | `universo_pares.csv` |
| COB-04 | P1 | **Realce y sombra: muy viables.** E/SE: Serralongue, Núria y Ulldeter → Aston y Cos, 94–98 %. N/NO: Aston → Das 97 %, Aston → Puigcerdà 86 %. La nivosa del Canigó no mide precipitación. Verdun solo tiene datos desde 2019 (56 %). | `universo_pares.csv` |
| COB-05 | P1 | **Canalización: no hay estación con viento en Puymorens ni en Envalira**, y Malniu no mide viento. Sí lo miden de forma completa Das y La Seu (valle del Segre), La Tosa d'Alp, Cadí Nord, Núria, Ulldeter y la nivosa del Puigmal (94 %). El rol «barlovento → sotavento» no encaja con la canalización: conviene definirla como comparación entre valle y atmósfera libre o entre cresta y valle. | `resumen.csv` (viento) |
| COB-06 | P1 | **Andorra: sin estaciones en el archivo auditado.** El par Pas de la Casa/Envalira → Encamp sigue en UNKNOWN. | `universo_pares.csv` (`foehn_norte_envalira`) |
| COB-07 | P2 | **Aston (1.781 m)** sustituye a la vertiente norte de Puymorens, pero está en otro valle, a unos 15–20 km. **SUPUESTO:** su representatividad como barlovento necesita revisión geográfica. | `estaciones.csv` (coordenadas) |
| COB-08 | P2 | **El periodo 2015–2025 es viable para la XEMA y para las mejores estaciones francesas.** Targasonne empieza en 2017 y Puigcerdà tiene un hueco en 2015. Los pares más completos cubren las 11 temporadas. | `resumen.csv` (primer y último mes) |

## 3. Decisiones que esto abre para 07-2b (las toma el titular)

1. **Firma de föhn sin presión observada (COB-02).** Opciones:
   - (a) **p estimada por altitud** con la atmósfera estándar. Implica un error de θ del orden de ±1 K (±10 hPa de
     variación sinóptica a unos 820 hPa), comparable al umbral de 2 K.
   - (b) **p del reanálisis** (presión en superficie de ERA5 en la estación). Necesita la clave CDS.
   - (c) **firma sin θ**: subida de T y bajada de HR en sotavento frente a barlovento y frente a la hora anterior,
     con viento. Cambia la definición de la variable verificada y obliga a declararlo.
   - (d) **limitar la firma Δθ a pares con presión** en las dos estaciones (XEMA–XEMA), que hoy no cubren el föhn
     del norte ni el del sur.
2. **Rediseñar el §5:**
   - sustituir los puntos de la divisoria sin serie (COB-01) por estaciones con cobertura;
   - redefinir la canalización (COB-05);
   - decidir si Aston es aceptable como barlovento norte (COB-07).
3. **Clasificación sinóptica:** el universo de este informe solo está filtrado por disponibilidad. **La
   clasificación por régimen con ERA5 sigue en UNKNOWN** hasta tener la clave CDS. Sin ella no se puede comprobar si
   hay 90 días por régimen.

## 4. No cubierto

- Archivo de radar (Coméphore y otros), rayos (MTG-LI) y clasificación ERA5 o CERRA.
- Estaciones de Andorra y de AEMET.
- Calidad de los datos más allá de la presencia: códigos de calidad, saltos, cambios de emplazamiento. Se registran
  los SHA-256 de los ficheros de origen, pero no se ha hecho un control de calidad.
- Precipitación sólida en las nivosas: el pluviómetro no calefactado puede infravalorarla (SUPUESTO).
