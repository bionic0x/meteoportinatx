"""Build the public bilingual documentation portal from curated public metadata.

No arbitrary Markdown/HTML rendering, credentials, private links or native
provider data. Publication is staged with the existing atomic site builder.
"""
from html import escape
import json
from pathlib import Path
import re
import subprocess

from generate_docs import EVIDENCE, STAGES, LANGS, validate, receipt_fraction

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/bionic0x/meteoportinatx"


def source_ref(root):
    try:
        result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root,
                                capture_output=True, text=True, timeout=5, check=True)
        sha = result.stdout.strip()
        if re.fullmatch(r"[a-f0-9]{40}", sha):
            return sha
    except (OSError, subprocess.SubprocessError):
        pass
    return "main"


def render_portal(data, status, lang, revision):
    validate(data)
    if lang not in LANGS or not re.fullmatch(r"(?:[a-f0-9]{40}|main)", revision):
        raise ValueError("invalid portal language or source ref")
    en = lang == "en"
    index = LANGS.index(lang)
    suffix = ".en" if en else ""
    home = "../../" if en else "../"
    other = "../" if en else "en/"
    def tr(es, eng):
        return eng if en else es
    def esc(value):
        return escape(str(value), quote=True)
    def link(label, url):
        return '<a href="' + esc(url) + '">' + esc(label) + "</a>"
    def doc(label, path):
        return link(label, REPO + "/blob/" + revision + "/" + path)
    def table(headers, rows):
        return ('<div class="table-wrap" tabindex="0"><table><thead><tr>'
                + "".join('<th scope="col">' + esc(x) + "</th>" for x in headers)
                + "</tr></thead><tbody>"
                + "".join("<tr>" + "".join("<td>" + esc(x) + "</td>" for x in row) + "</tr>"
                          for row in rows) + "</tbody></table></div>")
    nav = [(tr("Presentación", "Overview"), "README" + suffix + ".md"),
           (tr("Estado", "Status"), "STATUS" + suffix + ".md"),
           (tr("Evidencia científica", "Scientific evidence"), "SCIENCE" + suffix + ".md"),
           (tr("Operaciones", "Operations"), "OPERATIONS" + suffix + ".md"),
           (tr("Catálogo", "Catalogue"), "docs/CATALOG" + suffix + ".md"),
           (tr("Recibos", "Receipts"), "docs/RECEIPTS" + suffix + ".md"),
           (tr("Notas de versión", "Release notes"), "docs/RELEASE-NOTES" + suffix + ".md"),
           ("0.7.3 · " + tr("Preparación", "Preparation"), "docs/RELEASE-0.7.3-CANDIDATE.json")]
    p = status.get("publication_verification") or {}
    # Do not export arbitrary release metadata values or URLs; only these public fields.
    published = p.get("version") if p.get("state") == "PUBLISHED" else None
    status_rows = [
        (tr("Versión de trabajo", "Working version"), status.get("working_version") or "UNKNOWN"),
        (tr("Publicación registrada", "Recorded publication"), published or "UNKNOWN"),
        (tr("Aceptación independiente", "Independent acceptance"),
         p.get("independent_exact_acceptance") or "UNKNOWN"),
        (tr("Preparación operativa", "Operational readiness"),
         tr("Declarada en metadatos", "Declared in metadata")
         if status.get("operational_release_ready") is True else "NO GO"),
        (tr("Corte de despliegue (histórico)", "Historical deployment cutoff"),
         status.get("status_verified_at") or "UNKNOWN"),
    ]
    maturity_rows = [
        (row["label"][lang], STAGES[row["stage"]][index],
         ", ".join(EVIDENCE[item][index] for item in row["evidence"]),
         row["scope"][lang], row["next_gate"][lang]) for row in data["tracks"]]
    sections = []
    for row in data["receipts"]:
        a = row["run"]
        h = "<article><h3>" + esc(row["id"]) + "</h3><p>" + link(
            "Run " + str(a["id"]), REPO + "/actions/runs/" + str(a["id"])) + "</p>"
        h += "<p>" + esc(row["scope"][lang]) + "</p>"
        if row["kind"] == "archive_metadata":
            v = row["artifact"]
            h += "<p>" + esc(f"{v['bytes']} B · SHA-256: {v['sha256']}") + "</p>"
            h += "<p>" + esc(tr("Restauración independiente: ", "Independent restore: ") +
                             ("PASS" if v["independent_restore_verified"] else "NOT_ESTABLISHED")) + "</p>"
        elif row["kind"] == "archived_model_replay":
            v, s = row["artifact"], row["support"]
            h += "<p>" + esc(f"{v['bytes']} B · SHA-256: {v['sha256']}") + "</p>"
            h += table([tr("Campo", "Field"), tr("Valor", "Value")],
                       [(tr("Horas", "Hours"), s["hours"]),
                        (tr("Modelos de perfiles", "Profile models"), s["profile_models"]),
                        (tr("Grupos ensemble", "Ensemble groups"), s["ensemble_groups"]),
                        (tr("Ficheros recuperados", "Recovered files"), s["recovered_files"]),
                        (tr("Calibración", "Calibration"), "NOT_ESTABLISHED"),
                        (tr("Producción real", "Actual production"), "UNKNOWN"),
                        (tr("Probabilidad de apertura", "Opening probability"), "UNKNOWN")])
        elif row["kind"] == "a1_restore_log":
            s = row["support"]
            h += table([tr("Campo", "Field"), tr("Valor", "Value")],
                       [(tr("Archivos restaurados", "Restored files"), s["restored_files"]),
                        (tr("Paquetes", "Packages"), s["restored_packages"]),
                        (tr("Pendientes", "Pending"), s["pending"]),
                        (tr("Recibo de campaña", "Campaign receipt"), "false"),
                        (tr("Durabilidad integral", "System-wide durability"), "NOT_ESTABLISHED")])
        elif row["kind"] == "sat_cycle_log":
            s = row["support"]
            h += table([tr("Campo", "Field"), tr("Valor", "Value")],
                       [(tr("Frescura registrada", "Recorded freshness"), s["freshness"]),
                        (tr("Caché reutilizada", "Cache reused"), "PASS"),
                        (tr("FCI solicitado (min)", "Requested FCI (min)"), s["fci_requested_minutes"]),
                        (tr("Archivo verificado en log", "Archive verified in log"), "PASS"),
                        (tr("Cobertura continua", "Continuous coverage"), "NOT_ESTABLISHED")])
        else:
            h += "<p>" + esc(row["observed_day"]) + "</p>" + table(
                [tr("Producto", "Product"), tr("ROI", "ROI"), tr("Válidos", "Valid"),
                 tr("Nieve / válidos", "Snow / valid"), tr("Albedo n", "Albedo n"),
                 tr("Mediana", "Median")],
                [(v["name"], v["pixels"], v["valid"], receipt_fraction(v),
                  v["albedo_count"] if v["albedo_count"] is not None else "—",
                  f"{v['albedo_median']:.2f}" if v["albedo_median"] is not None else "UNKNOWN")
                 for v in row["products"]])
        sections.append(h + "</article>")
    title = tr("Documentación y evidencia", "Documentation and evidence")
    css = """body{font:16px/1.55 system-ui,sans-serif;background:#101b22;color:#e5edf1;margin:0}
main{max-width:1120px;padding:24px;margin:auto}h1{font-size:clamp(2rem,4vw,3rem);line-height:1.15}
a{color:#b4dcf0}a:focus-visible{outline:2px solid #fff;outline-offset:3px}
nav{display:flex;flex-wrap:wrap;gap:12px}section{margin:28px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px;list-style:none;padding:0}
.grid li,article{background:#192a34;border:1px solid #41525c;border-radius:10px;padding:14px}
article{margin:12px 0;overflow-wrap:anywhere}.table-wrap{overflow:auto}
table{width:100%;border-collapse:collapse;min-width:540px}td,th{padding:10px;text-align:left;border-bottom:1px solid #41525c;vertical-align:top}
th{background:#192a34}p{overflow-wrap:anywhere}.note{border-left:3px solid #b4dcf0;padding-left:12px}"""
    out = ["<!doctype html>", '<html lang="' + lang + '"><head><meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width,initial-scale=1">',
           "<title>MeteoPortinatx · " + esc(title) + "</title><style>" + css + "</style></head>",
           "<body><main><nav aria-label=\"" + tr("Navegación", "Navigation") + "\">",
           link(tr("Observatorio", "Observatory"), home), link("Español" if en else "English", other),
           "</nav><h1>" + esc(title) + "</h1>",
           '<p class="note">' + esc(tr("Cortes fechados, no estado en vivo ni servicio oficial de alertas.",
                                        "Dated evidence, not live status or an official warning service.")) + "</p>",
           "<p>" + esc(tr("Fuente de documentación: ", "Documentation source: ") + revision) + "</p>",
           "<section><h2>" + tr("Navegar por el proyecto", "Browse the project") + "</h2><ul class=\"grid\">",
           *("<li>" + doc(label, path) + "</li>" for label, path in nav), "</ul></section>",
           "<section><h2>" + tr("Metadatos de release", "Release metadata") + "</h2>",
           table([tr("Campo", "Field"), tr("Valor", "Value")], status_rows), "</section>",
           "<section><h2>" + tr("Madurez científica", "Scientific maturity") + "</h2>",
           "<p>" + esc(data["as_of"]) + "</p>",
           table([tr("Línea", "Track"), tr("Fase", "Stage"), tr("Evidencia", "Evidence"),
                  tr("Alcance", "Scope"), tr("Próxima puerta", "Next gate")], maturity_rows), "</section>",
           "<section><h2>" + tr("Recibos registrados", "Recorded receipts") + "</h2>",
           "<p>" + esc(data["receipt_cutoff"]) + "</p>", *sections, "</section>",
           "</main></body></html>", ""]
    return "\n".join(out)


def stage_portal(root, site):
    data = json.loads((root / "docs/SCIENCE-CATALOG.json").read_text(encoding="utf-8"))
    status = json.loads((root / "RELEASE_STATUS.json").read_text(encoding="utf-8"))
    revision = source_ref(root)
    for lang, rel in (("es", "docs/index.html"), ("en", "docs/en/index.html")):
        target = site / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(render_portal(data, status, lang, revision), encoding="utf-8")
    hub = site / "index.html"
    text = hub.read_text(encoding="utf-8")
    if text.count("</nav>") != 1:
        raise ValueError("public hub navigation marker changed")
    hub.write_text(text.replace("</nav>", ' · <a style="color:var(--snow)" href="docs/">'
                                "Documentación / Documentation</a></nav>", 1), encoding="utf-8")
