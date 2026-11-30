#!/usr/bin/env python3
"""Paquetes de evidencias para la verificación independiente Ante/NEXUS (uno por equipo).

    python scripts/ante_paquetes.py [--registros docs/ante/fase-b-equipos.json docs/ante/fase-c-equipos.json]
                                    [--out docs/ante/paquetes]

Para cada equipo escribe `docs/ante/paquetes/<id>.md` con:
- el **encargo** de cada especialista: objetivo, perfil fijado por SHA-256, alcance, qué NO debe hacer y formato;
- las **evidencias**: cada fichero con su SHA-256 en el momento de generar el paquete. Un fichero que no existe
  queda marcado **FALTA**, nunca se omite;
- los **comandos** para reproducir las pruebas;
- la **separación de resultados** en cuatro clases (implementación, pruebas sintéticas, observaciones reales y
  habilidad predictiva demostrada). Una clase vacía se escribe «ninguna», no se deja en blanco.
Si cambia una evidencia, el SHA-256 del paquete deja de cuadrar: el verificador lo comprueba antes de empezar.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLASSES = (("implementacion", "Implementación"), ("sinteticas", "Pruebas sintéticas"),
           ("observaciones_reales", "Observaciones reales (retrospectivo)"),
           ("habilidad", "Habilidad predictiva demostrada (prospectiva)"))
RULES = ("Solo lectura: no editar código, no fusionar, no publicar, no tocar credenciales ni pesos.",
         "Cada hallazgo: ID, severidad P0/P1/P2, evidencia (fichero:línea, medida o captura), recomendación y esfuerzo S/M/L.",
         "Marcar cada afirmación como OBSERVADO, SUPUESTO o UNKNOWN. Prohibido inventar datos, cifras o citas.",
         "Un dato ausente no es cero; un perfil escrito no es una capacidad medida.")


def sha(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def render(team: dict, toolkit: dict, root: Path = ROOT) -> str:
    lines = [f"# Paquete de evidencias · {team['id']} · {team['trabajo']}", "",
             f"**PR:** #{team['pr']}" if team.get("pr") else "**PR:** —",
             f"**Estado:** {team.get('estado', 'PREPARADO')}. **Toolkit:** `{toolkit['repo']}@{toolkit['commit']}`.", "",
             "## Objetivo", "", team["objetivo"], "", "## Especialistas y encargo", "",
             "| Perfil | Ruta en el toolkit | SHA-256 (16) |", "|---|---|---|"]
    lines += [f"| `{p['slug']}` | `{p['ruta']}` | `{p['sha256']}` |" for p in team["perfiles"]]
    lines += ["", "Arranque de cada especialista: «Lee primero tu perfil `/tmp/ante/<ruta>` y adopta su método y formato "
              "de salida». Reglas comunes:", ""] + [f"- {r}" for r in RULES]
    lines += ["", "## Evidencias (SHA-256 al generar el paquete)", "", "| Fichero | SHA-256 |", "|---|---|"]
    for e in team.get("evidencias", []):
        if "/" not in e and "." not in e.split()[0]:
            lines.append(f"| {e} | (no es un fichero: evidencia a aportar) |")
            continue
        path = e.split()[0].split(":")[0]          # «fichero:símbolo» → se resume el fichero
        h = sha(root / path)
        lines.append(f"| `{e}` | {'`' + h[:16] + '…`' if h else '**FALTA**'} |")
    if team.get("comandos"):
        lines += ["", "## Reproducción", "", "```bash"] + team["comandos"] + ["```"]
    lines += ["", "## Separación de resultados", "", "| Clase | Estado declarado |", "|---|---|"]
    cl = team.get("clases")
    lines += [f"| {name} | {(cl.get(key) or 'ninguna') if cl is not None else 'no declarado en el registro'} |"
              for key, name in CLASSES]
    lines += ["", "## Criterios de aceptación", ""] + [f"- {c}" for c in team.get("aceptacion", [])]
    lines += ["", "## Salida esperada", "",
              f"Un informe por especialista en `docs/ante/informes/{team['id']}/<slug>.md`, y un informe consolidado "
              "del verificador (`testing-reality-checker`), que no puede haber construido lo que verifica.", ""]
    return "\n".join(lines)


def build(registries, out: Path, root: Path = ROOT) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for reg_path in registries:
        reg = json.loads(Path(reg_path).read_text(encoding="utf-8"))
        for team in reg["equipos"]:
            f = out / f"{team['id']}.md"
            f.write_text(render(team, reg["toolkit"], root), encoding="utf-8")
            written.append(f)
    index = ["# Paquetes de evidencias Ante/NEXUS", "", "| Equipo | Trabajo | PR | Especialistas |", "|---|---|---|---|"]
    for reg_path in registries:
        for t in json.loads(Path(reg_path).read_text(encoding="utf-8"))["equipos"]:
            index.append(f"| [{t['id']}]({t['id']}.md) | {t['trabajo']} | {('#' + str(t['pr'])) if t.get('pr') else '—'} | {len(t['perfiles'])} |")
    (out / "README.md").write_text("\n".join(index) + "\n", encoding="utf-8")
    return written


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--registros", nargs="+", default=[str(ROOT / "docs/ante/fase-b-equipos.json"),
                                                          str(ROOT / "docs/ante/fase-c-equipos.json")])
    ap.add_argument("--out", type=Path, default=ROOT / "docs/ante/paquetes")
    a = ap.parse_args(argv)
    files = build(a.registros, a.out)
    print(f"{len(files)} paquetes en {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
