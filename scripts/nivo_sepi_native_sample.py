"""Bounded public native recovery using existing SEPI routes and official bulletin."""
import csv
import gzip
import hashlib
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

MF = "https://meteofrance.s3.sbg.io.cloud.ovh.net"
SOURCES = {
    "s2m_mf_2020": (MF + "/data/REF_CC/NIVO/donnees_nivologiques_2020.csv.gz", 25_000_000),
    "mf_nivo_2020": (MF + "/data/synchro_ftp/OBS/NIVOSE/nivo_2020.csv.gz", 25_000_000),
    "aran_caaml": ("https://static.lauegi.report/albina_files_local/latest/ES-CT-L_ca.xml", 2_000_000),
}
def sha(b):
    return hashlib.sha256(b).hexdigest()


def inspect_csv(raw):
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as z:
        data = z.read(100_000_001)
    if len(data) > 100_000_000:
        raise ValueError("expanded cap")
    stream = io.StringIO(data.decode("utf-8-sig"))
    header = stream.readline()
    delim = max((";", ",", "\t"), key=header.count)
    if header.count(delim) < 2:
        raise ValueError("unexpected CSV")
    stream.seek(0)
    reader = csv.DictReader(stream, delimiter=delim)
    count = 0
    pyr = 0
    for row in reader:
        if None in row or any(v is None for v in row.values()):
            raise ValueError("ragged CSV")
        count += 1
        if "num_massif" in row and row["num_massif"].isdigit() and 64 <= int(row["num_massif"]) <= 74:
            pyr += 1
    return {"columns": reader.fieldnames, "rows": count, "pyrenees_massif_rows": pyr,
            "source_units_and_qc_verified": False}


def inspect_xml(raw):
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("unsafe XML")
    root = ET.fromstring(raw)
    if "caaml" not in root.tag.lower():
        raise ValueError("unexpected namespace")
    counts = {}
    for node in root.iter():
        key = node.tag.rsplit("}", 1)[-1]
        counts[key] = counts.get(key, 0) + 1
    return {"root": root.tag, "tag_counts": counts, "schema_validated": False,
            "official_danger_recomputed": False}


def main(out):
    out.mkdir(parents=True, exist_ok=False)
    report = {"scope": "native public samples; MF CSV is NOT AERIS NetCDF; partner NIVO archive is NOT verified automatic station series",
              "sources": {}, "promotion": False}
    for key, (url, cap) in SOURCES.items():
        row = {"requested_url": url, "status": "UNKNOWN"}
        report["sources"][key] = row
        try:
            with urlopen(Request(url, headers={"User-Agent": "MeteoPortinatx research"}), timeout=45) as r:
                if urlsplit(r.geturl()).hostname != urlsplit(url).hostname:
                    raise ValueError("unexpected host")
                raw = r.read(cap + 1)
                if not raw or len(raw) > cap:
                    raise ValueError("empty or exceeds cap")
                row.update(final_url=r.geturl(), http=r.status, bytes=len(raw), sha256=sha(raw))
            path = out / (key + (".xml" if key == "aran_caaml" else ".csv.gz"))
            path.write_bytes(raw)
            if sha(path.read_bytes()) != row["sha256"]:
                raise ValueError("readback mismatch")
            row["file"] = path.name
            row["status"] = "BYTES_CAPTURED"
            row["inventory"] = inspect_xml(raw) if key == "aran_caaml" else inspect_csv(raw)
            row["status"] = "NATIVE_STRUCTURE_INSPECTED"
        except Exception as exc:
            row["error_type"] = type(exc).__name__
            row["http_error"] = getattr(exc, "code", None)
        row["retrieved_utc"] = datetime.now(timezone.utc).isoformat()
    (out / "manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    main(parser.parse_args().out)
