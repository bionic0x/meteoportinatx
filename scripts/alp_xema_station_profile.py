#!/usr/bin/env python3
"""Experimental prospective station-aligned profile capture, private archive only."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import argparse
import json
import math
import os
import time
import urllib.parse
import urllib.error
import urllib.request

from alp_xema import STATIONS
from alp_rc4 import STATIONS as RC4_STATIONS
from alp_single_run_probe import FIELDS, cycle, vertical_status
from alp_microclimate import column, interpolate, finite, field, field_state

UTC = timezone.utc
MODELS = {"icon_eu": "dwd_icon_eu",
          "meteofrance_arome_france": "meteofrance_arome_france0025"}
GFS = "ncep_gfs025"
WIND_FIELDS = ("wind_speed_10m", "wind_direction_10m")
XEMA_LABEL_SOURCE = "https://analisi.transparenciacatalunya.cat/Medi-Ambient/Dades-meteorol-giques-de-la-XEMA/nzvn-apee/data_preview"
REGIONAL_POINTS = {"masella": (42.35, 1.9), "la_molina": (42.3361, 1.9405),
                   "font_romeu": (42.5047, 2.0392), "arcalis": (42.6297, 1.4886)}
RADIUS_KM = 3.0
MATURITY_H = 48
MAX_BYTES = 4_000_000
PAUSE_S = 4
ROOT = "https://single-runs-api.open-meteo.com/v1/forecast"
META = "https://api.open-meteo.com/data/{}/static/meta.json"


def now():
    return datetime.now(UTC)


def digest(raw):
    return sha256(raw).hexdigest()


def distance_km(a,b):
    lat1,lon1,lat2,lon2 = map(math.radians, (*a,*b))
    h = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 6371.0088*2*math.asin(math.sqrt(max(0,min(1,h))))


def preflight():
    out = {}
    for sid, st in STATIONS.items():
        dist, point = min((distance_km((st["lat"],st["lon"]),xy), name)
                          for name,xy in REGIONAL_POINTS.items())
        out[sid] = {"nearest_regional_point": point, "distance_km": dist,
                    "within_radius": dist <= RADIUS_KM}
    return out


def get(url):
    req = urllib.request.Request(url,headers={"User-Agent":"MeteoPortinatx-ALP/0.1 station pilot",
                                               "Accept":"application/json"})
    with urllib.request.urlopen(req,timeout=30) as resp:
        if resp.geturl() != url or resp.status != 200:
            raise ValueError("unexpected response")
        raw=resp.read(MAX_BYTES+1)
    if not raw or len(raw)>MAX_BYTES:
        raise ValueError("invalid response size")
    return raw


def url_for(model,sid,run,profile=None):
    if profile is None:
        st=RC4_STATIONS[sid]
        profile={"latitude":st["lat"],"longitude":st["lon"],"elevation":"nan",
                 "cell_selection":"nearest","fields":list((*FIELDS,*WIND_FIELDS)),
                 "timezone":"UTC","forecast_days":3,"wind_speed_unit":"ms"}
    elif profile["kind"]!="profile" or profile["model"]!=model or profile["station_id"]!=sid:
        raise ValueError("request plan identity mismatch")
    q={k:profile[k] for k in ("latitude","longitude","elevation","cell_selection",
                               "timezone","forecast_days","wind_speed_unit")}
    q.update(models=model,run=run.strftime("%Y-%m-%dT%H:%M"),hourly=",".join(profile["fields"]))
    return ROOT+"?"+urllib.parse.urlencode(q)


def hourly_mean_candidates(samples):
    """Trapezoid under a linear temperature assumption; not native hourly means."""
    times = [datetime.fromisoformat(x["valid_at_utc"]) for x in samples]
    if times != sorted(set(times)) or any(
            t.utcoffset() != timedelta(0) or t.minute or t.second or t.microsecond for t in times):
        raise ValueError("invalid instant axis")
    candidates = []
    for a, b, start, end in zip(samples, samples[1:], times, times[1:]):
        if end - start != timedelta(hours=1):
            continue
        ta, tb = a["temperature_c"], b["temperature_c"]
        known = finite(ta) and finite(tb)
        candidates.append({"valid_from_utc": start.isoformat(), "valid_to_utc": end.isoformat(),
                           "matures_no_earlier_than_utc": (end+timedelta(hours=MATURITY_H)).isoformat(),
                           "temperature_mean_estimate_c": (ta+tb)/2 if known else None,
                           "method": "linear_endpoint_trapezoid", "native_mean": False})
    return candidates


def observed_hourly_temperature(rows, metadata, station, start, end, asof):
    """XEMA SH T32, beginning-labeled UTC, exact two half-hours, mature V only.

    Pure reduction; caller must verify original archive hashes and station history.
    No forecast pairing, and no implication of verified measurement uncertainty.
    """
    if station not in STATIONS:
        raise ValueError("unexpected instrument")
    if (not all(t.utcoffset() == timedelta(0) for t in (start, end, asof))
            or end <= start or any(t.minute or t.second or t.microsecond for t in (start,end))):
        raise ValueError("invalid UTC bounds")
    n=(end-start)//timedelta(hours=1)
    if n > 744 or not isinstance(rows,list) or len(rows)>=5000:
        raise ValueError("oversized interval or truncated response")
    matches=[r for r in metadata if str(r.get("codi_variable"))=="32"]
    if len(matches)!=1 or (matches[0].get("nom_variable"),matches[0].get("unitat"))!=("Temperatura","°C"):
        raise ValueError("temperature metadata mismatch")
    groups=defaultdict(list)
    for r in rows:
        if (r.get("codi_estacio")!=station or str(r.get("codi_variable"))!="32"
                or r.get("codi_base")!="SH"):
            continue
        t=datetime.fromisoformat(r["data_lectura"])
        if t.tzinfo is None:
            t=t.replace(tzinfo=UTC)  # Official XEMA dataset labels are UTC, at interval start.
        if t.utcoffset()!=timedelta(0) or t.minute not in (0,30) or t.second or t.microsecond:
            raise ValueError("invalid source timestamp")
        if start<=t<end:
            groups[t].append(r)

    def valid(t):
        rr=groups[t]
        if len(rr)!=1 or rr[0].get("codi_estat")!="V":
            return None
        try:
            v=float(rr[0]["valor_lectura"])
        except (ValueError,TypeError,KeyError):
            return None
        return v if math.isfinite(v) and -100<v<60 else None

    result=[]
    for i in range(n):
        a=start+i*timedelta(hours=1)
        b=a+timedelta(hours=1)
        x,y=valid(a),valid(a+timedelta(minutes=30))
        mature=asof>=b+timedelta(hours=MATURITY_H)
        state="NOT_MATURE" if not mature else "VALID" if x is not None and y is not None else "UNKNOWN"
        result.append({"valid_from_utc":a.isoformat(),"valid_to_utc":b.isoformat(),
                       "state":state,"temperature_mean_c":(x+y)/2 if state=="VALID" else None})
    return result


def native_wind(row, model, i):
    """Same-payload 10m grid wind; never local station wind or an Sx estimate."""
    n=len(row["hourly"]["time"])
    speed=field(row,model,WIND_FIELDS[0],i,n,("m/s",))
    if speed is None:
        kmh=field(row,model,WIND_FIELDS[0],i,n,("km/h",))
        speed=kmh/3.6 if kmh is not None else None
    direction=field(row,model,WIND_FIELDS[1],i,n,("°",))
    speed=speed if finite(speed) and 0<=speed<=120 else None
    direction=direction if finite(direction) and 0<=direction<=360 else None
    return {"grid_wind_ms":speed,"wind_from_deg":direction,
            "state":"GRID_WIND_KNOWN" if speed is not None and direction is not None else "UNKNOWN",
            "local_wind_ms":None,"terrain_adjusted":False}


def summarize(raw, model, sid, run, cutoff, *, evaluation_height_m=None):
    row=json.loads(raw)
    st=RC4_STATIONS[sid]
    # Preserve the legacy helper's ground-height default for old receipt reproduction.
    z=st["elevation_m"] if evaluation_height_m is None else evaluation_height_m
    if not finite(z) or z not in (st["elevation_m"],st["elevation_m"]+2):
        raise ValueError("unexpected evaluation height")
    if not isinstance(row,dict) or row.get("error") or row.get("utc_offset_seconds")!=0:
        raise ValueError("invalid forecast response")
    pos=[row.get(k) for k in ("latitude","longitude","elevation")]
    if not all(finite(v) for v in pos) or not (-90<=pos[0]<=90 and -180<=pos[1]<=180 and -500<=pos[2]<=9000):
        raise ValueError("invalid returned grid")
    dist=distance_km((st["lat"],st["lon"]),pos[:2])
    if dist>30:
        raise ValueError("implausible returned grid")
    times=[]
    for stamp in row["hourly"]["time"]:
        t=datetime.fromisoformat(stamp)
        if t.tzinfo is None:
            t=t.replace(tzinfo=UTC)
        if t.utcoffset()!=timedelta(0) or t.minute or t.second or t.microsecond:
            raise ValueError("invalid forecast label")
        times.append(t)
    if not times or times!=sorted(set(times)):
        raise ValueError("duplicate or unsorted labels")
    samples=[]
    for i,t in enumerate(times):
        if t<=cutoff or t<run:
            continue
        points=column(row,model,i)
        result=interpolate(points,z)
        surface_t=field(row,model,"temperature_2m",i,len(times),("°C","C"))
        if surface_t is not None and not -100<surface_t<60:
            surface_t=None
        # A diagnostic surface baseline is not a pressure-profile interpolation.
        # Both heights refer to the measurement level (normally ground + 2 m).
        fixed_t=surface_t-0.0065*(z-(pos[2]+2)) if finite(surface_t) else None
        vertical_qc=vertical_status(points,z,pos[2]+2,result)
        samples.append({"valid_at_utc":t.isoformat(),"matures_no_earlier_than_utc":(t+timedelta(hours=MATURITY_H)).isoformat(),
                        "temperature_c":result["t_c"] if result and finite(result.get("t_c")) else None,
                        "dewpoint_c":result["td_c"] if result and finite(result.get("td_c")) else None,
                        "model_pressure_hpa":result["p_hpa"] if result and finite(result.get("p_hpa")) else None,
                        "bracket":result["bracket"] if result else None,
                        "vertical_qc":vertical_qc,
                        "surface_temperature_qc":field_state(row,model,"temperature_2m",i,("°C","C")) if finite(surface_t) or field_state(row,model,"temperature_2m",i,("°C","C"))!="OK" else "OUT_OF_RANGE",
                        "baseline_temperature_c":{"raw":surface_t,"fixed":fixed_t},
                        "native_wind":native_wind(row,model,i)})
    return {"requested_station":sid,"requested_location":st,"evaluation_height_m":z,
            "returned_grid":{"latitude":pos[0],"longitude":pos[1],"elevation_m":pos[2],"distance_km":dist},
            "source_sha256":digest(raw),"samples":samples,
            "known_temperature_samples":sum(v["temperature_c"] is not None for v in samples),
            "known_native_wind_samples":sum(v["native_wind"]["state"]=="GRID_WIND_KNOWN" for v in samples),
            "known_temperature_and_native_wind_samples":sum(
                v["temperature_c"] is not None and v["native_wind"]["state"]=="GRID_WIND_KNOWN"
                for v in samples),
            "wind_source_sha256":digest(raw),
            "experimental_hourly_mean_candidates":hourly_mean_candidates(samples),
            "experimental_baseline_hourly_mean_candidates": {
                method: hourly_mean_candidates([
                    {"valid_at_utc":s["valid_at_utc"],"temperature_c":s["baseline_temperature_c"][method]}
                    for s in samples]) for method in ("raw","fixed")},
            "baseline_policy":{"fixed_lapse_c_per_km":6.5,"surface_reference_m":pos[2]+2,
                               "temperature_only":True,"calibrated":False,"not_vertical_interpolation":True},
            "vertical_qc_counts":dict(Counter(s["vertical_qc"] for s in samples)),
            "surface_temperature_qc_counts":dict(Counter(s["surface_temperature_qc"] for s in samples)),
            "observation_matching_state":"NOT_EXECUTED"}


def capture(getter=get, clock=now, sleep=time.sleep, include_gfs=False, *, unified=False, budget=None):
    """Execute the generated request matrix; never retry and stop globally on 429."""
    # Lazy import: the pure planner reuses this module's model constants.
    from alp_rc4_request_plan import plan
    if type(include_gfs) is not bool or type(unified) is not bool or (include_gfs and unified):
        raise ValueError("invalid scope flags")
    if unified and (type(budget) is not int or budget!=23):
        raise ValueError("unified requires explicit budget 23")
    scope="unified" if unified else "regional-gfs" if include_gfs else "regional"
    request_plan=plan(scope,budget=budget if budget is not None else (15 if include_gfs else 10))
    groups={}
    for entry in request_plan["requests"]:
        groups.setdefault(entry["model"],[]).append(entry)
    raw_files={}
    result={"schema":"alp-xema-station-profile-pilot/1","models":{},"preflight":preflight(),
            "max_requests":request_plan["max_attempts"],"attempts":0,
            "request_plan":request_plan,"attempted_requests":[],
            "gfs_requested":include_gfs or unified,
            "wind_request":{"fields":list(WIND_FIELDS),"speed_unit":"ms","same_payload":True,
                            "local_wind_verified":False,"terrain_adjusted":False},
            "xema_label_semantics":{"verified_in_catalog":True,"basis":"UTC interval start","source":XEMA_LABEL_SOURCE},
            "pressure_reference_verified":False,
            "observation_interval_verified":False,"scientific_skill_verified":False,
            "hourly_mean_method":"linear_endpoint_trapezoid; no native mean or observation match",
            "operational_release_ready":False}
    stopped=False
    def request(url,name):
        nonlocal stopped
        if result["attempts"] >= result["max_requests"]:
            raise ValueError("pilot request cap exhausted")
        if result["attempts"]:
            sleep(PAUSE_S)
        result["attempts"]+=1
        result["attempted_requests"].append({"name":name,"url":url})
        try:
            raw=getter(url)
            if not raw or len(raw)>MAX_BYTES:
                raise ValueError("invalid raw size")
            raw_files[name]=raw
            return raw
        except urllib.error.HTTPError as exc:
            stopped=exc.code==429
            raise
    def error(exc):
        return {"state":"UNKNOWN","error_type":type(exc).__name__,"http_status":getattr(exc,"code",None)}
    for model, entries in groups.items():
        component=entries[0]["component"]
        if entries[0]["kind"]!="metadata_before" or entries[-1]["kind"]!="metadata_after" or entries[-1]["component"]!=component:
            raise ValueError("invalid planned metadata sequence")
        info={"state":"UNKNOWN","stations":{}}
        result["models"][model]=info
        if stopped:
            info["state"]="NOT_REQUESTED_AFTER_RATE_LIMIT"
            continue
        try:
            before=request(META.format(component),model+"-before.json")
            run=cycle(before,clock())
            info["cycle_requested_utc"]=run.isoformat()
            for profile in entries[1:-1]:
                sid=profile["station_id"]
                if stopped:
                    info["stations"][sid]={"state":"NOT_REQUESTED_AFTER_RATE_LIMIT"}
                    continue
                try:
                    raw=request(url_for(model,sid,run,profile),model+"-"+sid+".json")
                    acquired=clock()
                    info["stations"][sid]={"state":"CAPTURED_UNATTESTED","acquired_utc":acquired.isoformat(),
                                            **summarize(raw,model,sid,run,acquired,
                                                        evaluation_height_m=profile["evaluation_height_m"])}
                except (OSError,ValueError,TypeError,KeyError) as exc:
                    info["stations"][sid]=error(exc)
            if stopped:
                info["state"]="RATE_LIMITED_UNATTESTED"
                continue
            after=request(META.format(component),model+"-after.json")
            after_run=cycle(after,clock())
            info["cycle_after_utc"]=after_run.isoformat()
            info["state"]="CAPTURED_UNATTESTED" if after_run==run else "CYCLE_CHANGED_UNKNOWN"
        except (OSError,ValueError,TypeError,KeyError) as exc:
            info.update(error(exc))
    result["completed_at_utc"]=clock().isoformat()
    result["raw_sha256"]={k:digest(v) for k,v in sorted(raw_files.items())}
    return result,raw_files


def archive_eligible_counts(result, checked_at):
    """Local readback clock is a necessary gate, not independent time attestation."""
    if checked_at.utcoffset() != timedelta(0):
        raise ValueError("readback clock must be UTC")
    if checked_at < datetime.fromisoformat(result["completed_at_utc"]):
        raise ValueError("readback precedes completed capture")
    counts = {}
    for model, info in result["models"].items():
        by_station = {}
        counts[model] = by_station
        for sid, row in info.get("stations",{}).items():
            stable = (info["state"] == "CAPTURED_UNATTESTED"
                      and info.get("cycle_requested_utc") == info.get("cycle_after_utc")
                      and row["state"] == "CAPTURED_UNATTESTED")
            candidates = row.get("experimental_hourly_mean_candidates", [])
            by_station[sid] = {"candidate_hours": len(candidates),
                "known_future_after_readback": sum(
                    stable and finite(x["temperature_mean_estimate_c"])
                    and datetime.fromisoformat(x["valid_from_utc"]) > checked_at
                    for x in candidates)}
    return counts



def archive_baseline_counts(result, checked_at):
    """Separate raw/fixed comparison support; never upgrade vertical or attestation."""
    archive_eligible_counts(result,checked_at)  # enforce identical temporal preconditions
    counts={}
    for model,info in result["models"].items():
        counts[model]={}
        for sid,row in info.get("stations",{}).items():
            stable=(info["state"]=="CAPTURED_UNATTESTED"
                    and info.get("cycle_requested_utc") is not None
                    and info["cycle_requested_utc"]==info.get("cycle_after_utc")
                    and row["state"]=="CAPTURED_UNATTESTED")
            variants=row.get("experimental_baseline_hourly_mean_candidates",{})
            keys={}
            for method in ("raw","fixed"):
                keys[method]={(x["valid_from_utc"],x["valid_to_utc"])
                              for x in variants.get(method,[])
                              if stable and finite(x["temperature_mean_estimate_c"])
                              and datetime.fromisoformat(x["valid_from_utc"])>checked_at}
            counts[model][sid]={"raw":len(keys["raw"]),"fixed":len(keys["fixed"]),
                               "common_raw_fixed":len(keys["raw"] & keys["fixed"])}
    return counts


def persist(store,result,raw_files,clock=now):
    from alp_operate import quota_gate,put
    quota_gate(store)
    if result["raw_sha256"]!={k:digest(v) for k,v in sorted(raw_files.items())}:
        raise ValueError("raw capture digest mismatch")
    for raw in raw_files.values():
        put(store,raw)
    raw=(json.dumps(result,sort_keys=True,allow_nan=False)+"\n").encode()
    h=put(store,raw)
    rel="alp/runs/xema-station-profile/"+h+".json"
    store.put(rel,raw)
    if store.get(rel)!=raw:
        raise RuntimeError("private manifest readback differs")
    checked_at=clock()
    receipt={"schema":"alp-xema-station-profile-readback/1",
             "manifest_sha256":h,"manifest_path":rel,
             "manifest_readback_at_utc":checked_at.isoformat(),
             "workflow_run_id":os.environ.get("GITHUB_RUN_ID"),
             "workflow_run_attempt":os.environ.get("GITHUB_RUN_ATTEMPT"),
             "code_commit":os.environ.get("GITHUB_SHA"),
             "future_candidates_after_readback":archive_eligible_counts(result,checked_at),
             "baseline_future_candidates_after_readback":archive_baseline_counts(result,checked_at),
             "clock_basis":"runner local UTC; not an independent time attestation",
             "independent_prospective_time_verified":False,
             "observation_interval_verified":False,
             "readback_verified":True,"operational_release_ready":False}
    seal=(json.dumps(receipt,sort_keys=True,allow_nan=False)+"\n").encode()
    seal_hash=put(store,seal)
    seal_path="alp/runs/xema-station-profile/readback/"+seal_hash+".json"
    store.put(seal_path,seal)
    if store.get(seal_path)!=seal:
        raise RuntimeError("private readback receipt differs")
    return {"manifest_sha256":h,"path":rel,"raw_objects":len(raw_files),
            "readback_receipt_sha256":seal_hash,"readback_receipt_path":seal_path,
            "manifest_readback_at_utc":checked_at.isoformat(),
            "future_candidates_after_readback":receipt["future_candidates_after_readback"],
            "baseline_future_candidates_after_readback":receipt["baseline_future_candidates_after_readback"],
            "readback_verified":True,"attempts":result["attempts"],
            "independent_prospective_time_verified":False,"operational_release_ready":False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight",action="store_true")
    parser.add_argument("--capture-private",action="store_true")
    parser.add_argument("--include-gfs",action="store_true",help="opt-in 5 additional GFS025 requests")
    parser.add_argument("--unified",action="store_true",help="explicit expanded experimental scope; requires --budget 23")
    parser.add_argument("--budget",type=int)
    args=parser.parse_args()
    if (args.include_gfs or args.unified or args.budget is not None) and not args.capture_private:
        parser.error("scope and budget options require --capture-private")
    if args.unified and (args.include_gfs or args.budget!=23):
        parser.error("--unified requires --budget 23 and excludes --include-gfs")
    if not args.unified and args.budget is not None and args.budget!=(15 if args.include_gfs else 10):
        parser.error("budget must match the selected scope")
    if args.preflight==args.capture_private:
        parser.error("choose exactly one mode")
    if args.preflight:
        print(json.dumps(preflight(),sort_keys=True))
    else:
        from archive_store import GDriveStore
        from alp_operate import quota_gate
        store=GDriveStore()
        quota_gate(store)  # fail before provider calls if private archive unavailable
        result,raw_files=capture(include_gfs=args.include_gfs,unified=args.unified,budget=args.budget)
        print(json.dumps(persist(store,result,raw_files),sort_keys=True))


if __name__=="__main__":
    main()
