# Partes oficiales · piloto de declaraciones diarias

La publicación de Pages puede incorporar un bloque de hechos numéricos
`ski_operator_daily` al core antes de sellarlo. El modo compartido del Mac
lo recibe sin peticiones al operador ni nuevos secretos. El parte de agente,
los modelos y los avisos no se alteran.

## Activación y alcance

- Masella: se reutiliza el parser ALP de declaración fechada. Pistas,
  kilómetros y remontes declarados. No operación confirmada en directo.
- La Molina: HTML dinámico, sin parser fiable; UNKNOWN.
- Francia y Andorra: pendientes de conectores y revisión por operador.
- Espesores, nevada reciente, tarifas y calidad: no se publican en este
  piloto. Requieren extracción semántica y fuentes específicas.

Solo cuando el titular haya comprobado condiciones de consulta y
redistribución, configurar la variable Actions `ALP_OPERATOR_PUBLIC`
con valor `masella`. Sin ella no se realiza ninguna consulta al operador
en el workflow público y se muestra UNKNOWN. El alcance es por operador,
no autorización genérica. Se captura una vez por publicación, sin saltarse
controles de acceso. Los ficheros HTML temporales no se publican ni se
incorporan a Drive en este paso; solo se conserva en el JSON su hash,
fecha de captura y fuente. La preservación independiente de evidencia
bruta para auditoría es un trabajo distinto.

Los valores solo se muestran si el parte corresponde al día local y la
captura tiene ≤6 h; un cero declarado se mantiene y un campo ausente queda
UNKNOWN. El hash del paquete incluye el bloque antes de la distribución.
Las pruebas son sintéticas y no prueban autorización ni disponibilidad real.
