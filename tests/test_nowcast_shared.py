import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import nowcast_shared as s


class SharedTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.parts = {p: b"{}" for p in s.PARTS}
        self.parts["core"] = json.dumps({"issued": self.now.isoformat(), "puntos": [{"id": "test", "modelos": {"icon_eu": {
            "tmin24": -3., "tmax24": 2., "pr24": 0.,
            "coverage": {"temperature_2m:0-24h": {"valid": 24, "expected": 24, "complete": True},
                         "precipitation:0-24h": {"valid": 24, "expected": 24, "complete": True}}}}}], "modelos": ["icon_eu"]}).encode()
        self.packet = s.make_packet(self.parts, "shared-pages", self.now)

    def test_numeric_zero_precipitation_is_valid_but_missing_support_is_not(self):
        core = s.read_json(self.parts["core"])
        core["modelos_esperados"] = ["icon_eu", "ecmwf_ifs"]
        report = s.mountain_coverage(core)
        self.assertEqual(report["usable_points"], 1)
        self.assertEqual(report["models"]["ecmwf_ifs"]["reason"], "MODEL_NOT_RETURNED")
        self.assertEqual(report["models"]["icon_eu"]["fields"]["precipitation:0-24h"]["valid"], 24)
        self.assertEqual(report["state"], "DEGRADED")
        value = core["puntos"][0]["modelos"]["icon_eu"]
        value["pr24"] = None
        self.assertEqual(s.mountain_coverage(core)["state"], "UNKNOWN")
        self.parts["core"] = json.dumps(core).encode()
        with self.assertRaisesRegex(ValueError, "NO_COMPLETE_TEMPERATURE_PRECIPITATION_PAIR"):
            s.make_packet(self.parts, "shared-pages", self.now)

    def test_partial_or_malformed_support_and_duplicates(self):
        core = s.read_json(self.parts["core"])
        value = core["puntos"][0]["modelos"]["icon_eu"]
        support = value["coverage"]["precipitation:0-24h"]
        for count, complete in ((23, False), (25, True), (True, True), (0, False)):
            with self.subTest(count=count, complete=complete):
                support.update(valid=count, complete=complete)
                self.assertEqual(s.mountain_coverage(core)["usable_points"], 0)
        support.update(valid=24, complete=True)
        core["puntos"].append(core["puntos"][0])
        self.assertEqual(s.mountain_coverage(core)["usable_points"], 0)

    def test_zero_coverage_all_fields(self):
        core = s.read_json(self.parts["core"])
        value = core["puntos"][0]["modelos"]["icon_eu"]
        for window, (hours, keys, _) in s.POINT_WINDOWS.items():
            value["coverage"][window] = dict(valid=0, expected=hours, complete=False)
            value.update(dict.fromkeys(keys))
        report = s.mountain_coverage(core)
        self.assertEqual(report["models"]["icon_eu"]["state"], "UNKNOWN")
        self.assertEqual(report["models"]["icon_eu"]["fields"]["precipitation:0-24h"]["reason"],
                         "ZERO_VALID_SAMPLES")

    def getter(self, url):
        if url.endswith("snapshot-manifest.json"):
            return json.dumps({"schema": "meteo-public-pirineo/1", "issued": self.packet.issued,
                               "parts": {p: s.sha(v) for p, v in self.parts.items()}}).encode(), {}
        p = url.rsplit("/", 1)[-1].removesuffix(".json")
        return self.parts[p], {"X-Meteo-Freshness": "fresh", "X-Meteo-Snapshot":
            self.now.strftime("%Y%m%dT%H%M%SZ") + "-" + self.packet.generation}

    def test_pages_and_render_exact_packet(self):
        self.assertEqual(s.pages(self.getter, self.now).generation, self.packet.generation)
        self.assertEqual(s.render(self.getter, self.now).source, "shared-render")
        with self.assertRaises(TypeError):
            self.packet.parts["core"] = b"{}"

    def test_reject_stale_and_future(self):
        for delta in (timedelta(hours=7), timedelta(hours=-1)):
            with self.assertRaises(ValueError):
                s.pages(self.getter, self.now + delta)

    def test_pages_mismatch_falls_back_to_render(self):
        def get(url):
            if url == s.PAGES + "grid.json":
                return b'{"changed":true}', {}
            return self.getter(url)
        p, failures = s.acquire(get, self.now)
        self.assertEqual(p.source, "shared-render")
        self.assertEqual(len(failures), 1)

    def test_render_mixed_generations_rejected(self):
        def get(url):
            raw, h = self.getter(url)
            if url.endswith("grid.json"):
                h["X-Meteo-Snapshot"] = "20261218T000000Z-" + "0" * 64
            return raw, h
        with self.assertRaises(ValueError):
            s.render(get, self.now)

    def test_no_valid_remote_packet(self):
        def get(url):
            raise OSError("private diagnostic")
        p, failures = s.acquire(get, self.now)
        self.assertIsNone(p)
        self.assertEqual(failures, ["Pages: OSError", "Render: OSError"])

    def test_independent_probe_no_fallback(self):
        def get(url):
            if url.startswith(s.RENDER):
                from urllib.error import HTTPError
                raise HTTPError(url, 503, "private message", None, None)
            return self.getter(url)
        result = s.probe(get, self.now)
        self.assertEqual(result["origins"]["Pages"]["parts_verified"], 5)
        self.assertEqual(result["origins"]["Render"], {"state": "UNKNOWN", "error_type": "HTTPError", "http_status": 503})
        self.assertFalse(result["both_verified"])
        self.assertFalse(result["local_fallback_used"])
        self.assertFalse(result["scientific_skill_verified"])
        self.assertNotIn("private message", json.dumps(result))
        self.assertTrue(s.probe(self.getter, self.now)["both_verified"])

    def test_manifest_emitted_from_final_files(self):
        with TemporaryDirectory() as d:
            folder = Path(d)
            for p, raw in self.parts.items():
                (folder / (p + ".json")).write_bytes(raw)
            doc = json.loads(s.emit_manifest(folder).read_bytes())
            self.assertEqual(doc["parts"]["core"], s.sha(self.parts["core"]))

    def test_collector_remote_does_not_export_or_persist(self):
        import nowcast
        collector = nowcast.Collector("pirineo", 10800, shared=True)
        with patch.object(s, "acquire", return_value=(self.packet, [])), patch.object(nowcast, "export") as export:
            collector.run_once()
            export.assert_not_called()
        self.assertEqual(collector.snapshot()["data_source"], "shared-pages")

    def test_collector_local_fallback(self):
        import nowcast
        collector = nowcast.Collector("pirineo", 10800, shared=True)
        with patch.object(s, "acquire", return_value=(None, ["Pages: OSError", "Render: OSError"])), \
                patch.object(nowcast, "export", return_value={"issued": self.packet.issued}) as export, \
                patch.object(nowcast, "read_data", side_effect=lambda domain, part: self.parts[part]):
            collector.run_once()
            export.assert_called_once_with("pirineo")
        self.assertEqual(collector.snapshot()["data_source"], "local-fallback")


if __name__ == "__main__":
    unittest.main()
