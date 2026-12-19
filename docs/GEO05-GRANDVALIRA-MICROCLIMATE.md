# Grandvalira conditional microclimate sensitivity

ES — 573 cañones, 72 h archivadas desde 16Z 18/12/2026, 41256 horas-cañón por modelo. Se mantienen los mismos pares T/Td/p y la cobertura nativa de #316. Corrección TPI existente de GEO-05: solo noche, TPI negativo, coeficientes 0/1/2 K por 100 m, viento hipotético en el activo 0/4/8 m/s, factores 1/0.5/0. Td limitado a T. No se aplica viento Sx como viento real; se conserva únicamente el rango de factor por dirección. Radiación potencial del 21 de diciembre es un descriptor topográfico, no un flujo medido. No se realiza balance energético sin irradiancia, nubosidad y viento. AROME HD UNKNOWN.

Snapshot [grandvalira-microclimate-20261218.json](datos/innivacion/grandvalira-microclimate-20261218.json) records locally executed independent NumPy analysis with verified ZIP hashes. Native support identical to #316. Strong calm adds 643 IFS, 111 AROME, 43 ICON cannon-hours at Tw <= -4 C; maximum local Tw change 2.397 C. Eight-hour confirmed records change 527->527, 164->170, 233->240, respectively. Do not equate thermal windows with machine availability or production. Counts are confirmed lower bounds; missing samples break runs.

EN — Repository implementation reuses the ALP kernel, GEO-05 conditional cooling and solar geometry, and adds a cannon-only fixed-lapse comparison (-6.5 K/km, constant surface RH, same interpolated pressure). Prior all-sample comparison remains documented in #316 comment 7854048086. Four unit tests written; repository implementation not yet replayed against ZIPs. No provider requests, no calibration, no production or deployment.

Replay: `python scripts/geo05_grandvalira_microclimate.py --native-zip grandvalira-native-50323395023.zip --thermal-zip grandvalira-thermal-replay-50322625501.zip --out sensitivity.json`.

Next gates: capture paired wind speed/direction and shortwave/longwave fields on explicit runs; calibrate TPI/Sx against observed station pairs; scenario-only H10 interface with separate hydraulic uncertainty and no operational promotion.
