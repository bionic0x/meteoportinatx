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

- **Primera ejecución: 16-12-2026**, en sesión cloud y con salida `parte-esqui/1` (§4). Respondieron masella.com,
  grandvalira.com, altiservice.com, meteo.ad, infonieve.es, snow-forecast.com y skiinfo.fr. No respondieron
  lesangles.com, forfaits.altiservice.com, bpa.icgc.cat, donneespubliques.meteofrance.fr, lamolina.cat ni
  ordinoarcalis.com, y ningún boletín de aludes devolvió nivel: los seis macizos quedaron en null. El parte validó con
  `pirineo_esqui.py validar`. No se ha guardado en el repositorio (datos de terceros, ver más abajo). El perfil no es
  una capacidad medida: la calidad del parte depende de qué fuentes respondan ese día.
- **Red de las sesiones cloud.** El entorno permite ya las webs de Masella, Grandvalira, Altiservice, Les Angles
  (www) y varios agregadores, pero no los subdominios de forfaits ni los de los boletines de aludes. Ampliarlos lo
  decide el titular.
- **El informe de ejemplo** que acompañaba al prompt (parte del 16 al 25 de diciembre de 2026) **no se ha
  incorporado**. Son cifras de terceros, fechadas y no verificadas aquí. Guardarlas como dato del repositorio
  contradiría la regla de no inventar ni congelar datos ajenos sin licencia (`06-FUENTES-Y-LICENCIAS.md`).
- **Grandvalira por sectores:** F3 tiene puntos `grandvalira` y `grandvalira-soldeu`, pero no un punto propio para
  Grau Roig. El contraste propio de Grau Roig es UNKNOWN.

## 4. Entrada en la consola del Pirineo (`/pirineo/`, 16-12-2026)

- El agente puede entregar el parte como JSON con el contrato `parte-esqui/1` (perfil §6 bis; esquema y validación en
  `src/pirineo_esqui.py`).
- `python3 src/pirineo_esqui.py instalar parte.json` lo valida y lo escribe de forma atómica en
  `$PIRINEO_HOME/app/esqui.json`. Si no valida, el parte anterior queda intacto.
- El servidor local lo sirve en `/pirineo/api/esqui.json` como parte **opcional**: no cuenta para «datos completos» y,
  si falta, la consola muestra UNKNOWN. `scripts/build_site.py` solo lo publica si valida; el manifiesto dice
  `NO_INSTALADO`, `RECHAZADO` o `PUBLICADO`.
- Publicarlo en Pages exige que exista en el estado del despliegue. Hoy el flujo de despliegue no lo genera, porque
  el agente no corre en CI. Decidir si se publica, y con qué licencias, corresponde al titular.
- Detalle de la consola: `docs/PIRINEO-V2-CONSOLA.md`.
