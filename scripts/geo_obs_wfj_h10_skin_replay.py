"""Read-only replay of frozen WFJ H10 endpoints; no new model state or tuning."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import statistics
import zipfile

from geo_obs_h10_skin_shadow import CONDUCTANCE, skin

SOURCE_ZIP = "eafd4e67507e4010fe64072119374785ea2e5d0176bf366a3b87bf610df902f0"
SOURCE = "cd22c6a1bf8d4c72e8671a54bef66d0255877c155c20cbe9fffa61cbbbeaa2e0"
SPRING_ZIP = "bf53fd1540d6739a0cf6f224169ea7c0f613ea5a502b8f5542afabcf98ad113b"
LOCAL = timezone(timedelta(hours=1))
DAYS = ("2017-03-28", "2017-03-29", "2017-03-30", "2017-03-31",
        "2017-04-04", "2017-04-05")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path, pin, member):
    if path.stat().st_size > 32*1024**2:
        raise ValueError("archive limit")
    raw = path.read_bytes()
    if digest(raw) != pin:
        raise ValueError("original ZIP identity")
    with zipfile.ZipFile(path) as z:
        if len(set(z.namelist())) != len(z.namelist()) or z.testzip() is not None:
            raise ValueError("ZIP inventory/CRC")
        return z.read(member)


def source(raw):
    if digest(raw) != SOURCE:
        raise ValueError("SMET source identity")
    header, data = raw.decode("ascii").split("[DATA]\n", 1)
    fields = next(line for line in header.splitlines() if line.startswith("fields =")).split("=")[1].split()
    if "tz = +01" not in header or "Version: 7" not in header:
        raise ValueError("SMET clock/version")
    rows = {}
    counts = Counter()
    for line in data.splitlines():
        bits = line.split()
        if len(bits) != len(fields):
            raise ValueError("SMET row width")
        stamp = bits[0]
        if not stamp.startswith("2017-"):
            continue
        r = {k: None if float(v) == -999 else float(v)
             for k, v in zip(fields[1:], bits[1:])}
        v = r["LYSI"]
        counts["labels"] += 1
        if v is None:
            counts["missing"] += 1
        elif v > 0:
            counts["positive"] += 1
            if math.isclose(v/0.16, round(v/0.16), abs_tol=1e-8, rel_tol=0):
                counts["on_lattice_0_16"] += 1
            if v == 0.16:
                counts["exact_0_16"] += 1
        elif v < 0:
            counts["negative"] += 1
        if stamp[:10] in DAYS:
            if stamp in rows:
                raise ValueError("duplicate label")
            rows[stamp] = r
    return rows, dict(counts)


def scores(errors):
    if not errors:
        return None
    return {"n": len(errors), "mae_c": statistics.mean(abs(v) for v in errors),
            "rmse_c": math.sqrt(statistics.mean(v*v for v in errors)),
            "bias_c": statistics.mean(errors)}


def run(raw, replay):
    rows, counts = source(raw)
    pressure = 1013.25*(1-2.25577e-5*2540)**5.2559
    results = []
    for profile in replay["profiles"]:
        base = next(r for r in profile["runs"] if r["state"] == 0 and
                    r["mode"] == "GRAVITY" and r["dt_max"] == 30.)
        errors = {k: [] for k in ("H10_bulk", "H11_skin", "persistence",
                                  *("H10_skin_g"+str(g) for g in CONDUCTANCE))}
        phase = Counter()
        dropped = Counter()
        for x in base["points"]:
            if any(x[k] is None for k in ("h10_c", "h11_c", "obs_tss_c", "persistence_c")):
                dropped["model_or_observation_missing"] += 1
                continue
            stamp = datetime.fromisoformat(x["utc"]).astimezone(LOCAL).strftime("%Y-%m-%dT%H:%M")
            v = rows.get(stamp)
            if v is None or any(v[k] is None for k in ("TA", "RH", "VW", "ISWR", "ILWR")):
                dropped["source_missing"] += 1
                continue
            t, rh, wind, sw, lw = v["TA"]-273.15, v["RH"], v["VW"], v["ISWR"], v["ILWR"]
            if not (0 < rh <= 1 and 0 <= wind <= 80 and min(sw, lw) >= 0):
                dropped["strict_forcing_rejected"] += 1
                continue
            q = math.log(rh*math.exp(17.67*t/(t+243.5)))
            td = t if rh == 1 else 243.5*q/(17.67-q)
            met = {"air_c": t, "dewpoint_c": td, "pressure_hpa": pressure, "wind_ms": wind}
            try:
                values = [skin(x["h10_c"], met, sw, lw, g) for g in CONDUCTANCE]
            except ValueError:
                dropped["surface_domain_rejected"] += 1
                continue
            if any(v["skin_c"] is None for v in values):
                dropped["unbracketed"] += 1
                continue
            obs = x["obs_tss_c"]
            for name, key in (("H10_bulk", "h10_c"), ("H11_skin", "h11_c"),
                              ("persistence", "persistence_c")):
                errors[name].append(x[key]-obs)
            for g, v in zip(CONDUCTANCE, values):
                name = "H10_skin_g"+str(g)
                errors[name].append(v["skin_c"]-obs)
                phase[name] += v["status"] == "PHASE_LIMIT"
        results.append({"date": profile["date"], "scores": {k: scores(v) for k,v in errors.items()},
                        "phase_limit_counts": dict(phase), "dropped": dict(dropped)})
    albedo = []
    for day in DAYS:
        day_rows = [r for t,r in rows.items() if t.startswith(day)]
        admitted = [r for r in day_rows if all(r[k] is not None for k in ("ISWR","OSWR","HS"))
                    and r["ISWR"] >= 50 and 0 <= r["OSWR"] <= r["ISWR"] and r["HS"] > 5]
        albedo.append({"fixed_utc_plus_one_day": day, "accepted_labels": len(admitted),
                       "observed_flux_weighted_albedo": (
                           math.fsum(r["OSWR"] for r in admitted)/math.fsum(r["ISWR"] for r in admitted)
                           if admitted else None)})
    return {"schema": "wfj-h10-skin-replay/1", "source_sha256": SOURCE,
            "source_zip_sha256": SOURCE_ZIP, "spring_zip_sha256": SPRING_ZIP,
            "lysi_2017_quantization": counts, "albedo": albedo, "episodes": results,
            "lysi_aggregation_certified": False, "operational": False,
            "physical_validation": False, "ledger_eligible": False,
            "limitations": ["Frozen H10 dry endpoints only; strictly nonnegative raw SW, no repair.",
                            "Standard-atmosphere pressure and prescribed conductance; no tuning or feedback.",
                            "Nominal daily albedo from SW ratio, no inference at night.",
                            "Quantization does not certify 10-to-30-minute aggregation or instrument footprint."]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--spring", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    raw = read(a.source, SOURCE_ZIP, "geo-obs-wfj-followup/wfj_optimaldataset_v7.smet")
    replay = json.loads(read(a.spring, SPRING_ZIP, "wfj-spring-conditional-shadow.json"))
    with a.out.open("x") as f:
        json.dump(run(raw, replay), f, indent=2, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    main()
