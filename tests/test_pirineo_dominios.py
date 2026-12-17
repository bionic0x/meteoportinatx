"""B5: arquitectura multidominio (preparada; solo el oriental se publica)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import pirineo_dominios as dm  # noqa: E402


class Domains(unittest.TestCase):
    def test_published_domains_and_sepi_does_not_extend(self):
        # Aran y Benasque, publicados por decisión del titular del 17/12/2026; SEPI sigue solo en el oriental.
        self.assertEqual(dm.published_domains(), ["oriental", "aran", "benasque"])
        for d in ("aran", "benasque"):
            self.assertTrue(dm.DOMINIOS[d]["decision"])
        self.assertTrue(dm.sepi_applicable("oriental"))
        for d in ("aran", "benasque", "tena", "jacetania"):
            self.assertFalse(dm.sepi_applicable(d))

    def test_known_places_fall_in_their_domain(self):
        places = {"oriental": [(42.540, 1.719), (42.433, 1.928)], "aran": [(42.72, 0.95), (42.70, 0.83)],
                  "benasque": [(42.60, 0.52), (42.68, 0.61)], "tena": [(42.77, -0.33), (42.80, -0.41)],
                  "jacetania": [(42.71, -0.52), (42.79, -0.53)]}
        for dom, pts in places.items():
            for lat, lon in pts:
                self.assertEqual(dm.domain_of(lat, lon), dom, (lat, lon))
        self.assertEqual(dm.domain_of(None, 1.0), "PENDIENTE_METADATOS")
        self.assertEqual(dm.domain_of(41.4, 2.17), "FUERA_DE_DOMINIO")

    def test_boxes_do_not_overlap(self):
        boxes = list(dm.DOMINIOS.items())
        for i, (a, da) in enumerate(boxes):
            for b, db in boxes[i + 1:]:
                la0, la1, lo0, lo1 = da["caja"]
                lb0, lb1, mo0, mo1 = db["caja"]
                overlap = la0 < lb1 and lb0 < la1 and lo0 < mo1 and mo0 < lo1
                self.assertFalse(overlap, (a, b))

    def test_registry_p1_pending_without_coordinates(self):
        from pirineo import CNP_REGISTRY
        a = dm.assign_stations(CNP_REGISTRY)
        self.assertEqual(a["envalira"]["estado"], "ACTIVA")
        self.assertEqual(a["envalira"]["dominio"], "oriental")
        self.assertEqual(a["pladeberet"]["estado"], "PENDIENTE_METADATOS")
        self.assertEqual(a["pladeberet"]["dominio"], "aran")                # declarado por zona, sin posición
        self.assertEqual((a["baqueira"]["estado"], a["baqueira"]["dominio"]), ("ACTIVA", "aran"))   # coordenadas del operador
        self.assertEqual((a["cerler"]["estado"], a["cerler"]["dominio"]), ("ACTIVA", "benasque"))
        self.assertEqual(a["sallent"]["dominio"], "tena")
        self.assertEqual(a["candanchu"]["dominio"], "jacetania")
        self.assertTrue(all(v["dominio"] for v in a.values()))

    def test_incoherent_coordinates_flagged(self):
        a = dm.assign_stations({"x": {"lat": 42.54, "lon": 1.72, "zona": "Aran · esquí", "activa": False}})
        self.assertEqual(a["x"]["estado"], "INCOHERENTE")

    def test_activation_requires_decision_permission_and_station(self):
        # Con un dominio aún preparado (Tena): las mismas tres condiciones que se cumplieron en Aran y Benasque.
        reg = {"b": {"lat": 42.77, "lon": -0.33, "zona": "Tena", "activa": False}}
        a = dm.assign_stations(reg)
        self.assertFalse(dm.can_activate("tena", a, True)[0])                 # sin decisión del titular
        dm.DOMINIOS["tena"]["decision"] = "prueba"
        self.addCleanup(dm.DOMINIOS["tena"].__setitem__, "decision", None)
        self.assertFalse(dm.can_activate("tena", a, False)[0])                # sin permiso
        self.assertTrue(dm.can_activate("tena", a, True)[0])
        self.assertFalse(dm.can_activate("tena", dm.assign_stations({"c": {"lat": None, "lon": None, "zona": "Tena"}}), True)[0])

    def test_compare_slopes_skips_missing(self):
        recs = [{"dominio": "oriental", "vertiente": "sur", "t": 1.0}, {"dominio": "oriental", "vertiente": "sur", "t": 3.0},
                {"dominio": "aran", "vertiente": "norte", "t": None}, {"dominio": "aran", "vertiente": "norte", "t": -1.0}]
        r = dm.compare_slopes(recs, "t")
        self.assertEqual(r["oriental/sur"], {"n": 2, "mediana": 2.0})
        self.assertEqual(r["aran/norte"]["n"], 1)


if __name__ == "__main__":
    unittest.main()
