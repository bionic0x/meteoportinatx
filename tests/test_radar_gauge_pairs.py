"""Archivo de pares radar–pluviómetro (#21): idempotencia, descarte de malformados, ausencia ≠ 0."""
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import radar_gauge_pairs as rg  # noqa: E402


def core(pares, cid="c1"):
    return {"cycle_id": cid, "engine": "x", "governance": {"bias_radar_gauge": {"n": 0, "pares_nuevos": pares}}}


P = {"t": "2026-12-16T10:00:00+00:00", "reading": "10:00", "gauge": 2.0, "station": "A", "dist_km": 3.0, "at": "pluviometro",
     "marshall_palmer": 1.5}


class Pares(unittest.TestCase):
    def setUp(self):
        self.f = Path(tempfile.mkdtemp()) / "x" / "pares.jsonl"

    def test_anade_y_es_idempotente(self):
        self.assertEqual(rg.anadir(core([P]), self.f), 1)
        self.assertEqual(rg.anadir(core([P], "c2"), self.f), 0)          # misma lectura: no se repite
        self.assertEqual(len(self.f.read_text().splitlines()), 1)
        self.assertEqual(json.loads(self.f.read_text())["ciclo"], "c1")

    def test_lectura_nueva_si_se_anade(self):
        rg.anadir(core([P]), self.f)
        self.assertEqual(rg.anadir(core([{**P, "reading": "10:10"}]), self.f), 1)

    def test_sin_pares_no_escribe_nada(self):
        self.assertEqual(rg.anadir(core([]), self.f), 0)
        self.assertFalse(self.f.exists())                                  # ausencia = UNKNOWN, no un archivo de ceros
        self.assertEqual(rg.anadir({"governance": {}}, self.f), 0)

    def test_malformados_se_descartan_sin_rellenar(self):
        malo = {**P, "gauge": None}
        self.assertEqual(rg.anadir(core([malo, "x", {**P, "station": None}]), self.f), 0)

    def test_el_motor_publica_solo_los_pares_de_este_ciclo(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
        import portinatx_degen as d
        from datetime import datetime, timezone
        gauges = type("G", (), {"available": True, "metrics": {"stations": [
            {"nombre": "A", "t": "10:00", "rate": 2.0, "near": True, "dist_km": 3.0, "radar_qpe": {"marshall_palmer": 1.5}}]}})()
        radar = type("R", (), {"available": True, "metrics": {}})()
        st = {}
        t = datetime(2026, 12, 16, 10, 0, tzinfo=timezone.utc)
        b1 = d.update_bias(st, t, radar, gauges)
        self.assertEqual(len(b1["pares_nuevos"]), 1)
        b2 = d.update_bias(st, t, radar, gauges)                           # misma lectura: no es nueva
        self.assertEqual(b2["pares_nuevos"], [])

    def test_tipos_raros_y_valores_no_finitos_se_descartan_sin_romper(self):
        malos = [{**P, "reading": ["x"]}, {**P, "station": {"a": 1}}, {**P, "gauge": float("nan")},
                 {**P, "dist_km": float("inf")}, {**P, "gauge": True}, {**P, "t": "x" * 500}]
        self.assertEqual(rg.anadir(core(malos), self.f), 0)

    def test_solo_se_copian_claves_conocidas_y_hay_tope(self):
        extra = {**P, "evil": "x" * 10000, "marshall_palmer": 1.5}
        rg.anadir(core([extra]), self.f)
        r = json.loads(self.f.read_text())
        self.assertNotIn("evil", r)
        self.assertEqual(r["marshall_palmer"], 1.5)
        muchos = [{**P, "reading": str(i)} for i in range(rg.MAX_PARES_CICLO + 50)]
        self.assertEqual(len(rg.pares_del_ciclo(core(muchos))), rg.MAX_PARES_CICLO)

    def test_nested_malformed_and_physical_bounds(self):
        for value in ([], 1, {"governance": "bad"}, {"governance": {"bias_radar_gauge": [1]}}):
            self.assertEqual(rg.pares_del_ciclo(value), [])
        bad = [{**P, "gauge": -1}, {**P, "dist_km": -1}, {**P, "at": "other"},
               {**P, "t": "2026-12-16T10:00:00"}, {**P, "marshall_palmer": -1},
               {**P, "station": ""}, {**P, "t": "not-a-date"}]
        self.assertEqual(rg.pares_del_ciclo(core(bad)), [])
        self.assertEqual(rg.pares_del_ciclo(core([{**P, "arbitrary": 1}]))[0].get("arbitrary"), None)

    def test_check_deduplicates_like_append(self):
        self.assertEqual(len(rg.pares_nuevos(core([P, P]), self.f)), 1)
        self.assertEqual(rg.anadir(core([P, P]), self.f), 1)
        self.assertEqual(len(rg.pares_nuevos(core([P]), self.f)), 0)

    def test_cap_before_append_and_check(self):
        with patch.object(rg, "MAX_BYTES_ARCHIVO", 10):
            with self.assertRaises(SystemExit):
                rg.anadir(core([P]), self.f)
            self.assertFalse(self.f.exists())
            self.f.parent.mkdir(parents=True)
            self.f.write_text("x" * 11)
            with self.assertRaises(SystemExit):
                rg.pares_nuevos(core([P]), self.f)


if __name__ == "__main__":
    unittest.main()
