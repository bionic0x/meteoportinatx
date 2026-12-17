"""Pure synthetic reference/revision tests; no archive writes."""
import json
import sys
import unittest
from pathlib import Path
from copy import deepcopy

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import a1_references as r  # noqa: E402
from ledger_a1_scoring import score  # noqa: E402

ST={"station_id":"mf-09024004","provider_station_id":"09024004","lat":42.724167,"lon":1.691,"alt_m":1781}
ROW={"NUM_POSTE":"09024004","AAAAMMJJHH":"2026121705","LAT":"42.724167","LON":"1.691","ALTI":"1781","T":"-2","QT":"1","RR1":"0","QRR1":"0"}
AT=r.dt("2026-12-17T11:00:00Z")


def source(rows):
    obs={"kind":"A1_MF_SOURCE_SUBSET","as_of":"2026-12-17T09:00:00Z","sources":{"09":{"files":[{"rows":rows,"acquired_at":"2026-12-17T09:01:00Z"}]}}}
    raw=json.dumps(obs)
    h=r.p.sha256(raw.encode())
    return {"capture_id":"1-1","published_at":"2026-12-17T10:00:00Z","manifest_sha256":"a"*64,
            "observations_text":raw,"observations_sha256":h,"manifest":{"ficheros":{"observations.json":h}}}


class References(unittest.TestCase):
    def test_select_latest_valid_and_real_zero(self):
        refs=r.select(source([ROW]),[ST],AT)[ST["station_id"]]
        self.assertEqual(refs["temperature_c"]["value"],-2)
        self.assertEqual(refs["precipitation_mm"]["value"],0)
        self.assertEqual(refs["temperature_c"]["source_valid_to"],"2026-12-17T06:00:00Z")

    def test_no_future_stale_or_ambiguous(self):
        for rows in ([ROW,ROW],[dict(ROW,QT="9",QRR1="9")],[dict(ROW,AAAAMMJJHH="2026121712")],[dict(ROW,ALTI="1800")]):
            self.assertEqual(r.select(source(rows),[ST],AT)[ST["station_id"]],{})
        with self.assertRaises(ValueError):
            r.select(source([ROW]),[ST],r.dt("2026-12-17T09:30:00Z"))
        self.assertEqual(r.select(source([ROW]),[ST],r.dt("2026-12-20T11:00:00Z"))[ST["station_id"]],{})

    def test_revisions(self):
        a=r.source_observations(source([ROW]))
        b=r.source_observations(source([dict(ROW,T="-1",QT="0")]))
        report=r.revisions(a,b)
        self.assertEqual(report["counts"],{"CHANGED":1,"T_QC_CHANGED":1,"T_VALUE_CHANGED":1})
        self.assertEqual(report["overlap_labels"],1)

    def test_reference_scoring_and_chronology(self):
        ref=r.select(source([ROW]),[ST],AT)[ST["station_id"]]["precipitation_mm"]
        row={"pair_id":"x","model":"ecmwf_ifs025","track":"ALIGNED","station_id":ST["station_id"],"variable":"precipitation_mm",
             "run_requested_at":"2026-12-17T00:00:00Z","cutoff_at":"2026-12-17T11:01:00Z","published_at":"2026-12-17T11:05:00Z",
             "valid_from":"2026-12-17T12:00:00Z","valid_to":"2026-12-17T13:00:00Z","lead_hours":12,
             "observation":{"value":1,"qc":"1","row_sha256":"b"*64},"variants":{"raw_provider":0,"provider_downscaled":1},"persistence":ref}
        snap={"kind":"A1_EXPERIMENTAL_MATCH_SNAPSHOT","campaign_started":False,"official_ledger_records":0,"as_of":"2026-12-20T14:00:00Z","pairs":[row],"counts":{"MATCHED_EXPERIMENTAL":1}}
        g=score(snap)["groups"][0]["persistence"]
        self.assertEqual(g["n_common"],1)
        self.assertEqual(g["mae"],1)
        self.assertEqual(g["comparisons"][1]["mae_reduction"],1)
        bad=deepcopy(snap)
        bad["pairs"][0]["persistence"]["frozen_at"]="2026-12-17T12:01:00Z"
        with self.assertRaises(ValueError):
            score(bad)


if __name__=="__main__":
    unittest.main()
