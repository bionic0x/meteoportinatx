"""Derive a blocked 3-hour rainfall reference from the immutable A1 historical candidate."""
import argparse
import calendar
import csv
import gzip
import json
import os
import statistics
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

import a1_climatology as clim
import a1_climatology_publish as source
import a1_references as refs
import nwp_archivo_release as arc

KIND="A1_EXPERIMENTAL_CLIMATOLOGY_3H"
HOUR=timedelta(hours=1)
START=datetime.strptime(clim.START,"%Y%m%d%H")
END=datetime.strptime(clim.END,"%Y%m%d%H")
THRESHOLDS=(1,5)


def accumulate(values):
    """Values keyed by (station ID, end label); no interpolation or partial sums."""
    for (sid,t),v in sorted(values.items()):
        if t.hour%3 or t-3*HOUR<START or not START<t<END:
            continue
        parts=[values.get((sid,t-i*HOUR)) for i in (2,1,0)]
        if all(x is not None for x in parts):
            yield sid,t,sum(parts)


def table(folder,provenance):
    stations={s["provider_station_id"]:s for s in provenance["stations"]}
    values={}
    seen=set()
    counts=Counter()
    for name in clim.FILES:
        entry=provenance["sources"][name]
        if entry["status"]!="CAPTURED":
            raise ValueError("incomplete historical source")
        path=folder/entry["subset"]
        if arc.sha256(path.read_bytes())!=entry["subset_sha256"]:
            raise ValueError("subset digest mismatch")
        with gzip.open(path,"rt",encoding="utf-8",newline="") as f:
            reader=csv.DictReader(f,delimiter=";")
            if tuple(reader.fieldnames or ())!=clim.FIELDS:
                raise ValueError("unexpected source schema")
            n=0
            for row in reader:
                n+=1
                sid,label=row["NUM_POSTE"],row["AAAAMMJJHH"]
                if sid not in stations or sid[:2]!=name[2:4] or not clim.START<=label<clim.END:
                    raise ValueError("out of scope")
                t=datetime.strptime(label,"%Y%m%d%H")
                key=(sid,t)
                if key in seen:
                    values.pop(key,None)
                    counts["DUPLICATE_LABEL"]+=1
                    continue
                seen.add(key)
                s=stations[sid]
                loc=[refs.num(row[k]) for k in ("LAT","LON","ALTI")]
                v=refs.num(row["RR1"])
                if any(x is None for x in loc) or clim.p.distance_m(loc,(s["lat"],s["lon"]))>25 or abs(loc[2]-s["alt_m"])>2:
                    counts["LOCATION_CONFLICT"]+=1
                elif row["QRR1"].strip() not in ("0","1") or v is None or v<0:
                    counts["QC_OR_VALUE_REJECTED"]+=1
                else:
                    values[key]=v
            if n!=entry["selected_rows"]:
                raise ValueError("subset row count mismatch")
    bins=defaultdict(list)
    for sid,t,total in accumulate(values):
        bins[sid,t.month,t.hour,t.year].append(total)
        counts["COMPLETE_3H_WINDOWS"]+=1
    entries=[]
    coverage=Counter()
    for sid,s in sorted(stations.items()):
        for month in range(1,13):
            for hour in range(0,24,3):
                yearly={}
                accepted=[]
                for year in clim.YEARS:
                    n_expected=calendar.monthrange(year,month)[1]-(year==START.year and month==1 and hour==0)
                    vals=bins.get((sid,month,hour,year),[])
                    if len(vals)>n_expected:
                        raise ValueError("duplicate 3h window")
                    ok=5*len(vals)>=4*n_expected
                    yearly[str(year)]={"n":len(vals),"expected":n_expected,"qualified":ok}
                    if ok:
                        accepted.extend(vals)
                years=sum(y["qualified"] for y in yearly.values())
                for k in (5,8,10):
                    coverage[str(k)]+=years>=k
                enough=years>=5
                entries.append({"station_id":s["station_id"],"variable":"precipitation_3h_mm",
                    "end_month":month,"end_hour_utc":hour,"yearly":yearly,"qualified_years":years,
                    "n":len(accepted),"mean":statistics.fmean(accepted) if enough else None,
                    "median":statistics.median(accepted) if enough else None,
                    "empirical_frequencies":{str(k):sum(x>=k for x in accepted)/len(accepted) for k in THRESHOLDS} if enough else None,
                    "operational_reference":False})
    return {"kind":KIND,"source_capture_id":source.CID,"source_manifest_sha256":source.MANIFEST_SHA,
            "period":"2015-2024","status":"BLOCKED_SOURCE_VERSION","homogeneity_verified":False,
            "operational_reference":False,"approved_bins":0,"campaign_started":False,
            "coverage_bins":dict(coverage),"counts":dict(counts),"bins":entries,
            "attribution":"Météo-France HOR, Licence Ouverte 2.0"}


def build(dest,token):
    dest=Path(dest)
    with tempfile.TemporaryDirectory(prefix="a1-climatology-3h-") as tmp:
        folder=Path(tmp)
        aa=source.assets(source.release(token,False),token,arc._http)
        for suffix in ("manifest.json","tar.gz"):
            name=f"captura-{source.CID}.{suffix}"
            (folder/name).write_bytes(arc._bajar(aa[name],token))
        restored=folder/"restored"
        if clim.restore(folder,source.CID,source.MANIFEST_SHA,restored):
            raise ValueError("historical candidate restore failed")
        report=json.loads((restored/"climatology.json").read_bytes())
        if report["candidate_status"]!="BLOCKED_SOURCE_VERSION" or report["operational_reference"] or report["eligible_candidate_bins"]!=0:
            raise ValueError("unexpected source eligibility")
        result=table(restored,json.loads((restored/"provenance.json").read_bytes()))
    raw=(json.dumps(result,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n").encode()
    with dest.open("xb") as f:
        f.write(raw)
    summary={k:v for k,v in result.items() if k!="bins"}
    summary.update(total_bins=len(result["bins"]),sha256=arc.sha256(raw))
    print(json.dumps(summary,sort_keys=True))
    clim.archive.outvar("sha",summary["sha256"])


if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--out",required=True,type=Path)
    build(a.parse_args().out,os.environ.get("GITHUB_TOKEN"))
