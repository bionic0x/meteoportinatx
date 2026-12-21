"""Read-only native provider inventory. File presence is not live availability."""
import argparse
import json
from pathlib import Path

PROVIDERS = {
    "cds": ("candidate", ["scripts/copernicus_native.py", "scripts/geo07_cds.py",
                          "scripts/era5_700_sondeo.py"]),
    "nasa": ("catalogue_only_verified_in_inventory", ["scripts/geo_obs_satellite_catalogue.py"]),
    "eumetsat": ("owner_local_and_hourly_candidate", ["scripts/geo_obs_li_acquire.py",
                                                     "scripts/geo_obs_li_hourly.py"]),
    "aemet": ("existing_core_requires_audit", ["src/weather_core.py", "src/nowcast.py"]),
    "xema": ("existing_capture_requires_audit", ["scripts/alp_xema.py",
                                                "scripts/alp_xema_station_profile.py"]),
    "meteofrance": ("existing_observations_require_audit", ["src/meteo_france_obs.py",
                                                          "scripts/probe_meteofrance.py"]),
    "cmems": ("native_probes_require_audit", ["scripts/geo_obs_cmems_catalogue_probe.py",
                                              "scripts/geo_obs_cmems_sst_probe.py"]),
    "cdse": ("native_probes_require_audit", ["scripts/geo_obs_s3_preflight.py",
                                             "scripts/geo_obs_sar_acquisition_probe.py"]),
    "ign_ideib_igme": ("external_originals_pending", []),
}


def inventory(root):
    root = Path(root)
    return {name: {"integration": state, "entrypoints": {
        path: (root / path).is_file() for path in paths},
        "credential_status": "UNKNOWN", "live_status": "UNKNOWN",
        "readback_status": "UNKNOWN", "operational": False}
        for name, (state, paths) in PROVIDERS.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    result = inventory(Path(__file__).resolve().parents[1])
    args.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
