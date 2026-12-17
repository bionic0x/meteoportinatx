import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_validation import archive, verify_objects, forecast, observation, score, readiness, sha

BEFORE=datetime(2026,12,17,8,tzinfo=timezone.utc)
AFTER=datetime(2026,12,17,12,tzinfo=timezone.utc)


class TestAlpValidation(unittest.TestCase):
    def records(self):
        common={"domain":"masella","asset_id":"masella:jet","target":"lift_open","event_id":"test",
                "valid_from":"2026-12-17T09:00Z","valid_to":"2026-12-17T10:00Z",
                "evidence_sha256":sha(b"synthetic")}
        return ({**common,"model":"synthetic","issued_at":"2026-12-17T07:00Z","prediction":True},
                {**common,"source_url":"https://www.masella.com/es/infoneu","evidence_kind":"operator_explicit","value":False})

    def test_archive_idempotent_and_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            k=archive(d,b"abc")
            self.assertEqual(archive(d,b"abc"),k)
            self.assertEqual(verify_objects(d)["objects"],1)
            (Path(d)/"objects"/k[:2]/k).write_bytes(b"bad")
            with self.assertRaises(ValueError):
                verify_objects(d)

    def test_late_import(self):
        f,o=self.records()
        r=score([forecast(f,AFTER)],[observation(o,AFTER)])
        self.assertEqual(r["pairs"],0)
        self.assertEqual(r["exclusions"]["not_prospective"],1)

    def test_exact_pair(self):
        f,o=self.records()
        r=score([forecast(f,BEFORE)],[observation(o,AFTER)])
        self.assertEqual(r["pairs"],1)
        self.assertEqual(r["contingency"]["FP"],1)
        self.assertFalse(r["scientific_skill_verified"])

    def test_ambiguous(self):
        f,o=self.records()
        label=observation(o,AFTER)
        self.assertEqual(score([forecast(f,BEFORE)],[label,label])["exclusions"]["ambiguous_label"],1)

    def test_wind_cause(self):
        _,o=self.records()
        o["target"]="lift_wind_stop"
        with self.assertRaises(ValueError):
            observation(o,AFTER)

    def test_unofficial(self):
        _,o=self.records()
        o["source_url"]="https://example.com/"
        with self.assertRaises(ValueError):
            observation(o,AFTER)

    def test_readiness(self):
        r=readiness({"schema":"alp-dashboard/1","mode":"historical_experimental"},
                    {"schema":"alp-operator-capture/1","records":[{"domain":"masella","state":"not_parsed"}]})
        self.assertFalse(r["operational_release_ready"])
        self.assertEqual(r["operator_parsed_domains"],[])
