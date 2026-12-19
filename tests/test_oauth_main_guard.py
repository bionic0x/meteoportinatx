"""Main-only guards on legacy credential-bearing archive jobs."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1] / ".github" / "workflows"
JOBS = {
    "archive-gdrive.yml": ("archive",),
    "archive-gdrive-verify.yml": ("verify",),
    "nwp-capture.yml": ("capture", "evo", "relanzar"),
}


class OAuthMainGuardTests(unittest.TestCase):
    def test_legacy_archive_jobs_require_trusted_main(self):
        for name, expected in JOBS.items():
            source = (ROOT / name).read_text(encoding="utf-8")
            jobs = source.split("\njobs:\n", 1)[1]
            blocks = re.split(r"\n(?=  [\w-]+:\n)", "\n" + jobs)
            for job in expected:
                with self.subTest(workflow=name, job=job):
                    block = next(b for b in blocks if b.startswith(f"  {job}:\n"))
                    guard = next(line for line in block.splitlines() if line.startswith("    if: "))
                    self.assertTrue(guard.startswith(
                        "    if: ${{ github.repository == 'bionic0x/meteoportinatx' && "
                        "github.ref == 'refs/heads/main' && ("
                    ))
                    self.assertNotIn("pull_request:", source.split("\njobs:\n", 1)[0])


if __name__ == "__main__":
    unittest.main()
