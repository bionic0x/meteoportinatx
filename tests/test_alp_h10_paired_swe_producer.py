import copy
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from alp_h10_paired_swe_producer import build, freeze, configuration
from alp_surface_energy import SIGMA
from alp_validation import sha


class PairedProducerTests(unittest.TestCase):
    def setUp(self):
        self.issue = datetime(2026, 12, 17, tzinfo=timezone.utc)
        self.support = dict(sample_id="sample-a", footprint_id="plot-a",
                            lat=42.5, lon=2., elevation_m=2200.)
        self.forcing = dict(schema="alp-paired-swe-forcing/1", basis="conditional",
                            domain="test", piste_id="p", event_id="e",
                            provider="fixture", model="fixture", support=self.support,
                            hours=[dict(air_c=-5., tw_c=-5., dewpoint_c=-5.,
                                        pressure_hpa=800., wind_ms=0., sw_w_m2=0.,
                                        lw_w_m2=SIGMA * (268.15**4),
                                        snow_mm=1., rain_mm=0.) for _ in range(72)])
        self.obs = dict(schema="alp-snow-observations/1", records=[
            dict(piste_id="p", kind="instrumental", qc="PASS",
                 representativeness="direct_piste_sample", source="synthetic fixture",
                 observation_id="initial", depth_cm=25., solid_density_kg_m3=400.,
                 liquid_mm=0., depth_uncertainty_cm=1., density_uncertainty_kg_m3=10.,
                 liquid_uncertainty_mm=0., support=copy.deepcopy(self.support),
                 bulk_temperature_c=-5., bulk_temperature_kind="instrumental")])
        self.set_times(self.issue)

    def set_times(self, issue):
        self.forcing.update(issued_at=issue.isoformat(), cycle_at=(issue-timedelta(hours=6)).isoformat(),
                            acquired_at=(issue+timedelta(minutes=1)).isoformat())
        for i, row in enumerate(self.forcing["hours"], 1):
            row["valid_at"] = (issue+timedelta(hours=i)).isoformat()
        self.obs["records"][0].update(observed_at=issue.isoformat(), available_at=issue.isoformat())

    def raw(self):
        return json.dumps(self.forcing).encode(), json.dumps(self.obs).encode()

    def test_matched_mass_and_exact_leads(self):
        r = build(*self.raw())
        self.assertEqual(r["initial_swe_mm"], 100.)
        self.assertEqual([x["lead_h"] for x in r["snapshots"]], [24, 48, 72])
        for x in r["snapshots"]:
            self.assertAlmostEqual(x["H9"], 100.+x["lead_h"], places=8)
            self.assertAlmostEqual(x["H10"], x["H9"], places=8)
        self.assertIsNone(r["depth"])
        self.assertFalse(r["scientific_skill_verified"])

    def test_same_support_required(self):
        self.obs["records"][0]["support"]["elevation_m"] += 1
        with self.assertRaisesRegex(ValueError, "support"):
            build(*self.raw())

    def test_future_initial_observation_rejected(self):
        self.obs["records"][0]["available_at"] = (self.issue+timedelta(minutes=1)).isoformat()
        with self.assertRaises(ValueError):
            build(*self.raw())

    def test_missing_bulk_temperature_rejected(self):
        self.obs["records"][0].pop("bulk_temperature_c")
        with self.assertRaisesRegex(ValueError, "bulk temperature"):
            build(*self.raw())

    def test_gap_rejected(self):
        self.forcing["hours"][2]["valid_at"] = self.forcing["hours"][3]["valid_at"]
        with self.assertRaisesRegex(ValueError, "hourly"):
            build(*self.raw())

    def test_missing_precip_not_zero(self):
        self.forcing["hours"][0]["rain_mm"] = None
        with self.assertRaises(ValueError):
            build(*self.raw())

    def test_freeze_future_complete_batch(self):
        self.set_times(datetime.now(timezone.utc)-timedelta(minutes=5))
        with tempfile.TemporaryDirectory() as tmp:
            r = freeze(tmp, *self.raw())
            self.assertEqual(len(set(r["receipt_sha256"])), 6)
            self.assertFalse(r["prospective_scoring_ready"])
            self.assertFalse(r["independent_prospective_time_verified"])
            for d in [r["manifest_sha256"], r["evidence_sha256"], r["config_sha256"],
                      r["forcing_sha256"], r["observations_sha256"], *r["receipt_sha256"]]:
                self.assertEqual(sha((Path(tmp)/"objects"/d[:2]/d).read_bytes()), d)

    def test_past_freeze_rejected(self):
        self.set_times(datetime.now(timezone.utc)-timedelta(hours=2))
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "freeze"):
                freeze(tmp, *self.raw())
            self.assertFalse((Path(tmp)/"objects").exists())

    def test_configuration_provenance(self):
        c = configuration()
        self.assertEqual(c["h10_dt_s"], 120)
        self.assertIn("alp_snowpack.py", c["source_file_sha256"])
