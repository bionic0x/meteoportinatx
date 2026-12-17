"""Prospective experimental persistence and source revision audit.

Only verified earlier MF releases, no current source query to reconstruct an old
reference. Preserve source subset and remote timestamps; not certified skill.
"""
from __future__ import annotations

import json
import math
import re
from collections import defaultdict, Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile

import nwp_station_probe as p
import nwp_archivo_release as arc

UTC = timezone.utc
HOUR = timedelta(hours=1)
MAX_AGE = timedelta(hours=48)
KIND = "A1_EXPERIMENTAL_PERSISTENCE"
MF_KIND = "A1_EXPERIMENTAL_MF_MATCH"
PATTERN = re.compile(r"captura-([0-9]+-[0-9]+)\.manifest\.json")
VARIABLES = {"temperature_c":"T","precipitation_mm":"RR1"}
LICENSE = "Météo-France, Données climatologiques de base horaires, Licence Ouverte 2.0"


def dt(s):
    t=datetime.fromisoformat(s.replace("Z","+00:00"))
    if t.utcoffset()!=timedelta(0):
        raise ValueError("UTC required")
    return t


def canonical(obj):
    return json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()


def num(v):
    try:
        x=float(v)
        return x if math.isfinite(x) else None
    except (ValueError,TypeError):
        return None


def latest_snapshot(repo,token,before,http=arc._http,bajar=arc._bajar):
    """Restore the latest complete MF asset pair published strictly before cutoff."""
    found=[]
    for month in sorted({(before-timedelta(days=i)).strftime("%Y-%m") for i in range(4)}):
        tag="archivo-a1-mf-"+month
        st,rel=http("GET",f"{arc.API}/repos/{repo}/releases/tags/{tag}",token)
        if st==404:
            continue
        if st!=200:
            raise RuntimeError("MF archive lookup failed")
        aa={a["name"]:a for a in arc._paginado(http,f"{arc.API}/repos/{repo}/releases/{rel['id']}/assets",token,"list MF reference assets")}
        for name,ma in aa.items():
            m=PATTERN.fullmatch(name)
            if not m:
                continue
            ta=aa.get(f"captura-{m[1]}.tar.gz")
            if ta is None:
                continue
            published=max(dt(a[k]) for a in (ma,ta) for k in ("created_at","updated_at"))
            if before-timedelta(days=3)<=published<before:
                found.append((published,tag,m[1],ma,ta))
    if not found:
        return None
    published,tag,cid,ma,ta=max(found,key=lambda x:(x[0],x[2]))
    raw=bajar(ma,token)
    digest=p.sha256(raw)
    man=json.loads(raw)
    if ma.get("digest") and ma["digest"]!="sha256:"+digest:
        raise ValueError("MF manifest digest mismatch")
    if man["kind"]!=MF_KIND or man["marca"]!=cid or man["tag"]!=tag or man["tar"]!=ta["name"]:
        raise ValueError("MF manifest identity mismatch")
    tar=bajar(ta,token)
    if arc.verificar_bytes(tar,man):
        raise ValueError("MF package digest mismatch")
    with tempfile.TemporaryDirectory(prefix="a1-reference-") as tmp:
        dest=Path(tmp)/"source"
        result=arc.extraer(tar,man,dest)
        if result["errores"] or result["conflictos"] or result["nuevos"]!=len(man["ficheros"]):
            raise ValueError("MF source restore incomplete")
        obsraw=(dest/"observations.json").read_bytes()
        obs=json.loads(obsraw)
        idx=json.loads((dest/"indice"/f"{cid}.json").read_bytes())
        if idx["kind"]!=MF_KIND or idx["capture_id"]!=cid or idx["sha256"]["observations.json"]!=p.sha256(obsraw):
            raise ValueError("MF observation index mismatch")
    if obs["kind"]!="A1_MF_SOURCE_SUBSET" or dt(obs["as_of"])>published:
        raise ValueError("invalid MF observation snapshot")
    return {"capture_id":cid,"tag":tag,"published_at":p.iso(published),
            "manifest_sha256":digest,"manifest":man,
            "observations_sha256":p.sha256(obsraw),"observations_text":obsraw.decode("utf-8")}


def source_observations(source):
    raw=source["observations_text"].encode("utf-8")
    if p.sha256(raw)!=source["observations_sha256"] or source["manifest"]["ficheros"]["observations.json"]!=source["observations_sha256"]:
        raise ValueError("reference source hash mismatch")
    obs=json.loads(raw)
    if obs["kind"]!="A1_MF_SOURCE_SUBSET" or dt(obs["as_of"])>dt(source["published_at"]):
        raise ValueError("invalid reference source")
    return obs


def index_rows(obs):
    """Do not resolve conflicting rows or duplicates within a source file."""
    grouped=defaultdict(list)
    for dept,d in obs["sources"].items():
        for f in d["files"]:
            local=defaultdict(list)
            for row in f["rows"]:
                if not row["NUM_POSTE"].startswith(dept):
                    raise ValueError("department mismatch")
                local[(row["NUM_POSTE"],row["AAAAMMJJHH"])].append(row)
            for key,rows in local.items():
                grouped[key].append((rows,f))
    return grouped


def unique_row(entries):
    if not entries or any(len(rows)!=1 for rows,_ in entries):
        return None
    if len({canonical(rows[0]) for rows,_ in entries})!=1:
        return None
    return entries[0][0][0],entries[0][1]


def select(source,stations,frozen_at):
    pub=dt(source["published_at"])
    if pub>=frozen_at:
        raise ValueError("source not published before freeze")
    obs=source_observations(source)
    index=index_rows(obs)
    refs={}
    for s in stations:
        sid=s["station_id"]
        refs[sid]={}
        for variable,field in VARIABLES.items():
            for (provider,label),entries in sorted(index.items(),reverse=True):
                if provider!=s["provider_station_id"]:
                    continue
                t=datetime.strptime(label,"%Y%m%d%H").replace(tzinfo=UTC)
                end=t+HOUR if field=="T" else t
                start=t if field=="T" else t-HOUR
                if end>pub or not timedelta(0)<=frozen_at-end<=MAX_AGE:
                    continue
                item=unique_row(entries)
                if item is None:
                    continue
                row,f=item
                acquired=dt(f["acquired_at"])
                if not end<=acquired<=pub:
                    continue
                loc=[num(row[k]) for k in ("LAT","LON","ALTI")]
                if any(v is None for v in loc) or p.distance_m(loc,(s["lat"],s["lon"]))>25 or abs(loc[2]-s["alt_m"])>2:
                    continue
                q=row["Q"+field].strip()
                v=num(row[field])
                if q not in ("0","1") or v is None or (field=="RR1" and v<0):
                    continue
                refs[sid][variable]={"value":v,"qc":q,"source_label":label,
                    "source_valid_from":p.iso(start),"source_valid_to":p.iso(end),
                    "source_acquired_at":f["acquired_at"],"source_published_at":source["published_at"],
                    "frozen_at":p.iso(frozen_at),"source_manifest_sha256":source["manifest_sha256"],
                    "source_row_sha256":p.sha256(canonical(row)),"source_capture_id":source["capture_id"],
                    "age_hours_at_freeze":(frozen_at-end).total_seconds()/3600}
                break
    return refs


def freeze(repo,token,stations,now=p.clock):
    before=now()
    try:
        source=latest_snapshot(repo,token,before)
        at=now()
        if at<before:
            raise ValueError("clock moved backwards")
        if source is None:
            return {"kind":KIND,"status":"UNKNOWN_NO_PRIOR_SOURCE","frozen_at":p.iso(at),"references":{}}
        refs=select(source,stations,at)
        return {"kind":KIND,"status":"FROZEN_EXPERIMENTAL","frozen_at":p.iso(at),
                "source":source,"references":refs,"attribution":LICENSE,
                "climatology":"UNKNOWN_NOT_FROZEN"}
    except Exception as exc:
        return {"kind":KIND,"status":"UNKNOWN_SOURCE_UNAVAILABLE","frozen_at":p.iso(now()),
                "error_type":type(exc).__name__,"references":{}}


def validate(bundle,stations,forecast_started):
    if bundle["kind"]!=KIND or dt(bundle["frozen_at"])>dt(forecast_started):
        raise ValueError("reference frozen after forecast start")
    if bundle["status"]=="FROZEN_EXPERIMENTAL":
        if select(bundle["source"],stations,dt(bundle["frozen_at"]))!=bundle["references"]:
            raise ValueError("reference selection not reproducible")
    elif bundle["status"] not in ("UNKNOWN_NO_PRIOR_SOURCE","UNKNOWN_SOURCE_UNAVAILABLE") or bundle["references"]:
        raise ValueError("invalid unknown reference")


def reference_for(bundle,sid,var,cut,valid_from):
    r=bundle.get("references",{}).get(sid,{}).get(var)
    if r is None:
        return None
    if not dt(r["source_valid_to"])<=dt(r["source_acquired_at"])<=dt(r["source_published_at"])<dt(r["frozen_at"])<=dt(cut)<dt(valid_from):
        raise ValueError("reference temporal leakage")
    return r


def revisions(previous,current):
    """Compare only overlapping labels; missing rows and QC transitions are not values."""
    old,new=index_rows(previous),index_rows(current)
    counts=Counter()
    changed=[]
    for key in sorted(set(old)&set(new)):
        a,b=unique_row(old[key]),unique_row(new[key])
        if a is None or b is None:
            counts["AMBIGUOUS"]+=1
            continue
        ar,br=a[0],b[0]
        if ar==br:
            counts["UNCHANGED"]+=1
            continue
        categories=[]
        for field in ("T","RR1"):
            if ar[field]!=br[field]:
                categories.append(field+"_VALUE_CHANGED")
            if ar["Q"+field]!=br["Q"+field]:
                categories.append(field+"_QC_CHANGED")
        if any(ar[k]!=br[k] for k in ("LAT","LON","ALTI")):
            categories.append("LOCATION_CHANGED")
        counts["CHANGED"]+=1
        counts.update(categories)
        changed.append({"station_id":"mf-"+key[0],"label":key[1],"categories":categories,
                        "previous_row_sha256":p.sha256(canonical(ar)),"current_row_sha256":p.sha256(canonical(br))})
    return {"overlap_labels":len(set(old)&set(new)),"counts":dict(sorted(counts.items())),
            "changed":changed,"new_only_labels":len(set(new)-set(old)),"old_only_labels":len(set(old)-set(new))}


def audit(repo,token,current,before):
    try:
        source=latest_snapshot(repo,token,before)
        if source is None:
            return {"status":"UNKNOWN_NO_PRIOR_SOURCE"}
        return {"status":"COMPARED","source":source,
                "report":revisions(source_observations(source),current)}
    except Exception as exc:
        return {"status":"UNKNOWN_SOURCE_UNAVAILABLE","error_type":type(exc).__name__}
