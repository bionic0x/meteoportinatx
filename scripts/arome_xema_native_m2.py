"""Retrospective native AROME temperature-only brackets at exact RC4 station targets.
Decoder adapted from reviewed 63f1f8cf6925d5b60474d604b416af0f2a18f147.
No provider access, terrain extrapolation, humidity/Tw, or skill promotion.
"""
import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import tempfile
import zipfile

from alp_xema import STATIONS as ORIGINAL_STATIONS
from arome_thermal_preserve import PINS, verify
from alp_radiation_preserve import download_original

STATIONS = {**ORIGINAL_STATIONS, "ZD": {"name": "la Tosa d'Alp", "lat": 42.32213,
                                      "lon": 1.89716, "elevation_m": 2478}}
POINTS = {k: (v["lat"], v["lon"]) for k, v in STATIONS.items()}
INIT = datetime(2026, 12, 20, 6, tzinfo=timezone.utc)
LEVELS = (1000,950,925,900,850,800,750,700,650,600,550,500)
EXPECTED = {"IP1": 168, "SP1": 7, "SP2": 7}
MAX_GAP_M = 1500


def valid(v):
    return type(v) in (float, int) and math.isfinite(v)


def bracket(row, target):
    """Pressure-only temperature interpolation, no surface height inference."""
    unknown = {"state": "UNKNOWN", "temperature_c": None}
    p = row.get("sp")
    if not valid(p) or not 55000 < p <= 110000 or not valid(target):
        return {**unknown, "reason": "SURFACE_OR_TARGET_SUPPORT"}
    levels = row.get("levels", {})
    points = []
    for hpa in LEVELS:
        if hpa >= p / 100:
            continue
        v = levels.get(hpa, {})
        z, t = v.get("z"), v.get("t")
        if not valid(z) or not valid(t) or not 180 < t < 330:
            return {**unknown, "reason": "MISSING_ABOVE_SURFACE_LEVEL", "level_hpa": hpa}
        points.append((z / 9.80665, t, hpa))
    if len(points) < 2 or any(b[0] <= a[0] for a, b in zip(points, points[1:])):
        return {**unknown, "reason": "INVALID_VERTICAL_ORDER"}
    info = {"lowest_level_m": points[0][0], "highest_level_m": points[-1][0]}
    if not points[0][0] <= target <= points[-1][0]:
        return {**unknown, **info, "reason": "OUTSIDE_PRESSURE_SUPPORT"}
    for a, b in zip(points, points[1:]):
        if not a[0] <= target <= b[0]:
            continue
        gap = b[0] - a[0]
        if target == a[0] or target == b[0]:
            x = a if target == a[0] else b
            return {"state": "EXPERIMENTAL", **info, "temperature_c": x[1]-273.15,
                    "bracket_hpa": [x[2], x[2]], "gap_m": 0}
        if gap > MAX_GAP_M:
            return {**unknown, **info, "reason": "GAP_EXCEEDS_1500_M", "gap_m": gap}
        w = (target-a[0])/gap
        return {"state": "EXPERIMENTAL", **info, "temperature_c": a[1]+w*(b[1]-a[1])-273.15,
                "bracket_hpa": [a[2], b[2]], "gap_m": gap}
    raise AssertionError("unreachable bracket")


def decode(path,package,rows):
    import eccodes as e
    inventory={};selected=0
    with path.open("rb") as f:
        while True:
            start=f.tell()
            gid=e.codes_grib_new_from_file(f)
            if gid is None:break
            try:
                short=e.codes_get(gid,"shortName")
                leveltype=e.codes_get(gid,"typeOfLevel")
                level=e.codes_get(gid,"level")
                ident=(short,leveltype,level)
                inventory[str(ident)]=inventory.get(str(ident),0)+1
                if package=="IP1":
                    if short not in ("t","z") or leveltype!="isobaricInhPa" or level not in LEVELS:continue
                    key=short;pressure=level
                elif short in ("sp","pres") and leveltype=="surface" and level==0:
                    key="sp";pressure=None
                elif short in ("2t","t2m","t") and leveltype=="heightAboveGround" and level==2:
                    key="t2m";pressure=None
                else:continue
                if e.codes_get(gid,"stepType")!="instant":continue
                lead=e.codes_get(gid,"endStep")
                if type(lead) is not int or not 0<=lead<=6:raise ValueError("lead mismatch")
                valid_at=INIT+timedelta(hours=lead)
                if (e.codes_get(gid,"centre")!="lfpw" or e.codes_get(gid,"dataDate")!=20261220 or
                        e.codes_get(gid,"dataTime")!=600 or e.codes_get(gid,"validityDate")!=int(valid_at.strftime("%Y%m%d")) or
                        e.codes_get(gid,"validityTime")!=int(valid_at.strftime("%H%M")) or
                        e.codes_get(gid,"stepUnits")!=1 or e.codes_get(gid,"gridType")!="regular_ll" or
                        any(abs(e.codes_get(gid,k)-.025)>1e-8 for k in ("iDirectionIncrementInDegrees","jDirectionIncrementInDegrees"))):
                    raise ValueError("native metadata mismatch")
                unit=e.codes_get(gid,"units").replace(" ","")
                if unit not in ({"t":{"K"},"t2m":{"K"},"z":{"m**2s**-2","m2s-2","m^2s^-2"},"sp":{"Pa"}}[key]):
                    raise ValueError("unit mismatch")
                field_sha=sha256(e.codes_get_message(gid)).hexdigest()
                selected+=1
                for name,(lat,lon) in POINTS.items():
                    pt=e.codes_grib_find_nearest(gid,lat,lon)[0]
                    cell=(round(float(pt["lat"]),6),round((float(pt["lon"])+180)%360-180,6))
                    if abs(cell[0]-lat)>.012501 or abs(cell[1]-lon)>.012501:raise ValueError("unexpected native cell")
                    v=float(pt["value"])
                    if not valid(v) or abs(v)>=1e8:raise ValueError("invalid native value")
                    row=rows.setdefault((name,lead),{"cell":cell,"levels":{},"sources":[]})
                    if row["cell"]!=cell:raise ValueError("profile cells differ")
                    dst=row if pressure is None else row["levels"].setdefault(pressure,{})
                    if key in dst:raise ValueError("duplicate native field")
                    dst[key]=v
                    row["sources"].append({"field":key,"pressure_hpa":pressure,"field_sha256":field_sha,"offset":start})
            finally:e.codes_release(gid)
    return {"selected_fields":selected,"inventory":inventory}




def replay(out, download=download_original):
    rows, packages = {}, {}
    out.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for aid, pin in PINS.items():
            raw = download(aid)
            verified = verify(raw, pin)
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                for name, identity in verified.items():
                    package = name.split(".")[0]
                    path = folder / name
                    with archive.open(name) as source, path.open("xb") as target:
                        while block := source.read(1024**2):
                            target.write(block)
                    result = decode(path, package, rows)
                    if result["selected_fields"] != EXPECTED[package]:
                        raise ValueError("unexpected selected field count")
                    packages[package] = {**identity, "artifact_id": aid,
                                         "zip_sha256": pin["sha"], "selected_fields": result["selected_fields"]}
                    path.unlink()
            del raw
    if set(packages) != set(EXPECTED) or set(rows) != {(s,l) for s in STATIONS for l in range(7)}:
        raise ValueError("incomplete exact station inventory")
    records = []
    for (station, lead), row in sorted(rows.items()):
        s = STATIONS[station]
        m2 = bracket(row, s["elevation_m"]+2)
        records.append({"station": station, "target": s, "target_height_m": s["elevation_m"]+2,
                        "native_cell": row["cell"], "lead_h": lead,
                        "valid_utc": (INIT+timedelta(hours=lead)).isoformat(),
                        "temperature_raw_c": row["t2m"]-273.15 if valid(row.get("t2m")) else None,
                        "temperature_fixed_c": None, "temperature_vertical": m2,
                        "surface_pressure_pa": row["sp"], "source_fields": row["sources"],
                        "wet_bulb_c": None})
    report = {"schema": "arome-xema-native-m2/1", "cycle": INIT.isoformat(),
              "grid_degrees": .025, "source": "pinned GitHub acquisition originals",
              "packages": packages, "records": records, "expected": 28,
              "supported": sum(r["temperature_vertical"]["state"]=="EXPERIMENTAL" for r in records),
              "max_gap_m": MAX_GAP_M, "retrospective": True, "calibrated": False,
              "matched_observations": 0, "ledger_eligible": False,
              "note": "Station-coordinate nearest cells, pressure-only M2 temperature. M1 unavailable without native surface height; no Tw without humidity. Different cycle from prospective RC4."}
    raw = json.dumps(report, sort_keys=True, allow_nan=False, indent=2)+"\n"
    (out/"receipt.json").write_text(raw, encoding="utf-8")
    print(json.dumps({"supported": report["supported"], "expected": 28,
                      "receipt_sha256": sha256(raw.encode()).hexdigest(), "calibrated": False}))
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    replay(p.parse_args().out)
