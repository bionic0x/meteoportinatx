# Benchmark de advección de radar contra persistencia (#10)

**Estado: arnés listo, sin datos reales.** `radar_motion.benchmark(episodios, geom)` compara, a 10/30/60/120 min, la advección con el vector estimado hasta cada base contra la persistencia euleriana (campo quieto), con CSI y FSS (vecindad de 7×7 celdas), por episodio independiente.

- Entrada: `{id_episodio: [frames]}` con frames `{time, grid, dup}` como los guarda el conector de radar. Hacen falta frames **archivados reales** (#7, `archive.yml`); hoy el archivo sigue `skipped`, así que no hay ningún episodio real.
- Si el movimiento es `MOTION_UNKNOWN` en una base, el par se cuenta en `sin_movimiento` y no se puntúa a favor de ninguno de los dos.
- La media se hace **por episodio**; con menos de 5 episodios puntuados el estado es `INSUFICIENTE_EPISODIOS` y `validated_skill` es siempre `false`.
- Las medias de CSI se hacen solo sobre pares con eco en la predicción o la observación; los pares sin eco en ambos no cuentan (no son 0). `MIN_EPISODES=5` es un mínimo operativo, **no** un umbral estadístico: superarlo no valida nada ni hay intervalos de confianza (pendiente un bootstrap por episodio con datos reales). El coste de `episode_skill` es O(n²) en frames y no está medido con datos reales.
- Los tests usan campos sintéticos y solo comprueban el arnés (una advección con desplazamiento conocido gana a la persistencia; un campo vacío no puntúa).
- La persistencia **lagrangiana** del criterio de #10 es la propia advección; la euleriana es la línea base. Los informes oficiales prevalecen.

**Sigue sin cumplirse #10:** faltan episodios reales independientes archivados y la campaña para acumularlos.
