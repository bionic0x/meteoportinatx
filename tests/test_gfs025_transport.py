"""Offline transport parity and provider identity checks."""
from datetime import datetime, timezone
import io
from pathlib import Path
import sys
import unittest
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import alp_gfs025_native_surface as surface  # noqa: E402
import alp_gfs_native_radiation as radiation  # noqa: E402
import gfs025_transport as gfs  # noqa: E402


class NativeTransport(unittest.TestCase):
    def test_exact_frozen_request_urls(self):
        self.assertEqual(surface.request_url(12), gfs.ENDPOINT +
                         "?dir=%2Fgfs.20261219%2F06%2Fatmos&file=gfs.t06z.pgrb2.0p25.f012&subregion=&leftlon=1&rightlon=2.5&bottomlat=42&toplat=43&lev_surface=on&lev_2_m_above_ground=on&lev_10_m_above_ground=on&var_TMP=on&var_RH=on&var_PRES=on&var_HGT=on&var_UGRD=on&var_VGRD=on")
        self.assertEqual(radiation.url(7), gfs.ENDPOINT +
                         "?dir=%2Fgfs.20261218%2F06%2Fatmos&file=gfs.t06z.pgrb2.0p25.f007&var_DLWRF=on&var_DSWRF=on&lev_surface=on&subregion=&leftlon=1.5&rightlon=2.5&toplat=43&bottomlat=42")

    def test_bounds_and_rate_limit_propagation(self):
        url = surface.request_url(12)
        self.assertEqual(gfs.read_bounded(url, 4, "test", opener=lambda *a, **k: io.BytesIO(b"1234")), b"1234")
        with self.assertRaises(ValueError):
            gfs.read_bounded(url, 4, "test", opener=lambda *a, **k: io.BytesIO(b"12345"))
        with self.assertRaises(ValueError):
            gfs.read_bounded(url, 4, "test", opener=lambda *a, **k: io.BytesIO(b""))
        self.assertEqual(gfs.read_bounded(url, 4, "test", require_nonempty=False,
                                          opener=lambda *a, **k: io.BytesIO(b"")), b"")
        def limited(*args, **kwargs):
            raise HTTPError(url, 429, "limited", {}, None)
        with self.assertRaises(HTTPError) as error:
            gfs.read_bounded(url, 4, "test", opener=limited)
        self.assertEqual(error.exception.code, 429)

    def test_no_alias_or_unbounded_request(self):
        with self.assertRaises(ValueError):
            gfs.read_bounded("https://api.open-meteo.com/v1/forecast", 4, "test")
        for fields in ({"file": "other"}, {"all_var": "on"}, {"all_lev": "on"}):
            with self.assertRaises(ValueError):
                gfs.filter_url(datetime(2026, 12, 19, 6, tzinfo=timezone.utc), 12, fields)
        with self.assertRaises(ValueError):
            gfs.filter_url(datetime(2026, 12, 19, 6), 12, {})
