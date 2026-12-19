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
        parts["core"] = json.dumps({"issued": issued, "modelos": ["ifs"], "puntos": [1]}).encode()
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
