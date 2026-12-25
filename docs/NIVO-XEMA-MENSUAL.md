# XEMA 2023–2025: temperatura y humedad con control propio

Dos estaciones, Vielha (YN, 1029 m) y Lac Redon (VS, 2245 m), cada media hora. `scripts/nivo_xema_monthly.py` descarga los datos públicos y calcula las horas con frío suficiente para producir nieve.

## Qué lecturas se usan

Meteocat marca cada lectura como válida (`V`), en validación (`T`) o en blanco, si no ha empezado a validarla. [No publica las que rechaza](https://analisi.transparenciacatalunya.cat/d/nzvn-apee). Casi todo 2024 sigue en blanco.

**El titular decidió el 25-12-2026 admitir las lecturas sin validar con un control propio.** Siempre se dan dos resultados: solo validadas, y validadas más las que pasan el control. El segundo es **provisional**: Meteocat aún puede retirar lecturas.

## Control propio

| Prueba | Temperatura | Humedad | Máximo visto en lecturas válidas |
|---|---|---|---|
| Salto en 30 minutos | más de 10 °C | más de 75 puntos | 6,8 °C y 69 puntos |
| Pico aislado | más de 5 °C | más de 40 puntos | 2,9 °C y 27 puntos |
| Sensor clavado | 12 h igual | 12 h igual, por debajo del 90 % | — |
| Media diaria frente a Bonaigua (Z1) | fuera de lo visto en 2023, ampliado un 25 % | igual | — |

También se rechaza lo que queda entre dos saltos separados menos de 6 horas. Las lecturas válidas no se tocan. Si falta la estación vecina, la lectura se admite y se cuenta aparte.

**Rendimiento medido**

- **Falsas alarmas:** ninguna en las lecturas válidas de 2023, con las que se fijaron los umbrales. En las de 2025, que no se usaron, 0 de 15 958 en Vielha y 33 de 15 960 en Lac Redon (0,2 %).
- **Picos simulados de temperatura:** detecta todos los de 8 °C, entre el 76 y el 94 % de los de 6 °C y casi ninguno de 5 °C o menos.
- **Sesgos diarios simulados:** en Lac Redon, casi todos los de 6 °C y entre el 39 y el 69 % de los de 4 °C. **En Vielha apenas los detecta**, porque la vecina está 1200 m más arriba.
- **Error real encontrado:** el 9-6-2023 Lac Redon marcó −21 y −23 °C, con 8 °C antes y después. No estaba validado y queda fuera.

## Resultado del 25-12-2026

Los 108 meses (tres estaciones) se capturaron completos. Cobertura: horas con las dos lecturas útiles.

| | Solo validadas | Con control propio | Lecturas rechazadas |
|---|---:|---:|---:|
| Vielha 2023 | 75,9 % | 100,0 % | 0 |
| Vielha 2024 | 0,7 % | 99,4 % | 0 |
| Vielha 2025 | 45,5 % | 99,9 % | 0 |
| Lac Redon 2023 | 75,9 % | 99,9 % | 7 |
| Lac Redon 2024 | 0,8 % | 96,7 % | 0 |
| Lac Redon 2025 | 45,5 % | 98,9 % | 168 |

Horas con temperatura húmeda estimada de −4 °C o menos, con control propio:

| | 2023 | 2024 | 2025 |
|---|---:|---:|---:|
| Vielha | 311 | 61 | 165 |
| Lac Redon | 1658 | 1415 | 1527 |

## Captura

Se piden lecturas por identificador exacto, de 450 en 450, porque las consultas por rango agotan el tiempo de espera. Cada petición tiene tres intentos de 20 segundos. Tras tres meses fallidos seguidos, o 35 minutos, se deja de preguntar y se publica lo que haya. Un mes con una respuesta perdida no se usa y deja su año en `UNKNOWN`. Se guarda la huella de cada respuesta.

## Límites

- Tres años no son una normal climática. La presión es estimada y no hay viento.
- Frío suficiente no es nieve producida: no se afirma nada sobre producción.
- El control encuentra errores gruesos, no sesgos pequeños ni derivas lentas.
- Conviene repetir la captura cuando Meteocat valide 2024 y comparar.

Fuente: Meteocat, Dades Obertes de Catalunya.
