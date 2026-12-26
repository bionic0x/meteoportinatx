"""Independent ERA5-Land semantic audit; no operational promotion."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
import math
import os
from pathlib import Path
import tempfile
import zipfile

import copernicus_native as cds

UTC = timezone.utc
ROOT = "1D7toYWSe_ta-45Y8OCv1SN2RvDLopO1w"
BUNDLE = "ALICE_OWNER_ORIGINALS_COMPLETE.zip"
PARAMS = dict(zip(cds.VARIABLES, (168,167,235,139,170,183,236,198,39,40,41,42,169,175,228251,205,9,8,182,165,166,134,228)))
TEMPERATURE = {168,167,235,139,170,183,236}
WATER = {198,228251,205,9,8,182,228}
ACC = {169,175,228251,205,9,8,182,228}
# Preserve encoded provider identity; physical aliases are applied only in downstream research.
PARAMS.update(zip(cds.EVAPORATION_COMPONENTS, (228100, 228101, 228102, 228103)))
WATER.update((228100, 228101, 228102, 228103))
ACC.update((228100, 228101, 228102, 228103))
SOIL = {39,40,41,42}
MAX_ZIP = 16 * 1024**2
DOCUMENTATION = "https://confluence.ecmwf.int/spaces/CKB/pages/140385202/ERA5-Land%2Bdata%2Bdocumentation"


def unit_ok(param, unit):
    unit = unit.strip()
    if param in TEMPERATURE:
        return unit == "K"
    if param in WATER:
        return unit in ("m", "m of water equivalent")
    if param in SOIL:
        return unit in ("m**3 m**-3", "m3 m-3", "m^3 m^-3", "m3/m3", "m**3/m**3", "1")
    if param in (169,175):
        return unit in ("J m**-2", "J m-2", "J m^-2", "J/m2")
    if param in (165,166):
        return unit in ("m s**-1", "m s-1", "m s^-1", "m/s")
    return param == 134 and unit == "Pa"


def instant(date, time):
    return datetime.strptime(f"{int(date):08d}{int(time):04d}", "%Y%m%d%H%M").replace(tzinfo=UTC)


def expected(req):
    q = cds.canonical(req)
    if q["area"] != [39.5,1.0,38.7,2.0] or not set(q["variable"]) <= PARAMS.keys():
        raise ValueError("outside audited Alice contract")
    times = {datetime.fromisoformat(f"{q['year'][0]}-{q['month'][0]}-{d}T{h}").replace(tzinfo=UTC)
             for d in q["day"] for h in q["time"]}
    return {(t, PARAMS[p]) for t in times for p in q["variable"]}


def grid():
    return {(round(39.5-i*.1,6), round(1+j*.1,6)) for i in range(9) for j in range(11)}


def support(ref, valid, start, end, kind, param):
    # Compare ecCodes support against documented product support, not inferred payload semantics.
    if kind != ("accum" if param in ACC else "instant"):
        return "STEP_TYPE_CONFLICT"
    if ref + timedelta(hours=end) != valid or end < start:
        return "VALIDITY_CONFLICT"
    if param not in ACC:
        return "INSTANT" if start == end else "INSTANT_SUPPORT_CONFLICT"
    midnight = valid.replace(hour=0,minute=0,second=0,microsecond=0)
    if midnight == valid:
        midnight -= timedelta(days=1)
    return "DOCUMENTED_ACCUMULATION" if ref + timedelta(hours=start) == midnight else "ACCUMULATION_HEADER_CONFLICT"


def decode_records(raw):
    import eccodes as ec
    with tempfile.TemporaryFile() as f:
        f.write(raw)
        f.seek(0)
        while True:
            gid = ec.codes_grib_new_from_file(f)
            if gid is None:
                break
            try:
                if ec.codes_get(gid,"edition") != 1 or ec.codes_get(gid,"stepUnits") != 1:
                    raise ValueError("unsupported edition or time unit")
                key = lambda name: ec.codes_get(gid,name)
                coords = [(round(float(a),6),round(float(b)%360,6))
                          for a,b in zip(ec.codes_get_array(gid,"latitudes"),ec.codes_get_array(gid,"longitudes"))]
                values = ec.codes_get_values(gid)
                bitmap = ec.codes_get_array(gid,"bitmap") if key("bitmapPresent") else [1]*len(coords)
                if len(coords) != len(values) or len(coords) != len(bitmap):
                    raise ValueError("grid/value mismatch")
                yield {"param":int(key("paramId")), "unit":key("units"),
                       "ref":instant(key("dataDate"),key("dataTime")),
                       "valid":instant(key("validityDate"),key("validityTime")),
                       "start":int(key("startStep")), "end":int(key("endStep")),
                       "kind":key("stepType"), "coords":coords,
                       "packing_error":float(key("packingError")),
                       "land":{c:float(v) for c,v,m in zip(coords,values,bitmap) if m}}
            finally:
                ec.codes_release(gid)


def audit_records(records, req, progress=None):
    progress = progress if progress is not None else {}
    wanted = expected(req)
    seen, units, supports = set(), Counter(), Counter()
    base_land = None
    tp = {}
    for r in records:
        progress["stage"] = "FIELD_CONTRACT"
        progress["field_index"] = len(seen) + 1
        param, valid = r["param"],r["valid"]
        k = (valid,param)
        if k not in wanted or k in seen:
            raise ValueError("unexpected or duplicate parameter/time")
        seen.add(k)
        if len(r["coords"]) != 99 or set(r["coords"]) != grid():
            raise ValueError("grid mismatch")
        land = set(r["land"])
        if not land or not land <= grid():
            raise ValueError("no valid land points")
        if base_land is None:
            base_land = land
        if base_land != land or any(not math.isfinite(v) for v in r["land"].values()):
            raise ValueError("mask changed or non-finite values")
        units[(param,r["unit"],unit_ok(param,r["unit"]))] += 1
        supports[(param,support(r["ref"],valid,r["start"],r["end"],r["kind"],param))] += 1
        if param in TEMPERATURE and any(not 180 <= v <= 350 for v in r["land"].values()):
            raise ValueError("temperature outside Kelvin sanity range")
        if param in SOIL and any(not 0 <= v <= 1 for v in r["land"].values()):
            raise ValueError("volumetric water outside physical range")
        if param == 228:
            tp[valid] = r["land"]
    progress["stage"] = "FIELD_COMPLETENESS"
    if seen != wanted:
        raise ValueError("missing parameter/time")
    unit_conflicts = sum(n for (_,_,ok),n in units.items() if not ok)
    support_conflicts = sum(n for (_,s),n in supports.items() if s.endswith("CONFLICT"))
    # Diagnostics only: never replace original values or clip negative increments.
    days = 0
    negatives, min_increment = 0, 0.
    for t in sorted(tp):
        if t.hour != 1:
            continue
        times = [t+timedelta(hours=i) for i in range(24)]
        if any(x not in tp for x in times):
            continue
        days += 1
        for c in sorted(base_land):
            last = 0.
            for x in times:
                value = tp[x][c]*1000.
                inc = value-last
                negatives += int(inc<0)
                min_increment = min(min_increment,inc)
                last = value
    return {"state":"HEADER_OR_UNIT_CONFLICT" if unit_conflicts or support_conflicts else "SEMANTIC_METADATA_CHECKED",
            "fields":len(seen),"land_points":len(base_land or ()),
            "unit_conflicts":unit_conflicts,"support_conflicts":support_conflicts,
            "units":[[p,u,ok,n] for (p,u,ok),n in sorted(units.items())],
            "support":[[p,s,n] for (p,s),n in sorted(supports.items())],
            "complete_tp_days_within_block":days,"negative_tp_differences":negatives,
            "minimum_tp_difference_mm":min_increment if not unit_conflicts else None,
            "native_coverage_verified":True,"operational":False,"ledger_eligible":False,
            "documentation":DOCUMENTATION}


def audit(raw, req, progress=None):
    if cds.grib_count(raw) != cds.count(req):
        raise ValueError("GRIB count mismatch")
    return audit_records(decode_records(raw), req, progress)


def audit_bundle(raw, progress=None):
    progress = progress if progress is not None else {}
    progress["stage"] = "BUNDLE_INVENTORY"
    if not 0 < len(raw) <= MAX_ZIP:
        raise ValueError("bundle size")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = z.namelist()
        if len(names) != 27 or len(set(names)) != 27 or sum(i.file_size for i in z.infolist()) > MAX_ZIP:
            raise ValueError("invalid bounded inventory")
        if z.testzip() is not None:
            raise ValueError("ZIP CRC")
        candidates = sorted(n.removesuffix(".grib.bin") for n in names if n.endswith(".grib.bin"))
        if len(candidates) != 9:
            raise ValueError("nine originals required")
        if set(names) != {stem + suffix for stem in candidates for suffix in
                          (".grib.bin", ".receipt.json", ".grib.sha256.bin")}:
            raise ValueError("unexpected archive inventory")
        accepted = {cds.request_id(q) for q in cds.plan("alice")}
        seen = set()
        results = []
        for stem in candidates:
            if not stem.startswith("ALICE_ERA5L_") or "/" in stem or "\\" in stem:
                raise ValueError("unexpected name")
            progress["stage"] = "ORIGINAL_IDENTITY"
            progress["block_index"] = len(results) + 1
            rec = json.loads(z.read(stem+".receipt.json"))
            original = z.read(stem+".grib.bin")
            side = z.read(stem+".grib.sha256.bin").decode().split()[0]
            digest = hashlib.sha256(original).hexdigest()
            q = rec["request"]
            rid = cds.request_id(q)
            if (rec["dataset"] != cds.DATASET or rid not in accepted or rid in seen
                    or digest != rec["sha256"] or digest != side or len(original) != rec["bytes"]
                    or cds.grib_count(original) != rec["grib_messages"]):
                raise ValueError("original identity or digest")
            seen.add(rid)
            progress["stage"] = "ECCODES_DECODE"
            result = audit(original,q,progress)
            results.append({"block":stem,**result})
        if seen != accepted or sum(x["fields"] for x in results) != 71760:
            raise ValueError("complete canonical inventory required")
        return {"schema":"alice-eccodes-audit/1","blocks":results,"total_fields":sum(x["fields"] for x in results),
                "operational":False,"ledger_eligible":False,"acquisition_performed":False}


# Only fixed diagnostic codes are public; never echo exceptions from OAuth or HTTP.
def read_private_bundle(store, progress):
    progress["stage"] = "DRIVE_LOOKUP"
    from cds_owner_import import locate_bundle
    name, meta = locate_bundle(store)
    if meta is None:
        progress["reason"] = "BUNDLE_NOT_VISIBLE"
        raise ValueError("bundle unavailable")
    if not 0 < meta["size"] <= MAX_ZIP:
        progress["reason"] = "BUNDLE_SIZE_INVALID"
        raise ValueError("bundle unavailable")
    if not meta.get("sha256"):
        progress["reason"] = "DRIVE_CHECKSUM_UNAVAILABLE"
        raise ValueError("bundle integrity")
    progress["stage"] = "DRIVE_DOWNLOAD"
    raw = store.get(name)
    if len(raw) != meta["size"] or cds.digest(raw) != meta["sha256"]:
        progress["reason"] = "BUNDLE_INTEGRITY_MISMATCH"
        raise ValueError("bundle integrity")
    progress["stage"] = "BUNDLE_VERIFIED"
    return raw


def temporal_shadow(raw):
    """Strict owner archive contract; no alteration of raw audit or operational gate."""
    from cds_owner_import import inspect_bundle
    from cds_temporal import collect, increments, precipitation_qc
    records = inspect_bundle(raw)
    if len(records) != 9 or sum(cds.count(r[1]) for r in records) != 71760:
        raise ValueError("complete owner inventory required")
    source_fingerprint = hashlib.sha256("\n".join(sorted(cds.digest(r[2]) for r in records)).encode("ascii")).hexdigest()
    if source_fingerprint != "b91c8e8681fdcf9fbfedc2e458978725302b0b3e818881c179f282b814c211a7":
        raise ValueError("unapproved shadow source identity")
    cycles, _, cells = collect(r for _, _, data, _, _ in records for r in decode_records(data))
    available, missing, qc = Counter(), Counter(), Counter()
    negative, outside, redistributed = 0, 0, 0.
    for (_, param, _), fields in cycles.items():
        values = increments(fields)
        available[param] += sum(x is not None for x in values.values())
        missing[param] += sum(x is None for x in values.values())
        if param == 228:
            outcome = precipitation_qc(fields)
            qc[outcome["state"]] += 1
            negative += outcome["negative_count"]
            outside += outcome["outside_bound"]
            redistributed += outcome["redistributed_m"]
    return {"state":"DOCUMENTED_SEMANTICS_RESEARCH_ONLY",
            "source_sha256":[cds.digest(r[2]) for r in records],
            "land_points":len(cells),"available_cell_values":dict(available),
            "missing_cell_values":dict(missing),"qc_cycle_cells":dict(qc),
            "tp_negative":negative,"tp_outside_packing":outside,
            "tp_redistributed_m":redistributed,
            "operational":False,"physical_validation":False,"ledger_eligible":False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--bundle",type=Path)
    parser.add_argument("--drive",action="store_true")
    parser.add_argument("--temporal-shadow",action="store_true",help="local research-only derived summary")
    args = parser.parse_args()
    if args.temporal_shadow and args.drive:
        parser.error("temporal shadow is local only")
    if bool(args.bundle) == args.drive:
        parser.error("choose exactly one input")
    args.out.parent.mkdir(parents=True,exist_ok=True)
    progress = {"stage": "AUTHORIZED_CONTEXT_CHECK"}
    try:
        if args.drive:
            if (os.getenv("GITHUB_REPOSITORY") != "bionic0x/meteoportinatx"
                    or os.getenv("GITHUB_REF") != "refs/heads/release/0.8.0-dev"
                    or os.getenv("GITHUB_EVENT_NAME") not in ("push","workflow_dispatch")
                    or os.getenv("GDRIVE_FOLDER_ID") != ROOT):
                progress["reason"] = "AUTHORIZED_CONTEXT_MISMATCH"
                raise ValueError("authorized private readback only")
            from archive_store import GDriveStore
            progress["stage"] = "DRIVE_STORE_INIT"
            store = GDriveStore()
            raw = read_private_bundle(store, progress)
        else:
            progress["stage"] = "LOCAL_BUNDLE_READ"
            if not 0 < args.bundle.stat().st_size <= MAX_ZIP:
                raise ValueError("bundle size")
            raw = args.bundle.read_bytes()
        progress["stage"] = "BUNDLE_INVENTORY"
        result = audit_bundle(raw, progress)
        if args.temporal_shadow:
            if any(x["unit_conflicts"] for x in result["blocks"]):
                raise ValueError("unit conflict prevents temporal shadow")
            result["temporal_shadow"] = temporal_shadow(raw)
        result["state"] = "AUDIT_COMPLETE_CONFLICTS_PRESERVED" if any(
            x["state"]=="HEADER_OR_UNIT_CONFLICT" for x in result["blocks"]) else "AUDIT_COMPLETE"
    except Exception as exc:
        result = {"state":"UNKNOWN","error_type":type(exc).__name__,"diagnostic":progress,"operational":False}
    args.out.write_bytes(cds.encode(result))
    print(result["state"])
    return int(result["state"]=="UNKNOWN")


if __name__=="__main__":
    raise SystemExit(main())
