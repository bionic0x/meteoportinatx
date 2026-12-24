import sys
import unittest
from pathlib import Path
from datetime import timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import arome_native_snow_series as p


def record(lead,mass,cell=(42.35,1.9)):
    valid=p.INIT+timedelta(hours=lead)
    meta={"centre":"lfpw","dataDate":20261220,"dataTime":600,
          "validityDate":int(valid.strftime("%Y%m%d")),"validityTime":int(valid.strftime("%H%M")),
          "stepType":"accum","stepUnits":1,"startStep":0,"endStep":lead,
          "discipline":0,"parameterCategory":1,"parameterNumber":66,"shortName":"tsnowp",
          "typeOfLevel":"surface","level":0,"units":"kg m**-2","gridType":"regular_ll",
          "iDirectionIncrementInDegrees":.01,"jDirectionIncrementInDegrees":.01}
    return {"state":"VERIFIED","lead":lead,"metadata":meta,
            "samples":{name:{"cell":list(cell),"accum_kg_m2":mass} for name in p.POINTS}}


class NativeSeries(unittest.TestCase):
    def test_exact_conservation_full_horizon(self):
        rows=[record(i,i/8) for i in range(1,52)]
        for doc in p.reconstruct(rows).values():
            self.assertEqual(doc["valid_hours"],51)
            self.assertEqual(doc["total_0_51_kg_m2"],51/8)
            self.assertEqual(doc["mass_residual_kg_m2"],0)
            self.assertTrue(doc["conservation_verified"])

    def test_gap_negative_and_cell_change_not_filled(self):
        rows=[record(1,1),record(3,3),record(4,2),record(5,5,(42.36,1.9)),record(6,6,(42.36,1.9))]
        doc=p.reconstruct(rows)["masella"]
        self.assertEqual([r["kg_m2"] for r in doc["intervals"][:6]],[1,None,None,None,None,1])
        self.assertIsNone(doc["total_0_51_kg_m2"])
        self.assertFalse(doc["conservation_verified"])

    def test_zero_is_valid_and_duplicate_rejected(self):
        self.assertEqual(p.reconstruct([record(1,0)])["masella"]["intervals"][0]["kg_m2"],0)
        with self.assertRaises(ValueError):
            p.reconstruct([record(1,0),record(1,0)])

    def test_mismatch_identity_and_support_rejected(self):
        for key,value in (("parameterNumber",13),("startStep",1),("validityTime",800)):
            row=record(1,1)
            row["metadata"][key]=value
            with self.assertRaises(ValueError):
                p.reconstruct([row])

    def test_comparison_only_common_native_mass(self):
        native=p.reconstruct([record(1,1)])
        interval=native["masella"]["intervals"][0]
        other={"model":"IFS","cycle":p.CYCLE,"point":"masella","target":list(p.POINTS["masella"]),
               "start_utc":interval["start_utc"],"end_utc":interval["end_utc"],
               "unit":"kg m-2","support":"hourly_solid_precipitation","source_sha256":"a"*64,"value":.5}
        self.assertEqual(p.compare_common(native,[other],"IFS")["mean_difference_kg_m2"],.5)
        self.assertEqual(p.compare_common(native,[other|{"unit":"cm"}],"IFS")["common_intervals"],0)
        self.assertEqual(p.compare_common(native,[other|{"cycle":"other"}],"IFS")["common_intervals"],0)

    def test_envelope_and_horizon_bounds(self):
        raw=b"GRIB"+b"\x00\x00\x00\x02"+(20).to_bytes(8,"big")+b"7777"
        self.assertEqual(p.envelope(raw+raw),2)
        with self.assertRaises(ValueError):
            p.envelope(raw[:-1])
        with self.assertRaises(ValueError):
            p.url(52)
