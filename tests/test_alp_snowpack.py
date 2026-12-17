import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_snowpack import advance,production,run_series,run_state_series,snow_fraction,solar_hour


class TestSnowpack(unittest.TestCase):
    def test_snow_and_mass(self):
        state,f=advance((0.,0.,0.),-4,-5,10,0)
        self.assertAlmostEqual(sum(state[:2]),10)
        self.assertEqual(f["natural_mm"],10)
        self.assertAlmostEqual(f["mass_residual_mm"],0)

    def test_rain_bare(self):
        state,f=advance((0.,0.,0.),5,4,10,0)
        self.assertEqual(state,(0.,0.,0.))
        self.assertEqual(f["runoff_mm"],10)

    def test_melt_and_refreeze(self):
        s,f=advance((30.,0.,0.1),5,4,2,2)
        self.assertGreater(f["melt_mm"],0)
        self.assertAlmostEqual(sum(s[:2])+f["runoff_mm"],32)
        s2,f2=advance(s,-5,-5,0,0)
        self.assertGreater(f2["refreeze_mm"],0)
        self.assertAlmostEqual(sum(s2[:2])+f2["runoff_mm"],sum(s[:2]))

    def test_compaction_conserves_mass(self):
        s,_=advance((30.,0.,0.1),-5,-5,0,0)
        self.assertEqual(s[0],30)
        self.assertLess(s[2],0.1)

    def test_solar_normalized(self):
        self.assertAlmostEqual(sum(solar_hour(10,i) for i in range(24)),10)

    def test_phase(self):
        self.assertEqual([snow_fraction(v) for v in (-2,0,2)],[1,.5,0])

    def test_machine(self):
        self.assertIsNone(production(-8,None))
        self.assertEqual(production(-8,20),(0.,0.,0.))
        self.assertGreater(production(-8,1)[1],0)

    def test_unknown_propagates(self):
        f={"t":-5,"tw":-6,"pr":1,"rad":0,"machine":None}
        self.assertEqual(run_series([f,None,f],(0,300))[1:],[None,None])
        self.assertEqual(run_series([f],(30,300),True),[None])

    def test_explicit_observed_state(self):
        f={"t":-5,"tw":-6,"pr":0,"rad":0,"machine":None}
        r=run_state_series([f],(120.,2.,.3))[0]
        self.assertAlmostEqual(r[0]+r[9],122)
        self.assertGreater(r[8],0)

    def test_invalid_initial_state(self):
        with self.assertRaises(ValueError):
            run_state_series([], (100.,0.,0.))
        with self.assertRaises(ValueError):
            run_state_series([], (917.,500.,1.))
