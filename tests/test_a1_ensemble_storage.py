"""Ensemble reports must survive the per-file bound without losing pairs."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import a1_mf_matching as m  # noqa: E402
from a1_mf_match_storage import read_matches,write_matches  # noqa: E402

STEM="ensemble-matches"
OBS={"as_of":"2026-12-20T00:00:00Z","sources":{}}


def report(n):
    return {"kind":m.ensemble.KIND,"as_of":OBS["as_of"],"counts":{"MATCHED_EXPLORATORY":n},
            "pairs":[{"pair_id":str(i),"members":[0.1*i,-2.5,1e-7],"label":"ñ"*40} for i in range(n)],
            "groups":[],"status":"EXPLORATORY_UNCALIBRATED","campaign_started":False,
            "scoring_eligible_certified":False}


def digests(root,names):
    return {n:hashlib.sha256((root/n).read_bytes()).hexdigest() for n in names}


class EnsembleStorage(unittest.TestCase):
    def test_sharded_without_losing_pairs(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);r=report(60)
            kept,names=m.write_ensemble(root,r,OBS,1024)
            self.assertIs(kept,r)
            self.assertGreater(len(names),2)
            self.assertTrue(all((root/n).stat().st_size<=1024 for n in names))
            self.assertEqual(read_matches(root,digests(root,names),1024,STEM),r)

    def test_previous_single_file_format_still_reads(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);r=report(3)
            (root/(STEM+".json")).write_bytes(json.dumps(r,sort_keys=True,allow_nan=False,separators=(",",":")).encode())
            self.assertEqual(read_matches(root,digests(root,[STEM+".json"]),8_000_000,STEM),r)

    def test_both_families_share_a_package(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);a=report(40);b=report(50)
            names=write_matches(root,a,1024)+m.write_ensemble(root,b,OBS,1024)[1]
            idx=digests(root,names)
            self.assertEqual(len(names),len(set(names)))
            self.assertEqual(read_matches(root,idx,1024),a)
            self.assertEqual(read_matches(root,idx,1024,STEM),b)

    def test_corrupt_missing_or_extra_part_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);_,names=m.write_ensemble(root,report(60),OBS,1024);idx=digests(root,names)
            part=root/names[1];old=part.read_bytes();part.write_bytes(old+b" ")
            with self.assertRaisesRegex(ValueError,"digest"):read_matches(root,idx,1024,STEM)
            part.unlink()
            with self.assertRaisesRegex(ValueError,"roster"):read_matches(root,idx,1024,STEM)
            part.write_bytes(old);(root/(STEM+"-part-999.json")).write_text("[]")
            with self.assertRaisesRegex(ValueError,"roster"):read_matches(root,idx,1024,STEM)

    def test_beyond_shard_bounds_is_explicit_unknown(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);kept,names=m.write_ensemble(root,report(400),OBS,1024)
            self.assertEqual(names,[STEM+".json"])
            self.assertEqual([f.name for f in root.iterdir()],names)
            self.assertEqual(kept["status"],"UNKNOWN_SNAPSHOT_SIZE_LIMIT")
            self.assertEqual(kept["counts"],{"SNAPSHOT_SIZE_LIMIT":1})
            self.assertEqual(kept["pairs"],[])

    def test_invalid_number_is_not_reported_as_size_limit(self):
        with tempfile.TemporaryDirectory() as td:
            r=report(2);r["pairs"][0]["members"]=[float("nan")]
            with self.assertRaisesRegex(ValueError,"JSON compliant"):m.write_ensemble(Path(td),r,OBS)
            self.assertEqual(list(Path(td).iterdir()),[])

    def test_unexpected_name_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(ValueError,"unexpected"):write_matches(td,report(1),1024,"../x")


if __name__=="__main__":
    unittest.main()
