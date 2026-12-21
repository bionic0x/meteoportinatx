import json
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import pages_handoff as h
import pages_prior_snapshot as p


class Prior(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026,12,21,15,tzinfo=timezone.utc)
        self.sha = "a"*40
        self.run = dict(id=100,run_attempt=1,created_at=self.now.isoformat(),
                        head_sha=self.sha,head_branch="main",event="schedule",
                        status="completed",conclusion="failure",path=p.PATH,
                        head_repository=dict(full_name=p.REPO),repository=dict(full_name=p.REPO))
        self.artifact = dict(id=9,name="verified-public-site-100-1",size_in_bytes=100,
                             expired=False,digest="sha256:"+"b"*64,
                             workflow_run=dict(id=100,head_sha=self.sha))
    def api(self,path):
        return dict(jobs=[dict(name="stage-public-snapshot",conclusion="success")]) if "/jobs?" in path else dict(artifacts=[self.artifact])
    def test_exact_origin(self):
        row=p.candidate([self.run],self.sha,"101",self.now,self.api)
        self.assertEqual(row["artifact_id"],"9")
    def test_refuse_cross_commit(self):
        self.run["head_sha"]="c"*40
        with self.assertRaises(ValueError):
            p.candidate([self.run],self.sha,"101",self.now,self.api)
    def test_refuse_wrong_event(self):
        self.run["event"]="pull_request"
        with self.assertRaises(ValueError):
            p.candidate([self.run],self.sha,"101",self.now,self.api)
    def test_refuse_expired(self):
        self.run["created_at"]=(self.now-timedelta(hours=5)).isoformat()
        with self.assertRaises(ValueError):
            p.candidate([self.run],self.sha,"101",self.now,self.api)
    def test_refuse_current_run(self):
        with self.assertRaises(ValueError):
            p.candidate([self.run],self.sha,"100",self.now,self.api)
    def test_restore_keeps_times_and_expiry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            site=root/"site"
            for name in h.REQUIRED:
                f=site/name
                f.parent.mkdir(parents=True,exist_ok=True)
                f.write_text("{}")
            (site/"SHA256SUMS.source.json").write_text(json.dumps({"commit":self.sha}))
            for domain in ("portinatx","pirineo"):
                (site/domain/"api/core.json").write_text(json.dumps(dict(issued=self.now.isoformat(),sources=[dict(status="ok")],puntos=[1])))
            bundle=root/"public-site.tar.gz"
            h.seal(site,bundle,self.sha,"100",self.now)
            zpath=root/"artifact.zip"
            with zipfile.ZipFile(zpath,"w") as z:
                z.write(bundle,"public-site.tar.gz")
            row=dict(run_id="100",attempt=1,artifact_id="9",size=zpath.stat().st_size,digest=h.file_sha(zpath))
            dest=root/"restored"
            marker=p.restore_prior(dest,zpath,row,self.sha,"101",self.now+timedelta(hours=1))
            self.assertFalse(marker["refreshed"])
            self.assertEqual(marker["domains"]["pirineo"]["age_seconds"],3600)
            self.assertEqual((dest/"pirineo/api/core.json").read_bytes(),(site/"pirineo/api/core.json").read_bytes())
            with self.assertRaises(ValueError):
                p.restore_prior(root/"stale",zpath,row,self.sha,"102",self.now+timedelta(hours=5))
            self.assertFalse((root/"stale").exists())


if __name__=="__main__":
    unittest.main()
