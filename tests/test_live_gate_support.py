import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import check_live_gate_support as p  # noqa: E402


class GateReadback(unittest.TestCase):
    def test_old_payload_cannot_certify_daily_support(self):
        doc={"sources":{m:{"state":"OK"} for m in p.meta.ENSEMBLES}}
        self.assertEqual(p.meta_report(doc)["reported_models"],0)

    def test_support_rejects_bad_count_and_unavailable_vote(self):
        model=next(iter(p.meta.ENSEMBLES))
        fields={k:{"valid_point_days":0,"expected_point_days":180,"state":"UNKNOWN"}
                for k in ("snowfall","precipitation","wet_bulb")}
        support={"schema":"meta-daily-support/1","expected_point_days":180,
                 "usable_point_days":0,"fields":fields,"state":"UNKNOWN"}
        doc={"sources":{model:{"state":"UNKNOWN","daily_support":support}}}
        self.assertEqual(p.meta_report(doc)["reported_models"],1)
        doc["sources"][model]["state"]="OK"
        self.assertEqual(p.meta_report(doc)["reported_models"],0)
        doc["sources"][model]["state"]="UNKNOWN"
        fields["snowfall"]["valid_point_days"]=181
        self.assertEqual(p.meta_report(doc)["reported_models"],0)

    def test_old_issue_not_post_change(self):
        cut=datetime(2026,12,20,13,2,34,tzinfo=timezone.utc)
        self.assertFalse(p.after("2026-12-20T12:42:40+00:00",cut))
        self.assertTrue(p.after("2026-12-20T13:03:00+00:00",cut))
