"""Synthetic guards for fixed historical training and censored wet clusters."""
import gzip
import sys
import tempfile
import unittest
from pathlib import Path
from datetime import timedelta

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import a1_climatology as c  # noqa: E402
import a1_episodes as e  # noqa: E402
from a1_references import dt  # noqa: E402

ST={"station_id":"mf-09024004","provider_station_id":"09024004","lat":42.724167,"lon":1.691,"alt_m":1781}
ROW=("09024004","2020010100","42.724167","1.691","1781","-2","1","0","0")


class Training(unittest.TestCase):
    def test_fixed_cut_and_duplicate(self):
        rows=[ROW,ROW,tuple("2025010100" if i==1 else x for i,x in enumerate(ROW))]
        raw=gzip.compress((";".join(c.FIELDS)+"\n"+"\n".join(";".join(r) for r in rows)+"\n").encode())
        self.assertEqual(list(c.subset(raw,{"09024004"})),[ROW,ROW])
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"subset.gz"
            n=c.save_subset(p,raw,{"09024004"})
            report=c.table(Path(tmp),[ST],{"H_09_previous-2020-2024.csv.gz":{"status":"CAPTURED","subset":p.name,"subset_sha256":c.p.sha256(p.read_bytes()),"selected_rows":n,"matches_geo07":True}})
            self.assertEqual(report["counts"]["DUPLICATE_LABEL"],1)
            self.assertEqual(report["eligible_candidate_bins"],0)
            self.assertEqual(report["candidate_status"],"BLOCKED_SOURCE_UNAVAILABLE")
            self.assertTrue(all(b["mean"] is None for b in report["bins"]))

    def test_location_qc_and_year_count(self):
        rows=[]
        for year in range(2020,2025):
            for day in range(1,32):
                rows.append(("09024004",f"{year}01{day:02d}00",*ROW[2:]))
        raw=gzip.compress((";".join(c.FIELDS)+"\n"+"\n".join(";".join(r) for r in rows)+"\n").encode())
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"subset.gz";n=c.save_subset(p,raw,{"09024004"})
            report=c.table(Path(tmp),[ST],{"H_09_previous-2020-2024.csv.gz":{"status":"CAPTURED","subset":p.name,"subset_sha256":c.p.sha256(p.read_bytes()),"selected_rows":n,"matches_geo07":True}})
            b=next(b for b in report["bins"] if b["variable"]=="temperature_c" and b["label_month"]==1 and b["label_hour_utc"]==0)
            self.assertEqual(b["qualified_years"],5)
            self.assertEqual(b["mean"],-2)
            self.assertFalse(b["eligible_candidate"]) # missing other pinned sources
            sources={name:{"status":"CAPTURED","subset":p.name,"subset_sha256":c.p.sha256(p.read_bytes()),"selected_rows":n,"matches_geo07":False,"source_sha256":"a"*64,"expected_geo07_sha256":"b"*64} for name in c.FILES if name.startswith("H_09")}
            # Explicitly test the global source-version gate with empty, valid other subsets.
            empty=Path(tmp)/"empty.gz"
            c.save_subset(empty,gzip.compress((";".join(c.FIELDS)+"\n").encode()),set())
            for name in c.FILES:
                if name!="H_09_previous-2020-2024.csv.gz":
                    sources[name]={"status":"CAPTURED","subset":empty.name,"subset_sha256":c.p.sha256(empty.read_bytes()),"selected_rows":0,"matches_geo07":True,"source_sha256":"c"*64,"expected_geo07_sha256":"c"*64}
            report=c.table(Path(tmp),[ST],sources)
            self.assertEqual(report["candidate_status"],"BLOCKED_SOURCE_VERSION")
            self.assertGreater(report["coverage_pass_bins"],0)
            self.assertEqual(report["eligible_candidate_bins"],0)


class Episodes(unittest.TestCase):
    def timeline(self,states):
        t=dt("2026-12-01T00:00:00Z")
        return [(t+timedelta(hours=i),state) for i,state in enumerate(states)]

    def test_unknown_breaks_separator(self):
        a=e.clusters(self.timeline(["WET"]+["BELOW_THRESHOLD"]*47+["UNKNOWN","BELOW_THRESHOLD","WET"]))
        self.assertEqual(len(a),1)
        self.assertEqual(a[0]["wet_hours"],2)
        self.assertTrue(a[0]["left_censored"])
        self.assertTrue(a[0]["right_censored"])

    def test_closed_cluster_requires_both_edges(self):
        a=e.clusters(self.timeline(["BELOW_THRESHOLD"]*48+["WET"]+["BELOW_THRESHOLD"]*48+["WET"]))
        self.assertEqual(len(a),2)
        self.assertFalse(a[0]["left_censored"])
        self.assertFalse(a[0]["right_censored"])
        self.assertTrue(a[1]["right_censored"])

    def test_missing_is_unknown_not_dry(self):
        self.assertEqual(e.classify({},[ST],dt("2026-12-01T00:00:00Z")),"UNKNOWN")


if __name__=="__main__":
    unittest.main()
