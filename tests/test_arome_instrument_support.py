import sys
import unittest
from pathlib import Path
from datetime import timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import arome_instrument_support as a


class InstrumentSupport(unittest.TestCase):
    def test_not_mature_and_no_score(self):
        doc={"schema":"regional-mf-nivo-replay/1","captured_at":a.INIT.isoformat(),"stations":{}}
        r=a.audit(doc,a.INIT+timedelta(hours=10))
        self.assertIsNone(r["scores"])
        self.assertFalse(r["skill_verified"])
        self.assertEqual(r["points"]["font_romeu"]["windows"][1]["state"],"NOT_MATURE")
        self.assertEqual(r["points"]["masella"]["reason"],"XEMA_OR_LOCAL_NIVOMETER_REQUIRED")

    def test_no_score_even_after_maturity(self):
        doc={"schema":"regional-mf-nivo-replay/1","captured_at":a.INIT.isoformat(),"stations":{}}
        r=a.audit(doc,a.INIT+timedelta(hours=120))
        self.assertEqual(r["points"]["les_angles"]["windows"][2]["state"],"OBSERVATION_ADMISSION_PENDING")
        self.assertIsNone(r["scores"])
