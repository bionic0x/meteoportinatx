"""Security regression for A1 write-capable publication jobs (issue #259)."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
MANUAL = (
    "a1-climatology-3h-publish",
    "a1-climatology-publish",
    "a1-climatology-review",
)
SCHEDULED = ("a1-ensemble-archive", "a1-mf-matching", "nwp-station-archive")


class A1PublicationGuardTests(unittest.TestCase):
    def test_write_jobs_main_only(self):
        for name in MANUAL + SCHEDULED:
            with self.subTest(workflow=name):
                source = (ROOT / ".github" / "workflows" / f"{name}.yml").read_text(
                    encoding="utf-8"
                )
                header = source.split("\njobs:\n", 1)[0]
                self.assertNotRegex(header, r"(?m)^\s+pull_request(?:_target)?:")
                self.assertIn("  workflow_dispatch:", header)
                if name in SCHEDULED:
                    self.assertIn("  schedule:", header)
                jobs = source.split("\njobs:\n", 1)[1]
                blocks = re.split(r"\n(?=  [\w-]+:\n)", "\n" + jobs)
                write_jobs = [block for block in blocks if "contents: write" in block]
                self.assertEqual(len(write_jobs), 1)
                job = write_jobs[0]
                self.assertTrue(job.startswith("  publish:\n"))
                event = (
                    "github.event_name == 'workflow_dispatch'"
                    if name in MANUAL
                    else "(github.event_name == 'workflow_dispatch' || "
                    "github.event_name == 'schedule')"
                )
                expected = (
                    "    if: ${{ github.repository == 'bionic0x/meteoportinatx' && "
                    "github.ref == 'refs/heads/main' && " + event + " }}"
                )
                self.assertIn(expected, job.splitlines())
                preparation = {"a1-climatology-review": "review",
                               "a1-ensemble-archive": "prepare",
                               "a1-mf-matching": "capture",
                               "nwp-station-archive": "capture"}.get(name)
                if preparation:
                    block = next(b for b in blocks if b.startswith(f"  {preparation}:\n"))
                    self.assertIn(expected, block.splitlines())
                self.assertNotIn("github.event.pull_request", source)

    def test_read_only_unified_ci_preserves_pr_regression(self):
        source = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        header = source.split("\njobs:\n", 1)[0]
        self.assertIn("pull_request:", header)
        self.assertNotRegex(source, r"(?m)^\s+(?:contents|actions|issues|pages|id-token):\s*write\b")
                self.assertIn("  contents: read", source.split("\njobs:\n", 1)[0])


if __name__ == "__main__":
    unittest.main()
