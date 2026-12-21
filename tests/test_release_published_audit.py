from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from release_published_audit import published_refs,published_metadata
from release_preflight import validate_remote_refs


class PublishedAuditTests(unittest.TestCase):
    def test_exact_published_target_and_main_ahead(self):
        main="b"*40+"\trefs/heads/main\n"
        tag="a"*40+"\trefs/tags/v0.7.2\n"
        out=published_refs(main+tag,"a"*40,"0.7.2")
        self.assertEqual(out["tag_commit_sha"],"a"*40)
        self.assertEqual(out["main_sha"],"b"*40)
        annotated="c"*40+"\trefs/tags/v0.7.2\n"+"a"*40+"\trefs/tags/v0.7.2^{}\n"
        self.assertEqual(published_refs(main+annotated,"a"*40,"0.7.2")["tag_object_sha"],"c"*40)
        # Existing pre-publication gate still rejects an already-published tag.
        with self.assertRaises(ValueError):
            validate_remote_refs("a"*40+"\trefs/heads/main\n"+tag,"a"*40,"0.7.2")

    def test_missing_ambiguous_wrong_and_alias(self):
        main="b"*40+"\trefs/heads/main\n"
        tag="a"*40+"\trefs/tags/v0.7.2\n"
        for raw in (main,main+tag+tag,main+"b"*40+"\trefs/tags/v0.7.2\n",
                    main+"a"*40+"\trefs/tags/0.7.2\n",main+tag+"invalid"):
            with self.assertRaises(ValueError):
                published_refs(raw,"a"*40,"0.7.2")

    def test_release_metadata(self):
        doc={"id":123,"tag_name":"v0.7.2","draft":False,"prerelease":False,
             "published_at":"2020-01-01T00:00:00Z"}
        self.assertEqual(published_metadata(doc,"0.7.2")["release_id"],123)
        for key,value in (("draft",True),("prerelease",True),("tag_name","0.7.2"),
                          ("published_at","2099-01-01T00:00:00Z")):
            with self.assertRaises(ValueError):
                published_metadata({**doc,key:value},"0.7.2")


if __name__=="__main__":
    unittest.main()
