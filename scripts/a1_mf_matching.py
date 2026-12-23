#!/usr/bin/env python3
"""A1 experimental MF observation snapshots and retrospective matching of frozen forecasts.

No forecast reconstruction, no certified ledger or automatic calibration.
Each immutable snapshot keeps selected source strings, duplicates and QC revisions.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import math
import os
import re
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import nwp_station_archive as archive
import nwp_station_probe as p
import nwp_archivo_release as arc
from ledger_station_evidence import fetch_bytes
from mf_obs import candidate_urls, ATTRIBUTION
from ledger_a1_scoring import score as score_a1
import a1_references as refs
import a1_episodes as episodes
import a1_ensemble_matching as ensemble
from a1_mf_match_storage import SizeBound, write_matches, read_matches

UTC = timezone.utc
KIND = "A1_EXPERIMENTAL_MF_MATCH"
TAG_RE = re.compile(r"archivo-a1-mf-\d{4}-\d{2}")
ASSET_RE = re.compile(r"captura-([0-9]+-[0-9]+)\.manifest\.json")
FIELDS = ("NUM_POSTE","AAAAMMJJHH","LAT","LON","ALTI","T","QT","RR1","QRR1")
LAG = timedelta(hours=48)
LOOKBACK = timedelta(days=7)
HOUR = timedelta(hours=1)
MAX_CAPTURES = 100
SOURCE = "https://www.data.gouv.fr/datasets/donnees-climatologiques-de-base-horaires"


def dt(value):
    t = datetime.fromisoformat(value.replace("Z","+00:00"))
    if t.utcoffset() != timedelta(0):
        raise ValueError("expected UTC timestamp")
    return t


def label(value):
    return datetime.strptime(value,"%Y%m%d%H").replace(tzinfo=UTC)


def number(value):
    try:
        v=float(value)
        return v if math.isfinite(v) else None
    except (ValueError,TypeError):
        return None


def canonical(obj):
    return json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()


SNAPSHOT_NAMES={"observations.json","matches.json","scores.json","revision-audit.json","episode-audit.json","ensemble-matches.json"}


def dump_snapshot(root,name,obj):
    """Bounded compact encoding of NEW derived snapshots, never rewrite originals."""
    if name not in SNAPSHOT_NAMES:
        raise ValueError("unexpected snapshot name")
    payload=canonical(obj)
    if len(payload)>archive.MAX_JSON:
        raise ValueError(f"snapshot {name}: size {len(payload)} exceeds bound {archive.MAX_JSON}")
    with (Path(root)/name).open("xb") as f:
        f.write(payload)


def check_snapshot(root,name,expected):
    """Preserve original gate, distinguish missing/size/digest without logging data."""
    if name not in SNAPSHOT_NAMES:
        raise ValueError("unexpected snapshot name")
    path=Path(root)/name
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"snapshot {name}: missing or not regular")
    size=path.stat().st_size
    if size>archive.MAX_JSON:
        raise ValueError(f"snapshot {name}: size {size} exceeds bound {archive.MAX_JSON}")
    try:
        archive.check_original(path,expected)
    except ValueError:
        raise ValueError(f"snapshot {name}: digest or expected identity mismatch") from None


def write_ensemble(root,report,obs,limit=None):
    """Store every ensemble pair, sharded when needed. Beyond the shard bounds, an explicit
    UNKNOWN replaces the report so the MF observations are still preserved."""
    limit=archive.MAX_JSON if limit is None else limit
    try:
        return report,write_matches(root,report,limit,"ensemble-matches")
    except SizeBound:
        report=ensemble.match([],obs,p.select_stations(),observation_index,match_observation)
        report.update(status="UNKNOWN_SNAPSHOT_SIZE_LIMIT",counts={"SNAPSHOT_SIZE_LIMIT":1})
        return report,write_matches(root,report,limit,"ensemble-matches")


def subset(raw,ids,start,end):
    """Preserve selected fields as source strings, including all duplicates and QC codes."""
    rows=[]
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as z, io.TextIOWrapper(z,encoding="utf-8-sig",errors="strict") as f:
        reader=csv.DictReader(f,delimiter=";")
        if not set(FIELDS)<=set(reader.fieldnames or ()):
            raise ValueError("MF schema changed")
        lo,hi=start.strftime("%Y%m%d%H"),end.strftime("%Y%m%d%H")
        for r in reader:
            t=r.get("AAAAMMJJHH")
            if r.get("NUM_POSTE") not in ids or not t or not lo<=t<=hi:
                continue
            label(t)
            if any(r[k] is None for k in FIELDS):
                raise ValueError("truncated source row")
            rows.append({k:r[k] for k in FIELDS})
    return sorted(rows,key=lambda r:(r["NUM_POSTE"],r["AAAAMMJJHH"],canonical(r)))


def acquire(now,get=fetch_bytes):
    start=(now-LOOKBACK).replace(minute=0,second=0,microsecond=0)
    end=now.replace(minute=0,second=0,microsecond=0)
    stations=p.select_stations()
    sources={}
    for dept in ("09","66"):
        ids={s["provider_station_id"] for s in stations if s["provider_station_id"].startswith(dept)}
        errors=[]
        # Include both years when the window crosses New Year; keep distinct files,
        # never silently collapse overlapping or revised rows.
        urls=list(dict.fromkeys(candidate_urls(dept,start)+candidate_urls(dept,end)))
        candidates=[]
        for url in reversed(urls):
            try:
                raw=get(url)
                rows=subset(raw,ids,start,end)
                if not rows:
                    raise ValueError("no selected rows")
                candidates.append({"url":url,"source_sha256":p.sha256(raw),"source_bytes":len(raw),
                                   "acquired_at":p.iso(p.clock()),"rows":rows})
                # Latest covering file is sufficient unless year boundary left a gap.
                if min(label(r["AAAAMMJJHH"]) for r in rows)<=start+HOUR:
                    break
            except Exception as exc:
                errors.append({"url":url,"error_type":type(exc).__name__})
        sources[dept]={"status":"CAPTURED" if candidates else "UNKNOWN","files":candidates,"errors":errors}
    return {"kind":"A1_MF_SOURCE_SUBSET","schema":1,"as_of":p.iso(now),
            "source":SOURCE,"license":"Licence Ouverte / Open Licence 2.0","attribution":ATTRIBUTION,
            "start":p.iso(start),"end":p.iso(end),"fields":list(FIELDS),
            "source_original_bytes_retained":False,"sources":sources}


def observation_index(snapshot):
    """Same bytes in overlapping source files may repeat; duplicates within a file
    or conflicting rows across files remain ambiguous. Never substitute zero."""
    grouped=defaultdict(list)
    for dept,d in snapshot["sources"].items():
        for f in d["files"]:
            local=defaultdict(list)
            for r in f["rows"]:
                if not r["NUM_POSTE"].startswith(dept):
                    raise ValueError("department mismatch")
                local[(r["NUM_POSTE"],r["AAAAMMJJHH"])].append(r)
            for key,rows in local.items():
                grouped[key].append((rows,f))
    return grouped


def match_observation(index,station,rec,asof):
    a,b=dt(rec["valid_from"]),dt(rec["valid_to"])
    if b-a!=HOUR or a.minute or a.second or a.microsecond:
        return None,"INVALID_WINDOW"
    if b>asof-LAG:
        return None,"NOT_MATURE"
    var=rec["variable"]
    if var not in ("temperature_c","precipitation_mm"):
        return None,"UNSUPPORTED_VARIABLE"
    field,t=("T",a) if var=="temperature_c" else ("RR1",b)
    key=(station["provider_station_id"],t.strftime("%Y%m%d%H"))
    sources=index.get(key,[])
    if not sources:
        return None,"MISSING_LABEL"
    if any(len(rows)!=1 for rows,_ in sources):
        return None,"DUPLICATE_LABEL"
    if len({canonical(rows[0]) for rows,_ in sources})!=1:
        return None,"CONFLICTING_SOURCE_ROWS"
    row,f=sources[0][0][0],sources[0][1]
    loc=[number(row[k]) for k in ("LAT","LON","ALTI")]
    if any(v is None for v in loc) or p.distance_m(loc,(station["lat"],station["lon"]))>25 or abs(loc[2]-station["alt_m"])>2:
        return None,"LOCATION_CONFLICT"
    q=row["Q"+field].strip()
    if q not in ("0","1"):
        return None,"QC_NOT_ACCEPTED"
    v=number(row[field])
    if v is None or (field=="RR1" and v<0):
        return None,"INVALID_VALUE"
    return {"value":v,"qc":q,"source_label":key[1],"row_sha256":p.sha256(canonical(row)),
            "source_sha256":f["source_sha256"],"source_url":f["url"],"source_acquired_at":f["acquired_at"],
            "observed_location":loc},"MATCHED_EXPERIMENTAL"


def candidates(root,manifest_sha,published_at):
    """Read only restored, validated A1 capture. Track identities stay separate."""
    idx=archive.read(next((root/"indice").glob("*.json")))
    stations={s["station_id"]:s for s in archive.read(root/"catalog.json")["stations"]}
    bundle=archive.read(root/"references.json") if "references_sha256" in idx else {}
    ar=archive.read(root/"aligned"/"receipt.json")
    for model,m in ar["models"].items():
        for sid,pair in m["station_pairs"].items():
            if pair["status"]!="CAPTURED_EXPERIMENTAL":
                continue
            for rec in archive.read(root/"aligned"/f"{model}-{sid}-paired.json"):
                ref=refs.reference_for(bundle,sid,rec["variable"],pair["cutoff_at"],rec["valid_from"])
                if ref is not None:
                    rec=dict(rec,persistence=ref)
                yield (idx,stations[sid],model,"ALIGNED",m["run_requested_at"],pair["cutoff_at"],rec,manifest_sha,published_at)
    rr=archive.read(root/"residual"/"receipt.json")
    if rr["kind"]!="A1_EXPERIMENTAL_RESIDUAL_PROBE":
        return
    for sid,pair in rr["stations"].items():
        if pair["status"]!="CAPTURED_EXPERIMENTAL":
            continue
        for rec in archive.read(root/"residual"/f"{sid}-variants.json"):
            if rec.get("correction_status")=="EXPERIMENTAL_C":
                ref=refs.reference_for(bundle,sid,rec["variable"],pair["cutoff_at"],rec["valid_from"])
                if ref is not None:
                    rec=dict(rec,persistence=ref)
                yield (idx,stations[sid],rr["model"],"RESIDUAL_C",rr["run_requested_at"],pair["cutoff_at"],rec,manifest_sha,published_at)


def matching(records,snapshot):
    asof=dt(snapshot["as_of"])
    index=observation_index(snapshot)
    unique={}
    counts=Counter()
    for idx,station,model,track,run,cut,rec,digest,published in records:
        a,b=dt(rec["valid_from"]),dt(rec["valid_to"])
        if not dt(run)<=dt(cut)<a or not dt(cut)<=dt(published)<a:
            counts["NOT_PROVABLY_FROZEN_BEFORE_WINDOW"]+=1
            continue
        if b<dt(snapshot["start"]):
            counts["OUTSIDE_OBSERVATION_LOOKBACK"]+=1
            continue
        # Same run/window/track: first verifiably published capture, not best error.
        key=(model,track,station["station_id"],run,rec["variable"],rec["valid_from"],rec["valid_to"])
        rank=(dt(published),dt(cut),idx["capture_id"])
        if key in unique:
            counts["REPEATED_FORECAST_ID"]+=1
        if key not in unique or rank<unique[key][0]:
            unique[key]=(rank,(idx,station,model,track,run,cut,rec,digest,published))
    matches=[]
    for key,(_,data) in sorted(unique.items()):
        idx,station,model,track,run,cut,rec,digest,published=data
        obs,status=match_observation(index,station,rec,asof)
        counts[status]+=1
        if obs is None:
            continue
        variants={k:rec[k] for k in ("raw_provider","provider_downscaled","system_experimental_c") if k in rec}
        if not all(p.finite(v) for v in variants.values()):
            raise ValueError("nonfinite archived forecast")
        matches.append({"pair_id":p.sha256(canonical(key)),"station_id":station["station_id"],"model":model,
                        "track":track,"run_requested_at":run,"cutoff_at":cut,"published_at":published,
                        "capture_id":idx["capture_id"],"forecast_manifest_sha256":digest,
                        "variable":rec["variable"],"valid_from":rec["valid_from"],"valid_to":rec["valid_to"],
                        "lead_hours":(dt(rec["valid_from"])-dt(run)).total_seconds()/3600,
                        "observation":obs,"variants":variants,**({"persistence":rec["persistence"]} if "persistence" in rec else {})})
    return {"kind":"A1_EXPERIMENTAL_MATCH_SNAPSHOT","as_of":snapshot["as_of"],
            "counts":dict(sorted(counts.items())),"pairs":matches,"unique_forecast_windows":len(unique),
            "campaign_started":False,"official_ledger_records":0,
            "note":"Rolling snapshot; pair_id stable per run/track/window. Do not sum snapshots or treat hours as independent."}


def remote_forecasts(repo,token,now,folder,http=arc._http,bajar=arc._bajar):
    # Enumerate monthly namespaces intersecting lookback plus forecast horizon.
    months={(now-timedelta(days=i)).strftime("%Y-%m") for i in range(12)}
    found=[]
    for month in sorted(months):
        tag="archivo-a1-"+month
        st,rel=http("GET",f"{arc.API}/repos/{repo}/releases/tags/{tag}",token)
        if st==404:
            continue
        if st!=200:
            raise RuntimeError(f"forecast release HTTP {st}")
        assets={a["name"]:a for a in arc._paginado(http,f"{arc.API}/repos/{repo}/releases/{rel['id']}/assets",token,"list forecasts")}
        for name,asset in assets.items():
            m=ASSET_RE.fullmatch(name)
            if not m:
                continue
            created=asset.get("created_at")
            updated=asset.get("updated_at")
            if not created or not updated:
                raise ValueError("missing remote publication timestamp")
            published=max(dt(created),dt(updated))
            if published<now-timedelta(days=12) or published>now:
                continue
            if f"captura-{m[1]}.tar.gz" not in assets:
                raise ValueError("incomplete published forecast")
            found.append((published,tag,m[1],asset,assets[f"captura-{m[1]}.tar.gz"]))
    if len(found)>MAX_CAPTURES:
        raise ValueError("forecast enumeration exceeds bounded lookback capacity")
    for published,tag,cid,ma,ta in sorted(found,key=lambda v:(v[0],v[2])):
        raw=bajar(ma,token);digest=p.sha256(raw);man=json.loads(raw)
        if man["kind"]!=archive.KIND or man["marca"]!=cid or man["tag"]!=tag or man["tar"]!=ta["name"]:
            raise ValueError("forecast manifest identity mismatch")
        if ma.get("digest") and ma["digest"]!="sha256:"+digest:
            raise ValueError("forecast manifest remote digest mismatch")
        tar=bajar(ta,token)
        if arc.verificar_bytes(tar,man):
            raise ValueError("forecast hash mismatch")
        dest=folder/cid
        if dest.exists():
            raise ValueError("duplicate remote capture id")
        result=arc.extraer(tar,man,dest)
        if result["errores"] or result["conflictos"] or result["nuevos"]!=len(man["ficheros"]):
            raise ValueError("incomplete forecast restoration")
        if archive.validate_capture(dest)!=man["summary"]:
            raise ValueError("forecast summary mismatch")
        yield from candidates(dest,digest,p.iso(published))


def validate(root):
    root=Path(root)
    idxs=list((root/"indice").glob("*.json"))
    if len(idxs)!=1:
        raise ValueError("invalid index")
    idx=archive.read(idxs[0])
    if idx["kind"]!=KIND or idx["campaign_started"] or idxs[0].stem!=idx["capture_id"]:
        raise ValueError("invalid experimental observation archive")
    for name in ("observations.json","matches.json"):
        check_snapshot(root,name,idx["sha256"][name])
    obs=archive.read(root/"observations.json")
    match=read_matches(root,idx["sha256"],archive.MAX_JSON)
    if obs["kind"]!="A1_MF_SOURCE_SUBSET" or match["kind"]!="A1_EXPERIMENTAL_MATCH_SNAPSHOT" or match["campaign_started"]:
        raise ValueError("invalid payload")
    index=observation_index(obs)
    ids=[x["pair_id"] for x in match["pairs"]]
    if len(ids)!=len(set(ids)):
        raise ValueError("duplicate pair")
    stations={s["station_id"]:s for s in p.select_stations()}
    for rec in match["pairs"]:
        key=(rec["model"],rec["track"],rec["station_id"],rec["run_requested_at"],rec["variable"],rec["valid_from"],rec["valid_to"])
        if p.sha256(canonical(key))!=rec["pair_id"] or not dt(rec["run_requested_at"])<=dt(rec["cutoff_at"])<=dt(rec["published_at"])<dt(rec["valid_from"]):
            raise ValueError("invalid match identity/chronology")
        o,status=match_observation(index,stations[rec["station_id"]],rec,dt(obs["as_of"]))
        if status!="MATCHED_EXPERIMENTAL" or o!=rec["observation"]:
            raise ValueError("observation matching not reproducible")
    if "scores.json" in idx["sha256"]:
        check_snapshot(root,"scores.json",idx["sha256"]["scores.json"])
        if archive.read(root/"scores.json")!=score_a1(match):
            raise ValueError("score snapshot not reproducible")
    if "revision-audit.json" in idx["sha256"]:
        check_snapshot(root,"revision-audit.json",idx["sha256"]["revision-audit.json"])
        audit=archive.read(root/"revision-audit.json")
        if audit["status"]=="COMPARED" and refs.revisions(refs.source_observations(audit["source"]),obs)!=audit["report"]:
            raise ValueError("revision audit not reproducible")
    if "episode-audit.json" in idx["sha256"]:
        check_snapshot(root,"episode-audit.json",idx["sha256"]["episode-audit.json"])
        if archive.read(root/"episode-audit.json")!=episodes.audit(obs,p.select_stations()):
            raise ValueError("episode audit not reproducible")
    if "ensemble-matches.json" in idx["sha256"]:
        check_snapshot(root,"ensemble-matches.json",idx["sha256"]["ensemble-matches.json"])
        ensemble.verify(read_matches(root,idx["sha256"],archive.MAX_JSON,"ensemble-matches"),obs,p.select_stations(),observation_index,match_observation)
    elif any(n.startswith("ensemble-matches") for n in idx["sha256"]) or any(root.glob("ensemble-matches*")):
        raise ValueError("ensemble parts without their main file")
    return {"capture_id":idx["capture_id"],"source_rows":sum(len(f["rows"]) for d in obs["sources"].values() for f in d["files"]),
            "departments_captured":sum(d["status"]=="CAPTURED" for d in obs["sources"].values()),
            "unique_forecast_windows":match["unique_forecast_windows"],"matched_windows":len(ids),
            "counts":match["counts"],"campaign_started":False,"official_ledger_records":0}


def capture(repo,token,cid,code_sha,out):
    archive.check_id(cid)
    if not re.fullmatch(r"[a-f0-9]{40}",code_sha):
        raise ValueError("bad commit")
    out=Path(out).resolve()
    if out.exists() or out.is_relative_to(p.ROOT.resolve()):
        raise ValueError("new output outside checkout required")
    with tempfile.TemporaryDirectory(prefix="a1-mf-") as tmp:
        tmp=Path(tmp);root=tmp/"archive";root.mkdir();(root/"indice").mkdir()
        now=p.clock()
        obs=acquire(now)
        # Keep observation archive even when matching source is temporarily unavailable.
        try:
            restored=tmp/"forecast";restored.mkdir()
            matches=matching(remote_forecasts(repo,token,now,restored),obs)
        except Exception as exc:
            matches=matching([],obs)
            matches.update(counts={"FORECAST_ARCHIVE_UNAVAILABLE":1},error_type=type(exc).__name__)
        dump_snapshot(root,"observations.json",obs)
        match_names=write_matches(root,matches,archive.MAX_JSON)
        dump_snapshot(root,"scores.json",score_a1(matches))
        revision=refs.audit(repo,token,obs,now)
        dump_snapshot(root,"revision-audit.json",revision)
        episode_report=episodes.audit(obs,p.select_stations())
        dump_snapshot(root,"episode-audit.json",episode_report)
        ensemble_report=ensemble.audit(repo,token,obs,p.select_stations(),observation_index,match_observation)
        ensemble_report,ensemble_names=write_ensemble(root,ensemble_report,obs)
        idx={"kind":KIND,"capture_id":cid,"captura_utc":p.iso(now),"code_commit":code_sha,
             "campaign_started":False,"sha256":{n:p.sha256((root/n).read_bytes()) for n in ("observations.json",*match_names,"scores.json","revision-audit.json","episode-audit.json",*ensemble_names)}}
        archive.dump(root/"indice"/f"{cid}.json",idx)
        summary=validate(root)
        tar,man=arc.empaquetar(root,out)
        m=json.loads(man.read_bytes());m.update(kind=KIND,clase="EXPERIMENTAL_ONLY",
              tag="archivo-a1-mf-"+now.strftime("%Y-%m"),summary=summary,attribution=ATTRIBUTION,
              source=SOURCE,license="Licence Ouverte 2.0")
        man.write_text(json.dumps(m,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
        if arc.verificar(tar,man):
            raise ValueError("package integrity failure")
        digest=p.sha256(man.read_bytes())
        for k,v in (("capture_id",cid),("manifest_sha",digest),("tag",m["tag"])):
            archive.outvar(k,v)
        print(json.dumps({**summary,"tag":m["tag"],"manifest_sha256":digest,"package_bytes":tar.stat().st_size,"revision_status":revision["status"],"revision_counts":revision.get("report",{}).get("counts",{}),"episode_hour_counts":episode_report["hour_counts"],"closed_wet_clusters":episode_report["closed_clusters"],"ensemble_status":ensemble_report["status"],"ensemble_counts":ensemble_report["counts"],"ensemble_groups":len(ensemble_report["groups"])}))


def release(repo,tag,token,http=arc._http,create=False):
    if not TAG_RE.fullmatch(tag):
        raise ValueError("invalid MF namespace")
    st,rel=http("GET",f"{arc.API}/repos/{repo}/releases/tags/{tag}",token)
    if st==404 and create:
        body=canonical({"tag_name":tag,"name":"A1 MF experimental "+tag[-7:],"prerelease":True,
                        "make_latest":"false","body":ATTRIBUTION+"; "+SOURCE+"; Licence Ouverte 2.0. Selected source fields and experimental matches, no official skill claim."})
        st,rel=http("POST",f"{arc.API}/repos/{repo}/releases",token,body)
    if st not in (200,201):
        raise RuntimeError(f"MF release HTTP {st}")
    return rel


def assets(repo,rel,token,http):
    return {a["name"]:a for a in arc._paginado(http,f"{arc.API}/repos/{repo}/releases/{rel['id']}/assets",token,"list MF assets")}


def publish(repo,token,cid,expected,folder,http=arc._http,bajar=arc._bajar):
    archive.check_id(cid);archive.check_sha(expected)
    folder=Path(folder)
    man=folder/f"captura-{cid}.manifest.json"
    if p.sha256(man.read_bytes())!=expected:
        raise ValueError("manifest hash mismatch")
    m=archive.read(man);tar=folder/f"captura-{cid}.tar.gz"
    if m["kind"]!=KIND or m["marca"]!=cid or m["tar"]!=tar.name or arc.verificar(tar,man):
        raise ValueError("invalid MF package")
    rel=release(repo,m["tag"],token,http,True);existing=assets(repo,rel,token,http)
    for f in (tar,man):
        raw=f.read_bytes();digest=p.sha256(raw)
        if f.name in existing:
            a=existing[f.name]
            got=(a.get("digest") or "").removeprefix("sha256:") or p.sha256(bajar(a,token))
            if got!=digest:
                raise arc.Conflict("MF immutable asset conflict")
            continue
        url=f"{arc.UPLOADS}/repos/{repo}/releases/{rel['id']}/assets?"+arc.urllib.parse.urlencode({"name":f.name})
        st,resp=http("POST",url,token,raw,"application/gzip" if f==tar else "application/json")
        if st not in (200,201) or (resp.get("digest") and resp["digest"]!="sha256:"+digest):
            raise ValueError("MF upload failed")
    print(json.dumps({"capture_id":cid,"published":True,"tag":m["tag"],"manifest_sha256":expected}))


def restore(repo,token,cid,expected,tag,dest,http=arc._http,bajar=arc._bajar):
    archive.check_id(cid);archive.check_sha(expected)
    dest=Path(dest).resolve()
    if dest.exists() or dest.is_relative_to(p.ROOT.resolve()):
        raise ValueError("new restore directory required")
    rel=release(repo,tag,token,http);aa=assets(repo,rel,token,http)
    raw=bajar(aa[f"captura-{cid}.manifest.json"],token)
    if p.sha256(raw)!=expected:
        raise ValueError("remote manifest hash mismatch")
    m=json.loads(raw)
    if m["kind"]!=KIND or m["marca"]!=cid or m["tag"]!=tag or m["tar"]!=f"captura-{cid}.tar.gz":
        raise ValueError("invalid manifest")
    tar=bajar(aa[m["tar"]],token)
    if arc.verificar_bytes(tar,m):
        raise ValueError("remote tar hash mismatch")
    r=arc.extraer(tar,m,dest)
    if r["errores"] or r["conflictos"] or r["nuevos"]!=len(m["ficheros"]):
        raise ValueError("restore failed")
    summary=validate(dest)
    if summary!=m["summary"]:
        raise ValueError("summary mismatch")
    print(json.dumps({**summary,"restored_identical":True,"restored_files":r["nuevos"],"manifest_sha256":expected}))
    return 0 if summary["departments_captured"]==2 and "FORECAST_ARCHIVE_UNAVAILABLE" not in summary["counts"] else 2


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="cmd",required=True)
    for name in ("capture","publish","restore"):
        s=sub.add_parser(name);s.add_argument("--repo",required=True);s.add_argument("--id",required=True)
        if name=="capture":
            s.add_argument("--code-sha",required=True);s.add_argument("--out",type=Path,required=True)
        else:
            s.add_argument("--manifest-sha",required=True)
            if name=="publish":
                s.add_argument("--dir",type=Path,required=True)
            else:
                s.add_argument("--tag",required=True);s.add_argument("--dest",type=Path,required=True)
    a=parser.parse_args();token=os.environ.get("GITHUB_TOKEN")
    if a.cmd=="capture":
        capture(a.repo,token,a.id,a.code_sha,a.out);return 0
    if a.cmd=="publish":
        if not token:
            raise ValueError("missing token")
        publish(a.repo,token,a.id,a.manifest_sha,a.dir);return 0
    return restore(a.repo,token,a.id,a.manifest_sha,a.tag,a.dest)


if __name__=="__main__":
    raise SystemExit(main())
