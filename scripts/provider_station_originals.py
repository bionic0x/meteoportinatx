"""Private original station capture; AEMET and DPObs, no operational promotion."""
import argparse
import hashlib
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import meteo_france_obs as mf  # noqa: E402

AEMET = "https://opendata.aemet.es/opendata"
MF = "https://public-api.meteofrance.fr/public/DPObs/v2"
ROOT_ID = "1D7toYWSe_ta-45Y8OCv1SN2RvDLopO1w"
STATIONS = ("B908X", "B954")
CAP = 16 * 1024**2
RESERVE = 1_000_000_000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def get(url, headers):
    p = urlsplit(url)
    if (p.scheme != "https" or p.netloc not in (
            "opendata.aemet.es", "public-api.meteofrance.fr") or p.fragment):
        raise ValueError("unapproved endpoint")
    req = Request(url, headers={**headers, "User-Agent": "MeteoPortinatx-native/0.8"})
    with build_opener(NoRedirect()).open(req, timeout=35) as res:
        if res.status != 200:
            raise ValueError("non-200 response")
        raw = res.read(CAP + 1)
    if not 0 < len(raw) <= CAP:
        raise ValueError("response size")
    return raw


def decode(raw):
    try:
        return json.loads(raw.decode("utf-8-sig"))
    except UnicodeDecodeError:
        return json.loads(raw.decode("latin-1"))


def encode(obj):
    return (json.dumps(obj, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def write(root, name, raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= CAP:
        raise ValueError("invalid original")
    with (root / name).open("xb") as f:
        f.write(raw)


def aemet_link(url):
    p = urlsplit(url)
    if (p.scheme, p.netloc) != ("https", "opendata.aemet.es") or not p.path.startswith("/opendata/"):
        raise ValueError("unexpected AEMET data host")
    return url


def aemet_capture(root, key, station, mode, fetch=get):
    if station not in STATIONS:
        raise ValueError("station outside allowlist")
    if mode == "current":
        path = "/api/observacion/convencional/datos/estacion/" + station
        field = "idema"
    elif mode == "alice":
        path = ("/api/valores/climatologicos/diarios/datos/fechaini/2025-09-01T00:00:00UTC"
                "/fechafin/2025-10-15T23:59:59UTC/estacion/" + station)
        field = "indicativo"
    else:
        raise ValueError("unapproved mode")
    env = decode(fetch(AEMET + path, {"api_key": key, "Accept": "application/json"}))
    if int(env["estado"]) != 200:
        raise ValueError("AEMET envelope not successful")
    # Do not archive ephemeral URLs or send credentials to data links.
    data = fetch(aemet_link(env["datos"]), {})
    write(root, f"aemet-{station}-{mode}-original.json", data)
    metadata = fetch(aemet_link(env["metadatos"]), {})
    write(root, f"aemet-{station}-{mode}-metadata.original", metadata)
    rows = decode(data)
    if not isinstance(rows, list) or not rows:
        raise ValueError("no station observations")
    if any(str(r.get(field)) != station for r in rows):
        raise ValueError("station identity mismatch")
    stamps = [r.get("fint" if mode == "current" else "fecha") for r in rows]
    if any(not isinstance(s, str) or not s for s in stamps) or len(set(stamps)) != len(stamps):
        raise ValueError("missing or duplicate time labels")
    if mode == "alice" and any(not "2025-09-01" <= s <= "2025-10-15" for s in stamps):
        raise ValueError("date outside historical request")
    return {"state": "SOURCE_ROWS_PRESENT", "rows": len(rows),
            "source_label_min": min(stamps), "source_label_max": max(stamps),
            "coverage": "UNKNOWN", "precipitation_interval": "METADATA_REVIEW_REQUIRED"}


def mf_capture(root, key, now, fetch=get):
    headers = {"apikey": key, "Accept": "*/*"}
    catalogue = fetch(MF + "/liste-stations?format=csv", headers)
    write(root, "mf-stations.csv", catalogue)
    stations = mf.station_catalog(catalogue.decode("utf-8-sig"))
    if not stations:
        raise ValueError("no stations")
    report = {}
    for station in stations:
        sid = station["id"]
        try:
            path = "/station/horaire?" + urlencode({"id_station": sid, "format": "geojson"})
            raw = fetch(MF + path, headers)
            write(root, f"mf-{sid}.geojson", raw)
            obs = mf.measurement(decode(raw), station, now)
            report[sid] = {"state": "RECENT_RECORD" if obs else "UNKNOWN",
                           "source_time": obs["t"] if obs else None,
                           "instrument_qc": "UNKNOWN"}
        except Exception as exc:
            report[sid] = {"state": "UNKNOWN", "error_type": type(exc).__name__}
    count = sum(r["state"] == "RECENT_RECORD" for r in report.values())
    return {"state": "SOURCE_ROWS_PRESENT" if count else "UNKNOWN",
            "recent_stations": count, "selected_stations": len(stations), "stations": report}


def manifest(root):
    result = {}
    total = 0
    for p in sorted(root.iterdir()):
        if not p.is_file() or p.is_symlink():
            raise ValueError("unexpected archive object")
        raw = p.read_bytes()
        total += len(raw)
        if len(raw) > CAP or total > 256 * 1024**2:
            raise ValueError("archive size cap")
        result[p.name] = {"sha256": sha(raw), "bytes": len(raw)}
    return result


def run(root, env, now, fetch=get, mode="current"):
    report = {"schema": "meteo-station-originals/1", "retrieved_utc": now.isoformat(),
              "mode": mode, "sources": {}, "operational": False, "ledger_eligible": False}
    actions = [(f"aemet-{s}", "AEMET_API_KEY", lambda k, s=s: aemet_capture(root, k, s, mode, fetch))
               for s in STATIONS]
    if mode == "current":
        actions.append(("meteofrance", "METEOFRANCE_API_KEY", lambda k: mf_capture(root, k, now, fetch)))
    for name, secret, action in actions:
        if not env.get(secret):
            report["sources"][name] = {"state": "CREDENTIAL_NOT_CONFIGURED"}
            continue
        try:
            report["sources"][name] = action(env[secret])
        except Exception as exc:
            report["sources"][name] = {"state": "UNKNOWN", "error_type": type(exc).__name__}
    report["originals"] = manifest(root)
    return report


def persist(store, root, report):
    from archive_store import check_quota
    files = manifest(root)
    if files != report["originals"]:
        raise ValueError("local original changed")
    payload = encode(report)
    prefix = "providers/stations/v1/" + sha(payload)
    if check_quota(store.quota(), sum(x["bytes"] for x in files.values()) + len(payload) + RESERVE) is not True:
        raise RuntimeError("archive quota unknown or insufficient")
    for name, info in files.items():
        raw = (root / name).read_bytes()
        if sha(raw) != info["sha256"]:
            raise ValueError("local original changed during archive")
        store.put(prefix + "/" + name, raw)
        if store.get(prefix + "/" + name) != raw:
            raise RuntimeError("original readback mismatch")
    store.put(prefix + "/receipt.json", payload)
    if store.get(prefix + "/receipt.json") != payload:
        raise RuntimeError("receipt readback mismatch")
    return prefix


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mode", choices=["current", "alice"], default="current")
    args = parser.parse_args()
    if (os.environ.get("GITHUB_REPOSITORY") != "bionic0x/meteoportinatx"
            or os.environ.get("GITHUB_REF") != "refs/heads/release/0.8.0-dev"
            or os.environ.get("GITHUB_EVENT_NAME") not in ("push", "workflow_dispatch")
            or os.environ.get("GDRIVE_FOLDER_ID") != ROOT_ID):
        raise SystemExit("restricted to trusted release and approved archive")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as work, tempfile.TemporaryDirectory() as state:
        from archive_store import GDriveStore
        root = Path(work)
        report = run(root, os.environ, datetime.now(timezone.utc), mode=args.mode)
        result = {"capture": report, "drive_readback_verified": False}
        try:
            result["archive_path"] = persist(GDriveStore(state_dir=state), root, report)
            result["drive_readback_verified"] = True
        except Exception as exc:
            result["archive_error_type"] = type(exc).__name__
        args.out.write_bytes(encode(result))
    return int(not result["drive_readback_verified"] or
               not any(v["state"] == "SOURCE_ROWS_PRESENT" for v in report["sources"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
