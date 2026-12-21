"""Fuente única de la versión de producto de MeteoPortinatx.

PRODUCT_VERSION es la versión de trabajo del código en esta rama; el sufijo «-dev»
indica que NO hay release declarada. LAST_RELEASE es la última release declarada
en RELEASE_STATUS.json. Declarar una release (quitar «-dev», etiquetar, desplegar)
es una decisión del dueño del proyecto, no un efecto de este archivo.

Las versiones de esquema y contrato (ledger, KB_VERSION, sidecars, paquetes) y las
de algoritmos de submódulo (orografía, relieve) son independientes y no se leen aquí.
"""

PRODUCT_VERSION = "0.7.3-dev"
LAST_RELEASE = "0.7.2"
