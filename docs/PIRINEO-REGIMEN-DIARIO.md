# Etiqueta diaria de régimen de flujo (EXPERIMENTAL, descriptiva)

Primera candidata del catálogo de dinámicas de relieve (flujo de embudo, bloqueo, desbordamiento, sombra): **nombrar** cada día en qué régimen de flujo estuvo el modelo, para poder agrupar y, más adelante, contrastar con observaciones. **No modula** ningún cálculo: el realce orográfico, la cota de nieve y la fusión no cambian.

## Qué publica
`core.json → regimen_diario.{norte|sur}.{día UTC}` con:
- `sector` (8 rumbos, de procedencia): media circular de la dirección a 700 hPa ponderada por la velocidad. Si hay horas con precipitación (≥0,1 mm/h) se usan solo esas (`sector_calculado_con: con_precipitacion`); si no, todas.
- `constancia` (0–1): longitud de la resultante. Cerca de 0 la dirección cambió y el sector dice poco.
- `froude` y `advección`: estado dominante (más de la mitad de las horas con dato) o `mixto`, con el recuento por horas. No se promedian estados.
- `etiqueta`: texto corto, p. ej. «N · sobre_cima · adv. fria».
- `horas`, `horas_con_dato`, `horas_base`.

## Reglas de honestidad
- Con menos de la mitad de las horas con viento a 700 hPa, el día es **UNKNOWN**, no «calma».
- Las horas con Froude o advección UNKNOWN no se cuentan como ningún estado.
- Umbrales (fracción mínima 0,5, dominante >0,5, Froude 0,5/1,0, giro 30°) son **HIPÓTESIS** sin calibrar; Froude usa h = 1000 m por convención.
- Describe el modelo, no la realidad: no se ha contrastado con observaciones ni con precipitación observada. No es aviso oficial.

## Qué NO hace todavía
- No usa el abrigo por sector del DEM (Sx) ni la geometría de valles; eso es otra candidata.
- No distingue Capcir de Cerdanya dentro de una misma vertiente: usa los dos perfiles (norte y sur) del motor.
- No hay estación en el Capcir con la que validar nada.
