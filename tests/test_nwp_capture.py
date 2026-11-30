"""NWP-05: captura prospectiva congelada (sin red: proveedor y metadatos simulados)."""
import gzip
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import nwp_capture as cap  # noqa: E402

UTC = timezone.utc
NOW = datetime(2026, 12, 1, 7, 10, tzinfo=UTC)


def fake_payload(model, kind, n_members=12, with_td=True, hours=6, start="2026-12-01T00:00"):
    t0 = datetime.fromisoformat(start)
    times = [(t0 + timedelta(hours=k)).strftime("%Y-%m-%dT%H:%M") for k in range(hours)]
    rows = []
    for p in cap.points():
        h = {"time": times}
        mids = range(n_members) if kind == "ensemble" else [None]
        for m in mids:
            suf = "" if m is None else (f"_member{m:02d}" if m else "")
            h[f"temperature_2m{suf}"] = [-3.0 + 0.1 * k for k in range(hours)]
            h[f"precipitation{suf}"] = [0.2] * hours
            h[f"snowfall{suf}"] = [0.1] * hours
            h[f"surface_pressure{suf}"] = [800.0] * hours
            if with_td:
                h[f"dew_point_2m{suf}"] = [-5.0] * hours
            h[f"wind_speed_10m{suf}"] = [None] * hours                # todo-null = ausente, no 0
        rows.append({"latitude": p["lat"], "longitude": p["lon"], "elevation": p["elevation"],
                     "hourly_units": {"temperature_2m": "°C"}, "hourly": h})
    return json.dumps(rows).encode()


class Capture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def fetch_ok(self, url):
        model = url.split("models=")[1].split("&")[0]
        kind = "ensemble" if "ensemble-api" in url else "determinista"
        return fake_payload(model, kind, with_td="aigefs" not in model and "icon_eu_eps" not in model)

    def meta_ok(self, url):
        return {"last_run_initialisation_time": int(datetime(2026, 12, 1, 0, tzinfo=UTC).timestamp())}

    def run_capture(self, clock=NOW, fetch=None, meta=None):
        return cap.capture(self.root, fetch=fetch or self.fetch_ok, meta_fetch=meta or self.meta_ok,
                           clock=lambda: clock, days=1)

    def test_tracks_are_separate_and_complete(self):
        res = self.run_capture()
        self.assertEqual({r["estado"] for r in res}, {"escrito"})
        for r in res:
            self.assertTrue(r["ruta"].startswith(r["pista"] + "/"))
        self.assertTrue(all(m in cap.TRACKS["experimental"] for m in ("ncep_aigefs025", "ecmwf_aifs025_single")))
        self.assertFalse(set(cap.TRACKS["operacional"]) & set(cap.TRACKS["experimental"]))
        self.assertTrue(cap.verify(self.root)["integro"])

    def test_original_frozen_and_times_separated(self):
        self.run_capture()
        f = next((self.root / "operacional" / "ecmwf_ifs025_ensemble").rglob("*.json.gz"))
        rec = json.loads(gzip.decompress(f.read_bytes()))
        self.assertEqual(rec["original"]["sha256"], cap.sha256(self.fetch_ok("https://ensemble-api/?models=ecmwf_ifs025_ensemble&x")))
        t = rec["tiempos"]
        self.assertEqual(t["inicializacion_estado"], "OK")
        self.assertNotEqual(t["captura_utc"], t["inicializacion_utc"])        # descarga ≠ ciclo
        self.assertIn("wind_speed_10m", rec["variables_ausentes"])            # todo-null es ausente
        self.assertEqual(rec["puntos"][0]["cota_pedida_m"], cap.points()[0]["elevation"])
        self.assertIn("presión en superficie del miembro", rec["derivados"]["tw_fuentes"])

    def test_no_dewpoint_means_tw_absent_not_zero(self):
        self.run_capture()
        f = next((self.root / "experimental" / "ncep_aigefs025").rglob("*.json.gz"))
        rec = json.loads(gzip.decompress(f.read_bytes()))
        self.assertTrue(all(v == {} for v in rec["derivados"]["tw_c"].values()))
        self.assertIn("dew_point_2m", rec["variables_ausentes"])

    def test_rerun_same_cycle_is_idempotent(self):
        self.run_capture()
        res = self.run_capture(clock=NOW + timedelta(minutes=5))
        self.assertTrue(all(r["estado"] == "omitido" for r in res if r["ruta"] and "ensemble" in r["modelo"]
                            and r.get("ciclo_estado") == "OK"))

    def test_same_cycle_other_content_is_conflict_not_overwrite(self):
        self.run_capture()
        other = lambda url: fake_payload(url.split("models=")[1].split("&")[0],  # noqa: E731
                                         "ensemble" if "ensemble-api" in url else "d", hours=7)
        res = self.run_capture(clock=NOW + timedelta(hours=1), fetch=other)
        conflicts = [r for r in res if r["estado"] == "CONFLICTO"]
        self.assertTrue(conflicts)
        self.assertTrue(cap.verify(self.root)["integro"])                      # lo anterior intacto

    def test_unverified_cycle_keys_by_content(self):
        res = self.run_capture(meta=lambda url: {})                           # sin ciclo declarado
        self.assertTrue(all("/sin-ciclo/" in r["ruta"] for r in res if r["estado"] == "escrito"))

    def test_stale_cycle_is_not_stored(self):
        res = self.run_capture(clock=NOW + timedelta(hours=40))
        self.assertTrue(any(r["estado"] == "tardio" for r in res))

    def test_model_failure_is_unknown(self):
        def fetch(url):
            if "gem_global" in url:
                raise OSError("caído")
            return self.fetch_ok(url)
        res = self.run_capture(fetch=fetch)
        self.assertEqual([r["estado"] for r in res if r["modelo"] == "gem_global_ensemble"], ["UNKNOWN"])

    def test_upload_never_overwrites(self):
        import archive_store as st
        self.run_capture()
        store = st.LocalStore(self.root.parent / (self.root.name + "-dest"))
        first = cap.upload(self.root, store)
        self.assertEqual(set(first.values()), {"subido"})
        self.assertEqual(set(cap.upload(self.root, store).values()), {"omitido"})



class Fetch(unittest.TestCase):
    def test_retries_429_then_succeeds(self):
        import io
        import urllib.error
        calls = []

        def opener(req, timeout):
            calls.append(1)
            if len(calls) < 3:
                raise urllib.error.HTTPError(req.full_url, 429, "x", {}, io.BytesIO())
            return io.BytesIO(b"[]")
        self.assertEqual(cap._get_bytes("https://x", sleep=lambda s: None, opener=opener), b"[]")
        self.assertEqual(len(calls), 3)

    def test_404_is_not_retried(self):
        import io
        import urllib.error

        def opener(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 404, "x", {}, io.BytesIO())
        with self.assertRaises(urllib.error.HTTPError):
            cap._get_bytes("https://x", sleep=lambda s: None, opener=opener)


if __name__ == "__main__":
    unittest.main()
