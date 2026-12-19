import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_water_deposition_ledger import adapt,replay,LF
from alp_resource_constraints import Reservoir,Circuit,Request,dispatch


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.d=dispatch(Reservoir(20.,20.,0.,0.,10.),[Circuit("C",10.,100.,.75,100.)],
                        [Request("A","C",10.,0.,5.,.8,0)],100.)
        self.p={"A":{"patch_id":"A","area_m2":2000.,"produced_temp_c":0.,
                     "produced_liquid_fraction":.15,"airborne_loss_fraction_of_supply":.05}}

    def test_exact_oracle_no_second_efficiency(self):
        x=adapt(self.d,self.p,1.)["patches"][0]
        self.assertEqual(x["supply_kg"],10000.)
        self.assertEqual(x["deposited_kg"],8000.)
        self.assertEqual(x["total_loss_kg"],2000.)
        self.assertEqual(x["airborne_loss_kg"],500.)
        self.assertEqual(x["other_non_deposited_kg"],1500.)
        self.assertAlmostEqual(x["deposited_ice_kg"],6800.)
        self.assertAlmostEqual(x["deposited_liquid_kg"],1200.)
        self.assertAlmostEqual(x["wet_bucket_input"]["produced_mass"],4.)
        self.assertAlmostEqual(x["deposition_enthalpy_j"],1200*LF)

    def test_unknown_split_remains_null(self):
        self.p["A"]["airborne_loss_fraction_of_supply"]=None
        x=adapt(self.d,self.p,1.)
        self.assertIsNone(x["totals"]["airborne_loss_kg"])
        self.assertIsNone(x["patches"][0]["other_non_deposited_kg"])
        self.assertEqual(x["totals"]["total_loss_kg"],2000.)

    def test_excess_loss_and_bad_ledger_rejected(self):
        self.p["A"]["airborne_loss_fraction_of_supply"]=.3
        with self.assertRaises(ValueError):
            adapt(self.d,self.p,1.)
        self.p["A"]["airborne_loss_fraction_of_supply"]=.05
        d=copy.deepcopy(self.d)
        d["allocations"][0]["retained_kg"]+=1
        with self.assertRaises(ValueError):
            adapt(d,self.p,1.)
        d=copy.deepcopy(self.d)
        d["withdrawal_m3"]+=1
        with self.assertRaises(ValueError):
            adapt(d,self.p,1.)

    def test_invalid_area_and_phase_rejected(self):
        self.p["A"]["area_m2"]=0
        with self.assertRaises(ValueError):
            adapt(self.d,self.p,1.)
        self.p["A"]["area_m2"]=2000.
        self.p["A"]["produced_temp_c"]=-1.
        with self.assertRaises(ValueError):
            adapt(self.d,self.p,1.)

    def test_zero_dispatch_ratios_unknown(self):
        d=dispatch(Reservoir(0.,20.,0.,0.,10.),[Circuit("C",10.,100.,.75,100.)],
                   [Request("A","C",10.,0.,5.,.8,0)],100.)
        x=adapt(d,self.p,1.)["patches"][0]
        self.assertEqual(x["wet_bucket_input"]["produced_mass"],0.)
        self.assertIsNone(x["effective_retention"])
        self.assertIsNone(x["energy_kwh_per_deposited_tonne"])

    def test_constrained_synthetic_dispatch(self):
        d=replay()
        self.assertFalse(d["operational"])
        self.assertEqual(len(d["scenarios"]),9)
        for v in d["scenarios"].values():
            self.assertEqual(v["totals"]["supply_kg"],12000.)
            self.assertEqual(len(v["patches"]),2)
            self.assertAlmostEqual(v["patches"][0]["supply_kg"],10000.)
            self.assertAlmostEqual(v["patches"][1]["supply_kg"],2000.)
            self.assertAlmostEqual(v["totals"]["deposited_kg"]+v["totals"]["total_loss_kg"],12000.)
