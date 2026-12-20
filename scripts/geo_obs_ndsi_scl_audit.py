#!/usr/bin/env python3
"""Frozen aggregate audit and optional private raw replay; SCL is not truth."""
import argparse
import hashlib
import json
import math
from pathlib import Path

SOURCE = Path("docs/datos/geo-obs/openeo-s2-grandvalira-output-audit-20261219.json")
SOURCE_BLOB = "27a02fea251b7e0509f851e51d74cd7d38ce5c78"
THRESHOLDS = (0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6)
CONTRAST_ZIP = "7a0315af7081908a45c84c65c3c8741631398ac332b9c17d6323b30ebfdf22a0"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(doc):
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def aggregate(raw):
    blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    if blob != SOURCE_BLOB:
        raise ValueError("original aggregate receipt changed")
    source = json.loads(raw)
    d = source["diagnostic_summary"]
    q = d["raw_normalized_difference_20m"]
    n, snow, high, both = d["SCL_20m_cells"], d["SCL_counts"]["11"], q["ge_0_4_cells"], q["scl11_ge_0_4_cells"]
    if n != 100 or sum(d["SCL_counts"].values()) != n or not 0 <= both <= min(snow, high) or snow+high-both>n:
        raise ValueError("invalid original cross-counts")
    cells = dict(both=both, scl_only=snow-both, ndsi_only=high-both, neither=n-snow-high+both)
    return {"schema": "geo-obs-ndsi-scl-disagreement/0.1", "status": "ARCHIVED_AGGREGATE_NOT_NEW_REPLAY",
            "ledger_eligible": False, "qa_audited": False, "physical_validation": False,
            "source_git_blob": blob, "source_receipt_bytes_sha256": sha(raw),
            "native_contrast_zip_sha256": CONTRAST_ZIP, "native_contrast_run": 50520100322,
            "threshold": 0.4, "cells_20m": n, "cross_counts": cells,
            "agreement_fraction": (cells["both"]+cells["neither"])/n,
            "jaccard": both/(snow+high-both) if snow+high-both else None,
            "scl11_below_threshold": snow-both, "scl11_below_threshold_fraction": (snow-both)/snow,
            "archived_ndsi_mean": q["mean"], "archived_ndsi_median": q["median"],
            "archived_ndsi_mean_by_scl": q["mean_by_scl"], "archived_ndsi_ge_0_4_cells": high,
            "scope": "Algebraic audit of frozen counts; same scale cancels in BOA ratio. SCL is not ground truth.",
            "hypotheses_not_tested": ["TOA multi-band SCL vs BOA single-index rule", "mixed pixels/canopy",
              "terrain illumination and shadows", "classification/spectral grid effects", "wet/dirty or aged snow"],
            "next_raw_controls": ["verify all hashes and exact grid", "fixed threshold sweep with no selection",
              "compare native 20m B03 and L1C TOA on exact product", "SNW/CLD and solar geometry",
              "independent snow observation on common support"]}


def replay(raw, nc, contrast):
    result = aggregate(raw)
    from geo_obs_ndsi_pilot import audit
    rr = audit(nc, contrast, thresholds=THRESHOLDS)
    d = rr["diagnostic"]
    current = next(x for x in d["scl_agreement_sensitivity"] if x["threshold"] == .4)
    if (d["metrics"]["cells"] != result["cells_20m"] or
        any(current[k] != v for k,v in result["cross_counts"].items()) or
        not math.isclose(d["metrics"]["mean"], result["archived_ndsi_mean"], rel_tol=0, abs_tol=1e-10) or
        not math.isclose(d["metrics"]["median"], result["archived_ndsi_median"], rel_tol=0, abs_tol=1e-10)):
        raise ValueError("raw replay disagrees with original aggregate; preserve originals and investigate")
    result.update(status="PINNED_RAW_REPLAY_AGREES", raw_replay=rr)
    return result


def self_test():
    import numpy as np
    from geo_obs_ndsi_pilot import calculate
    r = aggregate(SOURCE.read_bytes())
    assert r["cross_counts"] == {"both":3,"scl_only":31,"ndsi_only":0,"neither":66}
    assert math.isclose(r["jaccard"], 3/34)
    g = np.full((20,20),6000); b = np.full((20,20),2000); s = np.full((20,20),11)
    x = calculate(g,b,s,thresholds=(.4,.6))["scl_agreement_sensitivity"]
    assert x[0]["both"]==100 and x[1]["scl_only"]==100
    try:
        aggregate(SOURCE.read_bytes()+b" ")
    except ValueError:
        pass
    else:
        raise AssertionError("altered aggregate accepted")
    print("Frozen aggregate and fixed threshold agreement regression PASS")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--nc", type=Path)
    p.add_argument("--contrast", type=Path)
    p.add_argument("--out", type=Path)
    a=p.parse_args()
    if a.self_test:
        self_test()
        return 0
    if not a.out or bool(a.nc)!=bool(a.contrast):
        p.error("--out and either both original private inputs or neither")
    raw=SOURCE.read_bytes()
    result=replay(raw,a.nc,a.contrast) if a.nc else aggregate(raw)
    result["sha256_receipt"]=sha(canonical(result))
    with a.out.open("x", encoding="utf-8") as f:
        json.dump(result,f,indent=2,allow_nan=False)
        f.write("\n")
    print(result["status"],result["cross_counts"])
    return 0


if __name__=="__main__":
    raise SystemExit(main())
