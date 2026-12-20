"""#9 — sin permiso verificado no hay acceso automático a ClimayNievePirineos; lo manual sigue UNVERIFIED."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import pirineo as pi  # noqa: E402


class CnpGate(unittest.TestCase):
    """El repositorio ya tiene permisos/cnp.json (30-11-2026). Estas pruebas comprueban la PUERTA con un directorio
    de permisos vacío, que es lo que ocurriría tras una revocación (borrar el fichero)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_no_request_without_verified_permission(self):
        env = {k: v for k, v in os.environ.items() if k != pi.CNP_PERMISSION_ENV}
        env["METEO_PERMISSIONS_DIR"] = self.tmp.name
        with mock.patch.dict(os.environ, env, clear=True), \
             mock.patch.object(pi.pd, "http_get", side_effect=AssertionError("network call")) as http:
            with self.assertRaises(pi.CommunityPermissionError):
                pi.src_cnp()
            http.assert_not_called()

    def test_any_value_other_than_1_is_not_permission(self):
        with mock.patch.dict(os.environ, {pi.CNP_PERMISSION_ENV: "true", "METEO_PERMISSIONS_DIR": self.tmp.name}), \
             mock.patch.object(pi.pd, "http_get", side_effect=AssertionError("network call")):
            with self.assertRaises(pi.CommunityPermissionError):
                pi.src_cnp()

    def test_legacy_override_cannot_enable_the_adapter(self):
        for public in ("0", "1"):
            with self.subTest(public=public), \
                 mock.patch.dict(os.environ, {pi.CNP_PERMISSION_ENV: "1", "METEO_PUBLIC_BUILD": public,
                                              "METEO_PERMISSIONS_DIR": self.tmp.name}), \
                 mock.patch.object(pi.pd, "http_get") as http:
                with self.assertRaises(pi.CommunityPermissionError):
                    pi.src_cnp()
                http.assert_not_called()

    def test_parser_is_kept_for_authorized_or_manual_use(self):
        self.assertTrue(callable(pi.parse_cnp_table))


if __name__ == "__main__":
    unittest.main()
