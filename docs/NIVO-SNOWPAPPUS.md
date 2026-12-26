# SURFEX/SnowPappus: compilación y primera ejecución

Experimental. Comprueba que el modelo externo compila y se ejecuta. **No lo valida, no se compara con medidas y no alimenta ningún pronóstico ni aviso.** El repositorio no contiene código de SURFEX.

## Original

`SURFEX.zip`, 101.045.025 bytes, [DOI 10.5281/zenodo.7687821](https://doi.org/10.5281/zenodo.7687821), CC BY 4.0; el código declara licencia CeCILL-C. MD5 del proveedor `dc1892bc9b856692addfcaf9acb80a3e`, comprobado. SHA-256 `b7ebb0b455480e4858bb1be9ad4d1cd646548b82617dbce40401d1e3c58da52e`. Es la versión que los autores etiquetan SnowPappus-v1.0.

## Compilación

Hecha el 26-12-2026 en Ubuntu 24.04 con gfortran 13.3, netCDF-Fortran 4.5.4 y ecCodes del sistema, sin MPI ni OpenMP. Tarda unos cinco minutos. **No se modificó ningún archivo del modelo.**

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

Se obtienen PGD, PREP, OFFLINE y SODA. La utilidad `PRE_INPUT_EXPERIMENT`, que prepara los datos de ejemplo, **no compila** con esta versión: `src/FORC` contiene archivos anteriores. `scripts/nivo_surfex_cdp.py` la sustituye.

## Ejecución

Caso `cdp9697` incluido en el original: Col de Porte (1340 m), del 6-10-1996 al 10-6-1997, 5952 horas, 559 mm de nieve y 565 mm de lluvia. Resultados en [`nivo-snowpappus-20261226.json`](datos/geo-obs/nivo-snowpappus-20261226.json).

| Esquema de nieve | Espesor máximo | Agua máxima | Fecha |
|---|---:|---:|---|
| D95 | 1,53 m | 398 mm | 21-1-1997 |
| 3-L | 1,50 m | 468 mm | 19-2-1997 |
| Crocus | 1,53 m | 511 mm | 19-2-1997 |

La nieve desaparece en primavera en los tres, sin valores perdidos y sin acumular nunca más agua que la caída.

## Módulo de viento

Con el viento medido (4,1 m/s como máximo) SnowPappus no mueve nieve: los resultados son iguales a los de Crocus. Para comprobar que actúa se multiplicó el viento por 4 en todos los casos. **Es una prueba artificial, no un escenario real.**

| Viento × 4 | Agua máxima | Días con nieve |
|---|---:|---:|
| Módulo apagado | 387 mm | 128 |
| Encendido, sin transporte | 387 mm | 128 |
| Solo erosión | 279 mm | 114 |
| Solo depósito | 453 mm | 136 |

El sentido es el correcto. Los modos de erosión y depósito son opciones que los autores ofrecen para pruebas numéricas en un punto.

**Lo que no se ha probado es lo que importa:** el modo normal calcula cuánta nieve pasa de una celda a otra y necesita una malla. En un solo punto se detiene con una excepción numérica en la línea que divide por el tamaño de celda.

## Límites y siguientes pasos

- Que compile y dé valores razonables no acredita que acierte.
- Falta una malla pequeña con ladera, donde se compruebe que la nieve que sale de unas celdas llega a otras.
- Falta compararlo con H11 con los mismos datos, como pide [NIVO-SOURCE-VALIDATION](NIVO-SOURCE-VALIDATION.md).
- El CI no compila SURFEX; solo prueba el código propio.
