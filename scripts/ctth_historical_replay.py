"""Replay the three CTTH hypotheses from explicitly supplied private archive ZIPs."""
import argparse
import hashlib
import json
import re
import zipfile
from datetime import timedelta
from pathlib import Path
import ctth_hypotheses as c
import ctth_catalog_clock as clock_proxy

LIMIT=32*1024**2
HEX=re.compile(r"[0-9a-f]{64}")


def archive(path,expected):
    c.require(HEX.fullmatch(expected) and path.is_file() and 0<path.stat().st_size<=LIMIT,"archive identity")
    raw=path.read_bytes()
    c.require(hashlib.sha256(raw).hexdigest()==expected,"archive digest")
    import io
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist()
        names=[i.filename for i in infos]
        c.require(0<len(names)<=1000 and len(set(names))==len(names) and
                  all(re.fullmatch(r"[A-Za-z0-9_.-]+[.]json",n) for n in names) and
                  all(not i.is_dir() for i in infos) and
                  sum(i.file_size for i in infos)<=LIMIT and z.testzip() is None,"archive layout")
        return {n:json.loads(z.read(n)) for n in names}


def replay(pairs,catalog,mtg):
    c.require(set(catalog)=={"0662.json","0681.json","0691.json"} and
              set(mtg)=={"fci.json","metadata.json","observations.json","series.json"},"source layout")
    c.require(mtg["metadata.json"]["columns"]==["flash_id","epoch_utc","lat","lon"] and
              mtg["metadata.json"]["collection"]=="EO:EUM:DAT:0691","LI source schema")
    clock={}
    for product,record in catalog["0681.json"]:
        c.require(product not in clock and record["identifier"]==product and
                  record["parentIdentifier"]=="EO:EUM:DAT:0681","catalog identity")
        a,b=map(c.utc,record["date"].split("/"))
        updated=c.utc(record["updated"])
        c.require(b-a==timedelta(minutes=10) and updated>=b,"catalog chronology")
        clock[product]=(a,b,updated)
    support={}
    for row in mtg["series.json"]:
        stamp=c.utc(row["utc"])
        c.require(stamp not in support and type(row["complete"]) is bool,"support identity")
        support[stamp]=row["complete"]
    events=[]
    for chunks in mtg["observations.json"].values():
        for a,b,rows in chunks:
            c.require(b-a==600 and isinstance(rows,list),"LI product interval")
            events.extend(rows)
            c.require(len(events)<=2_000_000,"LI row cap")
    c.require(0<len(pairs)<=576,"CTTH sample cap")
    result=[]
    for name,sample in sorted(pairs.items()):
        c.require(HEX.fullmatch(sample["source_hash"]) is not None,"native source hash reference")
        a,b,updated=clock[sample["product"]]
        c.require(name==a.strftime("%Y%m%d%H%M")+".json" and a in support,"exact CTTH slot")
        h=c.hypotheses(sample)
        row=c.associate(h,events,a,b,support[a])
        row.update(slot_start=a.isoformat(),slot_end=b.isoformat(),catalog_updated=updated.isoformat(),
                   catalog_lag_seconds=(updated-b).total_seconds(),
                   archived_source_hash_reference=sample["source_hash"],
                   native_hash_rechecked=False,retrospective_only=True)
        row["catalog_decision_scenarios"]=[clock_proxy.gate(row,(b+timedelta(minutes=m)).isoformat())
                                            for m in clock_proxy.DELAYS]
        result.append(row)
    totals={k:{str(r):sum(x["raw_received_centres"][k][str(r)] for x in result) for r in c.RADII}
            for k in ("apparent","ctth_height_geometry","product_delta")}
    return dict(schema="ctth-three-hypotheses-replay-v1",state="HOLD",
                selected_correction=None,samples=result,totals=totals,
                local_exposure_verified=False,lightning_jump=None,
                operational=False,ledger_eligible=False)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("pairs","catalog","mtg"):
        p.add_argument("--"+key,type=Path,required=True)
        p.add_argument("--"+key+"-sha256",required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    root=Path(__file__).resolve().parents[1]
    c.require(not (root/".git").exists() or root not in a.out.resolve().parents,"private output outside repository")
    values={k:archive(getattr(a,k),getattr(a,k+"_sha256")) for k in ("pairs","catalog","mtg")}
    result=replay(**values)
    result["input_sha256"]={k:getattr(a,k+"_sha256") for k in values}
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,allow_nan=False)
        f.write("\n")
    print(json.dumps(dict(state=result["state"],sample_count=len(result["samples"]),totals=result["totals"],
                          operational=False),indent=2))


if __name__=="__main__":
    main()
