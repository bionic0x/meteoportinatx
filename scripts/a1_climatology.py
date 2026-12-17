#!/usr/bin/env python3
"""A1.5c: fixed historical MF reference candidate, not an operational baseline.

Four GEO-07 sources, 2015–2024 only. Preserve filtered source fields and
recompute the table on restore. No extrapolation across station relocations.
"""
from __future__ import annotations

import argparse
import calendar
import csv
import gzip
import io
import json
import math
import statistics
import tempfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import nwp_station_probe as p
import nwp_station_archive as archive
import nwp_archivo_release as arc
import a1_references as refs
from ledger_station_evidence import fetch_bytes

START, END = "2015010100", "2025010100"
YEARS = tuple(range(2015,2025))
MIN_YEARS = 5
COVERAGE = 0.8
FIELDS = ("NUM_POSTE","AAAAMMJJHH","LAT","LON","ALTI","T","QT","RR1","QRR1")
SOURCE = "https://meteofrance.s3.sbg.io.cloud.ovh.net/data/synchro_ftp/BASE/HOR/"
GEO = "docs/datos/geo07-cobertura/metadatos.json"
FILES = tuple(f"H_{d}_{period}.csv.gz" for d in ("09","66") for period in ("2010-2019","previous-2020-2024"))
KIND = "A1_EXPERIMENTAL_CLIMATOLOGY_CANDIDATE"


def subset(raw,ids,lo=START,hi=END):
    """Preserve selected source strings and duplicates, not original department bytes."""
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as z, io.TextIOWrapper(z,encoding="utf-8-sig",errors="strict") as f:
        reader=csv.reader(f,delimiter=";")
        header=next(reader)
        if not set(FIELDS)<=set(header) or len(header)!=len(set(header)):
            raise ValueError("unexpected historical MF schema")
        ix=[header.index(k) for k in FIELDS]
        for row in reader:
            if len(row)<=max(ix):
                raise ValueError("truncated historical row")
            sid,t=row[ix[0]],row[ix[1]]
            if sid not in ids or not lo<=t<hi:
                continue
            datetime.strptime(t,"%Y%m%d%H")
            yield tuple(row[i] for i in ix)


def save_subset(path,raw,ids):
    n=0
    with path.open("xb") as f, gzip.GzipFile(fileobj=f,mode="wb",mtime=0,filename="") as g, io.TextIOWrapper(g,encoding="utf-8",newline="") as t:
        writer=csv.writer(t,delimiter=";",lineterminator="\n")
        writer.writerow(FIELDS)
        for row in subset(raw,ids):
            writer.writerow(row)
            n+=1
    return n


def table(folder,stations,sources):
    by_provider={s["provider_station_id"]:s for s in stations}
    # Keep one row per station/label; any duplicate is ineligible.
    rows={}
    duplicates=set()
    counts=Counter()
    for filename,source in sorted(sources.items()):
        if source["status"]!="CAPTURED":
            continue
        path=folder/source["subset"]
        if p.sha256(path.read_bytes())!=source["subset_sha256"]:
            raise ValueError("historical subset hash mismatch")
        with gzip.open(path,"rt",encoding="utf-8",newline="") as f:
            reader=csv.DictReader(f,delimiter=";")
            if tuple(reader.fieldnames or ())!=FIELDS:
                raise ValueError("invalid subset schema")
            n=0
            for row in reader:
                n+=1
                sid,t=row["NUM_POSTE"],row["AAAAMMJJHH"]
                if sid not in by_provider or not START<=t<END or sid[:2]!=filename[2:4]:
                    raise ValueError("out-of-scope historical row")
                key=(sid,t)
                if key in rows:
                    duplicates.add(key)
                else:
                    rows[key]=row
            if n!=source["selected_rows"]:
                raise ValueError("historical row count mismatch")
    bins=defaultdict(list)
    locations=defaultdict(Counter)
    for (sid,t),row in sorted(rows.items()):
        loc=tuple(refs.num(row[k]) for k in ("LAT","LON","ALTI"))
        if all(v is not None for v in loc):
            locations[sid][str(loc)]+=1
        if (sid,t) in duplicates:
            counts["DUPLICATE_LABEL"]+=1
            continue
        s=by_provider[sid]
        if any(v is None for v in loc) or p.distance_m(loc,(s["lat"],s["lon"]))>25 or abs(loc[2]-s["alt_m"])>2:
            counts["LOCATION_CONFLICT"]+=1
            continue
        date=datetime.strptime(t,"%Y%m%d%H")
        for variable,field in refs.VARIABLES.items():
            value=refs.num(row[field])
            if row["Q"+field].strip() not in ("0","1"):
                counts[variable+":QC_REJECTED"]+=1
                continue
            if value is None or (field=="RR1" and value<0):
                counts[variable+":INVALID_VALUE"]+=1
                continue
            if field=="RR1" and t==START:
                continue
            bins[sid,variable,date.month,date.hour,date.year].append(value)
            counts[variable+":ACCEPTED"]+=1
    entries=[]
    eligible=0
    all_captured=set(sources)==set(FILES) and all(s["status"]=="CAPTURED" for s in sources.values())
    all_pinned=all_captured and all(s.get("matches_geo07") is True and s.get("source_sha256") == s.get("expected_geo07_sha256") and bool(s.get("source_sha256")) for s in sources.values())
    for sid,s in sorted(by_provider.items()):
        for variable in refs.VARIABLES:
            for month in range(1,13):
                for hour in range(24):
                    accepted=[]
                    yearly={}
                    for y in YEARS:
                        values=bins.get((sid,variable,month,hour,y),[])
                        expected=calendar.monthrange(y,month)[1]
                        ok=len(values)>=math.ceil(COVERAGE*expected)
                        yearly[str(y)]={"n":len(values),"expected":expected,"qualified":ok}
                        if ok:
                            accepted.extend(values)
                    ny=sum(v["qualified"] for v in yearly.values())
                    usable=ny>=MIN_YEARS
                    e={"station_id":s["station_id"],"variable":variable,"label_month":month,"label_hour_utc":hour,
                       "qualified_years":ny,"yearly":yearly,"n":len(accepted),"coverage_pass":usable,
                       "eligible_candidate":usable and all_pinned}
                    if usable:
                        e.update(mean=statistics.fmean(accepted),median=statistics.median(accepted))
                        if variable=="precipitation_mm":
                            e["empirical_frequencies"]={str(v):sum(x>=v for x in accepted)/len(accepted) for v in (1,5)}
                    else:
                        e.update(mean=None,median=None)
                    entries.append(e)
                    eligible+=e["eligible_candidate"]
    status=("BLOCKED_SOURCE_UNAVAILABLE" if not all_captured else "BLOCKED_SOURCE_VERSION" if not all_pinned else "CANDIDATE_COVERAGE_PASS" if eligible else "BLOCKED_COVERAGE")
    return {"kind":KIND,"candidate_status":status,"all_sources_captured":all_captured,"coverage_pass_bins":sum(e["coverage_pass"] for e in entries),"period_start":START,"period_end_exclusive":END,"source_hashes_match_geo07":all_pinned,
            "station_count":len(stations),"bins":entries,"eligible_candidate_bins":eligible,
            "counts":dict(sorted(counts.items())),"location_versions":{k:dict(v) for k,v in sorted(locations.items())},
            "campaign_started":False,"operational_reference":False,"homogenization_verified":False}


def build(cid,code,out):
    archive.check_id(cid)
    out=Path(out).resolve()
    if out.exists() or out.is_relative_to(p.ROOT.resolve()):
        raise ValueError("new output outside checkout required")
    with tempfile.TemporaryDirectory(prefix="a1-climatology-") as tmp:
        root=Path(tmp)/"source";root.mkdir();(root/"indice").mkdir()
        started=p.iso(p.clock())
        geo=json.loads((p.ROOT/GEO).read_bytes())
        expected=geo["fuentes"]["Météo-France HOR"]["ficheros"]
        stations=p.select_stations()
        sources={}
        for name in FILES:
            ids={s["provider_station_id"] for s in stations if s["provider_station_id"][:2]==name[2:4]}
            entry={"status":"UNKNOWN","url":SOURCE+name,"expected_geo07_sha256":expected[name]}
            sources[name]=entry
            dest=root/("subset-"+name)
            try:
                raw=fetch_bytes(SOURCE+name,limit=256*1024*1024)
                digest=p.sha256(raw)
                n=save_subset(dest,raw,ids)
                entry.update(status="CAPTURED",source_sha256=digest,source_bytes=len(raw),
                             matches_geo07=digest==expected[name],selected_rows=n,acquired_at=p.iso(p.clock()),
                             subset=dest.name,subset_sha256=p.sha256(dest.read_bytes()))
            except Exception as exc:
                dest.unlink(missing_ok=True)
                entry["error_type"]=type(exc).__name__
        report=table(root,stations,sources)
        archive.dump(root/"climatology.json",report)
        archive.dump(root/"provenance.json",{"kind":KIND,"sources":sources,"stations":stations,
                     "geo07_manifest_sha256":p.sha256((p.ROOT/GEO).read_bytes()),
                     "license":refs.LICENSE,"source_original_bytes_retained":False,
                     "source_subset_fields":list(FIELDS),"code_commit":code,"as_of":started})
        archive.dump(root/"indice"/f"{cid}.json",{"capture_id":cid,"captura_utc":started,"kind":KIND})
        tar,man=arc.empaquetar(root,out)
        m=json.loads(man.read_bytes())
        m.update(kind=KIND,clase="EXPERIMENTAL_REFERENCE_CANDIDATE",attribution=refs.LICENSE,
                 code_commit=code,operational_reference=False)
        man.write_text(json.dumps(m,sort_keys=True,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
        if arc.verificar(tar,man):
            raise ValueError("archive integrity failure")
        digest=p.sha256(man.read_bytes())
        archive.outvar("manifest_sha",digest)
        archive.outvar("capture_id",cid)
        print(json.dumps({"capture_id":cid,"manifest_sha256":digest,"package_bytes":tar.stat().st_size,
              "sources":{k:{x:y for x,y in v.items() if x not in ("subset",)} for k,v in sources.items()},
              "eligible_candidate_bins":report["eligible_candidate_bins"],
              "total_bins":len(report["bins"]),"coverage_pass_bins":report["coverage_pass_bins"],"candidate_status":report["candidate_status"],"counts":report["counts"],
              "by_station":{s["station_id"]:{v:sum(e["eligible_candidate"] for e in report["bins"] if e["station_id"]==s["station_id"] and e["variable"]==v) for v in refs.VARIABLES} for s in stations},
              "operational_reference":False},sort_keys=True))
        # Acquisition/restore integrity is separate from scientific eligibility.
        # A changed upstream version stays blocked but its diagnostic must be restorable.
        return 0 if report["all_sources_captured"] else 2


def restore(folder,cid,expected,dest):
    archive.check_id(cid);archive.check_sha(expected)
    folder=Path(folder);dest=Path(dest).resolve()
    if dest.exists() or dest.is_relative_to(p.ROOT.resolve()):
        raise ValueError("new restore directory required")
    man=folder/f"captura-{cid}.manifest.json"
    if p.sha256(man.read_bytes())!=expected:
        raise ValueError("manifest hash mismatch")
    m=json.loads(man.read_bytes())
    if m["kind"]!=KIND or m["marca"]!=cid or m["tar"]!=f"captura-{cid}.tar.gz":
        raise ValueError("invalid climatology manifest")
    tar=(folder/m["tar"]).read_bytes()
    if arc.verificar_bytes(tar,m):
        raise ValueError("package hash mismatch")
    r=arc.extraer(tar,m,dest)
    if r["errores"] or r["conflictos"] or r["nuevos"]!=len(m["ficheros"]):
        raise ValueError("restore incomplete")
    prov=json.loads((dest/"provenance.json").read_bytes())
    report=table(dest,prov["stations"],prov["sources"])
    if report!=json.loads((dest/"climatology.json").read_bytes()):
        raise ValueError("climatology not reproducible")
    print(json.dumps({"capture_id":cid,"restored_identical":True,"restored_files":r["nuevos"],
                      "eligible_candidate_bins":report["eligible_candidate_bins"],"coverage_pass_bins":report["coverage_pass_bins"],"candidate_status":report["candidate_status"],"manifest_sha256":expected,
                      "operational_reference":False}))
    return 0 if report["all_sources_captured"] else 2


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="cmd",required=True)
    b=sub.add_parser("build");b.add_argument("--id",required=True);b.add_argument("--code-sha",required=True);b.add_argument("--out",required=True,type=Path)
    r=sub.add_parser("restore");r.add_argument("--id",required=True);r.add_argument("--manifest-sha",required=True);r.add_argument("--dir",required=True,type=Path);r.add_argument("--dest",required=True,type=Path)
    a=parser.parse_args()
    return build(a.id,a.code_sha,a.out) if a.cmd=="build" else restore(a.dir,a.id,a.manifest_sha,a.dest)


if __name__=="__main__":
    raise SystemExit(main())
