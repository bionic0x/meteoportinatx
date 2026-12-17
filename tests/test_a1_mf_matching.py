"""Synthetic A1 matching guardrails: no synthetic record enters the archive."""
import gzip
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import a1_mf_matching as m  # noqa: E402

ST={"station_id":"mf-09024004","provider_station_id":"09024004","lat":42.724167,"lon":1.691,"alt_m":1781}
ROW=dict(zip(m.FIELDS,("09024004","2026121712","42.724167","1.691","1781","-2.0","1","0","0")))
NOW=m.dt("2026-12-20T12:00:00Z")
RR={"variable":"precipitation_mm","valid_from":"2026-12-17T11:00:00Z","valid_to":"2026-12-17T12:00:00Z","raw_provider":0.2,"provider_downscaled":0.1}
T={"variable":"temperature_c","valid_from":"2026-12-17T12:00:00Z","valid_to":"2026-12-17T13:00:00Z","raw_provider":-1.0,"provider_downscaled":-2.0}


def snapshot(rows):
    return {"as_of":m.p.iso(NOW),"start":"2026-12-13T00:00:00Z","sources":{"09":{"files":[{"rows":rows,"source_sha256":"a"*64,"url":"https://example.invalid","acquired_at":m.p.iso(NOW)}]}}}


class Match(unittest.TestCase):
    def test_exact_windows_zero_and_negative_temperature(self):
        idx=m.observation_index(snapshot([ROW]))
        self.assertEqual(m.match_observation(idx,ST,RR,NOW)[0]["value"],0)
        self.assertEqual(m.match_observation(idx,ST,T,NOW)[0]["value"],-2)
        wrong=dict(RR,valid_from="2026-12-17T12:00:00Z",valid_to="2026-12-17T13:00:00Z")
        self.assertEqual(m.match_observation(idx,ST,wrong,NOW)[1],"MISSING_LABEL")

    def test_qc_duplicate_location_and_maturity(self):
        for rows,reason in [([ROW,ROW],"DUPLICATE_LABEL"),([dict(ROW,QRR1="9")],"QC_NOT_ACCEPTED"),
                            ([dict(ROW,ALTI="1791")],"LOCATION_CONFLICT"),([dict(ROW,RR1="-1")],"INVALID_VALUE")]:
            self.assertEqual(m.match_observation(m.observation_index(snapshot(rows)),ST,RR,NOW)[1],reason)
        self.assertEqual(m.match_observation({},ST,RR,m.dt("2026-12-18T12:00:00Z"))[1],"NOT_MATURE")

    def test_first_publication_and_no_lookahead(self):
        def rec(cid,publication,value):
            return ({"capture_id":cid},ST,"ecmwf_ifs025","ALIGNED","2026-12-17T00:00:00Z","2026-12-17T10:00:00Z",dict(RR,raw_provider=value),"b"*64,publication)
        result=m.matching([rec("2-1","2026-12-17T10:20:00Z",0),rec("1-1","2026-12-17T10:10:00Z",2),rec("3-1","2026-12-17T11:00:00Z",0)],snapshot([ROW]))
        self.assertEqual(len(result["pairs"]),1)
        self.assertEqual(result["pairs"][0]["capture_id"],"1-1")
        self.assertEqual(result["counts"]["REPEATED_FORECAST_ID"],1)
        self.assertEqual(result["counts"]["NOT_PROVABLY_FROZEN_BEFORE_WINDOW"],1)
        self.assertFalse(result["campaign_started"])

    def test_subset_preserves_source_fields(self):
        raw=gzip.compress((";".join(m.FIELDS)+"\n"+";".join(ROW[k] for k in m.FIELDS)+"\n").encode())
        rows=m.subset(raw,{"09024004"},m.dt("2026-12-17T11:00:00Z"),m.dt("2026-12-17T13:00:00Z"))
        self.assertEqual(rows,[ROW])


if __name__=="__main__":
    unittest.main()
