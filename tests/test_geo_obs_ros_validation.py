import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo_obs_gfs_companion import self_test as gfs  # noqa: E402
from geo_obs_envidat_ros import self_test as ros  # noqa: E402
from geo_obs_h11_capillary import self_test as capillary  # noqa: E402
from geo_obs_h11_skill_gate import self_test as skill  # noqa: E402
class ROSValidationTests(unittest.TestCase):
    def test_gfs(self):gfs()
    def test_ros(self):ros()
    def test_capillary(self):capillary()
    def test_skill(self):skill()
