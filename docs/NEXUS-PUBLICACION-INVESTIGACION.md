# NEXUS · separar publicación de investigación independiente

El 19 de diciembre de 2026 se observaron 122 intentos NWP urllib en
dos publicaciones de Pages en una hora UTC (#328). Esto no identifica
duplicados exactos ni unidades de cuota. La instrumentación por fases
se fusionó en 4761af2 y su primera publicación aún estaba ejecutándose
al elaborar este cambio.

Un push exclusivamente de tests o del script independiente
scripts/alp_pressure_reference_probe.py (investigación de la presión
XEMA, #325) ya no desencadena una adquisición completa de Pages.
Se conserva scripts/** para todos los demás scripts por prudencia:
no se excluye por prefijos ALP, GEO, ni NWP. src/**, JS del laboratorio,
README y el workflow de publicación siguen activando la publicación.
Se añaden explícitamente las dos guías que build_zones.py copia al
sitio, antes no incluidas en la lista de paths.

CI no se modifica: todos los pushes a main y los PR siguen teniendo
regresión. El cron de 6 horas y workflow_dispatch no cambian.
Los cambios excluidos aparecerán en el manifiesto SHA del próximo
build, no se reetiqueta un snapshot anterior como uno del nuevo commit.
No se promete paridad instantánea de SHA para commits no publicables;
la publicación informa su commit real. No se toca la frescura ni
las puertas de integridad, ni se cancela una publicación en curso.
GitHub aplica sus propios límites al filtro de archivos de un push.

Decisión conservadora: no se introduce caché de previsiones ni se
eliminan adquisiciones de los módulos meteorológicos. Los próximos
ajustes requieren mediciones por fase y verificar dependencias.
Pruebas estáticas de los disparadores; pendiente verificar en Actions
que un push exclusivamente excluido no lanza Pages y sí ejecuta CI.
