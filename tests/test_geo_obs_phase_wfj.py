import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo_obs_gfs_phase_h11 import self_test as phase  # noqa: E402
from geo_obs_envidat_instrument_audit import self_test as instrument  # noqa: E402
from geo_obs_wfj_mod import self_test as wfj  # noqa: E402
from geo_obs_wfj_replay import self_test as replay  # noqa: E402
class PhaseWFJTests(unittest.TestCase):
    def test_phase(self):phase()
    def test_instrument(self):instrument()
    def test_wfj(self):wfj()
    def test_wfj_replay(self):replay()
