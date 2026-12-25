"""#256 criterio 3: peticiones HTTP por host, sin URL ni datos, medibles en 7 días."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import request_audit as ra  # noqa: E402

PROBE = ("import urllib.request\n"
         "for u in ('http://127.0.0.1:9/v1/forecast?lat=1&key=SECRETO', 'http://127.0.0.1:9/x', 'http://localhost:9/y'):\n"
         "    try: urllib.request.urlopen(u, timeout=0.2)\n"
         "    except Exception: pass\n")


class Counter(unittest.TestCase):
    def _run(self, env_log):
        env = dict(os.environ, PYTHONPATH=str(ROOT / "scripts/audit"))
        env.pop("METEO_REQUEST_LOG", None)
        env.pop("METEO_REQUEST_HOSTS", None)
        if env_log:
            env["METEO_REQUEST_LOG"] = env_log
        subprocess.run([sys.executable, "-c", PROBE + "import subprocess,sys;subprocess.run([sys.executable,'-c',%r])" % PROBE],
                       env=env, check=True, timeout=60)

    def test_counts_every_process_by_host_without_urls(self):
        with tempfile.TemporaryDirectory() as td:
            log = Path(td) / "r.jsonl"
            self._run(str(log))
            text = log.read_text()
            self.assertNotIn("SECRETO", text)
            self.assertNotIn("forecast", text)
            self.assertEqual(ra.total(log), {"127.0.0.1": 4, "localhost": 2})
            merged = ra.Counter()
            for hour, bucket in ra.hourly(log).items():
                datetime.strptime(hour, "%Y-%m-%dT%H")
                merged.update(bucket)
            self.assertEqual(merged, ra.total(log))

    def test_private_host_allowlist(self):
        with tempfile.TemporaryDirectory() as td:
            log = Path(td) / "r.jsonl"
            env = dict(os.environ, PYTHONPATH=str(ROOT / "scripts/audit"),
                       METEO_REQUEST_LOG=str(log), METEO_REQUEST_HOSTS="localhost")
            subprocess.run([sys.executable, "-c", PROBE], env=env, check=True, timeout=60)
            self.assertEqual(ra.total(log), {"localhost": 1})
            self.assertNotIn("127.0.0.1", log.read_text())

    def test_runtime_flush_does_not_double_count_at_exit(self):
        with tempfile.TemporaryDirectory() as td:
            log = Path(td) / "runtime.jsonl"
            env = dict(os.environ, PYTHONPATH=str(ROOT / "scripts/audit"),
                       METEO_REQUEST_LOG=str(log), METEO_REQUEST_HOSTS="localhost,127.0.0.1")
            program = PROBE + "\nimport sitecustomize\nsitecustomize.flush_request_audit()\nsitecustomize.flush_request_audit()\n" + PROBE
            subprocess.run([sys.executable, "-c", program], env=env, check=True, timeout=60)
            self.assertEqual(ra.total(log), {"127.0.0.1": 4, "localhost": 2})
            self.assertEqual(len(log.read_text().splitlines()), 2)
            if os.name == "posix":
                self.assertEqual(log.stat().st_mode & 0o777, 0o600)

    def test_phase_audit_and_legacy_rows(self):
        with tempfile.TemporaryDirectory() as td:
            log = Path(td) / "phases.jsonl"
            env = dict(os.environ, PYTHONPATH=str(ROOT / "scripts/audit"),
                       METEO_REQUEST_LOG=str(log), METEO_REQUEST_PHASE="private-value")
            env.pop("METEO_REQUEST_HOSTS", None)
            subprocess.run([sys.executable, "-c", PROBE], env=env, check=True, timeout=60)
            self.assertNotIn("private-value", log.read_text())
            self.assertEqual(json.loads(log.read_text().splitlines()[0])["phase"], "unattributed")
            hour = "2026-12-19T09"
            host = "api.open-meteo.com"
            rows = [
                {"phase": "mountain", "hours_utc": {hour: {host: 3, "private.example": 20}}},
                {"phase": "regional-zones", "hours_utc": {hour: {host: 5}}},
                {"hours_utc": {hour: {host: 2}}},
                {"phase": ["bad"], "hours_utc": {hour: {host: 1}}},
            ]
            log.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
            self.assertEqual(ra.phase_hourly(log), {hour: {
                "mountain": {host: 3}, "regional-zones": {host: 5}, "unattributed": {host: 3}}})

    def test_inert_without_the_variable(self):
        with tempfile.TemporaryDirectory() as td:
            self._run(None)
            self.assertEqual(list(Path(td).iterdir()), [])

    def test_notice_round_trip(self):
        msg = ra.notice(ra.Counter({"api.open-meteo.com": 12, "api.rainviewer.com": 3}))
        self.assertTrue(msg.startswith("::notice title=HTTP requests by host::"))
        self.assertEqual(ra.parse_notice(msg.split("::", 2)[2]), {"api.open-meteo.com": 12, "api.rainviewer.com": 3})
        self.assertEqual(ra.parse_notice("::1=4; api.open-meteo.com=2"), {"::1": 4, "api.open-meteo.com": 2})


class Report(unittest.TestCase):
    def test_per_hour_from_annotations(self):
        def api(path):
            if "/workflows/deploy.yml/runs" in path:
                return {"workflow_runs": [{"id": 1, "created_at": "2026-12-18T10:05:00Z"},
                                          {"id": 2, "created_at": "2026-12-18T10:40:00Z"}]}
            if "/workflows/" in path:
                return {"workflow_runs": []}
            if path.endswith("/runs/1/jobs?per_page=100"):
                return {"jobs": [{"id": 11, "started_at": "2026-12-18T10:06:00Z"}]}
            if path.endswith("/runs/2/jobs?per_page=100"):
                return {"jobs": [{"id": 22, "started_at": "2026-12-18T10:41:00Z"}]}
            if path.endswith("/11/annotations?per_page=100"):
                return [{"title": ra.TITLE, "message": "api.open-meteo.com=30; x=1"},
                        {"title": ra.HOURLY_TITLE, "message": "2026-12-18T10Z api.open-meteo.com=10"},
                        {"title": ra.HOURLY_TITLE, "message": "2026-12-18T11Z api.open-meteo.com=20"}]
            if path.endswith("/22/annotations?per_page=100"):
                return [{"title": ra.TITLE, "message": "api.open-meteo.com=20"}, {"title": "otra", "message": "api.open-meteo.com=999"}]
            raise AssertionError(path)
        out = ra.report("o/r", 7, "api.open-meteo.com", api=api, now=datetime(2026, 12, 18, 12, tzinfo=timezone.utc))
        self.assertEqual((out["runs"], out["jobs_measured"], out["total"], out["max_per_hour"]), (2, 2, 50, 50))
        self.assertEqual(out["busiest_hours"], [("2026-12-18T10", 50)])
        self.assertEqual(out["observed_utc_hour"]["jobs_with_hourly_annotations"], 1)
        self.assertEqual(out["observed_utc_hour"]["total"], 30)
        self.assertEqual(out["observed_utc_hour"]["max_per_hour"], 20)


class Resilience(unittest.TestCase):
    def test_api_retries_transient_failures_then_succeeds(self):
        calls = []
        def fake_run(cmd, **kw):
            calls.append(cmd)
            class R:
                returncode = 1 if len(calls) < 3 else 0
                stdout = "" if len(calls) < 3 else '{"ok": true}'
                stderr = "HTTP 502"
            return R
        waits = []
        with mock.patch.object(ra.subprocess, "run", fake_run):
            self.assertEqual(ra._api("repos/o/r/x", sleep=waits.append), {"ok": True})
        self.assertEqual((len(calls), waits), (3, [2, 4]))

    def test_api_gives_up_with_a_clear_error(self):
        class R:
            returncode, stdout, stderr = 1, "", "HTTP 502 Bad Gateway"
        with mock.patch.object(ra.subprocess, "run", lambda *a, **k: R), \
             self.assertRaisesRegex(ra.ApiError, "HTTP 502"):
            ra._api("repos/o/r/x?per_page=1", attempts=2, sleep=lambda s: None)

    def test_report_declares_gaps_instead_of_counting_them_as_zero(self):
        def api(path):
            if "/workflows/deploy.yml/runs" in path:
                return {"workflow_runs": [{"id": 1, "created_at": "2026-12-18T10:05:00Z"}, {"id": 2, "created_at": "2026-12-18T11:05:00Z"}]}
            if "/workflows/" in path:
                return {"workflow_runs": []}
            if "/runs/1/jobs" in path:
                raise ra.ApiError("jobs: HTTP 502")
            if "/runs/2/jobs" in path:
                return {"jobs": [{"id": 22, "started_at": "2026-12-18T11:06:00Z"}]}
            if "/22/annotations" in path:
                return [{"title": ra.TITLE, "message": "api.open-meteo.com=20"}]
            raise AssertionError(path)
        out = ra.report("o/r", 7, "api.open-meteo.com", api=api, now=datetime(2026, 12, 18, 12, tzinfo=timezone.utc))
        self.assertEqual((out["runs"], out["total"], out["api_errors"], out["complete"]), (2, 20, 1, False))
        self.assertIn("HTTP 502", out["api_error_samples"][0])


class Wiring(unittest.TestCase):
    def test_scheduled_acquisition_jobs_count_requests(self):
        targets = {"deploy": "export-and-deploy", "nwp-capture": "capture", "a1-ensemble-archive": "prepare",
                   "nwp-station-archive": "capture", "ax-experimental": "ax", "alp-operate": "operation"}
        self.assertEqual({f"{w}.yml" for w in targets}, set(ra.WORKFLOWS))
        for wf, job in targets.items():
            text = (ROOT / f".github/workflows/{wf}.yml").read_text(encoding="utf-8")
            m = re.search(rf"^  {re.escape(job)}:\n(.*?)(?=^  [\w-]+:\n|\Z)", text, re.S | re.M)
            self.assertIsNotNone(m, wf)
            block = m.group(1)
            self.assertRegex(block, r"\n      METEO_REQUEST_LOG: \$\{\{ github.workspace \}\}/\.request-log\.jsonl", wf)
            self.assertRegex(block, r"\n      PYTHONPATH: \$\{\{ github.workspace \}\}/scripts/audit", wf)
            last = block.rstrip().rsplit("\n      - name:", 1)[1]
            self.assertIn("Count HTTP requests by host", last, wf)
            self.assertIn("if: always()", last, wf)
            self.assertIn("run: python3 scripts/request_audit.py summarize", last, wf)

if __name__ == "__main__":
    unittest.main()
