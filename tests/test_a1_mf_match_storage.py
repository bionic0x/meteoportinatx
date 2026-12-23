import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from a1_mf_match_storage import write_matches,read_matches,canonical

def digests(root,names):
    return {n:hashlib.sha256((root/n).read_bytes()).hexdigest() for n in names}

class MatchStorage(unittest.TestCase):
    def test_legacy_and_sharded_roundtrip(self):
        for count in (1,45):
            with tempfile.TemporaryDirectory() as td:
                root=Path(td)
                m={"kind":"A1_EXPERIMENTAL_MATCH_SNAPSHOT","pairs":[{"id":i,"value":"ñ"*50} for i in range(count)],"counts":{"MATCHED_EXPERIMENTAL":count}}
                names=write_matches(root,m,1024)
                self.assertEqual(len(names)==1,count==1)
                self.assertTrue(all((root/n).stat().st_size<=1024 for n in names))
                self.assertEqual(read_matches(root,digests(root,names),1024),m)
                self.assertEqual(canonical(read_matches(root,digests(root,names),1024)),canonical(m))
                with self.assertRaises(FileExistsError):write_matches(root,m,1024)

    def test_corruption_missing_extra_and_index(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);m={"pairs":[{"id":i,"text":"x"*150} for i in range(25)]}
            names=write_matches(root,m,1024);idx=digests(root,names)
            part=root/names[1];old=part.read_bytes();part.write_bytes(old+b" ")
            with self.assertRaisesRegex(ValueError,"digest"):read_matches(root,idx,1024)
            part.write_bytes(old);part.unlink()
            with self.assertRaisesRegex(ValueError,"roster"):read_matches(root,idx,1024)
            part.write_bytes(old);(root/"matches-part-999.json").write_text("[]")
            with self.assertRaisesRegex(ValueError,"roster"):read_matches(root,idx,1024)

    def test_reassembled_digest_even_with_rehashed_part(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);names=write_matches(root,{"pairs":[{"id":i,"text":"x"*100} for i in range(40)]},1024)
            f=root/names[1];data=json.loads(f.read_bytes());data[0]["id"]=999;f.write_bytes(canonical(data))
            with self.assertRaisesRegex(ValueError,"reassembled"):read_matches(root,digests(root,names),1024)

    def test_single_pair_too_large(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            with self.assertRaisesRegex(ValueError,"individual match"):write_matches(root,{"pairs":[{"x":"x"*2000}]},1024)
            self.assertEqual(list(root.iterdir()),[])
