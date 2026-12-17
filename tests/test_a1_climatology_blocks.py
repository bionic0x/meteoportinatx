"""Synthetic only; no fabricated climatology or events in real archive."""
import sys
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import a1_climatology as c  # noqa: E402
from ledger_a1_blocks import partition  # noqa: E402

ST={"station_id":"mf-09024004","provider_station_id":"09024004","lat":42.724167,"lon":1.691,"alt_m":1781}
ROW={"LAT":"42.724167","LON":"1.691","ALTI":"1781","T":"-2","QT":"1","RR1":"0","QRR1":"0"}
UTC=timezone.utc


class Clim(unittest.TestCase):
    def test_equal_year_coverage_and_no_fake_zero(self):
        rows={}
        for y in range(2015,2023):
            for d in range(1,26):
                rows[("09024004",datetime(y,1,d,0,tzinfo=UTC))]=[dict(ROW,T=str(y-2015))]
        cells,counts=c.summarize(rows,[ST])
        t=next(x for x in cells if x["variable"]=="temperature_c" and x["month"]==1 and x["label_hour_utc"]==0)
        self.assertEqual(t["eligible_years"],8)
        self.assertEqual(t["mean"],3.5)
        self.assertEqual(counts["temperature_c_qc_pass"],200)
        self.assertIsNone(next(x for x in cells if x["month"]==2)["mean"])
        rr=next(x for x in cells if x["variable"]=="precipitation_mm" and x["month"]==1 and x["label_hour_utc"]==0)
        self.assertEqual(rr["mean"],0)
        self.assertEqual(rr["p_ge_1"],0)

    def test_duplicate_qc_and_location_excluded(self):
        rows={("09024004",datetime(2015,1,1,tzinfo=UTC)):[ROW,ROW],
              ("09024004",datetime(2015,1,2,tzinfo=UTC)):[dict(ROW,ALTI="1800")],
              ("09024004",datetime(2015,1,3,tzinfo=UTC)):[dict(ROW,QT="9",RR1="-1")]}
        _,counts=c.summarize(rows,[ST])
        self.assertEqual(counts["duplicate_labels"],1)
        self.assertEqual(counts["location_conflicts"],1)
        self.assertEqual(counts["temperature_c_excluded"],1)
        self.assertEqual(counts["precipitation_mm_excluded"],1)


class Blocks(unittest.TestCase):
    def test_dry_separation(self):
        st=list("abcde")
        start=datetime(2026,12,10,tzinfo=UTC)
        end=start+timedelta(hours=160)
        vals={start+timedelta(hours=i):dict.fromkeys(st,0) for i in range(160)}
        vals[start+timedelta(hours=48)]["a"]=1
        vals[start+timedelta(hours=100)]["b"]=2
        report=partition(vals,start,end,st)
        self.assertEqual(report["n_blocks"],2)
        self.assertTrue(all(b["separation_status"]=="CLOSED_OBSERVED_DRY_GAPS" for b in report["blocks"]))
        self.assertIsNone(report["independent_events"])

    def test_unknown_does_not_split(self):
        st=list("abcde")
        start=datetime(2026,12,10,tzinfo=UTC)
        end=start+timedelta(hours=100)
        vals={start+timedelta(hours=i):dict.fromkeys(st,0) for i in range(100)}
        vals[start+timedelta(hours=1)]["a"]=1
        vals[start+timedelta(hours=55)]["b"]=1
        del vals[start+timedelta(hours=27)]["e"]
        report=partition(vals,start,end,st)
        self.assertEqual(report["n_blocks"],1)
        self.assertEqual(report["hour_counts"]["UNKNOWN"],1)
        self.assertEqual(report["blocks"][0]["separation_status"],"CENSORED_OR_INCOMPLETE")


if __name__=="__main__":
    unittest.main()
