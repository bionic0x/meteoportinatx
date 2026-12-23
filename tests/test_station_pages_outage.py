"""#248: un proveedor de estaciones caído no agota la publicación ni se presenta como «cero estaciones»."""
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from datetime import timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import pirineo as pi  # noqa: E402


def http_error(code):
    exc = RuntimeError("GET falló")
    exc.__cause__ = urllib.error.HTTPError("https://example.test", code, "error", {}, io.BytesIO())
    return exc


def row(*_):
    return [{"t": pi.pd.now_utc().isoformat(), "T": 1.0, "HR": 80.0, "P": None, "viento": None,
             "racha": None, "prec_mmh": None}]


class StationPages(unittest.TestCase):
    def meteociel(self, answers):
        with mock.patch.object(pi.pd, "http_get", side_effect=answers) as http, \
             mock.patch.object(pi, "parse_meteociel_table", side_effect=row):
            try:
                return pi.src_meteociel(), http
            except RuntimeError as exc:
                return exc, http

    def test_outage_stops_after_two_failures_and_is_an_error(self):
        result, http = self.meteociel(TimeoutError("down"))
        self.assertIsInstance(result, RuntimeError)
        self.assertEqual(http.call_count, 2)
        for call in http.call_args_list:
            self.assertEqual((call.kwargs["timeout"], call.kwargs["retries"]), (10.0, 1))

    def test_server_errors_count_as_outage(self):
        result, http = self.meteociel(http_error(503))
        self.assertIsInstance(result, RuntimeError)
        self.assertEqual(http.call_count, 2)

    def test_stations_read_before_the_outage_are_kept(self):
        result, http = self.meteociel([b"a", b"b"] + [TimeoutError("down")] * 20)
        self.assertEqual([o["id"] for o in result], list(pi.MCL_STATIONS)[:2])
        self.assertEqual(http.call_count, 4)

    def test_isolated_failures_and_missing_pages_do_not_stop_the_rest(self):
        n = len(pi.MCL_STATIONS)
        alternate = [TimeoutError("slow") if i % 2 else b"x" for i in range(n)]
        result, http = self.meteociel(alternate)
        self.assertEqual((len(result), http.call_count), ((n + 1) // 2, n))
        result, http = self.meteociel([http_error(404)] * (n - 1) + [b"x"])
        self.assertEqual((len(result), http.call_count), (1, n))

    def test_exhausted_quota_stops_at_once(self):
        result, http = self.meteociel([b"x", http_error(429)] + [b"x"] * 20)
        self.assertEqual((len(result), http.call_count), (1, 2))

    def test_missing_stations_are_declared(self):
        n = len(pi.MCL_STATIONS)
        self.assertEqual(pi._missing_note("meteociel", [{}] * (n - 7)), " · 7 sin datos: desconocido")
        self.assertEqual(pi._missing_note("cnp", []), f" · {len(pi.CNP_STATIONS)} sin datos: desconocido")
        self.assertEqual(pi._missing_note("meteociel", [{}] * n), "")
        self.assertEqual(pi._missing_note("xema", []), "")
        longest = ("API falló (RuntimeError); caché de 179 min · 10 estaciones (10 sin dato en 24 h, no se muestran)"
                   + pi._missing_note("cnp", []))
        self.assertLessEqual(len(longest), 140)
        # y el estado publicado la incorpora
        self.assertIn("srcs[name] += _missing_note(name, val)", Path(pi.__file__).read_text(encoding="utf-8"))

    def test_time_budget_bounds_a_slow_provider(self):
        clock = iter(range(0, 10_000, 50))
        with mock.patch.object(pi.time, "monotonic", side_effect=lambda: float(next(clock))):
            result, http = self.meteociel([b"x"] * 20)
        self.assertEqual((len(result), http.call_count), (2, 2))

    def test_real_http_get_exposes_the_status_code(self):
        err = urllib.error.HTTPError("https://example.test", 404, "no", {}, io.BytesIO())
        with mock.patch.object(pi.pd.urllib.request, "urlopen", side_effect=err), \
             self.assertRaises(RuntimeError) as caught:
            pi.pd.http_get("https://example.test", retries=0)
        self.assertIs(caught.exception.__cause__, err)

    def test_outage_keeps_the_previous_good_copy_marked(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pi, "HOME", Path(tmp)):
            cache = Path(tmp) / "cache" / "meteociel.json"
            cache.parent.mkdir()
            good = {"t": (pi.pd.now_utc() - timedelta(minutes=100)).isoformat(), "v": [{"id": "9006"}]}
            cache.write_text(json.dumps(good))
            with mock.patch.object(pi.pd, "http_get", side_effect=TimeoutError("down")):
                value, state = pi._cached("meteociel", 50, pi.src_meteociel, max_age_min=180)
            self.assertEqual(value, good["v"])
            self.assertIn("API falló", state)
            self.assertEqual(json.loads(cache.read_text()), good)

    def test_cnp_uses_the_same_limits(self):
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.dict(os.environ, {pi.CNP_PERMISSION_ENV: "1", "METEO_PUBLIC_BUILD": "0",
                                          "METEO_PERMISSIONS_DIR": tmp}), \
             mock.patch.object(pi, "parse_cnp_table", return_value={"T": 1.0}), \
             mock.patch.object(pi.pd, "http_get", side_effect=[b"a"] + [TimeoutError("down")] * 20) as http:
            self.assertEqual(len(pi.src_cnp()), 1)
            self.assertEqual(http.call_count, 3)


if __name__ == "__main__":
    unittest.main()
