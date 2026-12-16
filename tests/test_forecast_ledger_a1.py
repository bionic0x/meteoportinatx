"""A1.1 structural contract, no synthetic claim of predictive skill."""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import forecast_ledger as fl  # noqa: E402
import ledger_campaign as campaign  # noqa: E402

UTC = timezone.utc
HASH = "a" * 64


class A1Contract(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.now = datetime(2026, 12, 17, 10, tzinfo=UTC)
        self.ledger = fl.Ledger(self.root / "private", clock=lambda: self.now)
        self.t0 = self.now + timedelta(hours=2)

    def fc(self, **kw):
        base = dict(event_id="test-day", domain="pirineo", site_id="mf-test", station_id="mf-test",
                    lat=42.5, lon=2.0, variable="temperature_c", unit="C", source_id="synthetic",
                    source_license="SYNTHETIC", dataset_sha256=HASH, config_sha256=HASH, code_sha256=HASH,
                    campaign_id="a1-burn-in", station_manifest_sha256=HASH, station_version="v1",
                    station_alt_m=1800, aggregation="INSTANT", sample_at=fl._iso(self.t0),
                    source_window_spec_id="t-instant", episode_policy_id="v1",
                    acquired_at=fl._iso(self.now-timedelta(minutes=2)),
                    issued_at=fl._iso(self.now-timedelta(minutes=1)),
                    provider_run_at=fl._iso(self.now-timedelta(hours=4)), provider_run_id="run-test",
                    provider_available_at=fl._iso(self.now-timedelta(hours=1)), run_provenance="VERIFIED",
                    provider="synthetic", model="model", family="nwp", mode="amount", prediction=-2,
                    baseline=False, valid_from=fl._iso(self.t0), valid_to=fl._iso(self.t0+timedelta(hours=1)),
                    forecast_group_id="test-group", prediction_variant="RAW_PROVIDER_GRID",
                    model_orography_m=1400, model_grid_lat=42.5, model_grid_lon=2.0,
                    grid_distance_km=0, delta_z_m=400, vertical_reference="test-datum",
                    correction_id=None, parent_forecast_id=None, reference_id=None, reference_cutoff_at=None)
        return {**base, **kw}

    def obs(self, **kw):
        return {**dict(event_id="test-day", domain="pirineo", site_id="mf-test", station_id="mf-test",
                       lat=42.5, lon=2.0, variable="temperature_c", unit="C",
                       source_id="meteo-france-base-horaire", source_license="SYNTHETIC",
                       dataset_sha256=HASH, campaign_id="a1-burn-in", station_manifest_sha256=HASH,
                       station_version="v1", station_alt_m=1800, aggregation="INSTANT",
                       sample_at=fl._iso(self.t0), source_window_spec_id="t-instant", episode_policy_id="v1",
                       acquired_at=fl._iso(self.now), observed_from=fl._iso(self.t0),
                       observed_to=fl._iso(self.t0+timedelta(hours=1)), value=-3,
                       qc="INSTRUMENT_QC_PASS", source_type="instrument", source_qc_code="1",
                       qc_policy_id="mf-v1", source_published_at=None, source_timestamp=fl._iso(self.t0),
                       measurement_type="DIRECT"), **kw}

    def test_variant_identity_and_immutable_replay(self):
        f = self.fc()
        raw = self.ledger.add("forecast", f, schema=2)
        op = self.ledger.add("forecast", self.fc(prediction_variant="SYSTEM_OPERATIONAL",
                             prediction=-3, correction_id="orography-v1",
                             parent_forecast_id=raw["id"]), schema=2)
        self.assertNotEqual(raw["id"], op["id"])
        self.assertEqual(raw["status"], "PROSPECTIVE")
        self.assertTrue(self.ledger.add("forecast", f, schema=2)["replay"])
        with self.assertRaises(fl.ConflictError):
            self.ledger.add("forecast", self.fc(prediction=4), schema=2)
        records = [r for _, r in self.ledger.records()]
        self.assertTrue(all(r["data"]["delta_z_m"] == 400 for r in records))
        self.assertTrue(self.ledger.verify()["ok"])

    def test_run_unknown_is_explicit_and_never_fabricated(self):
        self.ledger.add("forecast", self.fc(provider_run_at=None, provider_run_id=None,
                         run_provenance="UNKNOWN"), schema=2)
        for kw in (dict(run_provenance="UNKNOWN"), dict(provider_run_at=None),
                   dict(provider_run_at=fl._iso(self.now)), dict(provider_available_at=fl._iso(self.now))):
            with self.subTest(kw=kw), self.assertRaises(fl.ValidationError):
                self.ledger.add("forecast", self.fc(**kw), schema=2)

    def test_physical_contract_and_baseline_cutoff(self):
        for kw in (dict(delta_z_m=0), dict(grid_distance_km=8), dict(model_grid_lat=None),
                   dict(aggregation="MEAN"), dict(sample_at=None), dict(unit="K"),
                   dict(site_id="poi"), dict(domain="portinatx"), dict(prediction_variant="SYSTEM_OPERATIONAL"),
                   dict(reference_cutoff_at=fl._iso(self.t0))):
            with self.subTest(kw=kw), self.assertRaises(fl.ValidationError):
                self.ledger.add("forecast", self.fc(**kw), schema=2)
        reference = dict(prediction_variant="BASELINE_PERSISTENCE", baseline=True,
                         provider_run_at=None, provider_run_id=None, run_provenance="NOT_APPLICABLE",
                         model_orography_m=None, model_grid_lat=None, model_grid_lon=None,
                         grid_distance_km=None, delta_z_m=None, vertical_reference="UNKNOWN",
                         reference_id="observed-ref", reference_cutoff_at=fl._iso(self.now-timedelta(hours=1)))
        self.ledger.add("forecast", self.fc(**reference), schema=2)

    def test_qc_and_no_legacy_scoring_or_campaign(self):
        f = self.ledger.add("forecast", self.fc(), schema=2)
        self.ledger.append_journal("OK", [f["id"]])
        self.now = self.t0 + timedelta(hours=2)
        for kw in (dict(source_qc_code="9"), dict(source_qc_code=None), dict(measurement_type="DERIVED"),
                   dict(aggregation="MEAN")):
            with self.subTest(kw=kw), self.assertRaises(fl.ValidationError):
                self.ledger.add("observation", self.obs(**kw), schema=2)
        o = self.ledger.add("observation", self.obs(), schema=2)
        self.ledger.append_journal("OK", [o["id"]])
        pairs, excluded = self.ledger.pairs()
        self.assertEqual(pairs, [])
        self.assertEqual(excluded["A1_PENDING_MATCHING_CONTRACT"], 1)
        self.assertEqual(campaign.campaign_status(self.ledger)["estado"], "A1_PENDING_GATES")

    def test_bundle_and_legacy_bytes_preserved(self):
        legacy_fields = {k: v for k, v in self.fc().items() if k in fl.FORECAST_FIELDS}
        legacy = self.ledger.add("forecast", legacy_fields)
        path = self.root / "private" / "local" / "forecast" / (legacy["id"]+".json")
        before = path.read_bytes()
        new = self.ledger.add("forecast", self.fc(), schema=2)
        self.assertNotEqual(legacy["id"], new["id"])
        self.assertEqual(path.read_bytes(), before)
        bundle = self.root / "bundle.json"
        self.ledger.export(bundle)
        self.assertEqual(json.loads(bundle.read_text())["schema"], 2)
        other = fl.Ledger(self.root / "other", clock=lambda: self.now)
        self.assertEqual(other.import_bundle(bundle)["imported_unattested"], 2)
        self.assertEqual(other.score()["n_pairs"], 0)
        self.assertEqual({r["schema"] for _, r in other.records()}, {1, 2})


if __name__ == "__main__":
    unittest.main()
