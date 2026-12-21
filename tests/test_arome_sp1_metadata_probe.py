import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from arome_sp1_metadata_probe import differences


class MetadataDiagnostic(unittest.TestCase):
    def test_exact_discrepancies(self):
        self.assertEqual(differences({"process":204,"level":2},{"process":204,"level":2}),{})
        self.assertEqual(differences({"process":205},{"process":204,"level":2}),
                         {"process":{"actual":205,"expected":204},"level":{"actual":None,"expected":2}})
