import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import nivo_surfex_cdp as n  # noqa: E402

RESULT = json.loads((ROOT/"docs/datos/geo-obs/nivo-snowpappus-20261226.json").read_bytes())
HEAD = "#cabecera\n#unidades\n"


def rows(count=n.STEPS, first="1996100600", **change):
    v = {"sw": 100., "lw": 300., "total": 1e-3, "solid": .25, "t": 273.16, "u": 2., "hu": 50.} | change
    line = " ".join(str(x) for x in v.values())
    return HEAD+f"280 {first} {line}\n"+f"280 1996100601 {line}\n"*(count-1)


class SurfexTests(unittest.TestCase):
    def test_forcing_keeps_the_original_hypotheses(self):
        met = n.forcing(rows(), 4.)
        first = {k: v[0] for k, v in met.items()}
        self.assertEqual({len(v) for v in met.values()}, {n.STEPS})
        self.assertAlmostEqual(first["DIR_SW"]+first["SCA_SW"], 100.)
        self.assertAlmostEqual(first["RAIN"]+first["SNOW"], 1e-3)
        self.assertAlmostEqual(first["SNOW"], 2.5e-4)
        self.assertEqual((first["WIND"], first["PS"]), (8., 84000.))
        # Punto triple del agua: 611 Pa; con 50 % de humedad y 840 hPa, unos 2,3 g/kg.
        self.assertAlmostEqual(n.saturation_pressure(273.16), 611., delta=.5)
        self.assertAlmostEqual(first["QA"], .002266, places=6)

    def test_gaps_short_files_and_other_dates_stop_the_run(self):
        for text in (rows(lw=-999.), rows(n.STEPS-1), rows(first="1997100600")):
            with self.assertRaises(ValueError):
                n.forcing(text)

    def test_options_change_only_the_scheme_and_the_module(self):
        text = "&NAM_PREP_ISBA_SNOW CSNOW = 'D95'\n/\n"
        self.assertEqual(n.options(text, "CSNOW = 'D95'", ""), text)
        out = n.options(text, n.CROCUS, n.PAPPUS.format("ERO"))
        self.assertIn("CSNOW = 'CRO', NSNOW_LAYER = 50", out)
        self.assertIn("&NAM_ISBA_SNOWn LSNOWPAPPUS = T, CSNOWPAPPUSERODEPO = 'ERO' /", out)
        with self.assertRaises(ValueError):
            n.options("&OTRA /", n.CROCUS, "")

    def test_summary_detects_lost_values_and_created_water(self):
        met = {"SNOW": [1/3600]*72, "RAIN": [0.]*72}
        out = n.summary([.1, .3, .2], [20., 48., 30.], met)
        self.assertEqual((out["max_depth_date"], out["max_water_mm"], out["days_above_fallen_water"]), ("1996-10-08", 48, 0))
        self.assertEqual(n.summary([.1]*3, [25.]*3, met)["days_above_fallen_water"], 1)
        with self.assertRaises(ValueError):
            n.summary([.1, float("nan")], [1., 1.], met)
        with self.assertRaises(ValueError):
            n.summary([], [], met)

    def test_fortran_exponents(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"x.TXT"
            path.write_text(" 0.000000D+00\n 1.500000D-01\n")
            self.assertEqual(n.series(path), [0., .15])

    def test_a_failed_program_is_never_summarised(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)/"SURFEX"
            for folder, name, text in (("MY_RUN/DATA/cdp9697", "MET_CDP_9697.txt", rows()), ("MY_RUN/NAMELIST/cdp9697", "OPTIONS.nam", "CSNOW = 'D95'")):
                (base/folder).mkdir(parents=True)
                (base/folder/name).write_text(text)
            for code, text in ((136, ""), (0, "sin final")):
                with mock.patch.object(n.subprocess, "run", return_value=mock.Mock(returncode=code, stdout=text)), self.assertRaises(RuntimeError):
                    n.run(base, "X", "D95", Path(tmp)/f"w{code}")

    def test_published_result_shows_the_module_acts_in_the_right_direction(self):
        self.assertEqual((RESULT["source_sha256"], RESULT["validated"], list(RESULT["cases"])), (n.SOURCE_SHA256, False, list(n.CASES)))
        water = {k: v["max_water_mm"] for k, v in RESULT["cases"].items()}
        self.assertEqual(water["VIENTO_X4_APAGADO"], water["VIENTO_X4_SIN_TRANSPORTE"])
        self.assertLess(water["VIENTO_X4_EROSION"], water["VIENTO_X4_SIN_TRANSPORTE"])
        self.assertGreater(water["VIENTO_X4_DEPOSITO"], water["VIENTO_X4_SIN_TRANSPORTE"])


if __name__ == "__main__":
    unittest.main()
