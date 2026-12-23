"""Synthetic control for a real H10.6 transport roundtrip; never a weather observation."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import tempfile

from alp_h10_paired_swe_producer import freeze
from alp_h10_paired_manifest_store import preserve_batch, restore_batch
from alp_surface_energy import SIGMA
from alp_validation import canonical
from archive_store import GDriveStore, LocalStore


class IsolatedStore:
    """Synthetic content may never enter the operational archive namespace."""

    def __init__(self, backend):
        self.backend = backend
        self.name = backend.name

    def put(self, rel, raw):
        return self.backend.put("pruebas/h10-paired-transport/" + rel, raw)

    def get(self, rel):
        return self.backend.get("pruebas/h10-paired-transport/" + rel)


def fixture():
    issue = datetime.now(timezone.utc) - timedelta(minutes=5)
    stamp = issue.isoformat()
    support = dict(sample_id="synthetic-transport-only", footprint_id="synthetic-test-plot",
                   lat=42.5, lon=2., elevation_m=2200.)
    forcing = dict(schema="alp-paired-swe-forcing/1", basis="conditional",
                   domain="test", piste_id="synthetic-piste", event_id="synthetic-transport",
                   provider="synthetic_fixture", model="synthetic_fixture", support=support,
                   issued_at=stamp, cycle_at=(issue-timedelta(hours=6)).isoformat(),
                   acquired_at=(issue+timedelta(minutes=1)).isoformat(),
                   hours=[dict(valid_at=(issue+timedelta(hours=i)).isoformat(),
                               air_c=-5., tw_c=-5., dewpoint_c=-5., pressure_hpa=800.,
                               wind_ms=0., sw_w_m2=0., lw_w_m2=SIGMA*268.15**4,
                               snow_mm=1., rain_mm=0.) for i in range(1, 73)])
    # Exercise the required input shape, not an actual instrumental observation.
    observations = dict(schema="alp-snow-observations/1", records=[
        dict(piste_id="synthetic-piste", kind="instrumental", qc="PASS",
             representativeness="direct_piste_sample", source="SYNTHETIC TRANSPORT TEST ONLY",
             observation_id="synthetic-initial", depth_cm=25., solid_density_kg_m3=400.,
             liquid_mm=0., depth_uncertainty_cm=1., density_uncertainty_kg_m3=10.,
             liquid_uncertainty_mm=0., support=support, bulk_temperature_c=-5.,
             bulk_temperature_kind="instrumental", observed_at=stamp, available_at=stamp)])
    return canonical(forcing), canonical(observations)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("preserve", "restore"))
    parser.add_argument("--backend", choices=("local", "gdrive"), default="local")
    parser.add_argument("--local-root", type=Path)
    parser.add_argument("--digest")
    args = parser.parse_args()
    if args.backend == "local" and args.local_root is None:
        parser.error("--local-root required for local backend")
    if args.action == "restore" and args.digest is None:
        parser.error("--digest required for restore")
    store = IsolatedStore(GDriveStore() if args.backend == "gdrive" else LocalStore(args.local_root))
    if args.action == "preserve":
        with tempfile.TemporaryDirectory() as root:
            manifest = freeze(root, *fixture())
            digest = manifest["manifest_sha256"]
            report = preserve_batch(root, store, digest)
    else:
        digest = args.digest
        report = restore_batch(store, digest)
    if report["receipts"] != 6 or report["dependency_objects"] != 10 or not report["backend_readback_verified"]:
        raise RuntimeError("incomplete synthetic transport graph")
    report.update(input_kind="SYNTHETIC_CONTROL", actual_meteorological_observations=False,
                  archive_namespace="pruebas/h10-paired-transport", action=args.action)
    print(json.dumps(report, sort_keys=True, allow_nan=False))
    if args.action == "preserve" and os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            output.write(f"digest={digest}\n")


if __name__ == "__main__":
    main()
