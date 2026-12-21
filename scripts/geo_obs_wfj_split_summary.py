"""Aggregate only complete, phase-preserving matched WFJ runs."""
import json
import math
from pathlib import Path
from geo_obs_wfj_split_grid import CASES
from geo_obs_spatial_operator import canonical, sha


def summary(root):
    q = {}
    profiles = set()
    for case in CASES:
        path = root/(case+".json")
        if not path.exists():
            continue
        row = json.loads(path.read_text())
        if row.pop("sha256_receipt") != sha(canonical(row)) or row["case"] != case:
            raise ValueError("receipt mismatch")
        profiles.add(row["profile"])
        if row["eligible"] is True:
            q[case] = math.fsum(row["runoff_mm_by_domain"])
    if len(profiles) > 1:
        raise ValueError("profile mismatch")
    out = {"promotion": False, "eligible_mm": q}
    for n in ("34", "51"):
        keys = ["BASE", "THERM_"+n, "HYD_"+n, "FULL_"+n]
        if all(k in q for k in keys):
            b, t, h, f = (q[k] for k in keys)
            out[n] = dict(thermal_mm=t-b, hydraulic_mm=h-b, interaction_mm=f-t-h+b)
        else:
            out[n] = "UNKNOWN"
    return out


if __name__ == "__main__":
    print(json.dumps(summary(Path("receipts")), allow_nan=False))
