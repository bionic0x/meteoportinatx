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

    def test_doubtful_ice_cannot_be_affirmed(self):
        hour = {"cota_copo_m": 1500, "cota_estado": "OK", "cota_condicion": "GLACIACION_SIN_VERIFICAR"}
        self.assertTrue(study.affirmable(hour, 1600))
        self.assertFalse(study.affirmable({**hour, "cota_condicion": "GLACIACION_DUDOSA"}, 1600))
        self.assertFalse(study.affirmable({**hour, "cota_copo_m": None}, 1600))

    def test_episodes_are_resampled_whole(self):
        groups = study.episodes({1, 2, 10, 40, 41, 100})
        self.assertEqual(groups, [[1, 2, 10], [40, 41], [100]])
        self.assertEqual(study.interval([[1], [1]], lambda hours: float(sum(hours))), [2.0, 2.0])
        low, high = study.interval(groups, lambda hours: float(len(hours)))
        self.assertLess(low, high)

    def test_document_matches_the_results(self):
        result = json.loads((ROOT / "docs/datos/cota-malla/estudio.json").read_text(encoding="utf-8"))
        text = (ROOT / "docs/COTA-MALLA-ESTUDIO.md").read_text(encoding="utf-8")
        two = lambda v: f"{v:.2f}".replace(".", ",").replace("-", "−")
        whole = lambda v: f"{v:.0f}"
        options = {"Motor de hoy": ("hoy", 4), "Las cuatro de hoy, con la superficie real": ("hoy_superficie_real", 4), "Control: las cuatro de hoy, llevadas a 1.200 m": ("hoy_a_1200_m", 4),
                   "**Tres recolocadas, sur igual**": ("tres_recolocadas", 4), "Tres recolocadas y prolongadas 150 m, sur igual": ("tres_recolocadas_mas_150_m", 4),
                   "Seis columnas bajas": ("seis", 6), "Seis columnas bajas, prolongadas 150 m": ("seis_mas_150_m", 6)}
        for name, (key, columns) in options.items():
            row = result["opciones"][key]
            line = next(x for x in text.splitlines() if x.startswith(f"| {name} |"))
            high = row["tw_estaciones_altas"]
            self.assertEqual([c.strip() for c in line.split("|")[2:7]],
                             [f"{whole(row['fase_afirmable_con_precipitacion_pct'])} %", f"{whole(row['cota_conocida_con_precipitacion_pct'])} %",
                              f"{two(high['con_precipitacion']['eam_c'])} °C", f"{whole(high['horas_con_dato_pct'])} %", f"{columns * 2.9:.1f}".replace(".", ",")], name)
        main, today = result["opciones"]["tres_recolocadas"], result["opciones"]["hoy"]
        blind, valleys, warm = result["perfiles_norte_aran_pallars"], result["valles_prolongando_hasta_la_estacion"], result["capa_calida_por_perfil"]
        low, high = result["episodios"]["ic95_error_tw_menos_hoy_c"]["tres_recolocadas"]
        gain, same, nodes = result["episodios"]["ic95_fase_afirmable_menos_hoy"]["tres_recolocadas"], result["mismas_horas_que_hoy"], result["sensibilidad_al_nodo"]
        points, surfaces = result["fase_afirmable_por_punto_pct"], result["altitud_usada_y_superficie_del_nodo_m"]
        thousands = lambda v: f"{v:,}".replace(",", ".")
        gaps = [v["baja_m"] for v in valleys["por_estacion"].values()]
        claims = [
            f"lluvia o nieve el {whole(main['fase_afirmable_con_precipitacion_pct'])} % de las veces, frente al {whole(today['fase_afirmable_con_precipitacion_pct'])} % de hoy",
            f"del {whole(blind['hoy']['fase_afirmable_con_precipitacion_pct'])} al {whole(blind['tres_recolocadas']['fase_afirmable_con_precipitacion_pct'])} %",
            f"{two(valleys['con_precipitacion']['eam_c'])} °C, con +{two(valleys['con_precipitacion']['sesgo_c'])} °C", f"entre {min(gaps)} y {max(gaps)} m por debajo",
            f"Das llega a +{two(valleys['por_estacion']['DP']['sesgo_c'])} °C", f"de {two(low)} a +{two(high)} °C", f"entre {whole(gain[0])} y {whole(gain[1])} puntos",
            f"mismas {same['hoy']['n']} horas, {two(same['tres_recolocadas']['eam_c'])} °C frente a {two(same['hoy']['eam_c'])}",
            f"dejarían en {warm['tres_recolocadas_mas_150_m']['horas_columna']} las {warm['tres_recolocadas']['horas_columna']} horas-columna",
            f"en {warm['tres_recolocadas_mas_150_m']['horas_columna_con_precipitacion']} las {warm['tres_recolocadas']['horas_columna_con_precipitacion']} que tienen precipitación",
            f"habría {warm['sur_con_superficie_real']['horas_columna']} horas con capa cálida; como se pide hoy quedan {warm['sur_como_hoy']['horas_columna']}",
            f"las {nodes['combinaciones']} combinaciones", f"entre el {whole(nodes['min_pct'])} y el {whole(nodes['max_pct'])} %, con una mediana del {whole(nodes['mediana_pct'])} %",
            f"Envalira se pasa del {points['envalira']['hoy']} al {points['envalira']['tres_recolocadas']} % y en Puymorens del {points['col_puymorens']['hoy']} al {points['col_puymorens']['tres_recolocadas']} %",
            f"en el {points['camurac_esqui']['tres_recolocadas']} %, en vez del {points['camurac_esqui']['tres_recolocadas_mas_150_m']}",
            f"en el {whole(result['nodo_propio']['fase_afirmable_con_precipitacion_pct'])} %", f"{result['episodios']['numero']} episodios, y uno aporta el {result['episodios']['mayor_pct']} %",
            f"{thousands(result['horas_observadas'])} horas de bulbo húmedo", f"{result['estaciones_con_datos']} estaciones de Meteocat, {result['estaciones_altas']} de ellas",
            f"{result['nodos']} nodos", f"las {result['nodos_bajos']} bajas", f"hasta {thousands(max(v['nodo_arpege_mas_cercano'] for v in surfaces.values()) - 1200)} m",
            f"prolongada {surfaces['sur']['nodo_arpege_mas_cercano'] - surfaces['sur']['motor']} m"]
        claims += [f"| {k.capitalize()} | {thousands(v['motor'])} m | {thousands(v['nodo_arpege_mas_cercano'])} m |" for k, v in surfaces.items()]
        for claim in claims:
            self.assertIn(claim, text)


if __name__ == "__main__":
    unittest.main()
