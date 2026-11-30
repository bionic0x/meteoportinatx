"""Aviso de caducidad de la clave de AEMET: decide por fecha, nunca muestra el secreto."""
import io
import os
import sys
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_credential_expiry as ce  # noqa: E402

TODAY = date(2026, 11, 11)


class Evaluate(unittest.TestCase):
    def test_absent_key_does_not_fail(self):
        self.assertTrue(ce.evaluate(False, None, TODAY)[0])
        self.assertTrue(ce.evaluate(False, "2027-02-11", TODAY)[0])

    def test_present_key_without_date_fails(self):
        ok, msg = ce.evaluate(True, "", TODAY)
        self.assertFalse(ok)
        self.assertIn("AEMET_KEY_EXPIRES", msg)

    def test_invalid_date_fails(self):
        self.assertFalse(ce.evaluate(True, "11/02/2027", TODAY)[0])

    def test_full_iso_timestamp_is_accepted(self):
        for value in ("2027-02-02 16:52:02+00:00", "2027-02-02T16:52:02Z", "2027-02-02"):
            with self.subTest(value=value):
                ok, msg = ce.evaluate(True, value, TODAY)
                self.assertTrue(ok)
                self.assertIn("2027-02-02", msg)

    def test_thresholds(self):
        cases = {"2027-02-11": True, "2026-11-26": True, "2026-11-25": False,
                 "2026-11-11": False, "2026-11-01": False}
        for when, expected in cases.items():
            with self.subTest(expires=when):
                self.assertEqual(ce.evaluate(True, when, TODAY)[0], expected)

    def test_expired_message_says_so(self):
        self.assertIn("CADUCÓ", ce.evaluate(True, "2026-11-01", TODAY)[1])


class MeteoFrance(unittest.TestCase):
    def test_absent_or_undated_key_does_not_fail(self):
        self.assertTrue(ce.evaluate_meteofrance(False, None, TODAY)[0])
        ok, msg = ce.evaluate_meteofrance(True, "", TODAY)
        self.assertTrue(ok)
        self.assertIn("METEOFRANCE_KEY_EXPIRES", msg)

    def test_dated_key_is_watched(self):
        self.assertTrue(ce.evaluate_meteofrance(True, "2027-11-11", TODAY)[0])
        self.assertFalse(ce.evaluate_meteofrance(True, "2026-11-20", TODAY)[0])
        self.assertFalse(ce.evaluate_meteofrance(True, "mañana", TODAY)[0])


def _jwt(payload):
    import base64
    import json
    enc = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()  # noqa: E731
    return f"{enc({'alg': 'HS256'})}.{enc(payload)}.firma"


class TokenExpiry(unittest.TestCase):
    def test_reads_only_exp(self):
        tok = _jwt({"sub": "persona@ejemplo.org", "exp": 1800000000})
        self.assertEqual(ce.jwt_expiry(tok).isoformat(), "2027-01-15")
        self.assertIsNone(ce.jwt_expiry("no-es-un-jwt"))
        self.assertIsNone(ce.jwt_expiry(_jwt({"sub": "x"})))
        self.assertIsNone(ce.jwt_expiry(_jwt({"exp": True})))

    def test_undated_meteofrance_uses_token_exp(self):
        today = date(2027, 1, 10)
        ok, msg = ce.evaluate_meteofrance(True, "", today, token_exp=date(2027, 1, 15))
        self.assertFalse(ok)
        self.assertIn("2027-01-15", msg)
        ok, _ = ce.evaluate_meteofrance(True, "", today, token_exp=None)
        self.assertTrue(ok)


class NeverRevealsSecret(unittest.TestCase):
    def test_output_and_summary_do_not_contain_the_key(self):
        secret = "SECRET-AEMET-VALUE-123"
        with mock.patch.dict(os.environ, {"AEMET_API_KEY": secret, "AEMET_KEY_EXPIRES": "2026-11-01",
                                          "METEOFRANCE_API_KEY": secret + "-MF",
                                          "GITHUB_STEP_SUMMARY": os.devnull}):
            out = io.StringIO()
            with redirect_stdout(out):
                code = ce.main()
        self.assertEqual(code, 1)
        self.assertNotIn(secret, out.getvalue())


if __name__ == "__main__":
    unittest.main()
