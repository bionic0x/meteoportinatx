#!/usr/bin/env python3
"""Verify the official XEMA timestamp/QC contract without changing source records."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import unicodedata
import urllib.request
from urllib.parse import urlsplit

URL = "https://analisi.transparenciacatalunya.cat/api/views/nzvn-apee.json"
MAX_BYTES = 2 * 1024 * 1024
UTC = dt.timezone.utc

def normalize(s):
    return " ".join("".join(c for c in unicodedata.normalize("NFKD", str(s).lower())
                            if not unicodedata.combining(c)).split())

def contract(raw):
    obj = json.loads(raw)
    if obj.get("id") != "nzvn-apee":
        raise ValueError("unexpected XEMA dataset")
    columns = obj.get("columns", [])
    required = ("data_lectura", "data_extrem", "codi_base", "codi_estat")
    desc = {}
    for key in required:
        rows = [r for r in columns if r.get("fieldName") == key]
        if len(rows) != 1 or not rows[0].get("description"):
            raise ValueError("missing or ambiguous field description: " + key)
        desc[key] = rows[0]["description"]
    d = {k: normalize(v) for k, v in desc.items()}
    if not ("hora inicial" in d["data_lectura"] and "temps universal" in d["data_lectura"]
            and "temps universal" in d["data_extrem"]
            and "horaria" in d["codi_base"] and "semi-horaria" in d["codi_base"]
            and "v (dada valida)" in d["codi_estat"] and "t (el proces" in d["codi_estat"]):
        raise ValueError("official temporal/QC contract not confirmed")
    return {"dataset_id": obj["id"], "descriptions": desc,
            "timestamp_basis": "UTC", "timestamp_label": "INTERVAL_START",
            "interval_minutes": {"HO": 60, "SH": 30}, "validated_code": "V",
            "provisional_code": "T", "snow_depth_is_fresh_snowfall": False}

def interval(row, rules, captured):
    if (rules["timestamp_basis"] != "UTC" or rules["timestamp_label"] != "INTERVAL_START"
            or captured.utcoffset() != dt.timedelta(0)):
        raise ValueError("unverified time contract")
    stamp = row["data_lectura"]
    start = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if start.tzinfo is None:
        start = start.replace(tzinfo=UTC)
    elif start.utcoffset() != dt.timedelta(0):
        raise ValueError("non-UTC source offset")
    minutes = rules["interval_minutes"].get(row.get("codi_base"))
    if minutes is None:
        raise ValueError("unknown interval base")
    if start.second or start.microsecond or start.minute % minutes:
        raise ValueError("unaligned interval start")
    end = start + dt.timedelta(minutes=minutes)
    if end > captured:
        raise ValueError("interval not mature at capture")
    return {"source_timestamp": stamp, "valid_from": start.isoformat(),
            "valid_to": end.isoformat(), "available_at": captured.isoformat(),
            "source_qc": row.get("codi_estat"), "validated": row.get("codi_estat") == rules["validated_code"]}

def capture(out):
    out.mkdir(parents=True, exist_ok=False)
    report = {"schema": "regional-xema-time-contract/1", "source_url": URL,
              "state": "UNKNOWN", "observation_admission": False, "scores": None}
    try:
        req = urllib.request.Request(URL, headers={"User-Agent": "MeteoPortinatx research"})
        with urllib.request.urlopen(req, timeout=60) as res:
            if urlsplit(res.geturl()).hostname != "analisi.transparenciacatalunya.cat":
                raise ValueError("unexpected source host")
            raw = res.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("metadata size limit")
        (out / "dataset.json").write_bytes(raw)
        report.update(source_sha256=hashlib.sha256(raw).hexdigest(),
                      retrieved_utc=dt.datetime.now(UTC).isoformat())
        report.update(contract(raw), state="VERIFIED_TIME_QC_CONTRACT")
    except Exception as exc:
        report["error"] = str(exc)
    (out / "manifest.json").write_text(json.dumps(report, ensure_ascii=False, allow_nan=False) + "\n")
    print(json.dumps(report, ensure_ascii=False, allow_nan=False))
    return report["state"] == "VERIFIED_TIME_QC_CONTRACT"

def selftest():
    fields = {"data_lectura": "Data i Hora Inicial de la lectura. L’hora es facilita en Temps Universal (T.U.)",
              "data_extrem": "L’hora es facilita en Temps Universal (T.U.)",
              "codi_base": "HO (horària) o SH (semi-horària)",
              "codi_estat": "T (el procés de validació s’ha iniciat), V (dada vàlida)"}
    obj = {"id": "nzvn-apee", "columns": [{"fieldName": k, "description": v} for k, v in fields.items()]}
    rules = contract(json.dumps(obj).encode())
    row = {"data_lectura": "2026-12-19T10:30:00", "codi_base": "SH", "codi_estat": "V"}
    captured = dt.datetime(2026, 12, 19, 11, tzinfo=UTC)
    r = interval(row, rules, captured)
    assert r["valid_from"] == "2026-12-19T10:30:00+00:00" and r["valid_to"] == captured.isoformat()
    assert r["validated"] and not interval({**row, "codi_estat": "T"}, rules, captured)["validated"]
    for bad in ({**row, "codi_base": "HO"}, {**row, "codi_base": "XX"},
                {**row, "data_lectura": "2026-12-19T10:30:00+01:00"},
                {**row, "data_lectura": "2026-12-19T11:00:00"}):
        try:
            interval(bad, rules, captured)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid interval admitted")
    try:
        contract(json.dumps({**obj, "columns": obj["columns"][:-1]}).encode())
    except ValueError:
        pass
    else:
        raise AssertionError("missing official description accepted")
    print("XEMA temporal/QC contract selftest OK")

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--selftest", action="store_true")
    p.add_argument("--out", type=Path, default=Path("regional-xema-time-contract"))
    a = p.parse_args()
    if a.selftest:
        selftest()
    else:
        raise SystemExit(0 if capture(a.out) else 2)
