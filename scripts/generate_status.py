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
    publication = status.get("publication_verification")
    publication_state = status.get("release_preparation", {}).get("state")
    if publication_state == "PUBLISHED_ACCEPTED":
        a = (publication or {}).get("exact_audit", {})
        if (not publication or publication.get("state") != "PUBLISHED"
                or publication.get("version") != status["release"]
                or publication.get("tag") != "v" + status["release"]
                or len(publication.get("commit", "")) != 40
                or any(c not in "0123456789abcdef" for c in publication["commit"])
                or publication.get("independent_exact_acceptance") != "PASS"
                or a.get("commit") != publication["commit"]
                or a.get("conclusion") != "success"
                or any(a.get(k) is not True for k in ("render_exact", "pages_exact", "source_list_exact",
                                                      "backend_contract", "both_cores_fresh"))
                or any(type(a.get(k)) is not int or a[k] <= 0 for k in ("run_id", "job_id", "artifact_id", "artifact_bytes"))
                or len(a.get("artifact_sha256", "")) != 64
                or any(c not in "0123456789abcdef" for c in a["artifact_sha256"])
                or any(status.get(k) is not False for k in ("operational_release_ready", "scientific_skill_calibrated",
                                                            "forensic_state_durable"))):
            raise ValueError("published exact acceptance evidence mismatch")
    if publication_state == "PUBLISHED_ACCEPTANCE_PENDING":
        if (not publication or publication.get("state") != "PUBLISHED"
                or publication.get("version") != status["release"]
                or publication.get("tag") != "v" + status["release"]
                or len(publication.get("commit", "")) != 40
                or any(c not in "0123456789abcdef" for c in publication["commit"])
                or publication.get("independent_exact_acceptance") != "NOT_ESTABLISHED"
                or status.get("operational_release_ready") is not False):
            raise ValueError("published release evidence or acceptance mismatch")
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
    if publication and publication_state in ("PUBLISHED_ACCEPTANCE_PENDING", "PUBLISHED_ACCEPTED"):
        idx = lines.index("| Preparación operativa | NO GO / no acreditada |")
        lines[idx:idx] = [
            f"| Tag publicado | `{publication['tag']}` |",
            f"| Commit etiquetado | `{publication['commit']}` |",
            f"| Publicado (UTC) | `{publication['published_at']}` |",
            "| Aceptación exacta independiente | " + ("PASS (corte histórico)" if publication_state == "PUBLISHED_ACCEPTED" else "No acreditada") + " |",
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


def render_en(status):
    """Render the same validated metadata; preserve recorded status strings verbatim."""
    lines = render(status).splitlines(keepends=True)
    replacements = [
    ["| Tag publicado |", "| Published tag |"],
    ["| Commit etiquetado |", "| Tagged commit |"],
    ["| Publicado (UTC) |", "| Published (UTC) |"],
    ["| Aceptación exacta independiente |", "| Independent exact acceptance |"],
    ["PASS (corte histórico)", "PASS (historical checkpoint)"],
    [
        "# MeteoPortinatx · STATUS",
        "# MeteoPortinatx · STATUS\n\n[Español](STATUS.md) · **English**"
    ],
    [
        "Vista generada desde",
        "Generated from"
    ],
    [
        "No es una comprobación en vivo. Los cortes de evidencia no cambian por regenerar este archivo.",
        "Not a live check. Regeneration does not change evidence cutoffs."
    ],
    [
        "## Código y release",
        "## Code and release"
    ],
    [
        "| Campo | Valor |",
        "| Field | Value |"
    ],
    [
        "| Versión de trabajo |",
        "| Working version |"
    ],
    [
        "| Candidato preparado |",
        "| Prepared candidate |"
    ],
    [
        "| Última release declarada |",
        "| Last declared release |"
    ],
    [
        "| Última release publicada según metadatos |",
        "| Last published release according to metadata |"
    ],
    [
        "| Preparación operativa |",
        "| Operational readiness |"
    ],
    [
        "| Validación científica |",
        "| Scientific validation |"
    ],
    [
        "| Disco forense duradero |",
        "| Durable forensic disk |"
    ],
    [
        "NO GO / no acreditada",
        "NO GO / not established"
    ],
    [
        "Declarada en metadatos",
        "Declared in metadata"
    ],
    [
        "Declarado en metadatos",
        "Declared in metadata"
    ],
    [
        "No acreditada",
        "Not established"
    ],
    [
        "No acreditado",
        "Not established"
    ],
    [
        "## Componentes",
        "## Components"
    ],
    [
        "| Componente | Versión de código |",
        "| Component | Code version |"
    ],
    [
        "## Últimas mediciones registradas (históricas)",
        "## Last recorded measurements (historical)"
    ],
    [
        "Corte de metadatos:",
        "Metadata cutoff:"
    ],
    [
        "No implica frescura, paridad ni disponibilidad actuales.",
        "Does not imply current freshness, parity or availability."
    ],
    [
        "| Origen | Commit observado | Estado registrado |",
        "| Origin | Observed commit | Recorded status |"
    ],
    [
        "## Criterios de promoción",
        "## Promotion criteria"
    ],
    [
        "Consultar [criterios 0.7.0]",
        "See [0.7.0 criteria]"
    ],
    [
        " y [gate #500]",
        " and [gate #500]"
    ],
    [
        "La versión de trabajo no declara una release ni acredita habilidad predictiva.",
        "A working version does not declare a release or establish predictive skill."
    ],
    [
        "Regenerar:",
        "Regenerate:"
    ],
    [
        "Verificar:",
        "Verify:"
    ]
]
    result = []
    for line in lines:
        if not line.startswith(("| pages |", "| render |")):
            for source, target in replacements:
                line = line.replace(source, target)
        result.append(line)
    return "".join(result)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    status = json.loads((ROOT / "RELEASE_STATUS.json").read_text(encoding="utf-8"))
    expected = {"STATUS.md": render(status), "STATUS.en.md": render_en(status)}
    errors = []
    for name, content in expected.items():
        target = ROOT / name
        if args.write:
            target.write_text(content, encoding="utf-8")
        elif not target.is_file() or target.read_text(encoding="utf-8") != content:
            errors.append(name)
    if errors:
        print(", ".join(errors) + " differ: run python scripts/generate_status.py --write", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
