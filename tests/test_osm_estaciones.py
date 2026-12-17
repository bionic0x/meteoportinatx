"""GEO-05: capa OSM por estación; pertenencia por polígono y asociación a pista con controles (sin red)."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("oe", ROOT / "scripts/osm_estaciones.py")
oe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(oe)


def g(*pts):
    return [{"lon": x, "lat": y} for x, y in pts]


SQ = g((1.90, 42.30), (1.92, 42.30), (1.92, 42.32), (1.90, 42.32), (1.90, 42.30))
ELS = [
    {"type": "way", "id": 1, "tags": {"landuse": "winter_sports", "name": "Masella"}, "geometry": SQ},
    {"type": "way", "id": 10, "tags": {"piste:type": "downhill", "piste:name": "A", "piste:snowmaking": "yes"},
     "geometry": g((1.905, 42.301), (1.905, 42.319))},
    {"type": "way", "id": 11, "tags": {"piste:type": "downhill", "piste:name": "B"},
     "geometry": g((1.9056, 42.301), (1.9056, 42.319))},
    {"type": "way", "id": 12, "tags": {"piste:type": "downhill", "piste:name": "C"},
     "geometry": g((1.915, 42.301), (1.915, 42.319))},
    # cañón junto a C, lejos de A/B: asociado
    {"type": "node", "id": 100, "lat": 42.310, "lon": 1.9152, "tags": {"man_made": "snow_cannon", "snow_cannon": "fan"}},
    # cañón entre A y B (≈25 m de separación entre pistas): ambiguo
    {"type": "node", "id": 101, "lat": 42.310, "lon": 1.9053, "tags": {"man_made": "snow_cannon"}},
    # cañón dentro pero lejos de toda pista
    {"type": "node", "id": 102, "lat": 42.310, "lon": 1.9105, "tags": {"man_made": "snow_cannon"}},
    # cañón fuera de todo límite: no se asigna a la estación más cercana
    {"type": "node", "id": 103, "lat": 42.330, "lon": 1.9105, "tags": {"man_made": "snow_cannon"}},
]


class Geometria(unittest.TestCase):
    def test_ring_assembly_from_split_ways(self):
        a = [(0, 0), (1, 0), (1, 1)]
        b = [(0, 0), (0, 1), (1, 1)]  # invertido
        r = oe.unir_anillos([a, b])
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0][0], r[0][-1])

    def test_point_line_distance_metres(self):
        d = oe.dist_punto_linea((1.0, 42.0), [(1.0, 42.001), (1.0, 42.002)], 42.0)
        self.assertAlmostEqual(d, 110.5, delta=1)


class Construccion(unittest.TestCase):
    def setUp(self):
        self.out, self.por, self.fuera, self.res = oe.construir(ELS)
        self.c = {c["osm_id"]: c for c in self.out["masella"]["canones"]}

    def test_controlled_association_and_ambiguity(self):
        self.assertEqual(self.c["node/100"]["pista_estado"], "asociada_controlada")
        self.assertEqual(self.c["node/100"]["pista_candidatas"], ["way/12"])
        self.assertEqual(self.c["node/101"]["pista_estado"], "ambigua")
        self.assertEqual(len(self.c["node/101"]["pista_candidatas"]), 2)
        self.assertEqual(self.c["node/101"]["pista_motivo"], "dos_pistas_con_nombre")
        self.assertEqual(self.c["node/102"]["pista_estado"], "sin_pista")

    def test_outside_boundary_not_assigned_and_missing_boundaries_unknown(self):
        self.assertNotIn("node/103", self.c)
        self.assertEqual(self.fuera[0]["estacion"], "sin_estacion")
        self.assertEqual(self.res["estaciones"]["la-molina"]["limite"], "limite_UNKNOWN")
        self.assertEqual(self.res["estaciones"]["masella"]["pistas_con_innivacion_osm"], 1)
        self.assertFalse(self.res["metadata"]["umbrales"]["calibrados"])

    def test_operator_tag_does_not_assign_resort(self):
        els = [{"type": "way", "id": 2, "tags": {"landuse": "winter_sports", "name": "Pal-Arinsal",
                                                   "operator": "Grandvalira"}, "geometry": SQ}]
        _, por, _, res = oe.construir(els)
        self.assertEqual(res["estaciones"]["pal-arinsal"]["limite"], "ok")
        self.assertEqual(res["estaciones"]["grandvalira"]["limite"], "limite_UNKNOWN")

    def test_ax_requires_named_boundary_and_does_not_claim_outside_assets(self):
        ax = g((1.80, 42.69), (1.84, 42.69), (1.84, 42.71), (1.80, 42.71), (1.80, 42.69))
        cannon = {"type": "node", "id": 200, "lat": 42.70, "lon": 1.82,
                  "tags": {"man_made": "snow_cannon"}}
        outside = {**cannon, "id": 201, "lat": 42.715}
        for name in ("Ax 3 Domaines", "Ax Trois Domaines"):
            boundary = {"type": "way", "id": 3, "tags": {"landuse": "winter_sports", "name": name},
                        "geometry": ax}
            out, _, outside_rows, res = oe.construir([boundary, cannon.copy(), outside.copy()])
            self.assertEqual(res["estaciones"]["ax-3-domaines"]["limite"], "ok")
            self.assertEqual([c["osm_id"] for c in out["ax-3-domaines"]["canones"]], ["node/200"])
            self.assertEqual(outside_rows[0]["estacion"], "sin_estacion")
        boundary["tags"] = {"landuse": "winter_sports", "name": "Other", "operator": "Ax 3 Domaines"}
        _, _, _, res = oe.construir([boundary, cannon.copy()])
        self.assertEqual(res["estaciones"]["ax-3-domaines"]["limite"], "limite_UNKNOWN")

    def test_writes_geojson_and_csv_per_resort(self):
        with tempfile.TemporaryDirectory() as d:
            oe.escribir(d, self.out, self.por, self.fuera, self.res)
            gj = json.loads((Path(d) / "masella.geojson").read_text(encoding="utf-8"))
            capas = {f["properties"]["capa"] for f in gj["features"]}
            self.assertEqual(capas, {"limite", "pista", "canon"})
            self.assertIn("OpenStreetMap", gj["metadata"]["atribucion"])
            for s in oe.ESTACIONES:
                self.assertTrue((Path(d) / f"{s}-canones.csv").exists())
                self.assertTrue((Path(d) / f"{s}-pistas.csv").exists())


class CoberturaOficial(unittest.TestCase):
    def test_linear_coverage_separate_and_unknown_not_zero(self):
        import csv
        rows = list(csv.DictReader((ROOT / "docs/datos/innivacion/cobertura-oficial.csv").open(encoding="utf-8")))
        self.assertNotIn("canones", {r["magnitud"] for r in rows})  # inventario de máquinas va aparte
        for r in rows:
            if r["verificado"] == "si":
                self.assertTrue(r["url"].startswith("https://"), r)
            else:
                self.assertEqual(r["valor"], "UNKNOWN", r)


if __name__ == "__main__":
    unittest.main()
