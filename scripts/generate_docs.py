#!/usr/bin/env python3
"""Generate bilingual documentation indexes from one editorial evidence catalogue."""
import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
STAGES = {
    "published_service": [
        "Servicio publicado",
        "Published service"
    ],
    "candidate": [
        "Candidato de software",
        "Software candidate"
    ],
    "staged": [
        "Integración apilada",
        "Staged integration"
    ],
    "research": [
        "Investigación",
        "Research"
    ],
    "manual_pilot": [
        "Piloto manual",
        "Manual pilot"
    ],
    "restricted_research": [
        "Investigación restringida",
        "Restricted research"
    ]
}
EVIDENCE = {
    "historical_deployment": [
        "Despliegue histórico",
        "Historical deployment"
    ],
    "synthetic": [
        "Pruebas sintéticas",
        "Synthetic tests"
    ],
    "retrospective_replay": [
        "Replay retrospectivo",
        "Retrospective replay"
    ],
    "archive_restore": [
        "Restauración",
        "Archive restore"
    ],
    "contract": [
        "Contrato",
        "Contract"
    ],
    "native_transport": [
        "Transporte nativo",
        "Native transport"
    ],
    "experimental_matches": [
        "Pares experimentales",
        "Experimental matches"
    ]
}
LANGS = ("es", "en")
CATALOG = "docs/SCIENCE-CATALOG.json"
PAGES = ("README.md", "README.en.md", "STATUS.md", "STATUS.en.md",
         "SCIENCE.md", "SCIENCE.en.md", "OPERATIONS.md", "OPERATIONS.en.md",
         "docs/CATALOG.md", "docs/CATALOG.en.md", "docs/INDEX.md", "docs/INDEX.en.md")


def validate(data):
    if (data.get("schema_version") != 1
            or data.get("classification") != "editorial_snapshot_not_live"
            or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", data.get("as_of", ""))):
        raise ValueError("invalid catalogue metadata")
    ids = set()
    for row in data["tracks"]:
        name = row["id"]
        if not re.fullmatch(r"[a-z][a-z0-9_]*", name) or name in ids:
            raise ValueError("invalid or duplicate track: " + name)
        ids.add(name)
        if row["stage"] not in STAGES or not row["evidence"] or any(
                value not in EVIDENCE for value in row["evidence"]):
            raise ValueError("unknown maturity/evidence classification: " + name)
        for key in ("label", "scope", "next_gate"):
            values = row[key]
            if set(values) != set(LANGS) or any(
                    not isinstance(v, str) or not v.strip() or "|" in v or "\n" in v
                    for v in values.values()):
                raise ValueError("invalid bilingual field: " + name + "/" + key)
        if not row["references"] or any(not re.fullmatch(
                r"https://github\.com/bionic0x/meteoportinatx/(pull|issues)/[1-9]\d*",
                ref) for ref in row["references"]):
            raise ValueError("invalid reference: " + name)
    if not ids:
        raise ValueError("empty catalogue")
    return data


def render_catalog(data, lang):
    i = LANGS.index(lang)
    en = lang == "en"
    lines = [
        "# Scientific catalogue and maturity" if en else "# Catálogo científico y madurez",
        "",
        "[Español](CATALOG.md) · **English** · [Index](INDEX.en.md)" if en
        else "**Español** · [English](CATALOG.en.md) · [Índice](INDEX.md)",
        "",
        ("> Editorial cutoff " if en else "> Corte editorial ") + data["as_of"] +
        (". Generated from SCIENCE-CATALOG.json; not live status or certification." if en
         else ". Generado desde SCIENCE-CATALOG.json; no es estado en vivo ni certificación."),
        "",
        ("Stage and evidence are separate. A software delivery does not establish predictive skill."
         if en else "Fase y evidencia son independientes. Una entrega de software no acredita habilidad predictiva."),
        "",
        ("| Track | Stage | Evidence types | Demonstrated scope | Next gate | References |"
         if en else "| Línea | Fase | Tipos de evidencia | Alcance demostrado | Próxima puerta | Referencias |"),
        "|---|---|---|---|---|---|",
    ]
    for row in data["tracks"]:
        refs = ", ".join("[#" + ref.rsplit("/", 1)[1] + "](" + ref + ")" for ref in row["references"])
        cells = [row["label"][lang], STAGES[row["stage"]][i],
                 ", ".join(EVIDENCE[item][i] for item in row["evidence"]),
                 row["scope"][lang], row["next_gate"][lang], refs]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines + [""])


def render_index(lang):
    en = lang == "en"
    suffix = ".en" if en else ""
    rows = [
        ("Overview" if en else "Presentación", "../README" + suffix + ".md"),
        ("Release metadata" if en else "Metadatos de release", "../STATUS" + suffix + ".md"),
        ("Scientific evidence" if en else "Evidencia científica", "../SCIENCE" + suffix + ".md"),
        ("Operations and roadmap" if en else "Operaciones y hoja de ruta", "../OPERATIONS" + suffix + ".md"),
        ("Catalogue and maturity" if en else "Catálogo y madurez", "CATALOG" + suffix + ".md"),
        ("Architecture" if en else "Arquitectura", "ARQUITECTURA-UNIFICADA" + suffix + ".md"),
        ("Source catalogue" if en else "Catálogo de fuentes", "CATALOGO-FUENTES" + suffix + ".md"),
        ("Release notes" if en else "Notas de versión", "RELEASE-NOTES" + suffix + ".md"),
        ("Acceptance criteria" if en else "Criterios de aceptación", "ACEPTACION-0.7.0.md"),
    ]
    return "\n".join([
        "# MeteoPortinatx · Documentation" if en else "# MeteoPortinatx · Documentación",
        "",
        "[Español](INDEX.md) · **English**" if en else "**Español** · [English](INDEX.en.md)",
        "",
        "Generated navigation. No live status or new deployment." if en else "Navegación generada. No es estado en vivo ni un despliegue nuevo.",
        "",
        *("- [" + label + "](" + path + ")" for label, path in rows),
        "",
        "[Public observatory](https://bionic0x.github.io/meteoportinatx/)" if en
        else "[Observatorio público](https://bionic0x.github.io/meteoportinatx/)",
        "",
    ])


def render_all(data):
    validate(data)
    result = {}
    for lang in LANGS:
        suffix = ".en" if lang == "en" else ""
        result["docs/CATALOG" + suffix + ".md"] = render_catalog(data, lang)
        result["docs/INDEX" + suffix + ".md"] = render_index(lang)
    return result


def prose_lines(text):
    """Ignore fenced examples; curated pages use ordinary inline Markdown links."""
    fence = None
    for line in text.splitlines():
        match = re.match(r"^\s*([~]{3,}|[\x60]{3,})", line)
        if match:
            marker = match.group(1)
            if fence is None:
                fence = marker
            elif marker[0] == fence[0] and len(marker) >= len(fence):
                fence = None
            continue
        if fence is None:
            yield line


def anchors(text):
    found = set()
    for line in prose_lines(text):
        match = re.match(r"^#{1,6}\s+(.+?)\s*#*\s*$", line)
        if match:
            slug = re.sub(r"[^\w\s-]", "", match.group(1).lower()).replace(" ", "-")
            candidate = slug
            number = 1
            while candidate in found:
                candidate = slug + "-" + str(number)
                number += 1
            found.add(candidate)
    return found


def check_links(root, pages=PAGES):
    """Check local inline links and Markdown anchors only; never make network requests."""
    root = root.resolve()
    errors = []
    external = 0
    local = 0
    for name in pages:
        source = root / name
        if not source.is_file():
            errors.append(name + ": missing page")
            continue
        for line in prose_lines(source.read_text(encoding="utf-8")):
            for dest in re.findall(r"\]\(([^)\s]+)\)", line):
                url = urlsplit(dest)
                if url.scheme or url.netloc:
                    external += 1
                    continue
                local += 1
                target = (source.parent / unquote(url.path)).resolve() if url.path else source
                if not target.is_relative_to(root) or not target.exists():
                    errors.append(name + ": unresolved local link " + dest)
                elif url.fragment and target.is_file() and target.suffix.lower() == ".md":
                    if unquote(url.fragment) not in anchors(target.read_text(encoding="utf-8")):
                        errors.append(name + ": unresolved anchor " + dest)
    return errors, local, external


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    data = json.loads((ROOT / CATALOG).read_text(encoding="utf-8"))
    errors = []
    for name, expected in render_all(data).items():
        target = ROOT / name
        if args.write:
            target.write_text(expected, encoding="utf-8")
        elif not target.is_file() or target.read_text(encoding="utf-8") != expected:
            errors.append(name + ": generated file differs")
    broken, local, external = check_links(ROOT)
    errors.extend(broken)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"PASS: {len(data['tracks'])} tracks, {local} local links, {external} external links not fetched")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
