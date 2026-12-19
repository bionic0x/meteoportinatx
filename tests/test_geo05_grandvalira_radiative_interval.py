import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_radiative_interval import blackbody,net,grid_diagnostic

class RadiativeTests(unittest.TestCase):
    def test_thermal_equilibrium(self):
        for sky in (0.,.5,1.):
            self.assertAlmostEqual(net(0,blackbody(-5),sky,.8,-5,-5),0)

    def test_reflection_and_absorption(self):
        self.assertAlmostEqual(net(100,blackbody(0),.5,.8,0,0),20)
        self.assertGreater(net(0,250,.5,.8,-5,0),net(0,250,.5,.8,-5,-10))

    def test_invalid(self):
        for a in (-1,1.1,float("nan")):
            with self.assertRaises(ValueError):
                net(100,250,.8,a,-5,0)

    def test_grid_constant_temperature(self):
        p={"lat":42.5,"lon":1.5,"steps":{"9":{"skt":273.15,"asn":.8},"12":{"skt":273.15,"asn":.8}},
           "interval_mean_w_m2":{"ssrd":100,"strd":blackbody(0)}}
        self.assertAlmostEqual(grid_diagnostic(p,[])["net_horizontal_scenario_w_m2"],20)
