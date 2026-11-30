"""NWP-07: validación de ciclos contra proveedores (sin red)."""
import sys
import unittest
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import provider_cycles as pc  # noqa: E402

UTC = timezone.utc
C = lambda h, d=30: datetime(2026, 11, d, h, tzinfo=UTC)  # noqa: E731


class Compare(unittest.TestCase):
    prov = [{"ciclo": C(0), "completo": True}, {"ciclo": C(6), "completo": True}, {"ciclo": C(12), "completo": False}]

    def test_states(self):
        self.assertEqual(pc.compare(C(6), self.prov)["estado"], "CONFIRMADO")        # el 12 aún incompleto
        r = pc.compare(C(0), self.prov)
        self.assertEqual((r["estado"], r["retraso_h"]), ("OPENMETEO_RETRASADO", 6))
        self.assertEqual(pc.compare(C(18, 29), self.prov)["estado"], "NO_ENCONTRADO")
        self.assertEqual(pc.compare(datetime(2026, 10, 6, tzinfo=UTC), self.prov)["estado"], "META_CONGELADO")
        self.assertEqual(pc.compare(C(0), None)["estado"], "PROVEEDOR_UNKNOWN")
        self.assertEqual(pc.compare(None, self.prov)["estado"], "SIN_CICLO_OPENMETEO")

    def test_dwd_listing(self):
        html = ('<a href="icon-eu-eps_europe_icosahedral_single-level_2026113012_000_t_2m.grib2.bz2">'
                '<a href="icon-eu-eps_europe_icosahedral_single-level_2026113012_120_t_2m.grib2.bz2">')
        self.assertEqual(pc.parse_dwd_listing(html), (C(12), 120))
        self.assertIsNone(pc.parse_dwd_listing("<html></html>"))

    def test_exists_distinguishes_absent_from_unknown(self):
        def http404(url, method):
            raise urllib.error.HTTPError(url, 404, "x", {}, None)

        def down(url, method):
            raise OSError("caído")
        self.assertFalse(pc.exists("u", http404))
        self.assertIsNone(pc.exists("u", down))

    def test_gefs_unreachable_is_none_not_empty(self):
        self.assertIsNone(pc.gefs_cycles(C(14), http=lambda u, m="GET": (_ for _ in ()).throw(OSError())))

    def test_ecmwf_completeness(self):
        have = {pc.ECMWF.format(d=C(6), s=0), pc.ECMWF.format(d=C(6), s=144), pc.ECMWF.format(d=C(0), s=0)}

        def http(url, method):
            if url in have:
                return 200, b""
            raise urllib.error.HTTPError(url, 404, "x", {}, None)
        r = {x["ciclo"]: x["completo"] for x in pc.ecmwf_cycles(C(14), http, days=1)}
        self.assertEqual(r, {C(6): True, C(0): False})


if __name__ == "__main__":
    unittest.main()
