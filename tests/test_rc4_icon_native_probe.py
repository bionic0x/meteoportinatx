from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import tempfile
import unittest
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import rc4_icon_native_probe as p

RUN = datetime(2026,12,19,6,tzinfo=timezone.utc)
NOW = RUN + timedelta(hours=3)


def raw(d):
    return json.dumps(d).encode()


def meta(t):
    return raw({"last_run_initialisation_time":t.timestamp(),
                "last_run_availability_time":(t+timedelta(hours=1)).timestamp()})


def forecast():
    return raw({"latitude":42.32,"longitude":1.90,"elevation":2450,
                "utc_offset_seconds":0,
                "hourly":{"time":["2026-12-19T06:00","2026-12-19T07:00"],
                          "temperature_2m":[-2,-1],"relative_humidity_2m":[80,81],
                          "surface_pressure":[750,751]},
                "hourly_units":{"temperature_2m":"°C","relative_humidity_2m":"%",
                                "surface_pressure":"hPa"}})


class IconProbeTests(unittest.TestCase):
    def test_exact_cycle_both_aliases_and_raw_receipts(self):
        calls=[]
        def get(url):
            calls.append(url)
            if "static/meta.json" in url:
                return 200,meta(RUN if "_native" in url else RUN-timedelta(days=19))
            return 200,forecast()
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)/"private"
            result=p.capture(out,getter=get,now=lambda:NOW)
            self.assertEqual(len(calls),4)
            self.assertEqual(result["requests"][0]["state"],"METADATA_NOT_USABLE")
            self.assertEqual(result["requests"][1]["state"],"FRESH_METADATA")
            for url,alias in zip(calls[2:],p.ALIASES):
                q=parse_qs(urlsplit(url).query)
                self.assertEqual(q["models"],[alias])
                self.assertEqual(q["run"],["2026-12-19T06:00"])
                self.assertNotIn("visibility",q["hourly"][0])
            self.assertTrue(all(x["readback_verified"] for x in result["requests"]))
            self.assertEqual(result["requests"][2]["state"],"REQUEST_ACCEPTED_INTERMEDIATED")
            self.assertFalse(result["ledger_eligible"])

    def test_stale_native_blocks_forecast(self):
        with tempfile.TemporaryDirectory() as td:
            result=p.capture(Path(td)/"private",getter=lambda _: (200,meta(RUN-timedelta(days=19))),now=lambda:NOW)
            self.assertEqual(len(result["requests"]),2)
            self.assertNotIn("requested_cycle_utc",result)

    def test_generic_http_rejection_not_archive_delay(self):
        state,summary=p.classify_forecast(400,raw({"error":True,"reason":"invalid model"}),RUN)
        self.assertEqual(state,"HTTP_REJECTED_OR_API_ERROR")
        self.assertEqual(summary["provider_reason"],"invalid model")

    def test_units_and_axis_rejected(self):
        d=json.loads(forecast())
        d["hourly_units"]["surface_pressure"]="Pa"
        self.assertEqual(p.classify_forecast(200,raw(d),RUN)[0],"INVALID_RESPONSE")
        d=json.loads(forecast())
        d["hourly"]["time"][0]="2026-12-19T05:00"
        self.assertEqual(p.classify_forecast(200,raw(d),RUN)[0],"INVALID_RESPONSE")

    def test_error_bytes_preserved(self):
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)/"private"
            result=p.capture(out,getter=lambda _: (404,b"not found"),now=lambda:NOW)
            self.assertEqual(len(result["requests"]),2)
            for x in result["requests"]:
                self.assertEqual(x["state"],"HTTP_REJECTED")
                self.assertEqual((out/x["file"]).read_bytes(),b"not found")
