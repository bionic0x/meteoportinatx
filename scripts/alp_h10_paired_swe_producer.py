"""H10.6 paired natural-only SWE candidate producer; offline, research only."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from alp_validation import archive, canonical, sha, stamp
from alp_snowpack import PARAMS, advance as h9_advance
from alp_snowpack_observations import build as initialize
from alp_surface_energy import SIGMA, finite
from geo05_grandvalira_liquid_retention import CI, LF, advance as h10_advance, state
from geo05_grandvalira_turbulent_interval import turbulent
from geo05_wet_produced_input import deposit

LEADS = (24, 48, 72)
FIELDS = ("air_c", "tw_c", "dewpoint_c", "pressure_hpa", "wind_ms",
          "sw_w_m2", "lw_w_m2", "snow_mm", "rain_mm")
ALBEDO, CAP, COEFFICIENT, DT = .8, .05, .002, 120


def _text(x):
    return isinstance(x, str) and bool(x.strip())


def _support(s):
    if not isinstance(s, dict) or set(s) != {"sample_id", "lat", "lon", "elevation_m", "footprint_id"}:
        raise ValueError("explicit sample support required")
    if not (_text(s["sample_id"]) and _text(s["footprint_id"])
            and all(finite(s[k]) for k in ("lat", "lon", "elevation_m"))
            and -90 <= s["lat"] <= 90 and -180 <= s["lon"] <= 180):
        raise ValueError("invalid sample support")
    return s


def _hour(row, expected):
    if not isinstance(row, dict) or set(row) != {"valid_at", *FIELDS}:
        raise ValueError("missing or unexpected hourly fields")
    if stamp(row["valid_at"]) != expected or not all(finite(row[k]) for k in FIELDS):
        raise ValueError("invalid hourly support or forcing")
    t, tw, td, p, w, sw, lw, snow, rain = (row[k] for k in FIELDS)
    if not (-50 <= td <= t <= 50 and -50 <= tw <= t + .1
            and 300 <= p <= 1100 and 0 <= w <= 100
            and 0 <= sw <= 1600 and 0 <= lw <= 800 and snow >= 0 and rain >= 0):
        raise ValueError("unsupported weather")
    return t, tw, td, p, w, sw, lw, snow, rain


def configuration():
    # A reproducible policy snapshot, not an attestation of the runtime.
    names = ("alp_snowpack.py", "alp_snowpack_observations.py",
             "alp_surface_energy.py", "geo05_grandvalira_liquid_retention.py",
             "geo05_grandvalira_turbulent_interval.py", "geo05_wet_produced_input.py",
             Path(__file__).name)
    return {"schema": "alp-paired-swe-policy/1", "leads_h": list(LEADS),
            "h9_parameters": PARAMS, "h9_radiation_transmission": 1.,
            "albedo": ALBEDO, "h10_retention_total_mass_fraction": CAP,
            "h10_neutral_coefficient": COEFFICIENT, "h10_dt_s": DT,
            "h10_snow_temperature": "air_capped_at_zero",
            "h10_rain_temperature_c": 0., "ground_heat_h10_w_m2": 0.,
            "forcing": "declared_hourly_means_and_mass_totals_held_constant",
            "source_file_sha256": {n: sha(Path(__file__).with_name(n).read_bytes()) for n in names}}


def build(forcing_raw, observations_raw):
    """Use one normalized forcing bundle and one directly measured initial state.

    Input identities and times are declared, not independently authenticated.
    No NWP fetch, depth prediction, snowmaking, calibration or scoring.
    """
    s = json.loads(forcing_raw)
    if s.get("schema") != "alp-paired-swe-forcing/1" or s.get("basis") != "conditional":
        raise ValueError("explicit conditional forcing contract required")
    if not all(_text(s.get(k)) for k in ("domain", "piste_id", "event_id", "provider", "model")):
        raise ValueError("missing forcing identity")
    support = _support(s["support"])
    issue = stamp(s["issued_at"])
    cycle, acquired = stamp(s["cycle_at"]), stamp(s["acquired_at"])
    if not cycle <= issue <= acquired < issue + timedelta(hours=1):
        raise ValueError("forcing chronology outside first interval")
    hours = s["hours"]
    if not isinstance(hours, list) or len(hours) != 72:
        raise ValueError("72 complete hourly intervals required")
    weather = [_hour(row, issue + timedelta(hours=i)) for i, row in enumerate(hours, 1)]
    init = initialize(observations_raw, s["piste_id"], s["issued_at"])
    if init["state"] is None:
        raise ValueError("no aligned initial observation")
    obs = init["observation"]
    if (stamp(obs["observed_at"]) != issue or obs.get("support") != support
            or not _text(obs.get("observation_id"))):
        raise ValueError("initial observation support or time mismatch")
    ice, liquid, volume = init["state"]
    t0 = obs.get("bulk_temperature_c")
    if (not finite(t0) or not -50 <= t0 <= 0 or obs.get("bulk_temperature_kind") != "instrumental"
            or ice <= 0 or liquid != 0 or volume <= 0):
        raise ValueError("dry nonbare initial pack and measured bulk temperature required")
    initial_mass = ice + liquid
    h9 = tuple(init["state"])
    m, e = initial_mass, ice * CI * t0
    e0 = e
    totals = dict(snow=0., rain=0., vapor=0., drain=0., heat=0.,
                  vapor_adv=0., rain_enthalpy=0., natural_enthalpy=0., h9_drain=0.)
    snapshots = []
    for i, (t, tw, td, p, w, sw, lw, snow, rain) in enumerate(weather, 1):
        # H9 uses the same prescribed solid mass, not its Tw phase partition.
        h9, h9_ledger = h9_advance(h9, t, tw, snow + rain, sw * 3600 / 1e6,
                                   natural_swe_mm=snow, radiation_transmission=1.,
                                   snow_albedo=ALBEDO)
        totals["h9_drain"] += h9_ledger["runoff_mm"]
        for _ in range(3600 // DT):
            mn, en, d = deposit(m, e, natural_mass=snow * DT / 3600,
                                natural_temp=min(0., t), produced_mass=0.,
                                produced_temp=0., produced_liquid_fraction=0.)
            _, _, ts = state(mn, en)
            sensible, _, vapor = turbulent(t, td, p, w, ts, COEFFICIENT)
            q = (1 - ALBEDO) * sw + .99 * (lw - SIGMA * (ts + 273.15)**4) + sensible
            m, e, a = h10_advance(mn, en, q, vapor * DT, rain * DT / 3600, 0., CAP, DT)
            totals["snow"] += d["natural_mass"]
            totals["natural_enthalpy"] += d["natural_enthalpy"]
            for k in ("rain", "vapor", "drain", "heat", "vapor_adv", "rain_enthalpy"):
                totals[k] += a[k]
        if i in LEADS:
            h9_swe = h9[0] + h9[1]
            residual9 = initial_mass + totals["snow"] + totals["rain"] - totals["h9_drain"] - h9_swe
            residual10 = m - initial_mass - totals["snow"] - totals["rain"] - totals["vapor"] + totals["drain"]
            energy10 = e - e0 - totals["natural_enthalpy"] - totals["heat"] - totals["vapor_adv"] - totals["rain_enthalpy"] + LF * totals["drain"]
            if max(abs(residual9), abs(residual10)) > 1e-7 or abs(energy10) > 1e-4:
                raise ArithmeticError("paired ledger closure failed")
            snapshots.append({"lead_h": i, "valid_at": hours[i - 1]["valid_at"],
                              "H9": h9_swe, "H10": m, "mass_residual_h9": residual9,
                              "mass_residual_h10": residual10, "energy_residual_h10": energy10})
    return {"schema": "alp-paired-swe-candidates/1", "domain": s["domain"],
            "event_id": s["event_id"], "support": support, "issued_at": s["issued_at"],
            "cycle_at": s["cycle_at"], "acquired_at": s["acquired_at"],
            "provider": s["provider"], "model": s["model"],
            "initial_observation_id": obs["observation_id"], "initial_swe_mm": initial_mass,
            "initial_bulk_temperature_c": t0, "forcing_sha256": sha(forcing_raw),
            "observations_sha256": sha(observations_raw), "snapshots": snapshots,
            "target": "swe", "unit": "mm", "depth": None,
            "independent_prospective_time_verified": False, "source_authenticated": False,
            "spatial_support_verified": False, "scientific_skill_verified": False,
            "operational_release_ready": False}


def freeze(root, forcing_raw, observations_raw):
    """Preserve a complete candidate batch with one local capture timestamp.

    Only the final content-addressed batch manifest marks completion. Objects
    written before an error may remain unreferenced; no score is computed.
    """
    result = build(forcing_raw, observations_raw)
    policy = canonical(configuration())
    captured = datetime.now(timezone.utc)
    issue = stamp(result["issued_at"])
    if not stamp(result["acquired_at"]) <= captured < issue + timedelta(hours=1):
        raise ValueError("local freeze outside first forecast interval")
    evidence = canonical(result)
    config_hash = archive(root, policy)
    evidence_hash = archive(root, evidence)
    archive(root, forcing_raw)
    archive(root, observations_raw)
    receipts = []
    for row in result["snapshots"]:
        for model in ("H9", "H10"):
            record = {"domain": result["domain"], "sample_id": result["support"]["sample_id"],
                      "event_id": result["event_id"], "target": "swe", "unit": "mm",
                      "valid_at": row["valid_at"], "issued_at": result["issued_at"],
                      "captured_at": captured.isoformat(), "model": model, "value": row[model],
                      "evidence_sha256": evidence_hash, "config_sha256": config_hash}
            receipts.append(archive(root, canonical({"schema": "alp-snow-validation-receipt/1",
                                                     "kind": "forecast", "record": record})))
    manifest = {"schema": "alp-paired-swe-freeze/1", "receipt_sha256": receipts,
                "captured_at": captured.isoformat(), "support": result["support"],
                "config_sha256": config_hash, "evidence_sha256": evidence_hash,
                "forcing_sha256": result["forcing_sha256"],
                "observations_sha256": result["observations_sha256"],
                "independent_prospective_time_verified": False,
                "prospective_scoring_ready": False, "operational_release_ready": False}
    return {**manifest, "manifest_sha256": archive(root, canonical(manifest))}
