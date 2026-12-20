import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_cadi_wind_pressure import LABELS,extras,analyze


class WindPressureTests(unittest.TestCase):
    def row(self,k,v):
        return {"codi_variable":k,"valor_lectura":str(v),"codi_estacio":"Z9","codi_base":"SH",
                "codi_estat":"V","data_lectura":LABELS[0].isoformat()}

    def test_duplicates_and_negative_net_radiation(self):
        rows=[self.row("30",3),self.row("30",4),self.row("59",-40)]
        a,c=extras(rows,"Z9")
        self.assertEqual(c["rejected_30"],1)
        self.assertEqual(a[LABELS[0]]["59"],-40)
        self.assertNotIn("30",a[LABELS[0]])

    def test_no_full_integral_on_missing_wind(self):
        core={t:{"32":5,"33":80} for t in LABELS}
        a={LABELS[0]:{"30":2,"31":359}}
        d=analyze(core,a)
        self.assertEqual(d["paired_wind_thermodynamic_intervals"],1)
        self.assertIsNone(d["scenarios"]["p=800;c=0.002"]["integrated_H_plus_LE_j_m2"])
        self.assertIsNone(d["net_radiation_observed_j_m2"])
        self.assertFalse(d["pressure_reference_verified"])

    def test_circular_direction_and_full_support(self):
        core={t:{"32":5,"33":80} for t in LABELS}
        a={t:{"30":2,"31":359 if i%2 else 1,"59":-20,"34":850} for i,t in enumerate(LABELS)}
        d=analyze(core,a)
        angle=d["direction"]["circular_mean_deg"]
        self.assertLess(min(angle,360-angle),1e-6)
        self.assertEqual(d["net_radiation_observed_j_m2"],-864000)
        self.assertGreater(d["scenarios"]["p=800;c=0.002"]["integrated_H_plus_LE_j_m2"],0)
