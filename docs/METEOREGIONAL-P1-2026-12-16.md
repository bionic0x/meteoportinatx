# METEOREGIONAL · Corrección de alcance y prioridades (16-12-2026)

Referencia: [auditoría contrastada con el repositorio, PR #199](https://github.com/bionic0x/meteoportinatx/pull/199) y segunda especificación científica externa. La revisión externa no leyó código. Sus propuestas no son evidencia de capacidades ausentes; tampoco los tests son evidencia de habilidad predictiva.

## Decisión

- Mantener la arquitectura existente y las pruebas del archivo no sobrescribible, independencia de fuentes, CRPS/POD/FAR/CSI/FSS, perfiles sobre terreno, psicrometría con presión estimada, oceanografía y regresiones de octubre. La durabilidad del archivo es otra propiedad y no está demostrada en producción.
- P0: activar almacenamiento durable y captura prospectiva existentes; verificar dos instantáneas enlazadas, restauración y pares pronóstico-observación puntuables. No registrar habilidad con n=0. No crear un almacén público ni introducir credenciales en el código.
- P1: H-01 (UI sin falsa calma), H-04/05 (MTG-LI y WU con hora observada), H-02 (agrupación conservadora por institución), con tests sintéticos. No cambiar la semántica de aviso oficial ni la histéresis.
- P1 posterior: revisar H-07/08, contrato de calidad y procedencia incremental; BSS con referencia declarada y fiabilidad con incertidumbre. No entrenar pesos por régimen hasta tener muestra suficiente. El agrupamiento institucional no demuestra independencia.
- P2: diseñar motor predictivo de outflows sobre evidencia archivada. Existe `ch_gustfront` observacional, no un motor de propagación/diagnóstico de downburst. No abrir paquetes nuevos de hidrología ni de innivación; conservar GEO-05 y SEPI existentes.
- P3: producto y gobernanza según resultados, no quince agentes como requisito. No mover archivos a `meteoregional/`.

La segunda especificación aporta cuatro principios a incorporar explícitamente: probabilidad de impacto distinta de severidad condicional; peligro distinto de riesgo sobre receptor; resolución nominal distinta de habilidad local; incertidumbre espacial, temporal y física. La severidad condicional no es el nivel de aviso; el cuarto eje de calidad debe ser separado sin romper los tres actuales. No declarar implementación hasta verificar el contrato y UI.

## Evidencia externa y límites

- 20-08-2026: el Govern balear anunció una turbonada y rachas posibles de 100 km/h ([aviso oficial](https://www.caib.es/pidip2front/ficha_convocatoria.xhtml?lang=es&urlSemantica=emergencias-pide-precaucion-ante-las-fuertes-tormentas-y-los-vientos-que-pueden-afectar-a-las-illes-balears-durante-las-proximas-horas)); [Radio Ibiza](https://cadenaser.com/baleares/2026/08/20/el-temporal-provoca-retrasos-en-el-aeropuerto-de-ibiza-con-rachas-de-viento-hasta-91kmh-e-incidencias-con-barcos-fondeados-en-el-litoral-de-ibiza-radio-ibiza/) atribuye a AEMET 91 km/h en el aeropuerto. No es una medida de Portinatx ni prueba de un downburst; sin predicción congelada y observación equivalente, no es un par puntuable.
- [ECMWF AIFS ENS v2](https://confluence.ecmwf.int/spaces/FCST/pages/620418893/Implementation%2Bof%2BAIFS%2BENS%2Bv2): operativo desde 12-05-2026, usa condiciones iniciales de IFS ENS. La agrupación por institución evita duplicar peso institucional, no estima correlaciones.
- [AEMET Alice](https://www.aemet.es/es/conocermas/borrascas/2025-2026/estudios_e_impactos/alice) y [Govern balear Adam](https://www.caib.es/webgoib/es/w/emergencies-continua-coordinant-les-actuacions-a-les-zones-mes-afectades-per-la-dana-adam-a-les-pitiuses-i-mallorca-i-monitorant-una-situacio-que-millora-tot-i-la-inestabilitat): contexto histórico oficial, distinto de verificación del motor.
- PORTUS: cláusula de series históricas confirmada; condiciones exactas del servicio en tiempo real pendientes. Véase [catálogo de licencias](agency/06-FUENTES-Y-LICENCIAS.md). No se altera producción en este borrador.

## Aceptación

CI real (incluido navegador) y manifiesto de integridad; validar con datos reales antes de promover. H-01: UNKNOWN + quiet no da calma; peligro positivo conserva nivel con cobertura parcial. H-04/05: hora de adquisición no reemplaza observación; productos ausentes o ilegibles no producen calma. H-02: el conjunto promedia dentro de institución y después entre instituciones disponibles; emisiones históricas no se reetiquetan retrospectivamente. P0 solo se cierra con evidencia durable, no por crear un PR. No se han ejecutado tests locales desde este conector.
