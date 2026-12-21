import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import acquisition_budget as a
import acquisition_summary as s


class Budget(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.log = Path(self.tmp.name)/"trace.jsonl"
        env = patch.dict(os.environ, {"METEO_ACQUISITION_BUDGET":"1",
                                      "METEO_ACQUISITION_LOG":str(self.log)})
        env.start()
        self.addCleanup(env.stop)

    def test_result_and_trace(self):
        self.assertEqual(a.call("metar", lambda: 7), 7)
        self.assertEqual(s.summarize(self.log)["spans"][0]["state"],"RETURNED")

    def test_late_result_rejected(self):
        with patch.object(a.time,"monotonic",side_effect=[0,0,40,40]):
            with self.assertRaises(a.BudgetExceeded):
                a.call("metar",lambda: "late")
        self.assertEqual(s.summarize(self.log)["spans"][0]["state"],"BUDGET")

    def test_url_timeout_clamped(self):
        with patch.object(a,"_original",return_value="response") as opener:
            with patch.object(a,"remaining",return_value=3.0):
                self.assertEqual(a.bounded_urlopen("https://example.invalid",timeout=60),"response")
                self.assertEqual(opener.call_args.args[2],3.0)

    def test_interrupted_and_no_url(self):
        a.emit("START","metar","a",budget_seconds=25)
        row=s.summarize(self.log)["spans"][0]
        self.assertEqual(row["state"],"UNKNOWN_INTERRUPTED")
        self.assertIsNone(row["elapsed_seconds"])

    def test_model_allowlist(self):
        with self.assertRaises(ValueError):
            a.model("ensemble","secret-query",lambda x:x)
        self.assertFalse(self.log.exists())

    def test_parent_deadline_in_worker(self):
        from concurrent.futures import ThreadPoolExecutor
        from contextvars import copy_context
        with a.span('meta_15d', 1):
            with ThreadPoolExecutor(max_workers=1) as pool:
                left = pool.submit(copy_context().run, a.remaining).result()
                self.assertLessEqual(left, 1)
                self.assertGreater(left, 0)

    def test_portable_package_includes_budget_module(self):
        import ast
        build = Path(__file__).resolve().parents[1] / "scripts/build.py"
        tree = ast.parse(build.read_text(encoding="utf-8"))
        sources = next(ast.literal_eval(node.value) for node in tree.body
                       if isinstance(node, ast.Assign) and
                       any(isinstance(target, ast.Name) and target.id=="SOURCES"
                           for target in node.targets))
        self.assertIn("acquisition_budget.py", sources)

    def test_disabled_no_change(self):
        with patch.dict(os.environ,{"METEO_ACQUISITION_BUDGET":"0"}):
            self.assertEqual(a.call("unknown",lambda: 7),7)
        self.assertFalse(self.log.exists())


if __name__=="__main__":
    unittest.main()
