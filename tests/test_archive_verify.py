"""DATA-PERSIST: verificación de integridad y restauración del archivo (sin red)."""
import gzip
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import archive_snapshot as a  # noqa: E402
import archive_verify as v  # noqa: E402

T0 = datetime(2026, 11, 29, 0, 53, tzinfo=timezone.utc)


def files(n, absent=False):
    f = {"pirineo/core.json.gz": a.gz(json.dumps({"issued": f"ciclo-{n}"}).encode()),
         "portinatx/core.json.gz": a.gz(b'{"ok": true}')}
    if absent:
        f["portinatx/radar.json.gz"] = None
    return f


def build(root, hours):
    out = []
    for i, h in enumerate(hours):
        d, _ = a.write_snapshot(root, files(i, absent=(i == 1)), {"emision": {}, "errores": []},
                                T0 + timedelta(hours=h))
        out.append(d)
    return out


class Verify(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "snapshots"

    def tearDown(self):
        self.tmp.cleanup()

    def test_intact_chain_with_declared_absence_and_gap(self):
        build(self.root, [0, 6, 12, 30])
        rep = v.verify(self.root)
        self.assertTrue(rep["integro"], rep["errores"])
        self.assertEqual(rep["instantaneas"], 4)
        self.assertEqual(list(rep["ausentes"].values()), [["portinatx/radar.json.gz"]])   # declarado, no error
        self.assertEqual(len(rep["huecos"]), 1)                                            # 12 h → 30 h
        self.assertEqual(rep["huecos"][0]["horas"], 18.0)

    def test_corrupted_file_is_an_error(self):
        ds = build(self.root, [0, 6])
        (ds[1] / "pirineo/core.json.gz").write_bytes(a.gz(b'{"issued": "manipulado"}'))
        rep = v.verify(self.root)
        self.assertFalse(rep["integro"])
        self.assertTrue(any("SHA-256" in e for e in rep["errores"]))

    def test_missing_snapshot_breaks_chain(self):
        ds = build(self.root, [0, 6, 12])
        for p in sorted(ds[1].rglob("*"), reverse=True):
            p.unlink() if p.is_file() else p.rmdir()
        ds[1].rmdir()
        rep = v.verify(self.root)
        self.assertTrue(any("cadena rota" in e for e in rep["errores"]))

    def test_undeclared_file_and_resurrected_absent(self):
        ds = build(self.root, [0, 6])
        (ds[1] / "portinatx/radar.json.gz").write_bytes(b"x")     # declarado AUSENTE
        (ds[0] / "extra.txt").write_text("x")
        errs = v.verify(self.root)["errores"]
        self.assertTrue(any("declarado AUSENTE" in e for e in errs))
        self.assertTrue(any("no declarado" in e for e in errs))

    def test_last_n_uses_anchor_for_chain(self):
        build(self.root, [0, 6, 12, 18])
        rep = v.verify(self.root, last=2)
        self.assertTrue(rep["integro"], rep["errores"])
        self.assertEqual(rep["instantaneas"], 2)

    def test_restore_roundtrip_and_refusals(self):
        ds = build(self.root, [0, 6])
        snap = str(ds[1].relative_to(self.root))
        dest = Path(self.tmp.name) / "restaurado"
        res = v.restore(self.root, snap, dest)
        self.assertIn("pirineo/core.json", res["restaurados"])
        self.assertEqual(json.loads((dest / "pirineo/core.json").read_text())["issued"], "ciclo-1")
        self.assertEqual(res["ausentes"], ["portinatx/radar.json.gz"])
        self.assertTrue((dest / "manifest.json").is_file())
        with self.assertRaises(SystemExit):                         # nunca sobrescribe
            v.restore(self.root, snap, dest)
        (ds[1] / "pirineo/core.json.gz").write_bytes(gzip.compress(b"{}"))
        with self.assertRaises(SystemExit):                         # integridad fallida: no restaura
            v.restore(self.root, snap, Path(self.tmp.name) / "otro")
        self.assertFalse((Path(self.tmp.name) / "otro").exists())

    def test_cli_exit_codes(self):
        build(self.root, [0, 6])
        self.assertEqual(v.main(["verify", "--root", str(self.root)]), 0)


if __name__ == "__main__":
    unittest.main()
