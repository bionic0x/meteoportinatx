"""Bounded S2M portal identity and official CAAML schema checks. No science promotion."""
import argparse
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
from collections import Counter

META = "https://www.data.gouv.fr/api/1/datasets/donnees-de-modele-de-simulation-nivologique/"
SCHEMA = "https://caaml.org/Schemas/BulletinEAWS/CAAMLv6_BulletinEAWS.json"
FROZEN = "b446155b63733fe4ad2faf408d0b9b00968a33ac7b3b44874ebc9d7ca746b234"
BULLETIN = "efea30a14bec7997e9d97a4a07fdc0afe1d3b48d7336dc2994d1392d0e0704f4"
MFHOST = "meteofrance.s3.sbg.io.cloud.ovh.net"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def fetch(url, cap):
    with urlopen(Request(url, headers={"User-Agent": "MeteoPortinatx research"}), timeout=45) as r:
        p = urlsplit(r.geturl())
        if p.scheme != "https" or p.username or p.password:
            raise ValueError("unexpected URL")
        b = r.read(cap + 1)
        if not b or len(b) > cap:
            raise ValueError("size cap")
        return b, {"final_url": r.geturl(), "http": r.status, "bytes": len(b), "sha256": sha(b)}


def select_resource(meta):
    rows = [x for x in meta["resources"] if str(x.get("title", "")).lower().removesuffix(".csv.gz").strip() == "donnees_nivologiques_2020"]
    if len(rows) != 1:
        raise ValueError("ambiguous annual resource")
    return rows[0]


def csv_inventory(raw):
    counts = Counter()
    n = 0
    expanded = 0
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as z:
        def lines():
            nonlocal expanded
            for b in z:
                expanded += len(b)
                if expanded > 512_000_000:
                    raise ValueError("expanded cap")
                yield b.decode("utf-8-sig")
        r = csv.DictReader(lines(), delimiter=";")
        if "num_massif" not in (r.fieldnames or []):
            raise ValueError("missing native massif")
        for row in r:
            if None in row or not row["num_massif"].isdigit():
                raise ValueError("unexpected CSV")
            n += 1
            counts[int(row["num_massif"])] += 1
    return {"rows": n, "massif_counts": dict(sorted(counts.items())), "expanded_bytes": expanded,
            "massif75_rows": counts[75], "pyrenees_64_75_rows": sum(counts[i] for i in range(64, 76))}


def local_refs(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("$ref", "$dynamicRef") and (not isinstance(v, str) or not v.startswith("#")):
                raise ValueError("external schema reference requires separate pin")
            local_refs(v)
    elif isinstance(obj, list):
        for x in obj:
            local_refs(x)


def validate_schema(schema, bulletin):
    import jsonschema
    local_refs(schema)
    cls = jsonschema.validators.validator_for(schema)
    cls.check_schema(schema)
    errors = sorted(cls(schema, format_checker=cls.FORMAT_CHECKER).iter_errors(bulletin), key=lambda e: str(list(e.absolute_path)))
    return {"schema_validated": not errors, "error_count": len(errors),
            "error_paths": [{"path": list(e.absolute_path), "validator": e.validator} for e in errors[:40]],
            "operational": False}


def run(out, prior):
    out.mkdir(parents=True, exist_ok=False)
    report = {"scope": "provider provenance, no physical promotion", "s2m": {}, "caaml": {}}
    s = report["s2m"]
    try:
        raw, rec = fetch(META, 8_000_000)
        (out / "portal-metadata.json").write_bytes(raw)
        s["metadata"] = rec
        resource = select_resource(json.loads(raw))
        s["resource"] = {k: resource.get(k) for k in ("id", "title", "url", "filesize", "checksum", "last_modified", "format")}
        url = resource["url"]
        if urlsplit(url).hostname not in (MFHOST, "static.data.gouv.fr", "www.data.gouv.fr", "data.gouv.fr"):
            raise ValueError("unapproved official resource host")
        data, info = fetch(url, 100_000_000)
        s["native"] = info
        if urlsplit(info["final_url"]).hostname not in (MFHOST, "static.data.gouv.fr", "www.data.gouv.fr", "data.gouv.fr"):
            raise ValueError("unapproved redirect")
        s["inventory"] = csv_inventory(data)
        (out / "s2m-portal-2020.csv.gz").write_bytes(data)
        s["same_frozen_sha"] = info["sha256"] == FROZEN
        size = resource.get("filesize")
        s["catalogue_size_matches"] = size == len(data) if type(size) is int else None
        s["status"] = "IDENTITY_CHECKED_SIZE_MISMATCH" if s["catalogue_size_matches"] is False else "NATIVE_CAPTURED"
    except Exception as e:
        s.update(status="UNKNOWN", error_type=type(e).__name__, http_error=getattr(e, "code", None))
    c = report["caaml"]
    try:
        raw, rec = fetch(SCHEMA, 2_000_000)
        schema = json.loads(raw)
        (out / "caaml-schema.json").write_bytes(raw)
        c["schema"] = rec
        b = (prior / "aran_caaml_v6.json").read_bytes()
        if sha(b) != BULLETIN:
            raise ValueError("historical bulletin identity mismatch")
        c["bulletin_sha256"] = sha(b)
        c.update(validate_schema(schema, json.loads(b)))
        c["status"] = "PASS" if c["schema_validated"] else "FAIL"
    except Exception as e:
        c.update(status="UNKNOWN", error_type=type(e).__name__, http_error=getattr(e, "code", None))
    (out / "manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--prior", type=Path, required=True)
    a = p.parse_args()
    run(a.out, a.prior)
