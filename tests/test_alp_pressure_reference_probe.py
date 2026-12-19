import unittest
from alp_pressure_reference_probe import summarize, eligible


class PressureReferenceTest(unittest.TestCase):
    def test_additional_periods_limit_requests_to_mountain_pair(self):
        self.assertTrue(eligible("VS","february"))
        self.assertTrue(eligible("YN","march"))
        self.assertFalse(eligible("DP","november"))
        self.assertTrue(eligible("DP","historical"))

    def test_strict_validity_and_duplicate(self):
        rows = [{"codi_estacio":"DP", "codi_variable":code, "codi_base":"SH", "codi_estat":"V",
                 "data_lectura":"2026-01-01T00:00:00", "valor_lectura":value}
                for code, value in (("32","-3"),("33","70"),("34","890"))]
        self.assertEqual(summarize(rows,"DP")["unique_simultaneous_valid_triples"],1)
        self.assertEqual(summarize(rows+[rows[0]],"DP")["unique_simultaneous_valid_triples"],0)
        rows[1].pop("codi_estat")
        self.assertEqual(summarize(rows,"DP")["unique_simultaneous_valid_triples"],0)

    def test_reject_unexpected_station(self):
        with self.assertRaises(ValueError):
            summarize([{"codi_estacio":"YA", "codi_variable":"34"}],"DP")


if __name__ == "__main__":
    unittest.main()
