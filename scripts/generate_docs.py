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
         "docs/CATALOG.md", "docs/CATALOG.en.md", "docs/INDEX.md", "docs/INDEX.en.md",
         "docs/RECEIPTS.md", "docs/RECEIPTS.en.md")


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
    return validate_receipts(data)


def validate_receipts(data):
    """Validate recorded support and identity, never promote a maturity stage."""
    ids = set()
    tracks = {row["id"] for row in data["tracks"]}
    def positive(value):
        return type(value) is int and value > 0
    def digest(value):
        return isinstance(value, str) and bool(re.fullmatch(r"[a-f0-9]{64}", value))
    def day(value):
        return isinstance(value, str) and bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", value))
    if not day(data.get("receipt_cutoff")):
        raise ValueError("missing receipt cutoff")
    for receipt in data["receipts"]:
        rid = receipt["id"]
        if (not re.fullmatch(r"[a-z][a-z0-9_]*", rid) or rid in ids
                or receipt["track"] not in tracks):
            raise ValueError("invalid or duplicate receipt identity")
        ids.add(rid)
        run = receipt["run"]
        if (not all(positive(run[k]) for k in ("id", "workflow_id", "attempt"))
                or not re.fullmatch(r"[a-f0-9]{40}", run["head_sha"])
                or run["event"] not in ("push", "pull_request", "workflow_dispatch", "schedule")
                or run["conclusion"] != "success"):
            raise ValueError("invalid recorded run identity")
        scope = receipt["scope"]
        if set(scope) != set(LANGS) or any(
                not isinstance(v, str) or not v.strip() or "|" in v or "\n" in v
                for v in scope.values()):
            raise ValueError("invalid bilingual receipt scope")
        if receipt["kind"] == "archive_metadata":
            a = receipt["artifact"]
            if (not all(positive(a[k]) for k in ("id", "bytes", "manifest_entries"))
                    or not all(digest(a[k]) for k in ("sha256", "drive_sha256", "manifest_sha256"))
                    or a["sha256"] != a["drive_sha256"]
                    or a["crc_verified"] is not True
                    or type(a["independent_restore_verified"]) is not bool):
                raise ValueError("archive receipt mismatch")
            restored = a.get("restore")
            if a["independent_restore_verified"]:
                if (not isinstance(restored, dict)
                        or not day(restored.get("date"))
                        or restored.get("source") != "drive_only"
                        or restored.get("bytes") != a["bytes"]
                        or restored.get("sha256") != a["sha256"]
                        or restored.get("crc_verified") is not True
                        or not positive(restored.get("tar_entries"))
                        or restored.get("manifest_entries") != a["manifest_entries"]
                        or restored.get("manifest_sha256") != a["manifest_sha256"]
                        or restored.get("source_commit") != run["head_sha"]):
                    raise ValueError("independent restoration receipt mismatch")
            elif restored is not None:
                raise ValueError("unverified restore cannot carry verified evidence")
        elif receipt["kind"] == "archived_model_replay":
            a = receipt["artifact"]
            if (not all(positive(a[k]) for k in ("id", "bytes"))
                    or not all(digest(a[k]) for k in ("sha256", "drive_sha256"))
                    or a["sha256"] != a["drive_sha256"]
                    or a["crc_verified"] is not True):
                raise ValueError("replay archive mismatch")
            members = a["members"]
            expected = {"forecast.json", "microclimate.json", "profile-audit.json", "recovery.json"}
            if (len(members) != len(expected) or {m["name"] for m in members} != expected
                    or any(not positive(m["bytes"]) or not digest(m["sha256"]) for m in members)):
                raise ValueError("replay member identity mismatch")
            s = receipt["support"]
            from datetime import datetime, timedelta
            first = datetime.fromisoformat(s["first_hour_utc"])
            last = datetime.fromisoformat(s["last_hour_utc"])
            if (first.utcoffset() != timedelta(0) or last.utcoffset() != timedelta(0)
                    or not all(positive(s[k]) for k in ("hours", "profile_audit_records", "profile_models",
                                                       "ensemble_groups", "altitude_step_m",
                                                       "max_vertical_gap_m", "recovered_files"))
                    or last - first != timedelta(hours=s["hours"] - 1)
                    or not re.fullmatch(r"\d{8}T\d{6}Z", s["recovered_capture"])
                    or s["calibrated"] is not False
                    or any(s[k] is not None for k in ("actual_production", "opening_probability",
                                                       "cold_pool_correction", "snowline_m"))):
                raise ValueError("invalid or promoted experimental replay")
        elif receipt["kind"] in ("a1_restore_log", "sat_cycle_log"):
            from datetime import datetime, timedelta
            s = receipt["support"]
            checked = datetime.fromisoformat(s["checked_at"])
            if (not positive(receipt["job_id"]) or run["event"] != "schedule"
                    or checked.utcoffset() != timedelta(0)):
                raise ValueError("invalid scheduled log identity")
            if receipt["kind"] == "a1_restore_log":
                if (receipt["track"] != "ledger" or s["source"] != "gdrive_only"
                        or not positive(s["restored_files"]) or not positive(s["restored_packages"])
                        or type(s["pending"]) is not int or s["pending"] != 0
                        or s["incomplete"] != [] or not digest(s["manifest_sha256"])
                        or s["remote_readback_verified"] is not True
                        or s["campaign_receipt"] is not False):
                    raise ValueError("invalid A1 restoration support")
            elif (receipt["track"] != "sat" or s["freshness"] != "FRESH"
                  or s["cache_hit"] is not True or s["fci_requested_minutes"] not in (10, 30)
                  or type(s["fci_requested_minutes"]) is not int
                  or s["fci_due"] is not True or s["paired"] is not True
                  or type(s["alignment_reported"]) not in (int, float)
                  or not -3600 <= s["alignment_reported"] <= 3600
                  or s["archive_verified"] is not True
                  or not digest(s["prior_sha256"]) or not digest(s["checkpoint_sha256"])
                  or s["continuous_coverage_verified"] is not False):
                raise ValueError("invalid SAT checkpoint support")
        elif receipt["kind"] == "native_scene_log":
            if not day(receipt["observed_day"]) or not receipt["products"]:
                raise ValueError("missing scene support")
            names = set()
            for p in receipt["products"]:
                if (p["name"] in names or not re.fullmatch(r"[A-Z0-9]+", p["name"])
                        or not re.fullmatch(r"[A-Za-z0-9_.-]+", p["source"])
                        or not digest(p["sha256"])):
                    raise ValueError("invalid product identity")
                names.add(p["name"])
                if (not positive(p["pixels"])
                        or any(type(p[k]) is not int for k in ("valid", "snow"))
                        or not 0 <= p["snow"] <= p["valid"] <= p["pixels"]):
                    raise ValueError("invalid pixel support")
                n, median = p["albedo_count"], p["albedo_median"]
                if n is None:
                    if median is not None:
                        raise ValueError("albedo without count")
                elif (type(n) is not int or not 0 <= n <= p["snow"]
                      or (n == 0 and median is not None)
                      or (n > 0 and (type(median) not in (int, float)
                                     or not 0 <= median <= 1))):
                    raise ValueError("invalid albedo support")
        else:
            raise ValueError("unknown receipt kind")
    return data


def receipt_fraction(product):
    return f"{100 * product['snow'] / product['valid']:.2f}%" if product["valid"] else "UNKNOWN"


def render_receipts(data, lang):
    en = lang == "en"
    lines = [
        "# Recorded evidence receipts" if en else "# Recibos de evidencia registrados",
        "",
        "[Español](RECEIPTS.md) · **English** · [Index](INDEX.en.md)" if en
        else "**Español** · [English](RECEIPTS.en.md) · [Índice](INDEX.md)",
        "",
        ("> Reviewed cutoff " if en else "> Corte revisado ") + data["receipt_cutoff"] +
        (". Recorded evidence is not a live check, calibration or automatic promotion." if en
         else ". La evidencia registrada no es una comprobación en vivo, calibración ni promoción automática."),
        "",
    ]
    for row in data["receipts"]:
        run = row["run"]
        url = "https://github.com/bionic0x/meteoportinatx/actions/runs/" + str(run["id"])
        lines += ["## " + row["id"], "",
                  f"[Run {run['id']}]({url}) · {run['event']} · attempt {run['attempt']} · {run['conclusion']}",
                  "", f"Commit: {run['head_sha']} · workflow: {run['workflow_id']}", "",
                  row["scope"][lang], ""]
        if row["kind"] == "archive_metadata":
            a = row["artifact"]
            lines += [
                f"Artifact: {a['id']} · {a['bytes']} B · SHA-256: {a['sha256']}",
                "",
                (f"Source manifest: {a['manifest_entries']} entries; SHA-256: {a['manifest_sha256']}" if en
                 else f"Manifiesto de origen: {a['manifest_entries']} registros; SHA-256: {a['manifest_sha256']}"),
                "",
                ("CRC and provider checksum match; independent restore: PASS." if en
                 else "CRC y checksum del proveedor coinciden; restauración independiente: PASS.")
                if a["independent_restore_verified"] else
                ("CRC and provider checksum match; independent restore: NOT_ESTABLISHED." if en
                 else "CRC y checksum del proveedor coinciden; restauración independiente: NOT_ESTABLISHED."), "",
            ]
            if a["independent_restore_verified"]:
                restored = a["restore"]
                lines += [(f"Drive-only restore {restored['date']}: {restored['tar_entries']} TAR entries; source manifest rehashed."
                           if en else f"Restauración solo desde Drive {restored['date']}: {restored['tar_entries']} entradas TAR; manifiesto rehashado."), ""]
        elif row["kind"] == "archived_model_replay":
            a, s = row["artifact"], row["support"]
            lines += [
                f"Artifact: {a['id']} · {a['bytes']} B · SHA-256: {a['sha256']}", "",
                (f"Support: {s['hours']} hours; {s['profile_models']} profile models; {s['ensemble_groups']} ensemble groups; {s['profile_audit_records']} profile-audit records."
                 if en else f"Soporte: {s['hours']} horas; {s['profile_models']} modelos de perfiles; {s['ensemble_groups']} grupos ensemble; {s['profile_audit_records']} registros de auditoría de perfiles."),
                "",
                f"UTC: {s['first_hour_utc']} → {s['last_hour_utc']}", "",
                (f"Vertical step: {s['altitude_step_m']} m; maximum gap: {s['max_vertical_gap_m']} m; recovered files: {s['recovered_files']}."
                 if en else f"Paso vertical: {s['altitude_step_m']} m; salto máximo: {s['max_vertical_gap_m']} m; ficheros recuperados: {s['recovered_files']}."),
                "",
                "Calibrated: false; actual production and opening probability: UNKNOWN." if en
                else "Calibrado: false; producción real y probabilidad de apertura: UNKNOWN.", "",
                "Verified member hashes:" if en else "Hashes verificados de los miembros:", "",
            ]
            for member in a["members"]:
                lines.append(f"- {member['name']} · {member['bytes']} B · SHA-256: {member['sha256']}")
            lines += [""]
        elif row["kind"] == "a1_restore_log":
            s = row["support"]
            lines += [
                f"Job: {row['job_id']} · UTC: {s['checked_at']}", "",
                (f"Drive-only: {s['restored_files']} files / {s['restored_packages']} packages; pending: 0."
                 if en else f"Solo Drive: {s['restored_files']} archivos / {s['restored_packages']} paquetes; pendientes: 0."), "",
                f"Manifest SHA-256: {s['manifest_sha256']}", "",
                "Campaign receipt: false; system-wide durability: NOT_ESTABLISHED." if en
                else "Recibo de campaña: false; durabilidad integral: NOT_ESTABLISHED.", "",
            ]
        elif row["kind"] == "sat_cycle_log":
            s = row["support"]
            lines += [
                f"Job: {row['job_id']} · UTC: {s['checked_at']}", "",
                (f"FRESH; cache hit; FCI requested: {s['fci_requested_minutes']} min; paired; alignment (log): {s['alignment_reported']}."
                 if en else f"FRESH; acierto de caché; FCI solicitado: {s['fci_requested_minutes']} min; emparejado; alineación (log): {s['alignment_reported']}."), "",
                f"Prior SHA-256: {s['prior_sha256']}", "",
                f"Checkpoint SHA-256: {s['checkpoint_sha256']}", "",
                "Private archive verified in log; continuous coverage: NOT_ESTABLISHED." if en
                else "Archivo privado verificado en log; cobertura continua: NOT_ESTABLISHED.", "",
            ]
        else:
            lines += [(f"Scene date: {row['observed_day']}" if en else f"Fecha de escena: {row['observed_day']}"),
                      "",
                      "| Product | ROI pixels | Valid | Snow pixels | Snow / valid | Albedo n | Median |" if en
                      else "| Producto | Píxeles ROI | Válidos | Píxeles nieve | Nieve / válidos | Albedo n | Mediana |",
                      "|---|---|---|---|---|---|---|"]
            for p in row["products"]:
                count = str(p["albedo_count"]) if p["albedo_count"] is not None else "—"
                median = f"{p['albedo_median']:.2f}" if p["albedo_median"] is not None else "UNKNOWN"
                lines.append(f"| {p['name']} | {p['pixels']} | {p['valid']} | {p['snow']} | "
                             f"{receipt_fraction(p)} | {count} | {median} |")
            lines += ["", "Native identities and hashes from job log:" if en else "Identidades nativas y hashes del log:", ""]
            for p in row["products"]:
                lines.append(f"- {p['source']} · SHA-256: {p['sha256']}")
            lines += ["", "Zero valid pixels means UNKNOWN, not snow absence." if en
                      else "Cero píxeles válidos significa UNKNOWN, no ausencia de nieve.", ""]
    return "\n".join(lines)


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
        ("Recorded receipts" if en else "Recibos registrados", "RECEIPTS" + suffix + ".md"),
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
        result["docs/RECEIPTS" + suffix + ".md"] = render_receipts(data, lang)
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
