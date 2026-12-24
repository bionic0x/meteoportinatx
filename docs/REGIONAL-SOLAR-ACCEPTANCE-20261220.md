# Criterio solar regional · replay archivado 19-12-2026

Evidencia original: runs 50491419471 y 50491759621, ambos SUCCESS; artefacto de entrada 17311445270 del run 50491080172 (digest ZIP sha256:b0b32cc484506dba0de4fad5fac9416c87be1579cf53b4318c88481f86eb453a). No confundir con recibos de Drive #502.

| Sitio | Antes | Después | Horas miembro válidas |
|---|---:|---:|---:|
| Font-Romeu | 6 | 51 | 3672 |
| Les Angles | 6 | 51 | 3672 |
| Formiguères | 6 | 51 | 3672 |
| Pal-Arinsal | 34 | 51 | 3672 |

Total 14.688/14.688, sin rechazos revisados. Periodo 20–23 diciembre UTC (72 horas). La corrección project_native ya está en main, consumida por regional_grid_terrain_snowpack. El replay previo daba éxito ante cualquier sitio no vacío: ahora exige los cuatro sitios, 51 miembros por sitio, 72 horas por miembro, denominador fijo y ausencia de rechazos. Añadida regresión offline y replay del artefacto original en PR de solo lectura; no descarga datos nuevos de proveedores ni modifica originales. El manifiesto de salida registra el veredicto; el workflow conserva el informe incluso al fallar.

No prueba irradiancia observada ni calibración de nieve. La normalización de haz efectivo supone DNI constante en el intervalo; no hay radiación reflejada por terreno. El original en Actions tiene caducidad; la copia privada y su restauración se gestionan por separado. No autoriza publicar bytes de Drive ni acceder a sus credenciales en PR.
