"""Eight frozen S1C reference windows, private XEMA antecedents only.

Source: #746 artifact 17468402330, immutable catalogue witness.
No wet-snow classification, no reference certification, no public readings.
"""
import argparse
import contextlib
from datetime import timedelta
import json
import math
import os
from pathlib import Path
import unittest
from urllib.parse import urlencode

import alp_xema_sar_march as x
from alp_xema_march_protected import series, require, ROOT_SHA
from alp_xema_causal_support import support

CATALOGUE_SHA = "313b4a15703be589db3a1871ae79a34224843b8a1a17c772cc21a8aa2912f536"
CATALOGUE_ZIP_SHA = "88ad14f31f59057b3f78fbae8b258970ded610e69a18e513f2f8600d9b2b4ba8"
REGISTRY_SHA = "dc304d79dc5d0b9afeccd2f13849f41e828b6f8fa83eb4b16674a1c7822647e1"
REGISTRY_PATH = "alp/runs/xema-march-originals-20261221/variables-EXACT_ORIGINAL/" + REGISTRY_SHA + ".json"
PREFIX = "alp/runs/xema-s1c-reference-context-20261221"
REFERENCES = (
    (110, "2026-02-18T06:00:08.412000Z", "77673956-6dd0-4d26-bb04-a68b01995a7c", -24),
    (110, "2026-03-02T06:00:08.497000Z", "999f223a-4c3f-47ce-a9e1-f8a405aa3ad5", -12),
    (110, "2026-03-26T06:00:09.071140Z", "e7428cbb-75a1-46ff-bfc7-7ffcc9d4e7d8", 12),
    (110, "2026-04-07T06:00:09.498021Z", "2871fc57-5e5c-46bc-90e8-c28da5caee17", 24),
    (132, "2026-02-19T17:46:07.397000Z", "6741516c-4e42-45d4-a1a2-faf2adcf6396", -24),
    (132, "2026-03-03T17:46:07.326000Z", "803edaf7-68e1-4558-ad5e-4f8b29183f7c", -12),
    (132, "2026-03-27T17:46:07.985221Z", "381337ed-a3bb-4700-b6d3-b2df4572eb2e", 12),
    (132, "2026-04-08T17:46:08.538021Z", "c6da8b8d-c357-4956-ab16-984bec766c50", 24),
)
STEP = timedelta(minutes=30)


def bounds(anchor):
    a, b, t = support(anchor)
    return a - timedelta(hours=24), b, t


def query(anchor):
    a, b, _ = bounds(anchor)
    stations = ",".join("'" + s + "'" for s in x.STATIONS)
    codes = ",".join("'" + c + "'" for c in x.UNITS)
    where = f"codi_estacio in ({stations}) AND codi_variable in ({codes}) AND data_lectura >= '{a.isoformat()[:19]}' AND data_lectura < '{b.isoformat()[:19]}'"
    return x.HOST + "nzvn-apee.json?" + urlencode({"$where": where, "$limit": str(x.LIMIT), "$order": "data_lectura,codi_estacio,codi_variable,codi_base"})


def preserve(store, name, raw):
    digest = x.sha(raw)
    path = f"{PREFIX}/{name}/{digest}.json"
    if store.stat(path) is None:
        store.put(path, raw)
    meta = store.stat(path)
    require(meta is not None and meta["sha256"] == digest and meta["size"] == len(raw) and store.get(path) == raw, "archive readback")
    return dict(sha256=digest, bytes=len(raw), readback_verified=True)


def metrics(data, start, count):
    times = [start + i * STEP for i in range(count)]
    result = {}
    for station in x.STATIONS:
        result[station] = {}
        for code in x.UNITS:
            values = [data[(station, code)].get(t) for t in times]
            good = [v for v in values if v is not None]
            full = len(good) == count
            row = dict(expected=count, valid=len(good), complete=full, unit=x.UNITS[code],
                       minimum=min(good) if good else None, maximum=max(good) if good else None)
            if code == "32":
                row["positive_degree_hour_proxy"] = math.fsum(max(v, 0) * .5 for v in good) if full else None
                row["negative_degree_hour_proxy"] = math.fsum(max(-v, 0) * .5 for v in good) if full else None
                row["hours_since_last_positive_interval_end"] = ((count-1-max(i for i,v in enumerate(values) if v>0))*.5
                    if full and any(v>0 for v in good) else None)
                row["no_positive_temperature_within_window"] = not any(v>0 for v in good) if full else None
            if code == "35":
                row["precipitation_mm"] = math.fsum(good) if full else None
            if code == "36":
                row["incident_shortwave_MJ_m2_proxy"] = math.fsum(good)*.0018 if full else None
            if code == "38":
                row["endpoint_change_cm"] = values[-1]-values[0] if full else None
            result[station][code] = row
    return result


def summarize(rows, anchor):
    a, b, t = bounds(anchor)
    data = series(rows, a, b)
    return dict(start_utc=a.isoformat(), end_utc_exclusive=b.isoformat(), sensing_utc=t.isoformat(),
                lag_seconds=(t-b).total_seconds(), containing_interval_excluded=True,
                antecedent_24h=metrics(data,b-48*STEP,48), antecedent_48h=metrics(data,a,96),
                station_context_only=True, physical_validation=False, pixel_regime="UNKNOWN",
                radiation_note="incident shortwave proxy, not absorbed or net energy; assumes interval mean irradiance")


def run(store):
    registry = store.get(REGISTRY_PATH)
    require(x.sha(registry)==REGISTRY_SHA and len(registry)==10004,"registry hash mismatch")
    x.registry(json.loads(registry))
    report = dict(schema="alp-xema-s1c-reference-context/1", catalogue_sha256=CATALOGUE_SHA,
                  catalogue_zip_sha256=CATALOGUE_ZIP_SHA, registry_sha256=REGISTRY_SHA,
                  references={}, operational=False, ledger_eligible=False, physical_validation=False)
    for orbit, stamp, product, offset in REFERENCES:
        r = dict(orbit=orbit, sensing_utc=stamp, offset_days_nominal=offset, request=query(stamp),
                 dry_reference_verified=False, pixel_regime="UNKNOWN")
        report["references"][product] = r
        try:
            raw = x.get(r["request"])
            r["original"] = preserve(store, product+"-raw", raw)
            rows = json.loads(raw)
            result = summarize(rows,stamp)
            r["derived"] = preserve(store,product+"-context",x.canon(result))
            r["coverage"] = {w:{s:{c:{"valid":v["valid"],"expected":v["expected"]} for c,v in d.items()}
                              for s,d in result[w].items()} for w in ("antecedent_24h","antecedent_48h")}
            r["status"] = "VERIFIED_CONTEXT" if len(rows)>0 else "EMPTY"
        except Exception as e:
            r.update(status="HOLD",error_type=type(e).__name__)
    report["status"] = "ALL_CONTEXTS_ARCHIVED" if all(r["status"]=="VERIFIED_CONTEXT" for r in report["references"].values()) else "PARTIAL_OR_UNAVAILABLE"
    report["sha256_receipt"] = x.sha(x.canon(report))
    preserve(store,"receipt",x.canon(report))
    return report


class Tests(unittest.TestCase):
    def test_roster(self):
        self.assertEqual(len({r[2] for r in REFERENCES}),8)
        for o,t,p,offset in REFERENCES:
            a,b,s=bounds(t)
            self.assertEqual(b-a,96*STEP)
            self.assertLessEqual(b,s)
            self.assertLess(s-b,STEP)
            self.assertIn(offset,(-24,-12,12,24))
    def test_absence(self):
        r=summarize([],REFERENCES[0][1])
        self.assertIsNone(r["antecedent_24h"]["Z3"]["35"]["precipitation_mm"])
        self.assertIsNone(r["antecedent_48h"]["ZD"]["32"]["no_positive_temperature_within_window"])
    def test_containing_rejected(self):
        stamp=REFERENCES[0][1]
        _,b,_=bounds(stamp)
        row=dict(codi_estacio="Z3",codi_variable="32",data_lectura=b.isoformat(),
                 codi_estat="V",codi_base="SH",valor_lectura="1")
        with self.assertRaises(ValueError): summarize([row],stamp)
    def test_complete_metrics(self):
        a,b,_=bounds(REFERENCES[0][1])
        data={(s,c):{} for s in x.STATIONS for c in x.UNITS}
        data[("Z3","32")]={a+i*STEP:(2 if i<48 else -3) for i in range(96)}
        data[("Z3","36")]={a+i*STEP:100 for i in range(96)}
        r=metrics(data,a,96)["Z3"]
        self.assertEqual(r["32"]["positive_degree_hour_proxy"],48)
        self.assertEqual(r["32"]["negative_degree_hour_proxy"],72)
        self.assertEqual(r["32"]["hours_since_last_positive_interval_end"],24)
        self.assertAlmostEqual(r["36"]["incident_shortwave_MJ_m2_proxy"],17.28)
        self.assertIsNone(r["38"]["endpoint_change_cm"])
    def test_no_promotion(self):
        self.assertEqual(summarize([],REFERENCES[0][1])["pixel_regime"],"UNKNOWN")


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.self_test:
        raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful())
    if a.out is None: p.error("--out required")
    require(os.environ.get("ARCHIVE_ENABLED")=="activo" and x.sha(os.environ["GDRIVE_FOLDER_ID"].encode())==ROOT_SHA,"archive guard")
    from archive_store import GDriveStore
    try:
        with open(os.devnull,"w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            report=run(GDriveStore())
    except Exception as e:
        raise SystemExit("protected reference context blocked "+type(e).__name__) from None
    with a.out.open("xb") as f: f.write(x.canon(report))
    print(report["status"])
    raise SystemExit(0 if report["status"]=="ALL_CONTEXTS_ARCHIVED" else 2)
