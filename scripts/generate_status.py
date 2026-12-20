#!/usr/bin/env python3
"""Render a deterministic status view; never treat old measurements as live."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import meteo_version  # noqa: E402


def render(status):
    if (status["working_version"] != meteo_version.PRODUCT_VERSION
            or status["release"] != meteo_version.LAST_RELEASE
            or set(status["components"].values()) != {meteo_version.PRODUCT_VERSION}):
        raise ValueError("version metadata differs from code")
    def claim(key):
        return "Declarada en metadatos" if status[key] is True else "No acreditada"
    prepared = status.get("release_preparation", {}).get("state") == "TAG_AND_ACCEPTANCE_REQUIRED"
    label = "Candidato preparado" if prepared else "Última release declarada"
    published = status.get("previous_published_release", {}).get("version") if prepared else status["release"]
    published = published or "UNKNOWN"
    lines = [
        "# MeteoPortinatx · STATUS", "",
        "> Vista generada desde `RELEASE_STATUS.json`. No es una comprobación en vivo. Los cortes de evidencia no cambian por regenerar este archivo.",
        "", "## Código y release", "", "| Campo | Valor |", "|---|---|",
        f"| Versión de trabajo | `{status['working_version']}` |",
        f"| {label} | `{status['release']}` |",
        f"| Última release publicada según metadatos | `{published}` |",
        "| Preparación operativa | " + ("Declarada en metadatos" if status.get("operational_release_ready") is True else "NO GO / no acreditada") + " |",
        f"| Validación científica | {claim('scientific_skill_calibrated')} |",
        "| Disco forense duradero | " + ("Declarado en metadatos" if status["forensic_state_durable"] is True else "No acreditado") + " |",
        "", "## Componentes", "", "| Componente | Versión de código |", "|---|---|",
    ]
    for key, value in sorted(status["components"].items()):
        lines.append(f"| {key} | `{value}` |")
    lines += ["", "## Últimas mediciones registradas (históricas)", "",
              f"Corte de metadatos: `{status['status_verified_at']}`. No implica frescura, paridad ni disponibilidad actuales.",
              "", "| Origen | Commit observado | Estado registrado |", "|---|---|"]
    for key in ("pages", "render"):
        row = status["deployment_verification"][key]
        lines.append(f"| {key} | `{row['source_commit']}` | {row['status']} |")
    lines += ["", "## Criterios de promoción", "",
              "Consultar [criterios 0.7.0](docs/ACEPTACION-0.7.0.md) y [gate #500](https://github.com/bionic0x/meteoportinatx/issues/500). La versión de trabajo no declara una release ni acredita habilidad predictiva.",
              "", "Regenerar: `python scripts/generate_status.py --write`. Verificar: `python scripts/generate_status.py --check`.", ""]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    expected = render(json.loads((ROOT / "RELEASE_STATUS.json").read_text(encoding="utf-8")))
    target = ROOT / "STATUS.md"
    if args.write:
        target.write_text(expected, encoding="utf-8")
        return 0
    if not target.is_file() or target.read_text(encoding="utf-8") != expected:
        print("STATUS.md differs: run python scripts/generate_status.py --write", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
