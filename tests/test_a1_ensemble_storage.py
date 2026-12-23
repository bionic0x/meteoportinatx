"""Ensemble reports must survive the per-file bound without losing pairs."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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


class CapturePackage(unittest.TestCase):
    """Whole path: capture writes, indexes and validates a package with a sharded ensemble."""
    LIMIT=6000

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.report=report(200);self.verified=[]
        episode={"hour_counts":{},"closed_clusters":0}
        obs={**OBS,"kind":"A1_MF_SOURCE_SUBSET"}
        for target,name,value in (
                (m,"acquire",lambda now:obs),(m,"remote_forecasts",lambda *a:[]),
                (m.refs,"audit",lambda *a:{"status":"UNKNOWN"}),(m.episodes,"audit",lambda *a:episode),
                (m.ensemble,"audit",lambda *a:self.report),
                (m.ensemble,"verify",lambda r,*a:self.verified.append(r)),
                (m.archive,"MAX_JSON",self.LIMIT),(m.archive,"outvar",lambda *a:None)):
            q=patch.object(target,name,value);q.start();self.addCleanup(q.stop)

    def restored(self):
        out=Path(self.tmp.name)/"out"
        with patch("builtins.print"):
            m.capture("owner/repo",None,"1-1","a"*40,out)
        man=json.loads((out/"captura-1-1.manifest.json").read_bytes())
        dest=Path(self.tmp.name)/"restored"
        result=m.arc.extraer((out/"captura-1-1.tar.gz").read_bytes(),man,dest)
        self.assertEqual(result["nuevos"],len(man["ficheros"]))
        return dest,man

    def test_restored_package_verifies_every_pair(self):
        dest,man=self.restored()
        parts=list(dest.glob(STEM+"-part-*.json"))
        self.assertGreater(len(parts),1)
        index=json.loads((dest/"indice"/"1-1.json").read_bytes())["sha256"]
        self.assertTrue({f.name for f in parts}<=set(index))
        self.verified.clear()
        self.assertEqual(m.validate(dest),man["summary"])
        self.assertEqual(self.verified,[self.report])

    def test_parts_without_main_file_are_rejected(self):
        dest,_=self.restored()
        path=dest/"indice"/"1-1.json";index=json.loads(path.read_bytes())
        del index["sha256"][STEM+".json"];path.write_text(json.dumps(index))
        with self.assertRaisesRegex(ValueError,"without their main file"):m.validate(dest)


if __name__=="__main__":
    unittest.main()
