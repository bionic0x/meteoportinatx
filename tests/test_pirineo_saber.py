"""Saber local del Pirineo: tabla de testimonios, eficiencia XEMA por rumbo e integración en el relieve (sin red)."""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import pirineo_saber as saber  # noqa: E402
import pirineo_orografia as oro  # noqa: E402

spec = importlib.util.spec_from_file_location("efi", ROOT / "scripts/saber_local_eficiencia.py")
efi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(efi)


class Tabla(unittest.TestCase):
    def test_carga_y_toda_clase_tiene_fuente(self):
        doc = saber.load()
        self.assertIsNotNone(doc)
        for z in doc["zonas"].values():
            for t in z["testimonio"].values():
                self.assertIn(t["clase"], saber.CLASES)
                self.assertTrue(all(f in doc["fuentes"] for f in t["fuentes"]))

    def test_testimonio_sin_fuente_invalida_la_tabla(self):
        doc = json.loads((ROOT / "src/pirineo_saber_local.json").read_text(encoding="utf-8"))
        doc["zonas"]["capcir"]["testimonio"]["N"]["fuentes"] = ["no_existe"]
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "s.json"
            p.write_text(json.dumps(doc), encoding="utf-8")
            self.assertIsNone(saber.load(p))

    def test_zonas_sobre_puntos_reales_sin_duplicados(self):
        doc, puntos = saber.load(), set(oro.load()["puntos"])
        vistos = [p for z in doc["zonas"].values() for p in z["puntos"]]
        self.assertEqual(len(vistos), len(set(vistos)))
        self.assertTrue(set(vistos) <= puntos)

    def test_lectura_real_levante_en_la_molina_y_unknown_sin_testimonio(self):
        doc = saber.load()
        a = saber.lectura(doc, "la_molina", 125)
        self.assertEqual((a["rumbo"], a["testimonio"]["clase"]), ("SE", "muy_eficaz"))
        b = saber.lectura(doc, "la_molina", 270)            # W: sin testimonio en la zona
        self.assertIsNone(b["testimonio"]["clase"])
        self.assertNotEqual(b["testimonio"].get("clase"), "nulo")
        self.assertEqual(saber.lectura(doc, "pic_montcalm", 0)["estado"], "UNKNOWN")   # punto sin zona

    def test_auditoria_doble_escalon_y_contradiccion_cadi(self):
        doc = saber.load()
        a = saber.lectura(doc, "formigueres", 340)          # NNW en el Capcir
        self.assertIn("doble_escalon_oriental", a["reglas"])
        self.assertNotIn("doble_escalon_oriental", saber.lectura(doc, "formigueres", 125).get("reglas", []))
        cs = {c["id"]: c for c in doc["contradicciones"]}
        self.assertIn("UNKNOWN", cs["nw_cadi_nord"]["texto"])                 # no se promedia ni se decide
        self.assertTrue(all(f in doc["fuentes"] for c in cs.values() for f in c["fuentes"]))

    def test_informe_calibracion_reglas_informativas(self):
        doc = saber.load()
        ids = {r["id"] for r in doc["reglas"]}
        self.assertTrue({"levante_subregimenes", "lluvia_sobre_nieve_levante", "permeabilidad_collados"} <= ids)
        self.assertIn("levante_subregimenes", saber.lectura(doc, "formigueres", 125)["reglas"])
        self.assertIn("UNKNOWN", next(r for r in doc["reglas"] if r["id"] == "levante_subregimenes")["texto"])
        self.assertIn("EXPERIMENTO-RECALIBRACION-RELIEVE", oro.load()["modelo"]["calibracion"]["documento"])   # va por su experimento, no por esta capa

    def test_empirico_publicado_y_coherente(self):
        emp = saber.load()["empirico"]
        self.assertEqual(emp["estado"], "EXPERIMENTAL")
        for code, e in emp["estaciones"].items():
            self.assertEqual(e["estado"], "OK", code)
            self.assertEqual(set(e["relativa"]), set(saber.SECTORES))
            self.assertIsNotNone(e["contraste_modelo"]["spearman"])
        self.assertGreater(emp["estaciones"]["ZC"]["relativa"]["SE"], 3)    # Ulldeter vive del levante


class Eficiencia(unittest.TestCase):
    def test_unidad_mm_hasta_el_corte(self):
        self.assertEqual(efi.corrige_unidad("2021-11-14", 800.0), 80.0)
        self.assertEqual(efi.corrige_unidad("2021-11-15", 80.0), 80.0)

    def test_sector_coincide_con_el_modulo(self):
        for w in range(0, 360, 5):
            self.assertEqual(efi.sector(w), saber.sector(w))

    def test_flujo_media_vectorial_y_minimo_dos_sondeos(self):
        f = efi.flujo_diario({"2026-01-01T12": (350.0, 10.0), "2026-01-02T00": (10.0, 10.0), "2026-01-03T00": (90.0, 5.0)})
        self.assertAlmostEqual(f["2026-01-02"][0] % 360, 0.0, places=6)
        self.assertNotIn("2026-01-03", f)

    def test_eficiencia_y_dia_sin_espesor_no_cuenta(self):
        flujo = {"2026-01-02": (0.0, 10.0), "2026-01-03": (135.0, 10.0), "2026-01-04": (135.0, 10.0)}
        esp = {"2026-01-01": 10.0, "2026-01-02": 30.0, "2026-01-03": 31.0}     # 04 sin dato
        e = efi.eficiencia(esp, flujo)
        self.assertEqual(e["dias"]["SE"], 1)
        self.assertEqual(e["relativa"]["N"], 2.0)
        self.assertEqual(e["relativa"]["SE"], 0.0)
        self.assertIsNone(e["relativa"]["W"])
        self.assertEqual(efi.eficiencia({}, flujo)["estado"], "UNKNOWN")

    def test_contraste_detecta_sombra_del_modelo(self):
        rel = {s: 1.0 for s in efi.SECTORES}
        p_oro = [2.0] * 16
        p_oro[14] = 0.0                                     # NW sin forzamiento
        c = efi.contraste(rel, p_oro)
        self.assertEqual(c["discrepancias"][0]["rumbo"], "NW")
        self.assertEqual(efi.spearman([1, 2, 3], [1, 2, 3]), 1.0)


class Integracion(unittest.TestCase):
    def test_relieve_publica_saber_local_sin_tocar_la_cota(self):
        import pirineo
        r = pirineo.relieve_diag([], {}, None)
        self.assertIn("saber_local", r["orografia"])
        self.assertEqual(r["orografia"]["saber_local"]["estado"], "EXPERIMENTAL")
        p = r["orografia"]["puntos"]["est_la_molina"]
        self.assertIn("saber_local", p)
        self.assertIsNone(p.get("min24"))                   # sin perfil: la cota sigue UNKNOWN

    def test_con_perfil_real_la_capa_no_cambia_realce_ni_cota(self):
        from datetime import datetime, timedelta, timezone
        from unittest.mock import patch
        import pirineo
        now = datetime(2026, 11, 26, 3, 0, tzinfo=timezone.utc)
        perfil = [{"t": (now + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M"), "cota_copo_m": 1500, "pr_mm": 2.0,
                   "viento700_kmh": 50.0, "dir700": 125.0, "flujo": "SE"} for h in range(24)]
        pois = [{"id": "masella", "lat": 42.35, "lon": 1.9, "zona": "Cerdanya"}]
        con = pirineo.relieve_diag(pois, {"sur": perfil}, None, now=now)["orografia"]["puntos"]
        with patch.object(pirineo.saber, "load", return_value=None):
            sin = pirineo.relieve_diag(pois, {"sur": perfil}, None, now=now)["orografia"]["puntos"]
        self.assertEqual(sin["masella"]["saber_local"]["estado"], "UNKNOWN")
        quita = lambda d: {k: v for k, v in d.items() if k != "saber_local"}    # noqa: E731
        self.assertEqual({k: quita(v) for k, v in con.items()}, {k: quita(v) for k, v in sin.items()})
        sl = con["masella"]["saber_local"]
        self.assertEqual((sl["rumbo"], sl["testimonio"]["clase"]), ("SE", "muy_eficaz"))
        self.assertTrue(all(isinstance(f, str) for f in sl["testimonio"]["fuentes"]))   # solo ids por punto

    def test_json_con_forma_inesperada_es_unknown(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "m.json"
            for malo in ("[]", json.dumps({"schema": 1, "sectores": list(saber.SECTORES), "zonas": {"z": []}})):
                p.write_text(malo, encoding="utf-8")
                self.assertIsNone(saber.load(p))

    def test_tabla_carga_dentro_de_un_zipapp(self):
        src = ROOT / "src"
        with tempfile.TemporaryDirectory() as td:
            pyz = Path(td) / "t.pyz"
            with zipfile.ZipFile(pyz, "w") as z:
                for n in ("pirineo_saber.py", "pirineo_saber_local.json"):
                    z.write(src / n, n)
                z.writestr("__main__.py", "import pirineo_saber as s\nd = s.load()\nprint(len(d['zonas']) if d else 'NONE')\n")
            out = subprocess.run([sys.executable, "-I", str(pyz)], capture_output=True, text=True, timeout=60)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertNotEqual(out.stdout.strip(), "NONE")
            if sys.platform != "win32":
                # macOS temp directories can be reached through /var -> /private/var.
                alias = Path(td) / "alias"
                alias.symlink_to(Path(td).resolve(), target_is_directory=True)
                via_alias = subprocess.run([sys.executable, "-I", str(alias / pyz.name)],
                                           capture_output=True, text=True, timeout=60)
                self.assertEqual(via_alias.returncode, 0, via_alias.stderr)
                self.assertEqual(via_alias.stdout.strip(), out.stdout.strip())


if __name__ == "__main__":
    unittest.main()
