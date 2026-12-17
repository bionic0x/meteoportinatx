"""Fase 0: archivo de capturas en Releases. Determinismo, verificación y no reemplazo (sin red)."""
import gzip
import importlib.util
import json
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ar", ROOT / "scripts/nwp_archivo_release.py")
ar = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ar)


def arbol(d: Path):
    (d / "operacional/ecmwf").mkdir(parents=True)
    (d / "indice").mkdir()
    (d / "operacional/ecmwf/a.json.gz").write_bytes(gzip.compress(b'{"x":1}', mtime=0))
    (d / "indice/20261201T224100Z.json").write_text(json.dumps({"captura_utc": "2026-12-01T22:41:00+00:00"}))


class FakeGitHub:
    def __init__(self, assets=None, existe=True):
        self.assets, self.existe, self.subidos = list(assets or []), existe, []

    def __call__(self, method, url, token, body=None, ctype=None):
        assert token == "t"
        if method == "GET":
            return (200, {"id": 7, "tag_name": "archivo-nwp-2026-12", "assets": self.assets}) if self.existe else (404, {})
        if "/releases?" not in url and url.endswith("/releases"):
            self.existe = True
            return 201, {"id": 7, "tag_name": json.loads(body)["tag_name"], "assets": []}
        self.subidos.append(url.split("name=")[1])
        return 201, {"digest": "sha256:" + ar.sha256(body)}


class Archivo(unittest.TestCase):
    def test_deterministic_package_and_verify(self):
        with tempfile.TemporaryDirectory() as d:
            arbol(Path(d) / "c")
            t1, m1 = ar.empaquetar(Path(d) / "c", Path(d) / "p1")
            t2, _ = ar.empaquetar(Path(d) / "c", Path(d) / "p2")
            self.assertEqual(t1.read_bytes(), t2.read_bytes())
            self.assertEqual(ar.verificar(t1, m1), [])
            t1.write_bytes(t1.read_bytes()[:-3] + b"xyz")
            self.assertTrue(ar.verificar(t1, m1))

    def test_monthly_tag(self):
        self.assertEqual(ar.tag_de("20261201T224100Z"), "archivo-nwp-2026-12")

    def test_publish_creates_release_and_never_replaces(self):
        with tempfile.TemporaryDirectory() as d:
            arbol(Path(d) / "c")
            t, m = ar.empaquetar(Path(d) / "c", Path(d) / "p")
            gh = FakeGitHub(existe=False)
            r = ar.publicar(Path(d) / "p", "o/r", "t", gh)
            self.assertEqual(set(r["assets"].values()), {"subido"})
            self.assertEqual(gh.subidos[-1], m.name)  # manifiesto al final
            same = [{"name": t.name, "digest": "sha256:" + ar.sha256(t.read_bytes())},
                    {"name": m.name, "digest": "sha256:" + ar.sha256(m.read_bytes())}]
            self.assertEqual(set(ar.publicar(Path(d) / "p", "o/r", "t", FakeGitHub(same))["assets"].values()), {"omitido"})
            otro = [{"name": t.name, "digest": "sha256:" + "0" * 64}]
            with self.assertRaises(ar.Conflict):
                ar.publicar(Path(d) / "p", "o/r", "t", FakeGitHub(otro))

    def test_exact_capture_never_merges_indices(self):
        records=[{"marca":"20261217T121500Z","tar":{"name":"first.tar.gz"},
                  "manifiesto":{"name":"first.manifest.json"}},
                 {"marca":"20261217T152402Z","tar":{"name":"second.tar.gz"},
                  "manifiesto":{"name":"second.manifest.json"}}]
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(ar,"listar",return_value=(records,[])):
                # Synthetic invalid data: only the requested mark may be considered.
                report=ar.recuperar("o/r",Path(d),"t",marca="20261217T121500Z",
                                   bajar=lambda *args: b"bad manifest")
            self.assertEqual(report["seleccionadas"],1)
            self.assertEqual(report["rechazadas"][0]["marca"],"20261217T121500Z")
            self.assertEqual(report["recuperadas"],[])
            with self.assertRaises(ValueError):
                ar.recuperar("o/r",Path(d),"t",marca="../../secrets")


if __name__ == "__main__":
    unittest.main()
