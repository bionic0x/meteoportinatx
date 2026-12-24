import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo_obs_gfs_gaussian_slope import self_test as sw  # noqa: E402
from geo_obs_h11_hydraulic_skin import self_test as h11  # noqa: E402
from geo_obs_caaml_inventory import self_test as caaml  # noqa: E402
from geo_obs_caaml_structural import self_test as structural  # noqa: E402
class HydraulicSkinTests(unittest.TestCase):
    def test_gaussian_sw(self):sw()
    def test_hydraulic_skin(self):h11()
    def test_caaml(self):caaml()
    def test_caaml_structural(self):structural()
