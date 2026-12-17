"""Exploratory ensemble matching: complete 3h RR, frozen remote packages only."""
from collections import Counter, defaultdict
from datetime import timedelta
import json
from pathlib import Path
import tempfile

import a1_ensemble_archive as ens
import a1_ensemble_probe as probe
import nwp_archivo_release as arc
import a1_references as refs
from ledger_a1_probabilistic import crps, scores, probability, finite

HOUR=timedelta(hours=1)
LAG=48*HOUR
KIND="A1_EXPLORATORY_ENSEMBLE_MATCH"
STABLE="STABLE_METADATA_NOT_PROVIDER_ATTESTED"


def observation(index,station,rec,asof,match_hour):
    a,b=refs.dt(rec["valid_from"]),refs.dt(rec["valid_to"])
    if b>asof-LAG:
        return None,"NOT_MATURE"
    if rec["variable"]=="temperature_c" and b-a==HOUR:
        parts=[rec]
    elif rec["variable"]=="precipitation_3h_mm" and b-a==3*HOUR and b.hour%3==0:
        parts=[{"variable":"precipitation_mm","valid_from":probe.p.iso(a+i*HOUR),
                "valid_to":probe.p.iso(a+(i+1)*HOUR)} for i in range(3)]
    else:
        return None,"INVALID_WINDOW"
    values=[]
    for part in parts:
        obs,status=match_hour(index,station,part,asof)
        if status!="MATCHED_EXPERIMENTAL":
            return None,status
        if refs.dt(obs["source_acquired_at"])<refs.dt(part["valid_to"]):
            return None,"OBSERVATION_ACQUIRED_TOO_EARLY"
        values.append(obs)
    return {"value":sum(x["value"] for x in values),"components":values},"MATCHED_EXPLORATORY"


def identity(rec):
    return [rec[k] for k in ("model","station_id","run_reported_at","variable","valid_from","valid_to")]


def eligible(rec):
    if rec["metadata_status"]!=STABLE or not rec["run_reported_at"]:
        return "UNVERIFIED_RUN"
    a,b,run,cut,pub=map(refs.dt,(rec["valid_from"],rec["valid_to"],rec["run_reported_at"],rec["cutoff_at"],rec["published_at"]))
    if not run<=cut<=pub<a<b:
        return "NOT_PUBLISHED_BEFORE_WINDOW"
    values=rec["members"]
    if len(values)!=probe.MODELS[rec["model"]] or not all(finite(v) for v in values):
        return "INCOMPLETE_MEMBERS"
    if rec["variable"]=="precipitation_3h_mm":
        if any(v<0 for v in values) or b-a!=3*HOUR or b.hour%3:
            return "INVALID_RR_WINDOW"
        if rec["probabilities"]!={str(k):probability(values,k) for k in (1,5)}:
            return "PROBABILITY_MISMATCH"
    elif rec["variable"]!="temperature_c" or b-a!=HOUR:
        return "INVALID_WINDOW"
    return "ELIGIBLE_DIAGNOSTIC"


def remote(repo,token,now,http=arc._http,bajar=arc._bajar):
    if repo!=ens.REPO:
        raise ValueError("unexpected archive repository")
    found=[]
    for month in sorted({(now-timedelta(days=i)).strftime("%Y-%m") for i in range(12)}):
        tag="archivo-a1-ensemble-"+month
        st,rel=http("GET",f"{arc.API}/repos/{repo}/releases/tags/{tag}",token)
        if st==404:
            continue
        if st!=200:
            raise RuntimeError("ensemble archive unavailable")
        aa=ens.assets(rel,token,http)
        for name,ma in aa.items():
            if not name.startswith("captura-") or not name.endswith(".manifest.json"):
                continue
            cid=name[len("captura-"):-len(".manifest.json")]
            ens.archive.check_id(cid)
            ta=aa.get(f"captura-{cid}.tar.gz")
            if ta is None:
                raise ValueError("incomplete ensemble package")
            pub=max(refs.dt(x[k]) for x in (ma,ta) for k in ("created_at","updated_at"))
            if now-timedelta(days=12)<=pub<=now:
                found.append((pub,tag,cid,ma,ta))
    if len(found)>100:
        raise ValueError("ensemble lookback limit exceeded")
    for pub,tag,cid,ma,ta in sorted(found,key=lambda x:(x[0],x[2])):
        with tempfile.TemporaryDirectory(prefix="a1-ens-match-") as tmp:
            folder=Path(tmp)
            for asset in (ma,ta):
                raw=bajar(asset,token)
                digest=arc.sha256(raw)
                if asset.get("digest") and asset["digest"]!="sha256:"+digest:
                    raise ValueError("remote asset digest mismatch")
                (folder/asset["name"]).write_bytes(raw)
            tar,man,summary=ens.validate(folder,cid)
            if summary["tag"]!=tag:
                raise ValueError("archive tag mismatch")
            m=json.loads(man.read_bytes())
            dest=folder/"restored"
            r=arc.extraer(tar.read_bytes(),m,dest)
            if r["errores"] or r["conflictos"] or r["nuevos"]!=len(m["ficheros"]):
                raise ValueError("incomplete restore")
            report=json.loads((dest/"report.json").read_bytes())
            for stem,row in report["stations"].items():
                if row["status"]!="CAPTURED_DIAGNOSTIC":
                    continue
                windows=json.loads((dest/(stem+"-windows.json")).read_bytes())
                for rec in windows["records"]:
                    yield {**rec,"model":row["model"],"station_id":row["station_id"],
                           "metadata_status":row["metadata_status"],"run_reported_at":row["run_reported_at"],
                           "cutoff_at":row["cutoff_at"],"published_at":probe.p.iso(pub),
                           "capture_id":cid,"manifest_sha256":summary["manifest_sha256"]}


def summarize(pairs):
    groups=defaultdict(list)
    for r in pairs:
        h=(refs.dt(r["valid_from"])-refs.dt(r["run_reported_at"])).total_seconds()/3600
        lead=next((f"{a}-{b}h" for a,b in ((0,6),(6,12),(12,24),(24,48),(48,72)) if a<=h<b),"72h+")
        groups[(r["model"],r["station_id"],r["variable"],lead)].append(r)
    result=[]
    for (model,station,var,lead),rows in sorted(groups.items()):
        values=[{"pair_id":r["pair_id"],"members":r["members"],"observed":r["observation"]["value"]} for r in rows]
        out={"model":model,"station_id":station,"variable":var,"lead_bin":lead,
             "n":len(rows),"n_unique_observations":len({(r["valid_from"],r["valid_to"]) for r in rows}),
             "CRPS":sum(crps(x["members"],x["observed"]) for x in values)/len(values),
             "Brier":None,"BSS":None,"reference_status":"NO_APPROVED_PROSPECTIVE_CLIMATOLOGY"}
        if var=="precipitation_3h_mm":
            out["Brier"]={str(t):scores(values,t,probe.MODELS[model])["Brier"] for t in (1,5)}
        result.append(out)
    return result


def match(records,snapshot,stations,make_index,match_hour):
    asof=refs.dt(snapshot["as_of"])
    index=make_index(snapshot)
    ss={s["station_id"]:s for s in stations}
    counts=Counter()
    chosen={}
    for rec in records:
        status=eligible(rec)
        if status!="ELIGIBLE_DIAGNOSTIC":
            counts[status]+=1
            continue
        key=tuple(identity(rec))
        rank=(refs.dt(rec["published_at"]),refs.dt(rec["cutoff_at"]),rec["capture_id"])
        if key in chosen:
            counts["REPEATED_FORECAST_ID"]+=1
        if key not in chosen or rank<chosen[key][0]:
            chosen[key]=(rank,rec)
    pairs=[]
    for key,(_,rec) in sorted(chosen.items()):
        obs,status=observation(index,ss[rec["station_id"]],rec,asof,match_hour)
        counts[status]+=1
        if obs is not None:
            pairs.append({**rec,"observation":obs,"pair_id":probe.p.sha256(refs.canonical(key))})
    return {"kind":KIND,"as_of":snapshot["as_of"],"counts":dict(sorted(counts.items())),
            "pairs":pairs,"groups":summarize(pairs),"status":"EXPLORATORY_UNCALIBRATED" if pairs else "NO_MATURE_MATCHES",
            "scoring_eligible_certified":False,"campaign_started":False}


def audit(repo,token,snapshot,stations,make_index,match_hour):
    try:
        return match(remote(repo,token,refs.dt(snapshot["as_of"])),snapshot,stations,make_index,match_hour)
    except Exception as exc:
        result=match([],snapshot,stations,make_index,match_hour)
        result.update(status="UNKNOWN_ARCHIVE_OR_MATCH_FAILURE",counts={"ARCHIVE_OR_MATCH_FAILURE":1},error_type=type(exc).__name__)
        return result


def verify(report,snapshot,stations,make_index,match_hour):
    if report["kind"]!=KIND or report["as_of"]!=snapshot["as_of"] or report["campaign_started"] or report["scoring_eligible_certified"]:
        raise ValueError("invalid experimental ensemble report")
    idx=make_index(snapshot);ss={s["station_id"]:s for s in stations}
    ids=set()
    for rec in report["pairs"]:
        key=probe.p.sha256(refs.canonical(identity(rec)))
        if rec["pair_id"]!=key or key in ids or eligible(rec)!="ELIGIBLE_DIAGNOSTIC":
            raise ValueError("invalid pair identity")
        ids.add(key)
        o,status=observation(idx,ss[rec["station_id"]],rec,refs.dt(snapshot["as_of"]),match_hour)
        if status!="MATCHED_EXPLORATORY" or o!=rec["observation"]:
            raise ValueError("ensemble observation does not reproduce")
    if len(ids)!=report["counts"].get("MATCHED_EXPLORATORY",0) or summarize(report["pairs"])!=report["groups"]:
        raise ValueError("ensemble scores do not reproduce")
