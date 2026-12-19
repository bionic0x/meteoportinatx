"""RC4 M2/M3 common-support forecast-only candidate assembly, not an acquisition."""
import hashlib
import json
from datetime import timedelta

import alp_rc4 as rc
import alp_rc4_cold_pool as cold
import alp_rc4_wind_prepare as wind
from alp_microclimate import column, interpolate
from alp_rc4_glo30_reconstruct import EXPECTED_SHA256

CONFIG = {"M2": {"tpi_radius_m": 1000, "coefficient_k_per_100m": 1.0},
          "M3": {"tpi_radius_m": 5000, "coefficient_k_per_100m": 1.0},
          "combine": "alternative_not_additive", "kernel": "alp_rc4_cold_pool/1",
          "support": "same_two_hourly_endpoints"}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def reviewed_terrain(report_raw, expected_report_sha, review_raw, expected_review_sha,
                     station_id, captured_utc):
    """Check independent receipt bytes and exact reported descriptors; do not attest signer."""
    if digest(report_raw) != expected_report_sha or digest(review_raw) != expected_review_sha:
        raise ValueError("terrain report/review digest mismatch")
    report, review = json.loads(report_raw), json.loads(review_raw)
    if (report.get("schema") != "alp-rc4-exact-station-grid/1"
            or report.get("source_sha256") != EXPECTED_SHA256
            or report.get("crs") != "EPSG:32631" or report.get("pixel_m") != 30
            or report.get("operational") is not False):
        raise ValueError("unexpected terrain report")
    station = rc.STATIONS[station_id]
    row = report["stations"][station_id]
    check = row["nested_window_check"]
    if (row["station"] != station or check.get("state") != "PASS"
            or check.get("n") != 4489 or not rc.finite(check.get("max_cell_difference_m"))
            or not 0 <= check["max_cell_difference_m"] <= 1e-8
            or not rc.finite(row.get("dem_z_m"))
            or abs(row["dem_z_m"]-station["elevation_m"]) > 50):
        raise ValueError("terrain geometry requires review")
    if (review.get("schema") != "alp-rc4-sx-station-review/1"
            or review.get("review_state") != "APPROVED_FOR_EXPERIMENT"
            or review.get("report_sha256") != expected_report_sha
            or review.get("station_id") != station_id or review.get("station") != station
            or not isinstance(review.get("reviewer"), str) or not review["reviewer"].strip()
            or rc.utc(review["reviewed_utc"]) > rc.utc(captured_utc)
            or review.get("sx_deg") != row.get("sx_deg")
            or review.get("tpi_1000m_m") != row["tpi_m"]["1000"]
            or review.get("tpi_5000m_m") != row["tpi_m"]["5000"]
            or not all(rc.finite(review.get(k)) for k in ("tpi_1000m_m","tpi_5000m_m"))):
        raise ValueError("review missing, late or inconsistent")
    return review


def assemble(raw, station_id, model, cycle_utc, captured_utc, expected_source_sha,
             report_raw, expected_report_sha, review_raw, expected_review_sha):
    """Generate frozen candidate periods. Publication/metadata attestation remains external."""
    review = reviewed_terrain(report_raw, expected_report_sha, review_raw,
                              expected_review_sha, station_id, captured_utc)
    prepared = wind.prepare(raw, station_id, model, cycle_utc, captured_utc,
                            expected_source_sha, review_raw)
    station = rc.STATIONS[station_id]
    row = json.loads(raw)
    cap = rc.utc(captured_utc)
    cycle = rc.utc(cycle_utc)
    winds = {r["valid_utc"]: r for r in prepared["values"]}
    values = []
    for i, t in enumerate(rc.utc(s, True) for s in row["hourly"]["time"]):
        if not cap < t <= cap+timedelta(days=3):
            continue
        raw_t, raw_tw = rc.surface(row, model, i)
        fixed = raw_t-.0065*(station["elevation_m"]-row["elevation"]) if rc.finite(raw_t) else None
        dyn = interpolate(column(row, model, i), station["elevation_m"]+2)
        ep = {"valid_utc": t.isoformat(), "raw_t_c": raw_t, "fixed_t_c": fixed,
              "vertical_t_c": dyn["t_c"] if dyn else None,
              "vertical_state": "VALID" if dyn else "UNKNOWN",
              "vertical_td_c": dyn["td_c"] if dyn else None,
              "vertical_p_hpa": dyn["p_hpa"] if dyn else None,
              "forecast_asset_wind_ms": winds[t.isoformat()]["estimated_asset_wind_ms"]}
        values.append((ep, raw_tw, dyn["tw_c"] if dyn else None))
    periods = []
    for a,b in zip(values, values[1:]):
        if rc.utc(b[0]["valid_utc"])-rc.utc(a[0]["valid_utc"]) != rc.HOUR:
            raise ValueError("noncontiguous endpoints")
        base = {"schema": "alp-rc4-cold-pool-input/1", "model": model,
                "station": station_id, "cycle_utc": cycle.isoformat(),
                "captured_utc": cap.isoformat(), "lat": station["lat"], "lon": station["lon"],
                "source_sha256": expected_source_sha, "terrain_sha256": expected_review_sha,
                "wind_source_sha256": expected_source_sha, "endpoints": [a[0], b[0]]}
        local = cold.freeze({**base, "tpi_m": review["tpi_1000m_m"]})
        valley = cold.freeze({**base, "tpi_m": review["tpi_5000m_m"]})
        rec = {"valid_from": local["valid_from"], "valid_to": local["valid_to"],
               "M2": local, "M3_kernel": valley, "common_temperature": None,
               "common_model_tw": None, "state": "UNKNOWN"}
        if local["state"] == valley["state"] == "SHADOW_CANDIDATE":
            v = local["temperature_variants"]
            rec["state"] = "SHADOW_CANDIDATE"
            rec["common_temperature"] = {k:v[k] for k in ("raw","fixed","vertical")}
            rec["common_temperature"].update(M2=v["cold_pool"],
                M3=valley["temperature_variants"]["cold_pool"])
            if (local["wet_bulb_sensitivity"] is not None
                    and valley["wet_bulb_sensitivity"] is not None
                    and all(rc.finite(t) for t in (a[1],b[1],a[2],b[2]))):
                rec["common_model_tw"] = {"raw": (a[1]+b[1])/2,
                    "vertical": (a[2]+b[2])/2,
                    "M2": local["wet_bulb_sensitivity"]["cold_pool"],
                    "M3": valley["wet_bulb_sensitivity"]["cold_pool"]}
        periods.append(rec)
    return {"schema": "alp-rc4-multiscale-shadow/1", "config": CONFIG,
            "config_sha256": cold.sha(CONFIG), "station": station_id, "model": model,
            "cycle_utc": cycle.isoformat(), "captured_utc": cap.isoformat(),
            "source_sha256": expected_source_sha, "terrain_report_sha256": expected_report_sha,
            "terrain_review_sha256": expected_review_sha, "periods": periods,
            "n_periods": len(periods),
            "n_common_temperature": sum(r["common_temperature"] is not None for r in periods),
            "n_common_model_tw": sum(r["common_model_tw"] is not None for r in periods),
            "publication_attested": False, "terrain_review_attested": False,
            "pressure_reference_verified": False, "skill_verified": False, "operational": False}
