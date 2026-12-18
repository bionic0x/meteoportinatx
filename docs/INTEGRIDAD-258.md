# Lista SHA-256 generada en cada edición, no versionada (#258)

> 18-12-2026. Propuesta para que la elija el titular: fusionar el PR equivale a elegir la opción C.

## Problema medido (OBSERVADO, `git log origin/main --since=2026-12-04`)

| Medida | Valor |
|---|---|
| Commits sin merge | 545 |
| Commits que **solo** tocan `SHA256SUMS.txt` | **66** |
| Commits que mencionan integrity, manifest o reconcile | 106 |
| PR fusionados | 108 |

- Es aproximadamente un commit de reconciliación por PR: el criterio 2 de #258 pide ≤ 1 por PR y hoy está en el límite.
- Varias fusiones hechas desde la web de GitHub dejaron entradas duplicadas y el CI en rojo (p. ej. #276, `duplicate: src/portinatx_degen.py`).
- La causa es estructural: la lista está ordenada por ruta, así que dos PR que cambian archivos vecinos tocan líneas contiguas y git las marca como conflicto.

## Qué garantizaba

`integrity.py --check` solo comprueba que el archivo commiteado coincide con el árbol. Quien cambia un archivo regenera la lista en el mismo commit, así que no detecta manipulaciones que git no detecte ya: git identifica cada archivo y cada commit por su hash. Tampoco busca secretos, que se buscan en `deploy.yml` con un paso aparte.

Su valor real era **publicar** la lista de hashes del código fuente de cada edición. Eso se conserva.

## Opciones

| Opción | Conflictos | Coste | Riesgo |
|---|---|---|---|
| A. Seguir igual | ~1 por PR | Alto y continuo | Cada fusión desde la web puede romper `main` |
| B. Un bot regenera la lista tras cada fusión en `main` | Ninguno en los PR | Medio | Necesita escribir en `main` desde Actions, justo lo que #259 desaconseja |
| **C. Generarla al publicar y no versionarla** (recomendada) | **Ninguno** | Bajo | Hay que actualizar la costumbre de regenerarla (`CLAUDE.md` §7) |

## Qué cambia con C (este PR)

- `SHA256SUMS.txt` sale del repositorio y entra en `.gitignore`, anclado a la raíz (`/SHA256SUMS.txt`) para no ignorar otros archivos con ese nombre.
- La lista se construye con **`git ls-files`**: solo entran archivos versionados del alcance, nunca copias locales ni archivos ignorados. Sin git, recorre el disco con el mismo alcance.
- `deploy.yml` ejecuta `python scripts/integrity.py --emit site/SHA256SUMS.txt --require-clean`:
  - falla si algún paso de la construcción modificó un archivo versionado;
  - publica `SHA256SUMS.txt` y `SHA256SUMS.source.json`, con el **commit** exacto (`GITHUB_SHA`) y el número de entradas. Así la lista se puede verificar contra el repositorio: `https://bionic0x.github.io/meteoportinatx/SHA256SUMS.txt`.
- `--check` sigue existiendo para no romper ningún workflow ni rama abierta, y ahora es una puerta útil: **falla si hay archivos versionados con aspecto de secreto** (`*.env`, `*.key`, `*.pem`, `config.env`, `state.json`, `credentials.json`, `*.p12`). Si una rama antigua aún versiona `SHA256SUMS.txt`, lo compara como antes.
- `deploy.yml` solo se dispara con cambios en `src/`, `scripts/`, `tests/` y unos pocos archivos más. Tras un cambio solo de `docs/`, la lista publicada va por detrás de `main` hasta la siguiente ejecución programada; el archivo `.source.json` indica de qué commit es.
- `--write` sigue funcionando, pero escribe una copia local que git ignora.
- `CLAUDE.md` §7 y el README dejan de pedir que se regenere.

## Efecto en las ramas abiertas

- Una rama que todavía modifica `SHA256SUMS.txt` tendrá **un último** conflicto de tipo modificar/borrar al fusionar `main`. Se resuelve borrando el archivo: `git rm SHA256SUMS.txt`.
- Los filtros `paths: SHA256SUMS.txt` de 9 workflows ALP dejan de dispararse por ese archivo; los demás filtros de cada workflow siguen igual.

## Alternativas descartadas

`merge=union` en `.gitattributes` uniría las dos versiones y produciría justo las entradas duplicadas y los hashes viejos que rompieron #276. Que GitHub lo respete al fusionar desde la web es UNKNOWN; aunque lo hiciera, el resultado sería incorrecto.

## Fusiones en ráfaga

- Las 30 publicaciones «canceladas» de los últimos 7 días no son fallos. `deploy.yml` usa `concurrency` con `cancel-in-progress: false`, así que nunca corta la publicación en curso y solo descarta las pendientes que ya ha sustituido una más reciente.
- Ese comportamiento es correcto. El coste real es que cada push a `main` relanza una adquisición completa y consume cuota de Open-Meteo (#256).
- Agrupar las fusiones, o no adquirir datos de nuevo si la última edición tiene menos de N horas, queda como decisión aparte.
