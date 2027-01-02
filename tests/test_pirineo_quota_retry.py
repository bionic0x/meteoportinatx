"""Un 429 momentáneo de Open-Meteo no deja la publicación sin cota de nieve; fuera de ella no se espera ni se insiste."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import pirineo as pi  # noqa: E402


def quota(headers=None, code=429):
    exc = RuntimeError("GET falló")
    exc.__cause__ = HTTPError("https://example.invalid", code, "x", headers or {}, None)
    return exc


class QuotaRetry(unittest.TestCase):
    def run_sources(self, plan, env="65"):
        """plan: {fuente: [resultado o excepción por intento]}. Devuelve datos, estados, orden de llamadas y esperas."""
        calls, srcs = [], {}

        def source(name):
            def fn():
                calls.append(name)
                value = plan[name].pop(0)
                if isinstance(value, Exception):
                    raise value
                return value
            return fn
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pi, "HOME", Path(tmp)), \
             mock.patch.dict("os.environ", {pi.QUOTA_RETRY_ENV: env}), mock.patch.object(pi.time, "sleep") as sleep:
            out = pi._main_sources([(n, source(n)) for n in ("puntos", "malla", "perfil")], srcs)
        return out, srcs, calls, [c.args[0] for c in sleep.call_args_list]

    def test_recovers_after_one_wait_with_the_profile_first(self):
        out, srcs, calls, waits = self.run_sources({"puntos": [{"a": 1}], "malla": [quota(), {"b": 2}], "perfil": [quota(), {"c": 3}]})
        self.assertEqual(out, {"puntos": {"a": 1}, "malla": {"b": 2}, "perfil": {"c": 3}})
        self.assertEqual(calls, ["puntos", "malla", "perfil", "perfil", "malla"])
        self.assertEqual(waits, [65.0])
        self.assertEqual(srcs["puntos"], "ok")
        self.assertIn("segundo intento", srcs["perfil"])

    def test_a_second_429_stops_everything(self):
        out, srcs, calls, waits = self.run_sources({"puntos": [quota()], "malla": [quota()], "perfil": [quota(), quota()]})
        self.assertEqual((out, calls[3:], waits), ({}, ["perfil"], [65.0]))
        self.assertTrue(all(s.startswith("error") for s in srcs.values()))
        long = quota()
        long.args = ("GET falló (https://api.open-meteo.com/v1/forecast): HTTP Error 429: Too Many Requests",)
        _, srcs, _, _ = self.run_sources({"puntos": [long, long], "malla": [{}], "perfil": [{}]})
        self.assertLessEqual(len(srcs["puntos"] + " → respaldo MET Norway ok"), 140, "la interfaz recorta a 140")

    def test_outside_publication_nothing_waits_or_repeats(self):
        for env in ("", "0", "x"):
            _, _, calls, waits = self.run_sources({"puntos": [{}], "malla": [{}], "perfil": [quota()]}, env)
            self.assertEqual((calls, waits), (["puntos", "malla", "perfil"], []))

    def test_only_429_and_retry_after_is_respected(self):
        for exc in (quota(code=500), RuntimeError("red"), quota({"Retry-After": "3600"})):
            _, _, calls, waits = self.run_sources({"puntos": [{}], "malla": [{}], "perfil": [exc]})
            self.assertEqual((len(calls), waits), (3, []))
        _, _, _, waits = self.run_sources({"puntos": [{}], "malla": [{}], "perfil": [quota({"Retry-After": "90"}), {}]})
        self.assertEqual(waits, [90.0])

    def test_only_the_publication_enables_it(self):
        deploy = (ROOT / ".github/workflows/deploy.yml").read_text(encoding="utf-8")
        self.assertEqual(deploy.count(pi.QUOTA_RETRY_ENV), 1)
        self.assertNotIn(pi.QUOTA_RETRY_ENV, (ROOT / "render.yaml").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
