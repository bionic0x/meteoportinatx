"""Matched frozen native weather replay of natural and prescribed produced snow."""
import argparse
import json
from pathlib import Path
import tempfile
import zipfile

from alp_h10_ifs72_precipitation_snow import simulate, witnesses
from alp_h10_p4_retention_sensitivity import summarize, INITIAL, DTS
from alp_h10_ifs72_private_replay import PINS, ATMOSPHERE_SHA, fresh_decode
from alp_ifs72_precipitation_partition import ARTIFACT, PIN, load
from alp_radiation_preserve import ARTIFACTS, restore_zip
from archive_store import GDriveStore
from alp_h10_ifs72_coupled_replay import endpoints, verify_atmosphere_zip
from alp_h10_ifs72_thermal_feedback import paired
from alp_ifs72_frozen_recovery import run as reconstruct
from geo05_h10_native_wetbulb_gate import replay
from alp_surface_energy import finite

GATE_ID = 17319057531
GATE_PIN = (50511290384, 23312, "dc396dd4b2482ff8eba7a77368d3ef6059dc1b67b030836ffb1d7b4c2fc5aace")
CYCLE = "2026-12-18T06:00:00Z"
CELL = [42.5, 2.]
AREA = 2000.
CAP = .05
MODE = "assume_liquid_at_0c"
CASES = {"off": (None, 0.), "tw-2-dry": (-2., 0.), "tw-2-wet": (-2., .15),
         "tw-4-dry": (-4., 0.), "tw-4-wet": (-4., .15)}


def verified_dispatches(atm, gate):
    if (gate.get("schema") != "geo05-h10-native-wetbulb-gate/1"
            or gate.get("cycle_utc") != CYCLE or gate.get("native_cell") != CELL
            or gate.get("archive_sha256") != ATMOSPHERE_SHA
            or gate.get("fresh_decoded_fields") != 125
            or gate.get("operational") is not False
            or gate.get("calibrated") is not False
            or gate.get("actual_production", "missing") is not None):
        raise ValueError("gate receipt identity differs")
    result = {}
    for tw, hours in ((-2., 34), (-4., 8)):
        fresh = replay(atm, tw, 6.)
        archived = gate["scenarios"][f"tw={tw:g};wind=6"]
        if fresh != archived or fresh["known_hours"] != 72 or fresh["sampled_eligible_hours"] != hours:
            raise ArithmeticError("fresh dispatch differs from frozen gate")
        result[tw] = fresh
    return result


def build(rad, atm, choices, dispatches):
    if len(rad) != 24 or set(atm) != set(range(0, 73, 3)) or len(choices) != 9:
        raise ValueError("complete 72-hour forcing and nine witnesses required")
    if set(dispatches) != {-2., -4.}:
        raise ValueError("both matched dispatches required")
    trials = []
    for name, witness in sorted(choices.items()):
        intervals = witness["intervals"]
        for dt in DTS:
            base = None
            for case, (tw, fraction) in CASES.items():
                dispatch = dispatches[tw] if tw is not None else None
                kw = {} if dispatch is None else dict(
                    produced_dispatch=dispatch, produced_area_m2=AREA,
                    produced_liquid_fraction=fraction, produced_temperature_c=0.)
                v = simulate(rad, atm, intervals, mode=MODE, dt=dt, cap=CAP, **INITIAL, **kw)
                stats = summarize(v, intervals, MODE)
                mass = v["totals"]["produced_mass"]
                enthalpy = v["totals"]["produced_enthalpy"]
                expected = 0. if dispatch is None else dispatch["totals"]["deposited_kg"]/AREA
                if (not all(finite(x) for x in (mass, enthalpy))
                        or abs(mass-expected)>1e-8
                        or abs(v["produced_transfer_residual_mm"])>1e-8
                        or abs(v["produced_enthalpy_transfer_residual_j_m2"])>1e-4):
                    raise ArithmeticError("produced transfer differs")
                if case == "off":
                    base = stats
                delta = stats["final_swe_mm"]-base["final_swe_mm"]
                contrast_residual = delta-mass-(stats["vapor_mm"]-base["vapor_mm"])+(stats["drain_mm"]-base["drain_mm"])
                if abs(contrast_residual)>1e-7:
                    raise ArithmeticError("matched mass contrast does not close")
                trials.append(dict(stats, trajectory=name, dt_seconds=dt, case=case,
                                   produced_mass_mm=mass, produced_enthalpy_j_m2=enthalpy,
                                   delta_swe_vs_off_mm=delta, contrast_residual_mm=contrast_residual))
    expected_keys = {(n,d,c) for n in choices for d in DTS for c in CASES}
    keys = {(x["trajectory"],x["dt_seconds"],x["case"]) for x in trials}
    if len(trials)!=90 or keys!=expected_keys:
        raise ArithmeticError("incomplete or duplicated combined matrix")
    return {"schema":"alp-h10-combined-frozen-replay/1","operational":False,"calibrated":False,
            "actual_production":None,"remaining_mass_by_origin":None,
            "cycle_utc":CYCLE,"native_cell":CELL,"initial":INITIAL,"retention_cap":CAP,
            "receiving_area_m2":AREA,"precipitation_mode":MODE,"produced_temperature_c":0.,
            "cases":CASES,"dispatch_totals":{str(k):v["totals"] for k,v in dispatches.items()},
            "trials":trials,"complete_trials":90,
            "limitations":["Hypothetical uniform receiving area, hydraulic fixture and wet fraction.",
                           "No target-depth feedback, terrain correction or source-specific retained SWE.",
                           "Non-snow assumed liquid at 0 C, not observed phase.",
                           "Single frozen cell/cycle; no observational skill or operational production claim."]}


def run(store, out):
    if ARTIFACTS[ARTIFACT] != PIN or ARTIFACTS[GATE_ID] != GATE_PIN:
        raise ValueError("archive pins differ")
    pins = {**PINS,"precipitation":ARTIFACT,"gate":GATE_ID}
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        paths = {k:root/(k+".zip") for k in pins}
        restores = [restore_zip(store,aid,paths[k]) for k,aid in pins.items()]
        atm_raw = verify_atmosphere_zip(paths["atmosphere"],ATMOSPHERE_SHA)
        count = fresh_decode(paths["atmosphere"],atm_raw)
        if count != 125:
            raise ValueError("incomplete atmosphere decode")
        atm = endpoints(json.loads(atm_raw))
        with zipfile.ZipFile(paths["gate"]) as z:
            if z.namelist() != ["receipt.json"]:
                raise ValueError("unexpected frozen gate members")
            gate = json.loads(z.read("receipt.json"))
        dispatches = verified_dispatches(atm,gate)
        rad_file = root/"radiation.json"
        reconstruct(paths["coverage"],paths["original"],rad_file,paths["selective"])
        result = build(paired(json.loads(rad_file.read_bytes())),atm,
                       witnesses(load(paths["precipitation"])),dispatches)
        result.update(restored_archives=restores, fresh_fields={"atmosphere":count,"radiation":48,"precipitation":50},
                      gate_receipt_verified=True)
    out.mkdir(parents=True,exist_ok=False)
    (out/"combined-replay.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:result[k] for k in ("complete_trials","fresh_fields","gate_receipt_verified")}))
    return result


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    run(GDriveStore(),p.parse_args().out)
