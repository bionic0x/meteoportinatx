"""Estudio de la cota de nieve en malla: piezas puras y coherencia entre el documento y los resultados."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import cota_malla_estudio as study  # noqa: E402


def column(surface, t2=2.0, hours=2):
    heights = {925: 780, 850: 1480, 700: 3010, 600: 4200, 500: 5570}
    hourly = {"time": [f"2026-12-01T{h:02d}:00" for h in range(hours)], "temperature_2m": [t2] * hours, "dew_point_2m": [t2 - 3] * hours,
              "surface_pressure": [1013.25 * (1 - 2.25577e-5 * surface) ** 5.25588] * hours, "precipitation": [0.0] * hours}
    for p, z in heights.items():
        hourly.update({f"temperature_{p}hPa": [t2 - .0065 * (z - surface)] * hours, f"relative_humidity_{p}hPa": [80] * hours,
                       f"geopotential_height_{p}hPa": [z] * hours})
    return {"nodo": [42.4, 1.9], "superficie_m": surface, "hourly": hourly}


class CotaMalla(unittest.TestCase):
    def test_known_follows_the_engine(self):
        hour = {"cota_copo_m": 1500, "cota_estado": "OK"}
        self.assertEqual([study.known(hour, z) for z in (1400, 1500)], [False, True])
        self.assertIsNone(study.known({**hour, "cota_estado": "CENSURADA_SUPERFICIE"}, 1400))
        self.assertIsNone(study.known({"cota_copo_m": None, "cota_estado": "CAPA_CALIDA"}, 3000))

    def test_levels_below_the_surface_are_dropped_as_in_the_engine(self):
        nodes = study.column_tw(column(1320))[0]
        self.assertEqual([n["z"] for n in nodes], [1320, 1480, 3010, 4200, 5570])
        engine = study.diag(column(1320, t2=6.0))[0]
        self.assertEqual((engine["superficie_m"], engine["cota_estado"]), (1320, "OK"))

    def test_moving_the_surface_keeps_humidity_and_applies_the_fixed_gradient(self):
        source, low = column(1320), study.moved(column(1320), 1070)
        self.assertAlmostEqual(low["hourly"]["temperature_2m"][0], 2 + .0065 * 250)
        rh = study.pirineo.fase.rh_desde_td
        self.assertAlmostEqual(rh(low["hourly"]["temperature_2m"][0], low["hourly"]["dew_point_2m"][0]), rh(2.0, -1.0), places=6)
        self.assertGreater(low["hourly"]["surface_pressure"][0], source["hourly"]["surface_pressure"][0])
        self.assertEqual(source["superficie_m"], 1320)
        missing = column(1320)
        missing["hourly"]["temperature_2m"][0] = None
        self.assertIsNone(study.moved(missing, 1070)["hourly"]["temperature_2m"][0])

    def test_columns_are_chosen_by_geometry_only(self):
        nodes = [(42.5, .5), (42.5, 1.3), (42.5, 2.1), (42.8, 2.2)]
        self.assertEqual(study.spread(nodes, 1), [(42.5, 1.3)])
        self.assertEqual(len(set(study.spread(nodes, 3))), 3)

    def test_document_matches_the_results(self):
        result = json.loads((ROOT / "docs/datos/cota-malla/estudio.json").read_text(encoding="utf-8"))
        text = (ROOT / "docs/COTA-MALLA-ESTUDIO.md").read_text(encoding="utf-8")
        six, longer, today = result["columnas_bajas"]["6"], result["seis_prolongadas_250_m"], result["motor_hoy"]
        number = lambda v: f"{v:.2f}".replace(".", ",") if isinstance(v, float) and abs(v) < 5 else f"{v:.0f}"
        for name, row in (("Motor de hoy", today), ("6 columnas bajas", six), ("6 columnas bajas, prolongadas 250 m", longer)):
            wet = row["tw_estaciones_altas"]["con_precipitacion"]
            line = next(x for x in text.splitlines() if x.startswith(f"| {name} |"))
            for value in (row["se_puede_decir"]["con_precipitacion_pct"], row["se_puede_decir"]["todas_pct"], wet["eam_c"], row["tw_estaciones_altas"]["horas_con_dato_pct"]):
                self.assertIn(number(value), line)


if __name__ == "__main__":
    unittest.main()
