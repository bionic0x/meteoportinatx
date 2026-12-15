# Agente propio: parte de esquí (`parte-esqui-pirineo`)

**Incorporado el 15-12-2026** a partir de un prompt aportado por el titular del repositorio. Es el primer agente
**propio** del proyecto, no del toolkit Ante/NEXUS. Vive en `.claude/agents/parte-esqui-pirineo.md`, así que Claude
Code lo registra como subagente al abrir una sesión en el repositorio. Los perfiles de `.codex/` son de Codex y no
se tocan.

## 1. Qué hace

- Parte orientativo de **mañana (D+1)** y proyección a **10 días (D+1 a D+10)** de cuatro áreas:
  - Masella;
  - Grandvalira, desglosada en Pas de la Casa, Grau Roig y el resto, con el estado de los enlaces;
  - Font-Romeu Pyrénées 2000;
  - Les Angles.
- Cubre pistas, remontes, km, desnivel, nieve, forfait, tiempo, viento y opiniones recientes, con fuente y hora de
  cada dato.
- Formato fijo:
  1. resumen;
  2. tabla de mañana;
  3. escenario y tabla diaria a 10 días;
  4. fichas por estación;
  5. veredicto táctico por perfil de esquiador;
  6. fuentes.

**Invocación:** en Claude Code, por nombre (`parte-esqui-pirineo`). Si el subagente no está registrado (sesión cloud
abierta antes de que existiera el archivo), lanza un subagente `general-purpose` con este arranque: «Lee primero
`.claude/agents/parte-esqui-pirineo.md` y adopta su método y formato».

## 2. Adaptaciones al proyecto (respecto al prompt original)

| Prompt original | En el agente | Motivo (`CLAUDE.md` §6) |
|---|---|---|
| «Alertas» de viento ≥ 50 km/h | «Riesgo de cierre de remontes expuestos (diagnóstico, no aviso oficial)». Umbral SUPUESTO, orientativo. Los avisos oficiales vigentes se citan tal cual, con fuente | No presentar un diagnóstico como aviso oficial |
| «Previsión de apertura» de pistas a 10 días | Solo ampliaciones anunciadas por la estación; sin anuncio, «Dato no publicado» | No extrapolar aperturas desde la nieve prevista |
| Riesgo de aludes de cualquier fuente | Solo del boletín oficial (BERA, BPA de ICGC/Meteocat, Andorra); de D+3 a D+10, «Dato no publicado» | Sin autoridad operativa propia |
| Opiniones con nombre de usuario | Sin nombres ni datos personales; citas de una frase como máximo | Privacidad y derechos de autor |
| «Dato no publicado / no accesible» | Se mantiene, y equivale a UNKNOWN: nunca cero ni calma | UNKNOWN no es cero |
| Fuentes externas | Igual, más contraste con F3, F3-C y NWP-EVO del repositorio, etiquetado «experimental, sin calibrar» y nunca como relleno | Aprovechar lo propio sin mezclarlo con lo oficial |
| Recomendación de compra implícita | Precio con fecha y «confirmar en la web oficial» | Sin activar proveedores ni recomendar compras |
| — | Si una fuente se bloquea, se declara con su host; no se rellena de memoria | Estado honesto |

## 3. Límites conocidos

- **No ejecutado todavía.** El agente está escrito, pero no se ha lanzado. El perfil no es una capacidad medida: la
  calidad del parte depende de qué fuentes respondan.
- **Red de las sesiones cloud.** Ninguna de las webs de las estaciones ni de los agregadores está en la lista de
  hosts permitidos de esta sesión: solo `www.meteo.ad`, `www.meteo.cat` y los servicios de datos ya listados. En la
  nube, el agente devolverá la mayoría de los datos como «no accesible». Para usarlo de verdad hace falta una sesión
  local o añadir esos hosts al entorno, y eso lo decide el titular.
- **El informe de ejemplo** que acompañaba al prompt (parte del 16 al 25 de diciembre de 2026) **no se ha
  incorporado**. Son cifras de terceros, fechadas y no verificadas aquí. Guardarlas como dato del repositorio
  contradiría la regla de no inventar ni congelar datos ajenos sin licencia (`06-FUENTES-Y-LICENCIAS.md`).
- **Grandvalira por sectores:** F3 tiene puntos `grandvalira` y `grandvalira-soldeu`, pero no un punto propio para
  Grau Roig. El contraste propio de Grau Roig es UNKNOWN.
