"""Conditional radiation-only replay from frozen, privately archived native GRIB evidence."""
import argparse
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import zipfile

from alp_h10_native_intervals import replay
from alp_ifs_native_decode import run as decode_ifs, ARTIFACT_SHA as IFS_SHA

GFS_SHA = "e86540525c64ba6e802871cdbb75a254bae8d910fc5c6b2111b805c006992e5e"
CYCLE = "2026-12-18T06:00:00+00:00"
CELL = [42.5, 2.0]
SCENARIOS = (
    {"id": "temperate", "ice": 100., "cold": 0., "surface_c": 0., "albedo": .65},
    {"id": "cold", "ice": 100., "cold": 1050000., "surface_c": -5., "albedo": .8},
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def stamp(lead):
    return (datetime(2026, 12, 18, 6, tzinfo=timezone.utc)+timedelta(hours=lead)).isoformat()


def frozen_receipt(path, expected):
    raw = path.read_bytes()
    if sha(raw) != expected:
        raise ValueError("archive SHA-256 mismatch")
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None or len(z.namelist()) != len(set(z.namelist())):
            raise ValueError("invalid ZIP")
        return json.loads(z.read("receipt.json"))


def gfs_pairs(path):
    r = frozen_receipt(path, GFS_SHA)
    if r.get("schema") != "alp-native-gfs-radiation/1" or r.get("model") != "GFS025" or r.get("requested_cycle") != CYCLE:
        raise ValueError("unexpected frozen GFS receipt")
    verified = set()
    with zipfile.ZipFile(path) as z:
        for lead in range(7,13):
            rec = r["leads"][str(lead)]
            raw = z.read(f"gfs-f{lead:03d}.grib2")
            if rec["sha256"] != sha(raw) or rec["bytes"] != len(raw):
                raise ValueError("GFS GRIB member mismatch")
            verified.add(rec["sha256"])
    return pair_gfs(r["hourly_rows"], verified)


def pair_gfs(rows, verified):
    groups = {}
    for row in rows:
        if (row["cycle_utc"] != CYCLE or [row["native_lat"],row["native_lon"]] != CELL
                or row["field"] not in ("DSWRF","DLWRF")):
            raise ValueError("unexpected GFS native identity")
        field = "sw" if row["field"] == "DSWRF" else "lw"
        source = row["source_sha256"]
        digests = [source] if isinstance(source,str) else source
        if not digests or any(d not in verified for d in digests):
            raise ValueError("unverified GFS GRIB source")
        key = (row["interval_start_utc"],row["interval_end_utc"])
        group = groups.setdefault(key,{})
        if field in group:
            raise ValueError("duplicate GFS field")
        group[field] = (row["mean_w_m2"],digests)
    expected = [(stamp(i-1),stamp(i)) for i in range(7,12)]
    if not all(set(groups.get(k,{})) == {"sw","lw"} for k in expected):
        raise ValueError("missing scalar GFS pair")
    # Final 17-18Z interval is intentionally excluded: solar residual is not scalar.
    return [(a,b,groups[(a,b)]) for a,b in expected]


def ifs_pairs(r):
    if r.get("schema") != "alp-ifs-native-decode/1" or r.get("artifact_sha256") != IFS_SHA or r["errors"]:
        raise ValueError("unexpected or incomplete IFS decode")
    pair = {}
    for row in r["intervals"]:
        if (row["start_lead_h"],row["end_lead_h"]) != (9,12) or row["hourly_mean"]:
            raise ValueError("unexpected IFS interval")
        name = row["field"]
        field = {"ssrd":"sw","strd":"lw"}[name]
        if field in pair:
            raise ValueError("duplicate IFS field")
        sources = [r["fields"][str(i)][name] for i in (9,12)]
        if any([s["native_lat"],s["native_lon"]] != CELL for s in sources):
            raise ValueError("IFS cell mismatch")
        if row["source_sha256"] != [s["sha256"] for s in sources]:
            raise ValueError("IFS digest mismatch")
        pair[field] = (row["mean_w_m2"],row["source_sha256"])
    if set(pair) != {"sw","lw"}:
        raise ValueError("missing IFS radiation pair")
    return [(stamp(9),stamp(12),pair)]


def scenario(model, pairs, h):
    rows = []
    for a,b,pair in pairs:
        rows.append(dict(model=model,cycle_utc=CYCLE,native_cell=CELL,start_utc=a,end_utc=b,
            radiation_basis="native_interval_mean",
            source_sha256={k:v[1] for k,v in pair.items()},
            flux=dict(sw=pair["sw"][0],lw=pair["lw"][0],surface_c=h["surface_c"],
                      albedo=h["albedo"],sensible=0.,latent=0.,ground=0.,rain_heat=0.),
            hypothesis_fields=["albedo","ground","latent","sensible","surface_c"],
            vapor_kg_m2=0.,excluded_processes=["precipitation","snowmaking","compaction"]))
    spec = dict(schema="alp-h10-native-interval-input/1",basis="conditional_scenario",
                model=model,cycle_utc=CYCLE,native_cell=CELL,
                initial_pack=dict(ice=h["ice"],liquid=0.,cold=h["cold"]),
                initial_basis="hypothesis",initial_valid_at=pairs[0][0],intervals=rows)
    result = replay(spec)
    return {"scenario_id":h["id"],"input":spec,"result":result}


def run(gfs, ifs, out):
    gp = gfs_pairs(gfs)
    with tempfile.TemporaryDirectory() as d:
        decoded = Path(d)/"ifs-decoded.json"
        decode_ifs(ifs,decoded)
        ip = ifs_pairs(json.loads(decoded.read_text()))
    results = [scenario(model,pairs,h) for model,pairs in (("GFS025",gp),("IFS025",ip)) for h in SCENARIOS]
    receipt = {"schema":"alp-h10-frozen-radiation-replay/1","operational":False,
               "radiation_native":True,"radiation_only_sensitivity":True,
               "source_archives":{"GFS025":GFS_SHA,"IFS025":IFS_SHA},
               "notice":"Different time support; not a model skill comparison. Zero nonradiative fluxes and initial snow are hypotheses, not observations.",
               "gfs_excluded_interval":[stamp(11),stamp(12)],"scenarios":results}
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(receipt,indent=2,allow_nan=False)+"\n")
    print(json.dumps({"schema":receipt["schema"],"scenarios":[{"model":s["result"]["model"],"id":s["scenario_id"],
         "hours":len(s["result"]["intervals"])*s["result"]["native_duration_seconds"]/3600,
         "totals":s["result"]["totals"],"end_pack":s["result"]["intervals"][-1]["pack"],
         "mass_residual":s["result"]["mass_residual_kg_m2"]} for s in results]}))


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--gfs",type=Path,required=True)
    p.add_argument("--ifs",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    run(a.gfs,a.ifs,a.out)
