"""Paquetes de evidencias Ante/NEXUS: evidencias con SHA-256, FALTA visible y clases separadas."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ante_paquetes as ap  # noqa: E402


class Packages(unittest.TestCase):
    def test_missing_evidence_and_classes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "docs").mkdir()
            (root / "docs/a.md").write_text("x")
            reg = {"toolkit": {"repo": "r", "commit": "c"}, "equipos": [{
                "id": "T1", "trabajo": "w", "pr": 1, "objetivo": "o", "perfiles": [{"slug": "s", "ruta": "x/s.md", "sha256": "ab"}],
                "evidencias": ["docs/a.md", "docs/no.md", "ejecución en modo simulacion"],
                "clases": {"implementacion": "hecha"}, "aceptacion": ["a"]}]}
            (root / "reg.json").write_text(json.dumps(reg))
            ap.build([root / "reg.json"], root / "out", root)
            txt = (root / "out/T1.md").read_text()
            self.assertIn("**FALTA**", txt)
            self.assertIn("(no es un fichero", txt)
            self.assertIn("| Habilidad predictiva demostrada (prospectiva) | ninguna |", txt)
            self.assertIn("Solo lectura", txt)
            self.assertIn("[T1](T1.md)", (root / "out/README.md").read_text())

    def test_real_registries_render(self):
        root = Path(__file__).resolve().parents[1]
        for reg in ("docs/ante/fase-b-equipos.json", "docs/ante/fase-c-equipos.json"):
            r = json.loads((root / reg).read_text(encoding="utf-8"))
            for t in r["equipos"]:
                self.assertTrue(ap.render(t, r["toolkit"], root).startswith("# Paquete"))


if __name__ == "__main__":
    unittest.main()
