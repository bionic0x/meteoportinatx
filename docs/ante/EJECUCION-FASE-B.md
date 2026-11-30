# Ante/NEXUS: preparación de la verificación independiente de la Fase B

**Estado (30-11-2026):** **PREPARADO, sin ejecutar.** Bloqueos:
- la cuota de agentes de esta sesión está agotada hasta el 2-12;
- no hay un host autenticado para ejecuciones largas.

Ningún informe de agente existe todavía. Lo que hay aquí es el encargo, no su resultado.

**Registro máquina:** `docs/ante/fase-b-equipos.json`. Para cada equipo recoge:
- el trabajo y su PR;
- los perfiles, con su ruta y su **SHA-256** (versión fijada);
- el objetivo, las evidencias, las dependencias y los criterios de aceptación.

El toolkit está fijado en `bionic0x/Ante-agency-agents@9c54ba227875`, que es la versión más reciente del
30-11-2026.

## 1. Equipos

| Id | Trabajo (PR) | Perfiles | Aceptación (resumen) |
|---|---|---|---|
| VI-B1 | CLOUD-03 (#112) | devops-automator, code-reviewer, reality-checker | Simulación verde; sin secretos en los logs; prueba real con `restaurado_identico` |
| VI-B2 | NWP-05 (#113) | data-engineer, model-qa, reality-checker | `verify` íntegro 7 días seguidos; ningún conflicto sin explicar; ≤ 30 MB/día |
| VI-B3 | NWP-06 (#114) | convective-nowcasting-analyst, model-qa, red-team | Un ciclo inferido nunca es OK; pesos idénticos byte a byte |
| VI-B4 | OBS-03 (#115) | statistician, data-engineer, legal-compliance-checker, reality-checker | Sin petición sin permiso; B3 nunca aprende sin revisión; atribución visible |
| VI-B5 | Multidominio (#116) | academic-geographer, spatial-data-scientist, red-team | SEPI solo en el oriental; ninguna posición inventada |
| V07 | Revamp v0.7 | ux-researcher, ux-architect, ui-designer, cartography-designer, data-visualization-engineer, frontend-developer, accessibility-auditor, ui-finish-gate-reviewer, evidence-collector | WCAG 2.2 AA; LCP móvil ≤ 2,5 s; bilingüe; decisión del titular |

Todos los equipos llevan `specialized-strategic-assurance-lead` (registro de decisión y afirmaciones).

## 2. Protocolo de ejecución (CLAUDE.md §5)

1. Un subagente `general-purpose` por perfil, que **lee primero** su fichero en el toolkit. Solo lectura.
2. Encargo acotado: objetivo, ficheros, lo que no debe hacer, formato (ID, P0/P1/P2, evidencia, recomendación,
   esfuerzo) y marcas OBSERVADO, SUPUESTO o UNKNOWN.
3. El verificador nunca es quien construyó. Si dos informes se contradicen, se dice y no se promedia.
4. El coordinador comprueba por su cuenta los hallazgos que sostienen cada conclusión y entrega un plan
   priorizado al titular.
5. **Ningún agente concede autoridad:** no publica, no fusiona, no toca credenciales ni pesos.

## 3. Comprobar que el registro sigue vigente

```bash
GIT_LFS_SKIP_SMUDGE=1 git clone --depth 1 https://github.com/bionic0x/Ante-agency-agents /tmp/ante
python3 - <<'PY'
import json,hashlib,pathlib
r=json.load(open("docs/ante/fase-b-equipos.json"))
for t in r["equipos"]:
    for p in t["perfiles"]:
        h=hashlib.sha256(pathlib.Path("/tmp/ante",p["ruta"]).read_bytes()).hexdigest()[:16]
        print(t["id"],p["slug"],"OK" if h==p["sha256"] else "CAMBIADO")
PY
```

Un perfil `CAMBIADO` se revisa antes de ejecutar el equipo, porque el encargo se escribió para la versión fijada.
