"""SEPI-OPS: detección de revisiones del CSV nivológico entre copias diarias (sin red)."""
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts" / "sepi"))

import archive_snapshot as a  # noqa: E402
import nivo_revisions as nr  # noqa: E402

HEAD = "num_massif;dat;altitude;exposition;pente;neigetot;equivalent_eau;ecoulement\n"
T0 = datetime(2026, 12, 1, 0, 53, tzinfo=timezone.utc)


def copy(root, day, rows, corrupt=False):
    data = a.gz((HEAD + "".join(rows)).encode())
    d, _ = a.write_snapshot(root, {nr.NIVO_NAME: data}, {}, T0 + timedelta(days=day))
    if corrupt:
        (d / nr.NIVO_NAME).write_bytes(a.gz(b"x"))


class Revisions(unittest.TestCase):
    def test_first_seen_series_revisions_and_gaps(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            copy(root, 0, ["71;20261130;2100;-1;0;10;30;0\n"])
            copy(root, 1, ["71;20261130;2100;-1;0;10;30;0\n", "71;20261201;2100;-1;0;15;40;0\n"])
            # día 2 sin copia (hueco declarado); día 3 revisa el 30-11
            copy(root, 3, ["71;20261130;2100;-1;0;12;33;0\n", "71;20261201;2100;-1;0;15;40;0\n"])
            copies, rejected = nr.load_copies(root)
            first, revs = nr.analyse(copies)
            s = nr.summary(copies, rejected, first, revs)
            self.assertEqual(s["copias_leidas"], 3)
            self.assertEqual(s["dias_sin_copia"], ["2026-12-03"])
            self.assertEqual(s["claves_revisadas"], 1)
            self.assertEqual(s["por_variable"]["neigetot"]["max_cambio_abs"], 2.0)
            self.assertEqual(s["por_variable"]["equivalent_eau"]["max_cambio_abs"], 3.0)
            # la serie «en emisión» conserva el primer valor publicado, no el revisado
            self.assertEqual(first[("71", "20261130", "2100")][1]["equivalent_eau"], 30.0)
            self.assertEqual(first[("71", "20261201", "2100")][0].date().isoformat(), "2026-12-02")

    def test_corrupted_copy_is_rejected_not_used(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            copy(root, 0, ["71;20261130;2100;-1;0;10;30;0\n"])
            copy(root, 1, ["71;20261130;2100;-1;0;99;99;0\n"], corrupt=True)
            copies, rejected = nr.load_copies(root)
            self.assertEqual(len(copies), 1)
            self.assertEqual(len(rejected), 1)
            self.assertEqual(nr.analyse(copies)[1], [])

    def test_cli_writes_outputs(self):
        with tempfile.TemporaryDirectory() as t:
            root, out = Path(t) / "snap", Path(t) / "out"
            copy(root, 0, ["71;20261130;2100;-1;0;10;30;0\n"])
            self.assertEqual(nr.main(["--root", str(root), "--out", str(out)]), 0)
            self.assertTrue((out / "serie_en_emision.csv").is_file())
            self.assertTrue((out / "resumen.json").is_file())


if __name__ == "__main__":
    unittest.main()
