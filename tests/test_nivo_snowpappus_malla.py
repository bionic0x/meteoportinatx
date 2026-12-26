import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import nivo_snowpappus_malla as m  # noqa: E402

RESULT = json.loads((ROOT/"docs/datos/geo-obs/nivo-snowpappus-malla-20261226.json").read_bytes())
NAMELIST = "CGRID = 'LONLAT REG'\n&NAM_LONLAT_REG XLONMIN = 5.77\n/\nXTG = 288.71\nCSNOW = 'D95'\nLPRINT  = T\nXTSTEP_OUTPUT = 86400.\n"


class GridTests(unittest.TestCase):
    def test_wind_changes_along_its_path_and_vanishes_at_the_edges(self):
        self.assertEqual((m.FACTOR[0], m.FACTOR[-1]), (0, 0))
        for west in (True, False):
            met = m.weather(west)
            self.assertEqual({(len(v), len(v[0])) for v in met.values()}, {(m.HOURS, m.LONG*m.SHORT)})
            self.assertEqual(m.profiles([met["WIND"][-1]], west)[0], [3.*f for f in m.FACTOR])
            self.assertAlmostEqual(sum(r[0] for r in met["SNOW"])*3600, 150.)
        # Viento del oeste: la primera fila recorre el perfil. Del norte: la fila más al norte es la primera del recorrido.
        self.assertEqual(m.along(True)[:m.LONG], list(range(m.LONG)))
        self.assertEqual((m.along(False)[0], m.along(False)[-1]), (m.LONG-1, 0))

    def test_namelist_sets_the_grid_and_rejects_another_file(self):
        out = m.namelist(NAMELIST, False, "DIV")
        for text in ("CGRID = 'CARTESIAN'", "NIMAX=4, NJMAX=9", "LSHADOWS_SLOPE = T", "CSNOWPAPPUSERODEPO = 'DIV'", "XTSTEP_OUTPUT = 300."):
            self.assertIn(text, out)
        self.assertNotIn("NAM_LONLAT_REG", out)
        for lost in ("&NAM_LONLAT_REG XLONMIN = 5.77\n/\n", "LPRINT  = T"):
            with self.assertRaises(ValueError):
                m.namelist(NAMELIST.replace(lost, ""), True, "DIV")

    def test_balance_separates_a_leak_from_sublimation(self):
        zero = [[0.]*m.LONG]
        flux = [[0, 0, .1]+[0.]*(m.LONG-3)]
        still, less = [[10.]*m.LONG], [[10.]*(m.LONG-1)+[9.]]
        self.assertAlmostEqual(m.balance(still, still, flux, zero, zero)["moved"], .1*m.STEP/250, places=1)
        # Una fuga que se compensa entre celdas no altera el total, pero sí se ve celda a celda.
        swap = [[10.]*m.LONG, [11., 9.]+[10.]*(m.LONG-2)]
        out = m.balance(swap, still*2, flux*2, zero*2, zero*2)
        self.assertAlmostEqual(out["lost_with_transport"], 0)
        self.assertGreater(out["max_unexplained_in_a_cell"], .9)
        self.assertGreater(m.balance(less, still, flux, zero, zero)["unexplained_percent_of_moved"], 50)
        dry = [[m.SUBLIMATION/m.STEP]+[0.]*(m.LONG-1)]
        self.assertEqual(m.balance(less, still, flux, dry, zero)["unexplained_percent_of_moved"], 0)
        with self.assertRaises(ValueError):
            m.balance(still, still, zero, zero, zero)

    def test_published_result(self):
        final = RESULT["final_water_mm"]
        self.assertFalse(RESULT["validated"])
        self.assertLess(RESULT["balance_kg_m2"]["unexplained_percent_of_moved"], .05)
        self.assertLess(RESULT["balance_kg_m2"]["max_unexplained_in_a_cell"], .1)
        self.assertEqual((RESULT["max_difference_west_north_mm"], RESULT["max_difference_1_2_processes_mm"]), (0, 0))
        self.assertLess(max(final["OESTE"][2:4]), 10)
        self.assertGreater(min(final["OESTE"][4:6]), final["SIN_TRANSPORTE"][4]+50)
        self.assertEqual(final["OESTE"][-2:], final["SIN_TRANSPORTE"][-2:])


if __name__ == "__main__":
    unittest.main()
