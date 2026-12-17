"""Experimento de recalibración del relieve: el resultado está publicado y no toca el modelo operativo (sin red)."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "docs/datos/experimentos/recalibracion-relieve-2026-12.json"


class Experimento(unittest.TestCase):
    def setUp(self):
        self.r = json.loads(RES.read_text(encoding="utf-8"))

    def test_aplicada_la_configuracion_elegida(self):
        """El relieve operativo lleva la configuración «elegida» del experimento, documentada en el JSON."""
        self.assertEqual(self.r["estado"], "EXPERIMENTAL")
        e = self.r["elegido_cota_fisica"]
        m = json.loads((ROOT / "src/pirineo_orografia.json").read_text(encoding="utf-8"))["modelo"]
        self.assertAlmostEqual(m["humedad_por_sector"]["45"]["Cw"], 0.0035 * e["f_ne"], places=9)
        self.assertAlmostEqual(m["humedad_por_sector"]["90"]["Cw"], 0.006 * e["f_e"], places=9)
        self.assertEqual(m["humedad_por_sector"]["135"]["Cw"], 0.007)                 # el SE no cambia
        self.assertEqual(m["tau_c_s"], 1000.0)
        self.assertEqual({k for k, v in m["tau_f_s"].items() if v == e["tau_f"]}, {"0.0", "292.5", "315.0", "337.5"})
        self.assertIn("EXPERIMENTO-RECALIBRACION-RELIEVE", m["calibracion"]["documento"])

    def test_el_contraste_publicado_coincide_con_la_prediccion(self):
        """Tras aplicar, el contraste del bloque empírico reproduce lo que predijo el experimento."""
        emp = json.loads((ROOT / "src/pirineo_saber_local.json").read_text(encoding="utf-8"))["empirico"]["estaciones"]
        for k, rho in self.r["elegido_cota_fisica"]["xema"].items():
            self.assertAlmostEqual(emp[k]["contraste_modelo"]["spearman"], rho, delta=0.03, msg=k)

    def test_reproduce_el_modelo_actual(self):
        for k, v in self.r["reproduccion_modelo_actual"].items():
            self.assertLessEqual(v["max_dif_mmh"], 0.1, k)

    def test_validacion_dejando_una_estacion_fuera(self):
        loso = self.r["loso"]
        self.assertEqual(set(loso), {"Z3", "Z9", "DG", "ZC"})
        for k, v in loso.items():
            self.assertLessEqual(v["elegido_con_las_otras"]["tau_f"], self.r["loso_cota_tau_f"], k)
        self.assertGreater(self.r["loso_media_elegido"], self.r["loso_media_actual"])

    def test_control_independiente_registrado(self):
        self.assertGreaterEqual(len(self.r["control_mf"]), 10)
        e = self.r["elegido_cota_fisica"]
        self.assertLessEqual(e["mf_empeoran"], e["mf_mejoran"])


class ContrasteIndependiente(unittest.TestCase):
    def test_sin_ajuste_y_configuraciones_fijadas(self):
        r = json.loads((ROOT / "docs/datos/experimentos/contraste-nivosas-2026-12.json").read_text(encoding="utf-8"))
        self.assertEqual(r["estado"], "EXPERIMENTAL")
        self.assertEqual(r["configuraciones"]["elegida"], {"f_ne": 0.1, "f_e": 0.5, "tau_f": 2500.0})
        self.assertGreaterEqual(len(r["rho_por_estacion"]), 3)
        import importlib.util
        spec = importlib.util.spec_from_file_location("efi", ROOT / "scripts/saber_local_eficiencia.py")
        efi = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(efi)
        puntos_ajuste = {e["punto"] for e in efi.ESTACIONES.values()}
        puntos_contraste = {e["punto"] for e in r["estaciones"].values()}
        self.assertTrue(puntos_contraste.isdisjoint(puntos_ajuste))                       # no son los puntos de ajuste
        self.assertEqual(sum(k.startswith("rango_") for k in r["configuraciones"]), 7)  # 8 esquinas, una es la elegida


class ContrastesAndorraYEra5(unittest.TestCase):
    def test_sma_publicado_sin_ajuste(self):
        r = json.loads((ROOT / "docs/datos/experimentos/contraste-sma-andorra-2026-12.json").read_text(encoding="utf-8"))
        self.assertEqual(r["configuraciones"]["elegida"], {"f_ne": 0.1, "f_e": 0.5, "tau_f": 2500.0})
        self.assertGreaterEqual(len(r["rho_espesor"]), 5)
        self.assertIn("neu", " ".join(r["limites"]))                       # la interpretación de la variable consta

    def test_era5_rumbo_meteorologico(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("era5", ROOT / "scripts/era5_700_sondeo.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        self.assertEqual(m.a_sondeo(0.0, -10.0), [0.0, 10.0])    # sopla hacia el sur: viene del N
        self.assertEqual(m.a_sondeo(-10.0, 0.0)[0], 90.0)        # hacia el oeste: viene del E
        self.assertEqual(m.a_sondeo(10.0, 10.0)[0], 225.0)       # hacia el NE: viene del SW
        self.assertEqual(m.peticion(2020)["pressure_level"], ["700"])
        bl = m.bloques(2009, 2025)                                 # bloques bajo el límite de coste del CDS
        self.assertEqual(bl, [(2009, 2012), (2013, 2016), (2017, 2020), (2021, 2024), (2025, 2025)])
        u = m.peticion_unica(*bl[0])
        self.assertEqual((u["year"][0], u["year"][-1]), ("2009", "2013"))
        self.assertEqual(sorted(u["month"]), ["01", "02", "03", "04", "11", "12"])
        campos = len(u["year"]) * len(u["month"]) * len(u["day"]) * len(u["time"]) * len(u["variable"])
        self.assertLess(campos, 5000)                                # la petición de 17 temporadas (~13 400) se rechazó
        reqs = m.peticiones(2020)                                 # meses exactos de la temporada 2020-21
        self.assertEqual([(r["year"], r["month"]) for _, r in reqs], [(["2020"], ["11", "12"]), (["2021"], ["01", "02", "03", "04"])])

    def test_era5_reutiliza_trabajos_y_pide_solo_lo_que_falta(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("era5", ROOT / "scripts/era5_700_sondeo.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        previo = m.peticion(2009, ("11", "12"))                     # trabajo antiguo, de media temporada
        self.assertEqual(m.cubre(previo), {(2009, 11), (2009, 12)})
        self.assertEqual(m.cubre({**previo, "variable": ["temperature"]}), set())        # otra variable: no sirve
        self.assertEqual(m.cubre({**previo, "area": [44, 0, 42, 3]}), set())             # otra caja: no sirve
        self.assertEqual(m.cubre({**previo, "pressure_level": "700", "year": "2009"}), {(2009, 11), (2009, 12)})
        todo = set().union(*(m.unidades_temporada(y) for y in range(2009, 2026)))
        self.assertEqual(m.plan(2009, 2025, todo), [])                                    # nada que pedir
        cubierto = todo - {(2014, 2)}                                                     # falta un mes de 2013-14
        self.assertEqual(m.plan(2009, 2025, cubierto), [(2013, 2016)])

    def test_era5_rechazos_bajan_el_limite_o_parten_la_pieza(self):
        import importlib.util
        import tempfile
        spec = importlib.util.spec_from_file_location("era5", ROOT / "scripts/era5_700_sondeo.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        # La última temporada se pide por meses exactos: nada de noviembre–diciembre del año en curso.
        p = m.piezas(2021, 2025, set(), anio_actual=2026)
        self.assertEqual(p, [("b", 2021, 2024), ("m", 2025, ("11", "12")), ("m", 2026, ("01", "02", "03", "04"))])
        self.assertEqual(m.parte(("b", 2013, 2016)), [("b", 2013, 2014), ("b", 2015, 2016)])
        self.assertEqual(m.parte(("b", 2013, 2013)), [("m", 2013, ("11", "12")), ("m", 2014, ("01", "02", "03", "04"))])
        self.assertEqual(m.parte(("m", 2013, ("11", "12"))), [])

        class Rem:
            def __init__(self, rid, estado):
                self.request_id, self.status = rid, estado

            @property
            def results_ready(self):
                raise RuntimeError("The job has been rejected\nToo many queued requests")

        class Cliente:                  # el CDS de mentira acepta un solo trabajo en cola a la vez
            def __init__(self):
                self.enviados, self.activos = [], 0

            def submit(self, ds, req):
                rid = f"j{len(self.enviados)}"
                self.enviados.append(rid)
                if self.activos >= 1:
                    return Rem(rid, "rejected")
                self.activos += 1
                return Rem(rid, "accepted")

        cli = Cliente()
        pend = {"previo": Rem("previo", "accepted")}
        cli.activos = 1
        por = [("b", 2013, 2016), ("b", 2017, 2020)]
        with tempfile.TemporaryDirectory() as d, self.assertRaises(SystemExit) as fin:
            m.espera(cli, Path(d), pend, por, {}, {(2014, 1)}, limite=3, max_min=-1, sondeo_s=0,
                     t0=0.0, dormir=lambda s: None)
        self.assertEqual(fin.exception.code, 3)                 # tiempo agotado, no error
        self.assertEqual(por, [("b", 2013, 2016), ("b", 2017, 2020)])    # nada perdido: se reenvían al liberarse
        self.assertEqual(list(pend), ["previo"])                         # el trabajo en cola sigue enganchado

    def test_era5_caducados_rechazos_solos_y_permanentes(self):
        import importlib.util
        import tempfile
        spec = importlib.util.spec_from_file_location("era5", ROOT / "scripts/era5_700_sondeo.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)

        class Rem:
            def __init__(self, rid, estado, req=None, razon="Too many queued requests"):
                self.request_id, self.status, self.request, self.razon = rid, estado, req or {}, razon

            @property
            def results_ready(self):
                raise RuntimeError(self.razon)

            def download(self, destino):
                raise OSError("resultado caducado")

        class Cliente:
            def __init__(self, estado="accepted", razon=""):
                self.enviados, self.estado, self.razon = [], estado, razon

            def submit(self, ds, req):
                self.enviados.append(req)
                return Rem(f"j{len(self.enviados)}", self.estado, req, self.razon)

        def corre(cli, pend, por):
            with tempfile.TemporaryDirectory() as d:
                with self.assertRaises(SystemExit) as fin:
                    m.espera(cli, Path(d), pend, por, {}, {(2009, 11), (2009, 12)}, limite=1, max_min=-1,
                             sondeo_s=0, t0=0.0, dormir=lambda s: None)
                f = Path(d) / "trabajos_invalidos.json"
                return fin.exception.code, (f.read_text() if f.exists() else "")

        # Un trabajo previo «successful» cuyo resultado caducó: sus meses se piden otra vez y no se reutiliza más.
        previo = Rem("viejo", "successful", m.peticion(2009, ("11", "12")))
        cli, por = Cliente(), []
        codigo, inval = corre(cli, {"viejo": previo}, por)
        self.assertEqual((codigo, inval), (3, '["viejo"]'))
        self.assertEqual(por, [("m", 2009, ("11", "12"))])                # vuelve a la cola por meses exactos
        # Rechazado estando solo: se parte en dos, no se pierde.
        cli, por = Cliente("rejected", "too large"), [("b", 2013, 2016)]
        self.assertEqual(corre(cli, {}, por)[0], 3)
        self.assertEqual(por[:2], [("b", 2013, 2014), ("b", 2015, 2016)])
        # Rechazo permanente (licencia): sale con 5 sin insistir.
        cli, por = Cliente("rejected", "Required licences not accepted"), [("b", 2013, 2016)]
        self.assertEqual(corre(cli, {}, por)[0], 5)
        self.assertEqual(len(cli.enviados), 1)

    def test_sma_columnas_fecha_y_celdas_vacias(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("sma", ROOT / "scripts/contraste_sma_andorra.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        filas = [["1/21/2020", "", "", "", "0.490", "", "4.8"],     # M/D/AAAA; espesor en m; precipitación
                 ["1/22/2020 1", "", "", "", "", "", "3.4"],        # espesor vacío: no es cero
                 ["12/3/2019", "", "", "", "9.900", "", "-1"]]      # fuera de rango: se descarta
        esp, rr = m.series(filas)
        self.assertEqual(esp, {"2020-01-21": 49.0})
        self.assertEqual(rr, {"2020-01-21": 4.8, "2020-01-22": 3.4})


if __name__ == "__main__":
    unittest.main()
