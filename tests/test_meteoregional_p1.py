"""Synthetic regressions for H-02/H-04/H-05 (no external services or real skill)."""
import io
import sys
import unittest
import zipfile
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import portinatx_degen as d  # noqa: E402


class SuperensembleInstitution(unittest.TestCase):
    def stats(self, p):
        return {"ventanas": {w: {"prob": {"10": p}} for w in ("0-24", "24-48", "48-72")}}

    def test_equal_institution_not_equal_model(self):
        systems = {
            "ecmwf_ifs025": self.stats(1),
            "ecmwf_aifs025_ensemble": self.stats(1),
            "ncep_gefs025": self.stats(0),
            "ncep_aigefs025": self.stats(0),
            "google_weathernext2_ensemble": self.stats(0),
        }
        pooled, groups = d.pool_superens(systems)
        self.assertEqual(pooled["0-24"]["10"], 0.333)
        self.assertEqual(set(groups), {"ECMWF", "NOAA", "Google"})
        del systems["ecmwf_aifs025_ensemble"]
        self.assertEqual(d.pool_superens(systems)[0], pooled)
        del systems["google_weathernext2_ensemble"]
        self.assertEqual(d.pool_superens(systems)[0]["0-24"]["10"], 0.5)

    def test_mean_within_institution(self):
        systems = {"ecmwf_ifs025": self.stats(0), "ecmwf_aifs025_ensemble": self.stats(1),
                   "ncep_gefs025": self.stats(0)}
        pooled, groups = d.pool_superens(systems)
        self.assertEqual(groups["ECMWF"]["0-24"]["10"], 0.5)
        self.assertEqual(pooled["0-24"]["10"], 0.25)


class WUFreshness(unittest.TestCase):
    def run_wu(self, history, current):
        with patch.dict(d.os.environ, {"WU_API_KEY": "test"}), patch.object(
            d, "get_json", side_effect=[{"observations": history}, {"observations": current}]
        ):
            return d.src_wu()

    def test_missing_timestamp_or_empty_response_is_unknown(self):
        for current in ([], [{"metric": {"temp": 20, "precipRate": 0}}]):
            with self.subTest(current=current):
                result = self.run_wu([], current)
                self.assertNotEqual(result.status, "ok")
                self.assertFalse(result.data_time)

    def test_history_retains_real_timestamp_and_not_undated_total(self):
        t = (d.now_utc() - timedelta(hours=5)).isoformat()
        result = self.run_wu([{"obsTimeUtc": t, "metric": {"tempAvg": 19, "precipRate": 2}}],
                             [{"metric": {"precipRate": 0, "precipTotal": 20}}])
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.data_time, t)
        self.assertIsNone(result.payload["precip_total"])
        self.assertEqual(len(next(iter(result.payload["series"].values()))), 1)


class LightningFreshness(unittest.TestCase):
    def feature(self, when, href="https://example.invalid/product"):
        return {"properties": {"date": when, "links": {"data": [{"href": href}]}}}

    def run_li(self, features, downloads):
        dataset = MagicMock()
        dataset.__enter__.return_value.variables = {"latitude": [], "longitude": []}
        nc = SimpleNamespace(Dataset=MagicMock(return_value=dataset))
        with patch.dict(sys.modules, {"netCDF4": nc}), patch.dict(
            d.os.environ, {"EUMETSAT_KEY": "test", "EUMETSAT_SECRET": "test"}
        ), patch.object(d, "http_get", side_effect=[b'{"access_token":"test"}', *downloads]), patch.object(
            d, "get_json", return_value={"features": features}
        ):
            return d.src_lightning()

    def valid_zip(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("data.nc", b"fixture")
        return buf.getvalue()

    def test_empty_failed_and_undated_products_not_fresh(self):
        t = (d.now_utc() - timedelta(minutes=5)).isoformat()
        for features, downloads in (([], []), ([self.feature(t)], [OSError("failure")]),
                                    ([self.feature("")], []), ([self.feature(t)], [b"bad zip"])):
            with self.subTest(features=features, downloads=downloads):
                result = self.run_li(features, downloads)
                self.assertNotEqual(result.status, "ok")
                self.assertFalse(result.data_time)
                self.assertFalse(d.ch_lightning(result).available)

    def test_successful_empty_product_has_real_time(self):
        t = (d.now_utc() - timedelta(minutes=5)).isoformat()
        result = self.run_li([self.feature(t)], [self.valid_zip()])
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.data_time, t)
        self.assertEqual(result.payload["flashes"], [])

    def test_partial_products_cannot_claim_no_lightning(self):
        t = (d.now_utc() - timedelta(minutes=5)).isoformat()
        result = self.run_li([self.feature(t), self.feature(t)], [self.valid_zip(), OSError("failure")])
        self.assertTrue(result.payload["coverage_partial"])
        self.assertFalse(d.ch_lightning(result).available)


if __name__ == "__main__":
    unittest.main()
