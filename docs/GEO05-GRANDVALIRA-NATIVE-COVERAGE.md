# Grandvalira native coverage · 18 December 2026

Real archive, independently verified both ZIP SHA-256 and CRC, plan hash and all successfully captured raw response hashes. Run 50323395023; artifact 17238805970. See [evidence snapshot](datos/innivacion/grandvalira-native-coverage-20261218.json).

ES: se evalúan las 2115 muestras reales (573 cañones y 1542 roles de pista) en un eje común de 72 horas a partir de 16:00 UTC. Denominador fijo 152280 por modelo, incluidos horizontes no devueltos. IFS025 120714, AROME estándar 30060, ICON-EU 21864, AROME HD 0. No convertir ausencia en cero de producción o descartar denominadores. AROME HD: en las cinco respuestas recuperadas falta presión superficial y geopotenciales; sexta ubicación URLError. IFS tiene superficie de 2061 m en cinco celdas, que no son cinco columnas independientes. AROME estándar e ICON tienen orografía de modelo elevada y truncamiento de campos útiles. No se extrapola hacia abajo. La estabilidad de los metadatos de ciclo no certifica el run devuelto.

La comparación conserva T/Td y modifica solo la presión (interpolada logarítmicamente vs estándar a z+2m). Diferencia absoluta máxima 0,024 °C en este paquete; hay cambios de clasificación cerca de los umbrales, no garantía general. No confundir cobertura con habilidad predictiva.

EN: exact-sample accounting with fixed common future horizon, no imputation. Pressure-only sensitivity, not a lapse-rate comparison. The local analysis reproduced the ALP kernel equations; the new repo script uses the existing ALP implementation directly. Three new tests written; CI pending. No new provider requests, production or operational integration.

Reproduce with verified archives:
`python scripts/geo05_grandvalira_native_coverage.py --native-zip grandvalira-native-50323395023.zip --thermal-zip grandvalira-thermal-replay-50322625501.zip --out coverage.json`.
