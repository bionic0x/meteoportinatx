"""F0: auditoría del archivo en Releases (pares, huellas, huecos, alertas) sin red."""
import importlib.util
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("au", ROOT / "scripts/nwp_archivo_auditoria.py")
au = importlib.util.module_from_spec(spec)
spec.loader.exec_module(au)
UTC = timezone.utc


def asset(name, size=10, digest="a" * 64):
    return {"name": name, "size": size, "digest": "sha256:" + digest, "url": "u/" + name}


class Auditoria(unittest.TestCase):
    def test_pairs_digest_and_incomplete(self):
        rel = {"tag_name": "archivo-nwp-2026-12", "assets": [
            asset("captura-20261201T221508Z.tar.gz"), asset("captura-20261201T221508Z.manifest.json"),
            asset("captura-20261202T044100Z.tar.gz", digest="b" * 64), asset("captura-20261202T044100Z.manifest.json"),
            asset("captura-20261202T104100Z.tar.gz"), asset("otro.txt")]}
        mans = {"captura-20261201T221508Z.manifest.json": {"tar_sha256": "a" * 64, "tar_bytes": 10},
                "captura-20261202T044100Z.manifest.json": {"tar_sha256": "a" * 64, "tar_bytes": 10}}
        r = au.auditar_release(rel, lambda a: mans[a["name"]])
        self.assertEqual(r["capturas_ok"], ["20261201T221508Z"])
        self.assertEqual(len(r["errores"]), 1)
        self.assertIn("digest", r["errores"][0])
        self.assertEqual(r["incompletas"], [{"marca": "20261202T104100Z", "falta": "manifiesto"}])
        self.assertEqual(r["ajenos"], ["otro.txt"])

    def test_gaps_including_tail_and_start(self):
        m = ["20261202T044100Z", "20261202T104100Z", "20261203T044100Z"]
        desde = datetime(2026, 12, 2, 0, 0, tzinfo=UTC)
        ahora = datetime(2026, 12, 3, 20, 0, tzinfo=UTC)
        hs = au.huecos(m, desde, ahora)
        self.assertEqual([h["horas"] for h in hs], [18.0, 15.3])
        self.assertEqual(hs[0]["capturas_perdidas_aprox"], 3)
        self.assertEqual(au.huecos(m[:2], desde, datetime(2026, 12, 2, 12, 0, tzinfo=UTC)), [])

    def test_full_verification_hook_reports_errors(self):
        rel = {"tag_name": "t", "assets": [asset("captura-20261201T221508Z.tar.gz"),
                                            asset("captura-20261201T221508Z.manifest.json")]}
        r = au.auditar_release(rel, lambda a: {"tar_sha256": "a" * 64, "tar_bytes": 10},
                               (1, lambda t, m: ["x: SHA-256 distinto"]))
        self.assertEqual(r["verificacion_completa"][0]["errores"], ["x: SHA-256 distinto"])
        self.assertTrue(r["errores"])


if __name__ == "__main__":
    unittest.main()
