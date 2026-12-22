#!/usr/bin/env python3
"""Bounded public source discovery, preserve exact response bytes; never claim science data."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

SOURCES = {
    "s2m_datacite": "https://api.datacite.org/dois/10.25326/37",
    "mf_nivose_search": "https://www.data.gouv.fr/api/1/datasets/?q=NIVOSE&page_size=20",
    "erhin_inventory": "https://catalogo.datosabiertos.miteco.gob.es/catalogo/api/3/action/package_show?id=533e50fe-0a30-4aea-b31c-6f5ae36e0e40",
    "erhin_n004_public_page": "https://www.saihebro.com/tiempo-real/estacion-telenivometros-N004-bachimana",
}
LIMIT = 2 * 1024 * 1024


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    report = {"scope": "public catalogue and station page only", "sources": {},
              "ledger_eligible": False, "scientific_acquisition": False}
    for name, url in SOURCES.items():
        row = {"requested_url": url, "status": "UNKNOWN"}
        report["sources"][name] = row
        try:
            with urlopen(Request(url, headers={"User-Agent": "MeteoPortinatx research"}), timeout=30) as resp:
                data = resp.read(LIMIT + 1)
                if not data or len(data) > LIMIT:
                    raise ValueError("empty or exceeds cap")
                row.update(final_url=resp.geturl(), http=resp.status,
                           content_type=resp.headers.get("Content-Type"), bytes=len(data),
                           sha256=hashlib.sha256(data).hexdigest())
            path = out / (name + ".raw")
            path.write_bytes(data)
            if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
                raise ValueError("readback mismatch")
            row["status"] = "PUBLIC_RESPONSE_CAPTURED"
        except Exception as exc:
            row["error_type"] = type(exc).__name__
        row["retrieved_utc"] = datetime.now(timezone.utc).isoformat()
    (out / "manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.out), indent=2))
