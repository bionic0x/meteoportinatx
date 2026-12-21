"""Fixed March 2026 station witness. Research only; no snow wetness inference."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import unittest
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPRedirectHandler, Request

HOST="https://analisi.transparenciacatalunya.cat/resource/"
ANCHORS={"110":"2026-03-14T06:00:08.778000Z","132":"2026-03-15T17:46:07.745000Z"}
CATALOGUE_SHA="6d04e8f62aa6473f7985b2ea8c66f59f5385d0baf6e8ab2a3cf3de2cbc88beba"
STATIONS=("Z3","Z9","ZD")
UNITS={"32":"°C","33":"%","35":"mm","36":"W/m²","38":"cm"}
LIMIT=2000
MAX_BYTES=1024*1024

def sha(b):
    return hashlib.sha256(b).hexdigest()

def canon(d):
    return json.dumps(d,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()

def date(s):
    t=datetime.fromisoformat(s.replace("Z","+00:00"))
    if t.tzinfo is None:
        # XEMA's published station observations use universal time.
        t=t.replace(tzinfo=timezone.utc)
    if t.utcoffset()!=timedelta(0):
        raise ValueError("non-UTC observation")
    return t

def interval(s):
    t=date(s)
    f=t.replace(minute=t.minute//30*30,second=0,microsecond=0)
    return f-timedelta(hours=24),f,f+timedelta(minutes=30)

def url(track):
    a,_,b=interval(ANCHORS[track])
    stations=",".join("'"+s+"'" for s in STATIONS)
    codes=",".join("'"+c+"'" for c in UNITS)
    where=f"codi_estacio in ({stations}) AND codi_variable in ({codes}) AND data_lectura >= '{a.isoformat()[:19]}' AND data_lectura < '{b.isoformat()[:19]}'"
    return HOST+"nzvn-apee.json?"+urlencode({"$where":where,"$limit":str(LIMIT),"$order":"data_lectura,codi_estacio,codi_variable,codi_base"})

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kw):
        raise ValueError("redirect prohibited")

def get(u):
    with build_opener(NoRedirect()).open(Request(u,headers={"Accept":"application/json","User-Agent":"MeteoPortinatx-research"}),timeout=30) as r:
        if r.status!=200 or r.geturl()!=u:
            raise ValueError("source mismatch")
        b=r.read(MAX_BYTES+1)
    if len(b)>MAX_BYTES:
        raise ValueError("byte cap")
    return b

def registry(rows):
    for c,u in UNITS.items():
        found=[x for x in rows if str(x["codi_variable"])==c]
        if len(found)!=1 or found[0]["unitat"]!=u or found[0]["codi_tipus_var"]!="DAT":
            raise ValueError("variable identity or unit mismatch")

def audit(rows,track,private=False):
    if not isinstance(rows,list) or len(rows)>=LIMIT:
        raise ValueError("incomplete or unexpected response")
    a,f,b=interval(ANCHORS[track])
    expected=[a+timedelta(minutes=30*i) for i in range(48)]
    data={(s,c):{} for s in STATIONS for c in UNITS}
    seen=set()
    qc={}
    for row in rows:
        key=(row["codi_estacio"],str(row["codi_variable"]))
        t=date(row["data_lectura"])
        if key not in data or not a<=t<b:
            raise ValueError("outside query")
        flag,base=row.get("codi_estat") or "MISSING",row.get("codi_base") or "MISSING"
        k=flag+"/"+base
        qc[k]=qc.get(k,0)+1
        ident=(*key,t,base)
        if ident in seen:
            raise ValueError("duplicate observation")
        seen.add(ident)
        if flag!="V" or base!="SH" or t.minute not in (0,30) or t.second or t.microsecond:
            continue
        v=float(row["valor_lectura"])
        c=key[1]
        if not math.isfinite(v) or c in ("35","36","38") and v<0 or c=="33" and not 0<=v<=100:
            raise ValueError("invalid accepted value")
        data[key][t]=v
    summary={}
    for (s,c),vals in data.items():
        prev=[vals[t] for t in expected if t in vals]
        r=dict(unit=UNITS[c],expected_previous=48,valid_previous=len(prev),
               sensing_valid=f in vals,complete=len(prev)==48 and f in vals)
        if private:
            r.update(sensing_value=vals.get(f),min=min(prev) if prev else None,max=max(prev) if prev else None,
                     precip_total=sum(prev) if c=="35" and len(prev)==48 else None)
        summary.setdefault(s,{})[c]=r
    return dict(track=track,sensing_utc=ANCHORS[track],preceding_start_utc=a.isoformat(),
                interval_start_utc=f.isoformat(),interval_end_utc=b.isoformat(),rows=len(rows),
                qc=qc,station_context=summary,complete_stations=sum(all(x["complete"] for x in s.values()) for s in summary.values()),
                pixel_regime="UNKNOWN",physical_validation=False)

def run(out,private_dir=None):
    if private_dir is not None:
        private_dir.mkdir(parents=True,exist_ok=False)
    r=dict(schema="alp-xema-sar-march/1",anchor_catalogue_sha256=CATALOGUE_SHA,sources={},tracks={},
           operational=False,physical_validation=False,ledger_eligible=False,raw_published=False)
    private_tracks={}
    for key,u in [("variables",HOST+"4fb2-n3yi.json?$limit=1000")]+[(k,url(k)) for k in ANCHORS]:
        q=dict(url=u)
        r["sources"][key]=q
        try:
            raw=get(u)
            digest=sha(raw)
            q.update(sha256=digest,bytes=len(raw))
            if private_dir is not None:
                p=private_dir/(key+"-"+digest+".json")
                with p.open("xb") as f:
                    f.write(raw)
                if p.read_bytes()!=raw:
                    raise ValueError("readback mismatch")
                q["local_readback"]=True
            rows=json.loads(raw)
            if key=="variables":
                if not isinstance(rows,list) or len(rows)>=1000:
                    raise ValueError("incomplete registry")
                registry(rows)
            else:
                if r["sources"]["variables"].get("state")!="VERIFIED":
                    raise ValueError("registry not verified")
                r["tracks"][key]=audit(rows,key)
                if private_dir is not None:
                    private_tracks[key]=audit(rows,key,True)
            q["state"]="VERIFIED"
        except Exception as e:
            q.update(state="UNKNOWN",error_type=type(e).__name__)
    r["status"]="REAL_STATION_CONTEXT" if len(r["tracks"])==2 and all(t["rows"]>0 for t in r["tracks"].values()) else "PARTIAL_OR_UNAVAILABLE"
    r["sha256_receipt"]=sha(canon(r))
    with out.open("xb") as f:
        f.write(canon(r))
    if private_dir is not None:
        private=dict(public_receipt=r,private_tracks=private_tracks,remote_archive_verified=False)
        b=canon(private)
        with (private_dir/(sha(b)+"-private-context.json")).open("xb") as f:
            f.write(b)
    print(r["status"],{k:v.get("state") for k,v in r["sources"].items()})
    return r

class Tests(unittest.TestCase):
    def row(self):
        return dict(codi_estacio="Z3",codi_variable="38",data_lectura="2026-03-15T17:30:00",codi_estat="V",codi_base="SH",valor_lectura="0")
    def test_support(self):
        a,f,b=interval(ANCHORS["132"])
        self.assertEqual((f-a).total_seconds(),86400)
        self.assertEqual((b-f).total_seconds(),1800)
        self.assertEqual(f.hour,17)
    def test_zero_missing(self):
        x=audit([self.row()],"132",True)
        self.assertEqual(x["station_context"]["Z3"]["38"]["sensing_value"],0)
        self.assertIsNone(x["station_context"]["Z9"]["38"]["sensing_value"])
        self.assertEqual(x["complete_stations"],0)
    def test_qc(self):
        a=self.row();a["codi_estat"]="T"
        self.assertFalse(audit([a],"132")["station_context"]["Z3"]["38"]["sensing_valid"])
    def test_duplicate(self):
        with self.assertRaises(ValueError):
            audit([self.row(),self.row()],"132")
    def test_outside(self):
        a=self.row();a["codi_estacio"]="DP"
        with self.assertRaises(ValueError):
            audit([a],"132")
    def test_registry(self):
        r=[dict(codi_variable=c,unitat=u,codi_tipus_var="DAT") for c,u in UNITS.items()]
        registry(r)
        r[0]["unitat"]="K"
        with self.assertRaises(ValueError):registry(r)
    def test_public_redaction(self):
        r=audit([self.row()],"132")
        self.assertNotIn("sensing_value",r["station_context"]["Z3"]["38"])
        self.assertEqual(r["pixel_regime"],"UNKNOWN")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--out",type=Path)
    p.add_argument("--private-dir",type=Path)
    a=p.parse_args()
    if a.self_test:
        raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful())
    if a.out is None:p.error("--out required")
    r=run(a.out,a.private_dir)
    raise SystemExit(0 if r["status"]=="REAL_STATION_CONTEXT" else 2)
