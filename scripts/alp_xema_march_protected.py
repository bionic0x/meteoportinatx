"""Recover the exact public XEMA witness and archive only in the owner's Drive.

Provider revisions are preserved separately, never presented as the frozen original.
A fourth bounded request covers the 11-hour gap. No public numerical observations.
"""
import argparse
import base64
import contextlib
from datetime import timedelta
import io
import json
import math
import os
from pathlib import Path
import unittest
from urllib.parse import urlencode
import zipfile

import alp_xema_sar_march as x

ZIP_SHA = "13f7da8947e7581fd640181ec9cc5f7134287337eca4e3c23a11b87513594b5c"
RECEIPT_SHA = "7471dda33635f03282e6fb8d8f6fe02ad2b07eace4c9372925832814fe640278"
ROOT_SHA = "59a86f0db2efcca704eaf72d36571ec8ba82f011c7ad23409ab16e251f4cd7fe"
FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/xema-march-public-receipt.zip.b64"
PREFIX = "alp/runs/xema-march-originals-20261221"
GAP_START = x.date("2026-03-14T06:30:00Z")
GAP_END = x.date("2026-03-14T17:30:00Z")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def frozen():
    raw = base64.b64decode(FIXTURE.read_text().strip(), validate=True)
    require(len(raw) == 1168 and x.sha(raw) == ZIP_SHA, "frozen ZIP mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(z.namelist() == ["xema-march-receipt.json"] and z.testzip() is None, "ZIP contract")
        d = json.loads(z.read(z.namelist()[0]))
    h = d.pop("sha256_receipt")
    require(h == RECEIPT_SHA == x.sha(x.canon(d)), "receipt mismatch")
    require(d["anchor_catalogue_sha256"] == x.CATALOGUE_SHA and d["status"] == "REAL_STATION_CONTEXT", "wrong witness")
    require(set(d["sources"]) == {"variables","110","132"}, "source roster")
    for k in ("110","132"):
        require(d["sources"][k]["url"] == x.url(k) and d["sources"][k]["state"] == "VERIFIED", "request changed")
    require(d["sources"]["variables"]["url"] == x.HOST+"4fb2-n3yi.json?$limit=1000", "registry request changed")
    d["sha256_receipt"] = h
    return raw,d


def gap_url():
    stations = ",".join("'"+s+"'" for s in x.STATIONS)
    codes = ",".join("'"+c+"'" for c in x.UNITS)
    where = f"codi_estacio in ({stations}) AND codi_variable in ({codes}) AND data_lectura >= '{GAP_START.isoformat()[:19]}' AND data_lectura < '{GAP_END.isoformat()[:19]}'"
    return x.HOST+"nzvn-apee.json?"+urlencode({"$where":where,"$limit":str(x.LIMIT),"$order":"data_lectura,codi_estacio,codi_variable,codi_base"})


def identity(raw, ref):
    return "EXACT_ORIGINAL" if len(raw)==ref["bytes"] and x.sha(raw)==ref["sha256"] else "PROVIDER_REVISION_OR_DIFFERENT_SERIALIZATION"


def preserve(store, name, raw):
    digest = x.sha(raw)
    rel = f"{PREFIX}/{name}/{digest}.json" if not name.endswith("-zip") else f"{PREFIX}/{name}/{digest}.zip"
    old = store.stat(rel)
    if old is None:
        store.put(rel, raw)
    meta = store.stat(rel)
    require(meta is not None and meta["sha256"]==digest and meta["size"]==len(raw) and store.get(rel)==raw, "archive readback failed")
    return dict(sha256=digest, bytes=len(raw), readback_verified=True)


def series(rows, start, end):
    require(isinstance(rows,list) and len(rows)<x.LIMIT, "truncated response")
    data={(s,c):{} for s in x.STATIONS for c in x.UNITS}
    seen=set()
    for r in rows:
        k=(r["codi_estacio"],str(r["codi_variable"]))
        t=x.date(r["data_lectura"])
        require(k in data and start<=t<end, "outside fixed request")
        base=r.get("codi_base")
        ident=(*k,t,base)
        require(ident not in seen, "duplicate")
        seen.add(ident)
        if r.get("codi_estat")!="V" or base!="SH" or t.minute not in (0,30) or t.second or t.microsecond:
            continue
        v=float(r["valor_lectura"])
        c=k[1]
        require(math.isfinite(v) and not(c in ("35","36","38") and v<0) and not(c=="33" and not 0<=v<=100), "bad value")
        data[k][t]=v
    return data


def reconstruct(left, gap, right):
    a,_,b=x.interval(x.ANCHORS["110"])
    c,_,d=x.interval(x.ANCHORS["132"])
    require(b==GAP_START and c==GAP_END, "gap alignment")
    chunks=[series(left,a,b),series(gap,b,c),series(right,c,d)]
    n=int((d-a).total_seconds()//1800)
    expected=[a+timedelta(minutes=30*i) for i in range(n)]
    result={}
    for s in x.STATIONS:
        result[s]={}
        for code in x.UNITS:
            vals={}
            for chunk in chunks:
                v=chunk[(s,code)]
                require(not (set(vals)&set(v)), "overlap")
                vals.update(v)
            seq=[vals.get(t) for t in expected]
            good=[v for v in seq if v is not None]
            complete=len(good)==n
            result[s][code]=dict(unit=x.UNITS[code],expected=n,valid=len(good),complete=complete,
                                  samples=[{"time_utc":t.isoformat(),"value":v} for t,v in zip(expected,seq)],
                                  minimum=min(good) if good else None,maximum=max(good) if good else None,
                                  positive_degree_hour_proxy=sum(max(v,0)*.5 for v in good) if code=="32" and complete else None,
                                  precipitation_total_mm=sum(good) if code=="35" and complete else None,
                                  endpoint_snow_change_cm=seq[-1]-seq[0] if code=="38" and seq[0] is not None and seq[-1] is not None else None)
    return dict(stations=result, start_utc=a.isoformat(), end_utc=d.isoformat(), expected_per_variable=n,
                station_context_only=True, pixel_regime="UNKNOWN", operational=False, physical_validation=False)


def run(store):
    raw,f=frozen()
    public=dict(schema="alp-xema-march-private-readback/1",frozen_receipt=RECEIPT_SHA,
                files={},operational=False,physical_validation=False,ledger_eligible=False)
    public["files"]["public-zip"]=preserve(store,"public-zip",raw)
    raws={}
    for k in ("variables","110","132","gap"):
        url=gap_url() if k=="gap" else f["sources"][k]["url"]
        try:
            b=x.get(url)
            state="NEW_GAP_WITNESS" if k=="gap" else identity(b,f["sources"][k])
            public["files"][k]=dict(preserve(store,k+"-"+state,b),identity=state)
            raws[k]=json.loads(b)
        except Exception as e:
            public["files"][k]=dict(identity="UNAVAILABLE",error_type=type(e).__name__)
    try:
        require(all(public["files"][k]["identity"]=="EXACT_ORIGINAL" for k in ("variables","110","132")), "frozen original not reproduced")
        x.registry(raws["variables"])
        for k in ("110","132"):
            require(x.audit(raws[k],k)==f["tracks"][k],"frozen QC mismatch")
        if "gap" in raws:
            private=reconstruct(raws["110"],raws["gap"],raws["132"])
            public["files"]["private-context"]=preserve(store,"private-context",x.canon(private))
            public["coverage"]={s:{c:{"valid":v["valid"],"expected":v["expected"]} for c,v in a.items()} for s,a in private["stations"].items()}
            public["status"]="EXACT_ORIGINALS_AND_GAP_ARCHIVED"
        else:
            private={k:x.audit(raws[k],k,True) for k in ("110","132")}
            public["files"]["private-context"]=preserve(store,"private-context-disjoint",x.canon(private))
            public["status"]="EXACT_ORIGINALS_ARCHIVED_GAP_UNKNOWN"
    except Exception as e:
        public.update(status="HOLD",error_type=type(e).__name__)
    public["sha256_receipt"]=x.sha(x.canon(public))
    preserve(store,"public-readback-receipt",x.canon(public))
    return public


class Tests(unittest.TestCase):
    def test_frozen(self):
        _,d=frozen()
        self.assertEqual(sum(r["rows"] for r in d["tracks"].values()),1274)
    def test_identity(self):
        raw=b"original";r={"bytes":len(raw),"sha256":x.sha(raw)}
        self.assertEqual(identity(raw,r),"EXACT_ORIGINAL")
        self.assertNotEqual(identity(b"revision",r),"EXACT_ORIGINAL")
    def test_gap(self):
        self.assertEqual((GAP_END-GAP_START).total_seconds(),39600)
        r=reconstruct([],[],[])
        self.assertEqual(r["expected_per_variable"],120)
        self.assertIsNone(r["stations"]["Z3"]["35"]["precipitation_total_mm"])
    def test_unknown_not_zero(self):
        r=reconstruct([],[],[])
        self.assertIsNone(r["stations"]["Z3"]["38"]["endpoint_snow_change_cm"])
    def test_archive(self):
        class Store:
            def __init__(self): self.d={}
            def stat(self,k):
                return {"sha256":x.sha(self.d[k]),"size":len(self.d[k])} if k in self.d else None
            def put(self,k,b):self.d[k]=b
            def get(self,k):return self.d[k]
        s=Store()
        self.assertTrue(preserve(s,"test",b"data")["readback_verified"])
        self.assertEqual(preserve(s,"test",b"data")["bytes"],4)
        self.assertEqual(len(s.d),1)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.self_test:
        raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful())
    if a.out is None:p.error("--out required")
    require(os.environ.get("ARCHIVE_ENABLED")=="activo" and x.sha(os.environ["GDRIVE_FOLDER_ID"].encode())==ROOT_SHA,"archive guard")
    from archive_store import GDriveStore
    try:
        with open(os.devnull,"w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            d=run(GDriveStore())
    except Exception as e:
        raise SystemExit("protected XEMA readback blocked "+type(e).__name__) from None
    with a.out.open("xb") as f:f.write(x.canon(d))
    print(d["status"])
    raise SystemExit(0 if d["status"].startswith("EXACT_ORIGINALS_") else 2)
