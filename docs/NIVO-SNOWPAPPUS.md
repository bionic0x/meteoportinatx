# SURFEX/SnowPappus: compilación y primera ejecución

Experimental. Comprueba que el modelo externo compila y se ejecuta. **No lo valida, no se compara con medidas y no alimenta ningún pronóstico ni aviso.** El repositorio no contiene código de SURFEX.

## Original

`SURFEX.zip`, 101.045.025 bytes, [DOI 10.5281/zenodo.7687821](https://doi.org/10.5281/zenodo.7687821), de Matthieu Baron, Ange Haddjeri, Matthieu Lafaysse, Louis le Toumelin, Vincent Vionnet y Mathieu Fructus, con licencia [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) según Zenodo; el código declara además CeCILL-C. MD5 del proveedor `dc1892bc9b856692addfcaf9acb80a3e`, comprobado. SHA-256 `b7ebb0b455480e4858bb1be9ad4d1cd646548b82617dbce40401d1e3c58da52e`. Es la versión que los autores etiquetan SnowPappus-v1.0.

## Compilación

Hecha el 26-12-2026 en Ubuntu 24.04 con gfortran 13.3, netCDF-Fortran 4.5.4 y ecCodes del sistema, en dos versiones: sin MPI, para un punto, y con MPI, para mallas. Cada una tarda unos cinco minutos. **No se modificó ningún archivo del modelo.**

```bash
apt-get install -y gfortran libnetcdff-dev libnetcdf-dev libeccodes-dev
```

Dentro de `SURFEX/src`, con el ZIP extraído fuera del repositorio:

```bash
export ARCH=LXgfortran VER_MPI=NOMPI VER_OMP=NOOMP VER_XIOS=0 OPTLEVEL=O2 NEED_NCARG=NO MVWORK=NO VER_DRHOOK=MINI VER_OASIS=NOmct MNHENV=" "
export VER_CDF=CDFEXT INC_NETCDF="-I/usr/include" LIB_NETCDF="-lnetcdff -lnetcdf"
export VER_ECCODES=EXT INC_ECCODES="-I/usr/lib/x86_64-linux-gnu/fortran/gfortran-mod-15" LIB_ECCODES="-leccodes_f90 -leccodes"
chmod +x configure ../bin/* && ./configure
. ../conf/profile_surfex-LXgfortran-SFX-V8-1-1-NOMPI-NOOMP-O2-X0
make -j3 && make installmaster
```

Para la versión con MPI, en otra copia, se instala `libopenmpi-dev openmpi-bin` y se cambian `VER_MPI=MPIAUTO`, `VER_DRHOOK=BYPASS` y el nombre del perfil (`…-MPIAUTO-NOOMP-O2-X0`). **La versión sin MPI no puede mover nieve entre celdas:** los autores solo programaron ese intercambio para MPI, y sin él el modelo da cero sin avisar.

Se obtienen PGD, PREP, OFFLINE y SODA. La utilidad `PRE_INPUT_EXPERIMENT`, que prepara los datos de ejemplo, **no compila** con esta versión: `src/FORC` contiene archivos anteriores. `scripts/nivo_surfex_cdp.py` la sustituye.

## Ejecución en un punto

Caso `cdp9697` incluido en el original: Col de Porte (1340 m), del 6-10-1996 al 10-6-1997, 5952 horas, 559 mm de nieve y 565 mm de lluvia. Resultados en [`nivo-snowpappus-20261226.json`](datos/geo-obs/nivo-snowpappus-20261226.json).

| Esquema de nieve | Espesor máximo | Agua máxima | Fecha del agua máxima |
|---|---:|---:|---|
| D95 | 1,53 m | 398 mm | 21-1-1997 |
| 3-L | 1,50 m | 468 mm | 19-2-1997 |
| Crocus | 1,53 m | 511 mm | 19-2-1997 |

Son valores de las 00 h de cada día, no máximos horarios. La nieve desaparece en primavera en los tres y no hay valores perdidos. Tampoco acumulan más agua que la caída, pero es una comprobación floja: solo detectaría un error muy grande.

## Módulo de viento en un punto

Con el viento medido (4,1 m/s como máximo) SnowPappus no mueve nieve: el resultado es el de Crocus, con diferencias de menos de 0,1 mm. Para comprobar que actúa se multiplicó el viento por 4 en todos los casos. **Es una prueba artificial, no un escenario real.**

| Viento × 4 | Agua máxima | Días con nieve |
|---|---:|---:|
| Módulo apagado | 387 mm | 128 |
| Encendido, sin transporte | 387 mm | 128 |
| Solo erosión | 279 mm | 114 |
| Solo depósito | 453 mm | 136 |

El sentido es el correcto. Los modos de erosión y depósito son opciones que los autores ofrecen para pruebas numéricas en un punto.

El modo normal no sirve en este caso porque el ejemplo define una celda de tamaño cero y el modelo divide por él.

## Transporte entre celdas

Es lo esencial de SnowPappus. `scripts/nivo_snowpappus_malla.py` lo prueba en una malla de 9 × 4 celdas de 250 m con **meteorología artificial**: −10 °C, sin sol, 29 horas de nevada (145 mm) y 110 de viento de hasta 12 m/s, distinto en cada celda y nulo en los bordes. Resultados en [`nivo-snowpappus-malla-20261226.json`](datos/geo-obs/nivo-snowpappus-malla-20261226.json).

| Posición a lo largo del viento | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| Viento relativo | 0 | 1 | 3 | 4 | 4 | 2 | 1 | 0 | 0 |
| Agua final sin transporte (mm) | 145,0 | 145,7 | 145,5 | 145,3 | 145,3 | 145,7 | 145,7 | 145,0 | 145,0 |
| Agua final con transporte (mm) | 145,0 | 145,7 | 0,0 | 5,6 | 361,5 | 210,8 | 148,6 | 145,0 | 145,0 |

- **La nieve sale de las celdas donde el viento aumenta y se deposita donde deja de aumentar o amaina.**
- **Se conserva.** Sumando las celdas de una fila se movieron 293 kg/m²; la malla perdió 1,035 de más y la sublimación adicional explica 1,003. La diferencia es del orden del 0,01 % de lo movido. Celda a celda, el cambio de agua coincide con lo que entra menos lo que sale: el mayor descuadre es de 0,03 kg/m², en la celda que se vacía. Una fuga no puede estar compensando a otra.
- El viento del norte da el mismo resultado que el del oeste, y con uno o dos procesos no cambia nada, también cuando la nieve pasa de un proceso a otro.

La prueba y su criterio se diseñaron después de una primera ejecución exploratoria, no antes. Problemas encontrados: hay que activar `LSHADOWS_SLOPE` o el modelo no lee la malla; con tres procesos y nueve filas se detuvo por una excepción numérica al calcular pendientes (`init_slope_param`), antes de transportar nieve y sin causa averiguada; y la variable `QDEP_TOT_ISBA`, en salida de texto, no coincide con el cambio real de agua, por causa desconocida. Aquí se mide el agua directamente.

## Límites y siguientes pasos

- Que compile y dé valores razonables no acredita que acierte.
- Esta malla es plana. La prueba en relieve real y con viento oblicuo está en [NIVO-SNOWPAPPUS-RELIEVE](NIVO-SNOWPAPPUS-RELIEVE.md). Faltan viento calculado sobre el relieve y fusión.
- Crocus y H11 se comparan con agua de deshielo medida en [NIVO-CROCUS-H11](NIVO-CROCUS-H11.md); falta la estructura del manto. La redistribución que [NIVO-SOURCE-VALIDATION](NIVO-SOURCE-VALIDATION.md) atribuye a H11 es en realidad de NIVO-09.
- Que conserve la nieve no acredita que mueva la cantidad correcta.
- El CI no compila SURFEX; solo prueba el código propio.
