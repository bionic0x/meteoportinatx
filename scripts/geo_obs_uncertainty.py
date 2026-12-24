#!/usr/bin/env python3
"""Separate uncertainty components of the optical snow streams, from versioned receipts only.

Three things are measured and never added together: what missing data leaves undetermined,
how much the result moves between acquisitions, and how a stated radiometric error would
propagate to NDSI. None of them is accuracy: there is no independent snow truth here."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path

import geo_obs_mask_archive_audit as mask
from geo_obs_frozen_receipts import FROZEN
from geo_obs_spatial_operator import canonical, number, sha

DATA = Path(__file__).resolve().parents[1] / "docs/datos/geo-obs"
SOURCES = "uncertainty-sources-20261224.json"
EVIDENCE = "alpha-evidence-sensitivity-20261220.json"
CROSSWALK = "catalogue-geometry-crosswalk-20261224.json"
IDENTITY = "catalogue-crosswalk-audit-20261219.json"
REPORT = DATA / "uncertainty-optical-snow-20261224.json"
# Hypothetical green reflectances of the scenario table; they are not observations.
GREEN = (0.2, 0.4, 0.8)
CORRELATIONS = (-1, 0, 1)


def missing_bounds(observed, unknown, total):
    """[observed/total, (observed+unknown)/total]; None without support."""
    if not all(number(v) and v >= 0 for v in (observed, unknown, total)):
        raise ValueError("invalid support")
    if observed + unknown > total * (1 + 1e-9):
        raise ValueError("support exceeds total")
    return [observed / total, min(1.0, (observed + unknown) / total)] if total else None


def acquisition_range(values):
    """Range over acquisitions. The unit is the acquisition, never the pixel; no interval of
    confidence is derived. None marks an acquisition without support and is counted, not zeroed."""
    seen = [v for v in values.values() if v is not None]
    return {"unit": "acquisition", "acquisitions": len(values), "with_support": len(seen),
            "min": min(seen) if len(seen) > 1 else None, "max": max(seen) if len(seen) > 1 else None,
            "confidence_interval": None}


def ndsi(green, swir):
    return (green - swir) / (green + swir) if green + swir > 0 else None


def band_sigma(reflectance, params):
    return params["slope"] * reflectance + params["offset"]


def ndsi_radiometric(green, swir, green_params, swir_params):
    """First order propagation for each assumed band correlation, plus the exact corner range
    (green down with SWIR up, and the reverse). None if any reflectance or band parameter is missing."""
    if None in (green, swir, green_params, swir_params) or ndsi(green, swir) is None:
        return None
    ug, us = band_sigma(green, green_params), band_sigma(swir, swir_params)
    dg, ds = 2 * swir / (green + swir) ** 2, -2 * green / (green + swir) ** 2
    sigma = {str(r): math.sqrt(max(0.0, (dg * ug) ** 2 + (ds * us) ** 2 + 2 * r * dg * ds * ug * us))
             for r in CORRELATIONS}
    return {"ndsi": ndsi(green, swir), "u_green": ug, "u_swir": us, "u_ndsi_by_correlation": sigma,
            "corner_range": [ndsi(max(0.0, green - ug), swir + us), ndsi(green + ug, max(0.0, swir - us))]}


def fsc_stream(frozen):
    """Six site and date receipts. la-molina and masella share a product, and both tiles of a day
    belong to the same satellite pass, so there are two acquisitions, not six."""
    cases, by_site = [], defaultdict(dict)
    for pin in mask.PINS:
        raw = (frozen / f"{pin[0]}.zip").read_bytes()
        r = mask.inspect(raw, pin)
        total, row = r["domain_area_m2"], {"site": r["site"], "acquisition": r["date"], "artifact": pin[0]}
        for level in ("qa03", "qa01"):
            valid = r[f"{level}_area_m2"]
            # OG = min(TOC / (1 - TCD), 1) >= TOC, so the correction lies in [0, 100] points.
            known = math.fsum(s[f"joint_{level}_area_m2"] * s[f"og_minus_toc_pp_{level}"] / 100
                              for s in r["strata"] if s[f"joint_{level}_area_m2"])
            row[level] = {
                "observed_support": min(1.0, valid / total),
                "station_mean_fsc_undetermined_width_pp": max(0.0, 100 * (total - valid) / total),
                "canopy_correction_on_support_pp": 100 * known / valid if valid else None,
                "canopy_correction_bounds_pp": [100 * b for b in missing_bounds(known, max(0.0, total - valid), total)]}
        cases.append(row)
        by_site[r["site"]][r["date"]] = row
    return {
        "cases": cases,
        "acquisition_range_by_site": {site: {
            f"{level}_{key}": acquisition_range({d: x[level][key] for d, x in dates.items()})
            for level in ("qa03", "qa01") for key in ("observed_support", "canopy_correction_on_support_pp")}
            for site, dates in sorted(by_site.items())},
        "station_mean_fsc": None,
        "unknown": ["The receipts hold valid areas and the OG minus TOC difference, not the mean FSC: only the "
                    "width left undetermined by missing data is known, not where the mean lies.",
                    "Error of the FSC value: the provider states it is high and has not published a figure.",
                    "Two acquisitions eight days apart mix real change and measurement; they cannot be separated."]}


def scl_stream(evidence):
    e = evidence["evidence_refs"]["scene_acquisition_sensitivity"]
    if [sum(g[i] for g in e["groups"].values()) for i in range(6)] != [
            e["combined"][k] for k in e["group_order"]] or len(e["groups"]) != e["acquisitions"]:
        raise ValueError("acquisition groups do not close")
    rows = {}
    for name, (tp, fp, fn, tn, support, excluded) in sorted(e["groups"].items()):
        if tp + fp + fn + tn != support:
            raise ValueError("confusion does not close")
        n = support + excluded
        rows[name] = {"cells": n, "unknown_cells": excluded,
                      "scl_snow_fraction_bounds": missing_bounds(tp + fn, excluded, n),
                      "disagreement_bounds": missing_bounds(fp + fn, excluded, n),
                      "scl_snow_fraction_on_support": (tp + fn) / support if support else None,
                      "disagreement_on_support": (fp + fn) / support if support else None}
    c = e["combined"]
    total = c["support"] + c["excluded"]
    return {
        "acquisitions": rows,
        "pooled": {"cells": total, "unknown_cells": c["excluded"],
                   "scl_snow_fraction_bounds": missing_bounds(c["tp"] + c["fn"], c["excluded"], total),
                   "disagreement_bounds": missing_bounds(c["fp"] + c["fn"], c["excluded"], total)},
        "acquisition_range": {k: acquisition_range({a: r[k] for a, r in rows.items()})
                              for k in ("scl_snow_fraction_on_support", "disagreement_on_support")},
        "unknown": ["Disagreement compares SCL class 11 with the dilated SNW mask of the same product: it is internal "
                    "consistency, not error against real snow.",
                    "Acquisitions differ in place, season and processing baseline; the range mixes all of them."]}


def ndsi_stream(evidence, sources):
    qa = evidence["evidence_refs"]["native_qa"]
    march = evidence["evidence_refs"]["march_b11_recovery"]["statistics"]
    bands = sources["band_uncertainty"]
    values = {"class_threshold": 0.4, "march_TP_median": march["TP"]["NDSI_median"],
              "march_FN_median": march["FN"]["NDSI_median"]}
    fits = {k: v for k, v in sources["all_band_fits_s2c"].items() if isinstance(v, dict)}
    scenarios = []
    for source, p in [*sorted(fits.items()), ("mission requirement", sources["requirement"])]:
        for label, value in values.items():
            for green in GREEN:
                scenarios.append({"parameters": source, "ndsi_case": label, "assumed_green": green,
                                  **ndsi_radiometric(green, green * (1 - value) / (1 + value), p, p)})
    return {
        "pilot_2026-12-15": {
            "cells": qa["joint_cells"], "ndsi_ge_0_4_bounds":
                missing_bounds(qa["ndsi_ge_0_4"], 0, qa["joint_cells"])},
        # Reflectances of the observed cells are not versioned and the official report prints no band figure.
        "radiometric_observed": ndsi_radiometric(None, None, bands["B03"], bands["B11"]),
        "radiometric_scenarios": {
            "status": "SCENARIO_NOT_OBSERVATION",
            "assumption": "The same all-band fit applied to B03 and B11, on assumed green reflectances, over snow, "
                          "where the report has no reference site.", "rows": scenarios},
        "acquisition_range": None,
        "unknown": [bands["reason"],
                    "Correlation between B03 and B11 errors is not published; -1, 0 and 1 are shown, none is chosen.",
                    "The two NDSI acquisitions use different cells and selections, so no range between them is given.",
                    "How many cells would cross 0.4 needs the private pixels, which are not versioned."]}


def stac_stream(crosswalk, identity):
    if sha(canonical({k: v for k, v in crosswalk.items() if k != "sha256_receipt"})) != crosswalk["sha256_receipt"]:
        raise ValueError("crosswalk receipt")
    rows, n = crosswalk["rows"], crosswalk["expected"]
    if len(rows) != n:
        raise ValueError("crosswalk cohort")
    out = {}
    for kind in ("beta", "legacy"):
        fields = {"geometry": [r["stac"][kind]["geometry"]["status"] for r in rows]}
        for edge in ("start", "end"):
            fields[f"time_{edge}"] = [r["stac"][kind]["time"][edge]["status"] for r in rows]
        out[kind] = {k: {"products": n, "compared": sum(not s.startswith("MISSING") for s in v),
                         "equal_fraction_bounds": missing_bounds(v.count("EQUAL_WITHIN_TOLERANCE"),
                                                                 sum(s.startswith("MISSING") for s in v), n)}
                     for k, v in fields.items()}
        out[kind]["catalogue_status"] = sorted({r["stac"][kind]["status"] for r in rows})
    return {"tolerance": crosswalk["tolerance"], "stac_against_odata": out,
            "earlier_identity": {"receipt_sha256": identity["receipt_sha256"], "products": identity["cohort"],
                                 "beta_exact": identity["beta_exact"],
                                 "nominal_time_equal": identity["beta_nominal_time_equal"]},
            "unknown": ["Footprint agreement between STAC and OData: the public catalogue returned none of the products "
                        "and the beta catalogue could not be reached from this session."]}


def rounded(value):
    """Nine decimals: far below any meaning here, and stable between Python versions."""
    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [rounded(v) for v in value]
    return round(value, 9) if isinstance(value, float) else value


def build(data=DATA, frozen=FROZEN):
    raw = {name: (data / name).read_bytes() for name in (SOURCES, EVIDENCE, CROSSWALK, IDENTITY)}
    docs = {k: json.loads(v) for k, v in raw.items()}
    sources = docs[SOURCES]
    streams = {"FSC_TCD_CLD_QA": fsc_stream(frozen), "SCL_NATIVE": scl_stream(docs[EVIDENCE]),
               "NDSI": ndsi_stream(docs[EVIDENCE], sources),
               "STAC_METADATA": stac_stream(docs[CROSSWALK], docs[IDENTITY])}
    for name, row in streams.items():
        row.update(combined_uncertainty=None, accuracy=None,
                   external_reference_not_transferred=sources["external_reference_not_transferred"].get(name, []))
    report = {"schema": "geo-obs-optical-snow-uncertainty/0.1", "snapshot": "20261224",
              "operational": False, "ledger_eligible": False, "physical_validation": False,
              "components_summed": False,
              "inputs_sha256": {**{k: sha(v) for k, v in raw.items()},
                                **{f"{p[0]}.zip": p[2] for p in mask.PINS}},
              "documents": sources["documents"], "streams": rounded(streams)}
    report["sha256_receipt"] = sha(canonical(report))
    return report


def render(report):
    return json.dumps(report, indent=1, ensure_ascii=False, allow_nan=False) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true", help="regenerate and compare with the versioned report")
    g.add_argument("--out", type=Path)
    a = p.parse_args()
    text = render(build())
    if a.check:
        if REPORT.read_text(encoding="utf-8") != text:
            print("Uncertainty report differs from its versioned inputs")
            return 1
        print("Uncertainty report matches its versioned inputs")
        return 0
    with a.out.open("x", encoding="utf-8") as f:
        f.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
