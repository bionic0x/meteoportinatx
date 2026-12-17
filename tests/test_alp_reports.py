import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_reports import parse, text_of


class TestAlpReports(unittest.TestCase):
    def test_daily_declaration(self):
        html=("<h2>Previsión para el Jueves, 17 de Diciembre de 2026</h2>"
              "<p>8 pistas abiertas 12Km esquiables</p>"
              "<p>3 remontes en funcionamiento Coma Oriola Masella Jet Jumbo Tosa</p>"
              "<p>Meteo Hoy 20-30cm</p><p>Masella informa: Masella Jet abierto sólo de transporte</p>")
        r=parse("masella",html)
        self.assertEqual(r["report_date"],"2026-12-17")
        self.assertEqual(r["km_open_declared"],12)
        self.assertEqual(r["lifts_running_declared"],3)
        self.assertEqual(r["depth_min_cm"],20)
        self.assertEqual(r["lift_declarations"][1]["mode"],"transport_only")
        self.assertIsNone(r["lift_declarations"][0]["mode"])
        self.assertIsNone(r["link_state"])

    def test_undated(self):
        self.assertIsNone(parse("masella","8 pistas abiertas"))

    def test_shell(self):
        self.assertIsNone(parse("la-molina","<h2>Estado APERTURA</h2> -"))

    def test_conflicting_metrics(self):
        r=parse("masella","Previsión para el jueves, 17 de diciembre de 2026 8 pistas abiertas 12Km esquiables 14Km esquiables")
        self.assertIsNone(r["km_open_declared"])

    def test_ignore_script(self):
        self.assertEqual(text_of("<p>Hola</p><script>fake</script><p>mundo</p>"),"Hola mundo")

    def test_actual_html_header_shape(self):
        html=("<title>INFO NEU MASELLA</title><p>Jueves, 17 de Diciembre de 2026</p>"
              "<p>8 pistas abiertas<br/>12Km esquiables</p>"
              "<p>3 remontes en funcionamiento</p><p>Coma Oriola</p><p>Masella Jet</p>"
              "<p>Jumbo Tosa</p><p>Meteo Hoy</p><p>20-30cm</p>"
              "<p>Masella informa: Masella Jet abierto sólo de transporte</p>")
        r=parse("masella",html)
        self.assertEqual(r["report_date"],"2026-12-17")
        self.assertEqual(r["km_open_declared"],12)
        self.assertEqual(r["lift_declarations"][1]["mode"],"transport_only")

    def test_no_metrics(self):
        self.assertIsNone(parse("masella","INFO NEU MASELLA Jueves, 17 de Diciembre de 2026"))

    def test_impossible_total(self):
        self.assertIsNone(parse("masella","INFO NEU MASELLA Jueves, 17 de Diciembre de 2026 75Km esquiables"))
