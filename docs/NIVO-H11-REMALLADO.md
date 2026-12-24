# H11 · Remallado superficial y compactación (experimental)

## Problema

En las 144 h de Weissfluhjoch (WFJ, 3 a 9 de enero de 2017) H11 acabó con una sola capa superior de 61,5 cm y 112,3 cm de nieve, frente a 64 cm medidos. Hay dos causas en el código: `step()` suma toda la nevada a la primera capa y ninguna ley reduce el espesor.

## Qué se añade

`scripts/nivo_h11_remesh.py` envuelve el mismo paso del solver, sin modificarlo:

- **Remallado:** la capa superior se divide por la mitad al superar 2 cm y se une a la siguiente por debajo de 0,5 cm. Con más de 80 capas se unen las dos vecinas profundas más parecidas; nunca una húmeda con una seca. Conserva masa, espesor, entalpía y resistencia térmica en serie.
- **Compactación:** ley viscosa de Crocus (Vionnet y otros, 2012), con sus constantes publicadas y el factor de tipo de grano en 1, porque no se observa.
- **Conductividad (solo la última variante):** se recalcula con la densidad (Yen, 1981), la misma fórmula del estado inicial.

Los parámetros se fijaron antes de la primera ejecución y no se ajustan con WFJ.

## Cómo se compara

Cuatro variantes acumulativas (`LEGACY`, `REMESH`, `REMESH_COMPACT`, `REMESH_COMPACT_YEN`) por dos tratamientos del albedo. `LEGACY` debe reproducir el error publicado el 22-12-2026 (3,9228 y 3,8921 °C) o el proceso falla. Una trayectoria incompleta queda en `UNKNOWN`, sin puntuación.

El perfil manual se compara con los estados de 143,5 h y 144 h, a igual profundidad y a igual altura: los dos criterios difieren mientras el espesor simulado no coincida con el medido.

## Resultado del 24-12-2026

Ejecución [51577633127](https://github.com/bionic0x/meteoportinatx/actions/runs/51577633127). El control se reproduce y las ocho trayectorias completan las 144 h. Se muestra el albedo fijo de 0,8; con radiación reflejada observada las conclusiones son las mismas.

| | `LEGACY` | `REMESH` | `REMESH_COMPACT` | `REMESH_COMPACT_YEN` |
|---|---:|---:|---:|---:|
| Capa superior final (cm) | 61,5 | 1,6 | 1,5 | 1,5 |
| Espesor final (cm) | 112,3 | 112,3 | 97,5 | 97,7 |
| Error de temperatura superficial, RMSE (°C) | 3,92 | 3,47 | 3,47 | 2,84 |
| Error interior a igual profundidad, RMSE (°C) | 5,69 | 5,88 | 5,30 | 5,86 |
| Error interior a igual altura, RMSE (°C) | 5,01 | 4,38 | 4,22 | 5,82 |

El sensor automático medía 64 cm y el perfil manual, 78 cm. La temperatura interior usa 13 profundidades del perfil manual y el estado de 144 h.

- **Resuelto:** la capa única de 61,5 cm.
- **Mitigado:** el exceso de espesor baja unos 15 cm.
- **No resuelto:** todavía sobran entre 20 y 34 cm de nieve y el interior sigue demasiado frío. `REMESH_COMPACT_YEN` mejora la superficie y empeora el interior; ninguna variante gana en todo. La auditoría previa dio 3,31 °C para SNOWPACK con otra definición, así que solo orienta.
- **Sin comprobar:** cuánto se debe a la densidad fija de la nieve nueva, al flujo basal nulo o a la precipitación. Hay un único valor de equivalente en agua para contrastar: el modelo da 22,5 mm más.

## Límites

- Es un episodio ya visto: contraste de desarrollo, **no validación independiente**.
- Densidad de nieve nueva fija (150 kg/m³), flujo basal nulo y trabajo de compactación despreciado.
- No alimenta previsiones, avisos ni la web. La 0.8.0 sigue en NO GO.
- Una capa superficial húmeda muy fina sobre nieve seca detiene la trayectoria (`UNKNOWN`). No ocurrió en WFJ; habrá que resolverlo antes de los episodios de fusión.
