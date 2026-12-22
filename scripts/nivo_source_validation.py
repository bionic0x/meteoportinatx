"""Bounded public source evidence; no credential use or operational alerts."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
import io
import zipfile

SOURCES = {
    "mf_nivo_dictionary": ("https://donneespubliques-int.meteofrance.fr/client/document/doc_parametres_nivo_197.pdf", "pdf"),
    "mf_s2m_dictionary": ("https://www.data.gouv.fr/fr/datasets/r/7e61bea9-c635-4173-9ab0-8cdbfdf999a5", "pdf"),
    "mf_s2m_massifs": ("https://www.data.gouv.fr/fr/datasets/r/f01a1852-0a69-42f9-b0c7-b4ecc7b4d5cb", "pdf"),
    "eran_gml_inventory": ("https://gis.miteco.gob.es/descargas/app/DescargaFichero?f=gml-telenivometros_erhin.zip", "zip"),
    "aran_caaml_v6": ("https://static.lauegi.report/albina_files/2026-03-01/2026-03-01_ES-CT-L_ca_CAAMLv6.json", "json"),
    "aeris_doi_metadata": ("https://api.datacite.org/dois/10.25326/37", "json"),
    "snowpack_release_inventory": ("https://code.wsl.ch/api/v4/projects/snow-models%2Fsnowpack/releases", "json"),
}
CAP = 4_000_000

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def inspect(raw, kind):
    if kind == "pdf":
        if not raw.startswith(b"%PDF-"):
            raise ValueError("not a PDF")
        return {"format": "PDF", "semantic_review": False}
    if kind == "zip":
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            infos = z.infolist()
            if len(infos) > 100 or sum(x.file_size for x in infos) > 8_000_000:
                raise ValueError("expanded ZIP cap")
            if len(set(z.namelist())) != len(infos) or z.testzip() is not None:
                raise ValueError("bad archive")
            members = []
            for x in infos:
                if x.filename.lower().endswith(".gml"):
                    b = z.read(x)
                    if b"<!DOCTYPE" in b.upper() or b"<!ENTITY" in b.upper():
                        raise ValueError("unsafe XML")
                    root = ET.fromstring(b)
                    members.append({"file": x.filename, "root": root.tag, "sha256": sha(b),
                                    "feature_members": sum(n.tag.rsplit("}", 1)[-1] in ("featureMember", "member") for n in root.iter())})
            return {"format": "ZIP", "files": z.namelist(), "gml": members, "observed_series": False}
    if kind == "json":
        obj = json.loads(raw)
        return {"format": "JSON", "root_keys": sorted(obj) if isinstance(obj, dict) else None,
                "count": len(obj), "schema_validated": False}
    raise ValueError("unsupported format")

def run(out):
    out.mkdir(parents=True, exist_ok=False)
    report = {"scope": "public source evidence only; no warning or skill promotion", "sources": {}, "promotion": False}
    for key, (url, kind) in SOURCES.items():
        row = {"requested_url": url, "status": "UNKNOWN"}
        report["sources"][key] = row
        try:
            with urlopen(Request(url, headers={"User-Agent": "MeteoPortinatx research"}), timeout=30) as resp:
                final = urlsplit(resp.geturl())
                if final.scheme != "https" or final.username or final.password:
                    raise ValueError("unexpected redirect")
                raw = resp.read(CAP + 1)
                if not raw or len(raw) > CAP:
                    raise ValueError("size cap")
                row.update(final_url=resp.geturl(), http=resp.status, bytes=len(raw), sha256=sha(raw))
            row["inventory"] = inspect(raw, kind)
            name = key + "." + kind
            (out / name).write_bytes(raw)
            if sha((out / name).read_bytes()) != row["sha256"]:
                raise ValueError("readback mismatch")
            row.update(status="STRUCTURE_INSPECTED", file=name)
        except Exception as exc:
            row.update(error_type=type(exc).__name__, http_error=getattr(exc, "code", None))
        row["retrieved_utc"] = datetime.now(timezone.utc).isoformat()
    (out / "manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    run(p.parse_args().out)
