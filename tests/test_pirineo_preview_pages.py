"""Offline checks for opt-in Pages reuse by the ephemeral preview."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import nowcast_backend as backend  # noqa: E402
import nowcast_shared as shared  # noqa: E402


class PreviewTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, PIRINEO_PREVIEW_PAGES="1", NOWCAST_REQUIRE_DISK="0", METEO_LEDGER="")
        env.start()
        self.addCleanup(env.stop)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.runner = Mock(side_effect=RuntimeError("local collector invoked"))
        self.service = backend.Service(Path(temp.name), runner=self.runner)
        self.now = datetime.now(timezone.utc)
        self.sources = {key: {"state": "OK"} for key in
                        set(backend.pirineo_meta.ENSEMBLES) | set(backend.pirineo_meta.DETERMINISTIC)}

    def packet(self, minutes=1, extended_minutes=1):
        issued = (self.now - timedelta(minutes=minutes)).isoformat()
        parts = {p: b"{}" for p in shared.PARTS}
        parts["core"] = json.dumps({"issued": issued, "modelos": ["icon_eu"], "puntos": [{"id": "test", "modelos": {"icon_eu": {
            "tmin24": -3., "tmax24": 2., "pr24": 0.,
            "coverage": {"temperature_2m:0-24h": {"valid": 24, "expected": 24, "complete": True},
                         "precipitation:0-24h": {"valid": 24, "expected": 24, "complete": True}}}}}]}).encode()
        parts["extended"] = json.dumps({
            "version": backend.VERSION, "sources": self.sources, "stations": {"a": {}},
            "deterministic": {"a": {}},
            "issued_utc": (self.now - timedelta(minutes=extended_minutes)).isoformat()
        }).encode()
        return shared.make_packet(parts, "shared-pages")

    def test_whole_packet_and_no_regression(self):
        packet = self.packet()
        with patch.object(shared, "pages", return_value=packet):
            result = self.service.collect_once("pirineo")
        self.runner.assert_not_called()
        self.assertEqual(result["issued"], packet.issued)
        self.assertEqual(self.service.status()["domains"]["pirineo"]["data_source"], "shared-pages")
        for part in shared.PARTS:
            raw, _, ptr = self.service.store.read_public("pirineo", part)
            self.assertEqual(json.loads(raw), json.loads(packet.parts[part]))
            self.assertEqual(ptr["issued"], packet.issued)
        with patch.object(shared, "pages", return_value=self.packet(3)):
            self.assertIsNone(self.service._pages_preview())

    def test_identical_generation_is_noop(self):
        packet = self.packet()
        with patch.object(shared, "pages", return_value=packet):
            with patch.object(self.service.store, "publish", wraps=self.service.store.publish) as publish:
                first = self.service.collect_once("pirineo")
                _, _, before = self.service.store.read_public("pirineo", "core")
                summary = self.service.store.summary("pirineo")
                second = self.service.collect_once("pirineo")
                _, _, after = self.service.store.read_public("pirineo", "core")
                publish.assert_called_once()
        self.runner.assert_not_called()
        self.assertTrue(second["reused"])
        self.assertEqual(second["sha256"], first["sha256"])
        self.assertEqual(second["issued"], first["issued"])
        self.assertEqual(before, after)
        self.assertEqual(self.service.store.summary("pirineo"), summary)
        self.assertEqual(self.service.status()["domains"]["pirineo"]["data_source"], "shared-pages")

    def test_same_issue_changed_part_or_corrupt_current_is_not_reused(self):
        packet = self.packet()
        with patch.object(shared, "pages", return_value=packet):
            self.service.collect_once("pirineo")
        parts = dict(packet.parts)
        parts["series"] = b'{"changed":true}'
        conflict = shared.make_packet(parts, "shared-pages")
        with patch.object(shared, "pages", return_value=conflict):
            self.assertIsNone(self.service._pages_preview())
        _, _, pointer = self.service.store.read_public("pirineo", "core")
        folder = self.service.store.public / "pirineo" / pointer["version"]
        (folder / "series.json").write_text('{"corrupt":true}')
        with patch.object(shared, "pages", return_value=packet):
            self.assertIsNone(self.service._pages_preview())
        self.runner.assert_not_called()

    def test_reject_partial_stale_or_unverified(self):
        packets = [self.packet(70), self.packet(1, 70)]
        self.sources["icon_eu"]["state"] = "UNKNOWN"
        packets.append(self.packet())
        for packet in packets:
            with patch.object(shared, "pages", return_value=packet):
                self.assertIsNone(self.service._pages_preview())
        with patch.object(shared, "pages", side_effect=ValueError("Pages snapshot mismatch")):
            with self.assertRaisesRegex(RuntimeError, "local collector"):
                self.service.collect_once("pirineo")
        self.runner.assert_called_once_with("pirineo")

    def test_no_remote_in_other_modes(self):
        with patch.object(shared, "pages") as fetch:
            for env in ({"NOWCAST_REQUIRE_DISK": "1"}, {"PIRINEO_PREVIEW_PAGES": "0"}, {"METEO_LEDGER": "1"}):
                with patch.dict(os.environ, env):
                    self.assertIsNone(self.service._pages_preview())
            with self.assertRaisesRegex(RuntimeError, "local collector"):
                self.service.collect_once("portinatx")
            fetch.assert_not_called()

    def test_cold_start_serves_pages_before_coastal_export_finishes(self):
        import threading
        ready = threading.Event()
        packet = self.packet()
        publish = self.service.store.publish
        calls = []

        def observe(domain, folder):
            if domain == "pirineo":
                result = publish(domain, folder)
                ready.set()
                return result
            return {"issued": packet.issued}

        def coastal(domain):
            calls.append(domain)
            if domain == "portinatx":
                ready.wait(3)
                calls.append(ready.is_set())
            return Path("unused")

        self.service.runner = coastal
        with patch.object(shared, "pages", return_value=packet) as fetch, \
                patch.object(self.service.store, "publish", side_effect=observe), \
                patch.object(self.service.stop, "wait", side_effect=lambda delay: delay > 0):
            self.service.serial_loop(clock=lambda: 0)
        self.assertEqual(calls, ["portinatx", True])
        fetch.assert_called_once()
        self.assertEqual(self.service.status()["domains"]["pirineo"]["data_source"], "shared-pages")

    def test_cold_start_failure_leaves_local_collectors_serial(self):
        calls = []
        self.service.runner = lambda domain: calls.append(domain)
        with patch.object(shared, "pages", side_effect=ValueError("incomplete")), \
                patch.object(self.service.store, "publish", return_value={"issued": self.now.isoformat()}), \
                patch.object(self.service.stop, "wait", side_effect=lambda delay: delay > 0):
            self.service.serial_loop(clock=lambda: 0)
        self.assertEqual(calls, ["portinatx", "pirineo"])
        self.assertEqual(self.service.state["pirineo"]["data_source"], "local")

    def test_quota_only_bootstrap_never_replaces_current_or_skips_refresh(self):
        self.sources["icon_eu"] = {"state": "UNKNOWN", "reason": "RATE_LIMITED"}
        packet = self.packet()
        with patch.object(shared, "pages", return_value=packet):
            self.assertIsNone(self.service._pages_preview())
            result = self.service.collect_once("pirineo", preview_only=True)
            self.assertTrue(result["provisional"])
            self.runner.assert_not_called()
            self.assertIsNone(self.service._pages_preview(bootstrap=True))
            self.assertEqual(self.service.status()["domains"]["pirineo"]["data_source"], "shared-pages-partial")
            with self.assertRaisesRegex(RuntimeError, "local collector"):
                self.service.collect_once("pirineo")
            raw, _, ptr = self.service.store.read_public("pirineo", "extended")
            self.assertEqual(json.loads(raw)["sources"]["icon_eu"]["state"], "UNKNOWN")
            self.assertEqual(ptr["issued"], packet.issued)

    def test_bootstrap_rejects_missing_ensemble_and_other_errors(self):
        for model, reason in (("icon_eu", "INVALID_SCHEMA"), ("dwd_icon_eu_eps", "RATE_LIMITED")):
            with patch.dict(self.sources, {model: {"state": "UNKNOWN", "reason": reason}}):
                with patch.object(shared, "pages", return_value=self.packet()):
                    self.assertIsNone(self.service._pages_preview(bootstrap=True))
