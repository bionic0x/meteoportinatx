"""Read-only, pinned GEO05 hourly replay; missing fields remain UNKNOWN."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile

import arome_wcs_geo05_native_adapter as native
from alp_radiation_preserve import download_original

PARENT = (17451386309, 123750, "7a27c26b10f3d7562472f2ee2f6760fa906877546db020ec5cae314daad86236", "fbd38a971cca1ee571f70cc2237b7f87a0618e2d49ce96bdb91f019b8d30e7ef")
MISSING = {("001", "t2", native.CYCLE, 5), ("001", "wind", native.CYCLE, 4)}
EXPECTED = {("001", f, native.CYCLE, l) for l in range(1, 7) for f in ("t2", "tw2", "rh2")} | {("001", "wind", native.CYCLE, l) for l in range(7)} | {("001", f, c, 0) for c in native.CYCLES[:2] for f in ("t2", "tw2", "rh2", "wind")}

def capture(pin, expected):
    aid, size, digest, receipt_digest = pin
    raw = download_original(aid)
    if len(raw) != size or sha256(raw).hexdigest() != digest:
        raise ValueError("archive identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(z.namelist()) != len(set(z.namelist())):
            raise ValueError("ZIP identity")
        b = z.read("receipt.json")
        if sha256(b).hexdigest() != receipt_digest:
            raise ValueError("receipt identity")
        d = json.loads(b)
        if d["bbox_lonlat"] != list(native.BBOX) or d["expected"] != len(expected):
            raise ValueError("subset identity")
        found, fields = set(), {}
        for r in d["rows"]:
            k = (r["grid"], r["field"], r["cycle"], r["lead_h"])
            if k not in expected or k in found:
                raise ValueError("field roster")
            found.add(k)
            h = 10 if k[1] == "wind" else 2
            if r["height_m"] != h or r["url"] != native.url(k[0], k[1], h, k[3], k[2]):
                raise ValueError("request identity")
            if r["state"] != "GRIB_CAPTURED":
                continue
            b = z.read(r["file"])
            if len(b) != r["bytes"] or sha256(b).hexdigest() != r["sha256"]:
                raise ValueError("message identity")
            fields[k] = native.decode(b, k[0], k[1], h, k[3], k[2])
        if found != expected or len(fields) != d["captured"]:
            raise ValueError("receipt incomplete")
    return fields

def sample(fields, coords, idx, candidate, cid, grid, cycle, lead, terrain):
    selected = {}
    for key in ("t2", "tw2", "rh2", "wind"):
        x = fields.get((grid, key, cycle, lead))
        if x is not None and x["coords"] != coords:
            raise ValueError("different cell support")
        selected[key] = x
    values = {k: v["values"][idx] if v is not None else None for k, v in selected.items()}
    if all(selected[k] is not None for k in ("t2", "tw2", "rh2")):
        q = native.qc(values["t2"], values["tw2"], values["rh2"], *(selected[k]["step"] for k in ("t2", "tw2", "rh2")))
    else:
        q = {"state": "UNKNOWN", "tw_qc_k": None, "rh_qc": None, "reason": "MISSING_NATIVE_FIELD"}
    return {"candidate": cid, "grid": grid, "cycle": cycle, "lead_h": lead, "cell": coords[idx],
            "distance_m": native.distance((candidate["lat"], candidate["lon"]), coords[idx]),
            "terrain_m": terrain, "candidate_z_m": candidate["z_m"],
            "t_c": values["t2"] - 273.15 if values["t2"] is not None else None,
            "tw_c": values["tw2"] - 273.15 if values["tw2"] is not None else None,
            "rh_raw": values["rh2"], "wind_ms": values["wind"], "qc": q,
            "local_gun_forcing_verified": False}

def replay(retry=None, final_t2=None):
    f = native.capture(native.TRANS, True)
    p = capture(PARENT, EXPECTED)
    if set(p) != EXPECTED - MISSING:
        raise ValueError("parent coverage changed")
    if retry:
        add = capture(retry, MISSING)
        if set(add) & set(p):
            raise ValueError("duplicate successful field")
        p.update(add)
    if final_t2:
        if set(p) != EXPECTED - {("001", "t2", native.CYCLE, 5)}:
            raise ValueError("retry coverage mismatch")
        add = capture(final_t2, {("001", "t2", native.CYCLE, 5)})
        if set(add) & set(p):
            raise ValueError("duplicate final field")
        p.update(add)
        if set(p) != EXPECTED:
            raise ValueError("complete roster required")
    f.update(p)
    rows, scenarios = [], []
    candidates = native.candidates()
    for grid, cycle, leads in [("001", native.CYCLE, range(7)), ("0025", native.CYCLE, (0,))] + [("001", c, (0,)) for c in native.CYCLES[:2]]:
        terrain = f[grid, "terrain", native.CYCLE, 0]
        coords = terrain["coords"]
        for cid, c in sorted(candidates.items()):
            i = min(range(len(coords)), key=lambda j: native.distance((c["lat"], c["lon"]), coords[j]))
            seq = [sample(f, coords, i, c, cid, grid, cycle, lead, terrain["values"][i] if cycle == native.CYCLE else None) for lead in leads]
            rows.extend(seq)
            if len(seq) == 7:
                # A missing input is not a forecast of zero production. The fixture
                # is evaluated only on complete, consecutive sampled intervals.
                gates = [{"threshold_c": t, "wind_limit_ms": w, "states": [native.screen_pair(a, b, t, w) for a, b in zip(seq, seq[1:])]} for t in native.THRESHOLDS for w in native.WIND_LIMITS]
                for gate in gates:
                    gate["resource_result"] = None if "UNKNOWN" in gate["states"] else native.scenario(seq, gate["threshold_c"], gate["wind_limit_ms"])
                scenarios.append({"candidate": cid, "gates": gates})
    return {"schema": "geo05-hourly-partial/1", "source_fields": len(f), "missing": sorted(EXPECTED - set(p)),
            "records": rows, "scenarios": scenarios, "operational": False, "actual_production": None,
            "calibrated": False, "independent_episodes_verified": False}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--retry", nargs=4)
    parser.add_argument("--complete", action="store_true")
    a = parser.parse_args()
    retry = (int(a.retry[0]), int(a.retry[1]), *a.retry[2:]) if a.retry else None
    if a.complete and retry:
        parser.error("--complete uses fixed original receipts")
    if a.complete:
        retry = (17452064772, 4495, "47c4417133248143f17eded993506ec721763d6856c6ee6bf71e09a97c40054c", "968a27f46a7c67d09bc41cb5d141e05307ab259105798912e33cd78cb35f3b1a")
        final = (17455441196, 5414, "4718ae3fb9539337c98348d6ce3d42689902f3685a0f78db11bfadc718c460d0", "9b2c192deb2317c4878758c5c37f9b1a2dc7d5b8d7c342764c1a6c349fabddf7")
    else:
        final = None
    d = replay(retry, final)
    a.out.write_text(json.dumps(d, sort_keys=True, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"fields": d["source_fields"], "missing": d["missing"], "records": len(d["records"]), "candidates": len(d["scenarios"])}))
