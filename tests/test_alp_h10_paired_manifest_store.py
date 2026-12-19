import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from alp_h10_paired_manifest_store import preserve_batch, restore_batch, PREFIX
from alp_validation import archive, canonical
from archive_store import LocalStore


class TrackingStore(LocalStore):
    def __init__(self, root):
        super().__init__(root)
        self.writes = []
        self.corrupt_dependency_readback = False

    def put(self, rel, data):
        self.writes.append(rel)
        return super().put(rel, data)

    def get(self, rel):
        data = super().get(rel)
        if self.corrupt_dependency_readback and "/objects/" in rel:
            return b"corrupt"
        return data


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "local"
        self.store = TrackingStore(Path(self.tmp.name) / "backend")
        self.issue = datetime(2026, 12, 17, tzinfo=timezone.utc)
        self.support = {"sample_id": "sample-a", "footprint_id": "plot-a",
                        "lat": 42.5, "lon": 2., "elevation_m": 2200.}
        self.forcing = {"schema": "alp-paired-swe-forcing/1", "basis": "conditional",
                        "domain": "test", "piste_id": "p", "event_id": "e",
                        "provider": "fixture", "model": "fixture", "support": self.support,
                        "issued_at": self.issue.isoformat(),
                        "cycle_at": (self.issue-timedelta(hours=6)).isoformat(),
                        "acquired_at": (self.issue+timedelta(minutes=1)).isoformat(),
                        "hours": [{"valid_at": (self.issue+timedelta(hours=i)).isoformat(),
                                   "air_c": -5., "tw_c": -5., "dewpoint_c": -5.,
                                   "pressure_hpa": 800., "wind_ms": 0., "sw_w_m2": 0.,
                                   "lw_w_m2": 290., "snow_mm": 1., "rain_mm": 0.}
                                  for i in range(1, 73)]}
        self.obs = {"schema": "alp-snow-observations/1", "records": [
            {"piste_id": "p", "kind": "instrumental", "qc": "PASS",
             "representativeness": "direct_piste_sample", "source": "synthetic fixture",
             "observation_id": "initial", "depth_cm": 25., "solid_density_kg_m3": 400.,
             "liquid_mm": 0., "depth_uncertainty_cm": 1., "density_uncertainty_kg_m3": 10.,
             "liquid_uncertainty_mm": 0., "support": copy.deepcopy(self.support),
             "bulk_temperature_c": -5., "bulk_temperature_kind": "instrumental",
             "observed_at": self.issue.isoformat(), "available_at": self.issue.isoformat()}]}
        self.config = {"schema": "alp-paired-swe-policy/1", "leads_h": [24, 48, 72],
                       "source_file_sha256": {"fixture.py": "a"*64}}
        self.result = {"schema": "alp-paired-swe-candidates/1", "target": "swe", "unit": "mm",
                       "depth": None, "initial_observation_id": "initial",
                       "initial_swe_mm": 100., "initial_bulk_temperature_c": -5.,
                       "independent_prospective_time_verified": False, "source_authenticated": False,
                       "spatial_support_verified": False, "scientific_skill_verified": False,
                       "operational_release_ready": False,
                       **{k: self.forcing[k] for k in ("domain", "event_id", "issued_at",
                                                       "cycle_at", "acquired_at", "provider", "model", "support")},
                       "snapshots": [{"lead_h": lead, "valid_at": self.forcing["hours"][lead-1]["valid_at"],
                                      "H9": 100.+lead, "H10": 100.+lead,
                                      "mass_residual_h9": 0., "mass_residual_h10": 0.,
                                      "energy_residual_h10": 0.} for lead in (24, 48, 72)]}

    def fixture(self):
        config = archive(self.root, canonical(self.config))
        self.result["forcing_sha256"] = archive(self.root, canonical(self.forcing))
        self.result["observations_sha256"] = archive(self.root, canonical(self.obs))
        evidence = archive(self.root, canonical(self.result))
        captured = (self.issue+timedelta(minutes=5)).isoformat()
        receipts = []
        for row in self.result["snapshots"]:
            for model in ("H9", "H10"):
                record = {"domain": self.result["domain"], "event_id": self.result["event_id"],
                          "sample_id": self.support["sample_id"], "target": "swe", "unit": "mm",
                          "issued_at": self.result["issued_at"], "valid_at": row["valid_at"],
                          "captured_at": captured, "model": model, "value": row[model],
                          "evidence_sha256": evidence, "config_sha256": config}
                receipts.append(archive(self.root, canonical(
                    {"schema": "alp-snow-validation-receipt/1", "kind": "forecast", "record": record})))
        manifest = {"schema": "alp-paired-swe-freeze/1", "receipt_sha256": receipts,
                    "captured_at": captured, "support": self.support, "config_sha256": config,
                    "evidence_sha256": evidence, "forcing_sha256": self.result["forcing_sha256"],
                    "observations_sha256": self.result["observations_sha256"],
                    "independent_prospective_time_verified": False,
                    "prospective_scoring_ready": False, "operational_release_ready": False}
        return manifest, archive(self.root, canonical(manifest))

    def test_roundtrip_manifest_last(self):
        _, digest = self.fixture()
        report = preserve_batch(self.root, self.store, digest)
        self.assertEqual(report["dependency_objects"], 10)
        self.assertEqual(len(self.store.writes), 11)
        self.assertEqual(self.store.writes[-1], f"{PREFIX}/manifests/{digest}.json")
        self.assertEqual(restore_batch(self.store, digest), report)
        self.assertTrue(report["backend_readback_verified"])
        for flag in ("independent_prospective_time_verified", "runtime_recomputed",
                     "scientific_skill_verified", "prospective_scoring_ready",
                     "operational_release_ready", "spatial_support_verified"):
            self.assertFalse(report[flag])

    def test_corrupt_readback_does_not_publish_manifest(self):
        _, digest = self.fixture()
        self.store.corrupt_dependency_readback = True
        with self.assertRaisesRegex(ValueError, "readback"):
            preserve_batch(self.root, self.store, digest)
        self.assertFalse(any("/manifests/" in p for p in self.store.writes))

    def test_duplicate_receipt_fails_before_write(self):
        m, _ = self.fixture()
        m["receipt_sha256"][1] = m["receipt_sha256"][0]
        with self.assertRaisesRegex(ValueError, "six unique"):
            preserve_batch(self.root, self.store, archive(self.root, canonical(m)))
        self.assertEqual(self.store.writes, [])

    def test_reordered_receipts_rejected(self):
        m, _ = self.fixture()
        m["receipt_sha256"].reverse()
        with self.assertRaisesRegex(ValueError, "does not bind"):
            preserve_batch(self.root, self.store, archive(self.root, canonical(m)))

    def test_changed_result_with_valid_hash_rejected(self):
        m, _ = self.fixture()
        self.result["snapshots"][0]["H10"] += 1
        m["evidence_sha256"] = archive(self.root, canonical(self.result))
        with self.assertRaisesRegex(ValueError, "does not bind"):
            preserve_batch(self.root, self.store, archive(self.root, canonical(m)))

    def test_spatial_disagreement_rejected(self):
        self.obs["records"][0]["support"]["elevation_m"] += 1
        _, digest = self.fixture()
        with self.assertRaisesRegex(ValueError, "initial observation binding"):
            preserve_batch(self.root, self.store, digest)

    def test_bad_declared_closure_rejected(self):
        self.result["snapshots"][1]["energy_residual_h10"] = 1.
        _, digest = self.fixture()
        with self.assertRaisesRegex(ValueError, "conservation"):
            preserve_batch(self.root, self.store, digest)

    def test_false_authentication_claim_rejected(self):
        m, _ = self.fixture()
        m["independent_prospective_time_verified"] = True
        with self.assertRaisesRegex(ValueError, "authentication"):
            preserve_batch(self.root, self.store, archive(self.root, canonical(m)))

    def test_missing_and_corrupt_remote_dependency(self):
        m, digest = self.fixture()
        preserve_batch(self.root, self.store, digest)
        h = m["forcing_sha256"]
        path = self.store.root / f"{PREFIX}/objects/{h[:2]}/{h}"
        path.write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "dependency hash"):
            restore_batch(self.store, digest)
        path.unlink()
        with self.assertRaises(FileNotFoundError):
            restore_batch(self.store, digest)

    def test_late_declared_capture_rejected(self):
        m, _ = self.fixture()
        m["captured_at"] = (self.issue+timedelta(hours=1)).isoformat()
        with self.assertRaisesRegex(ValueError, "chronology"):
            preserve_batch(self.root, self.store, archive(self.root, canonical(m)))
