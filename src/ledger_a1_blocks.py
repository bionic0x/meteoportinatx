"""Conservative retrospective weather blocks, not independent episodes.

Use only simultaneous mature QC precipitation observations from all five
candidate stations. Missing/ambiguous labels break proof of separation.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import hashlib
import math
import json

UTC=timezone.utc
HOUR=timedelta(hours=1)
DRY_HOURS=48
WET_MM=1.0


def parse(s):
    t=datetime.fromisoformat(s.replace("Z","+00:00"))
    if t.utcoffset()!=timedelta(0) or t.minute or t.second or t.microsecond:
        raise ValueError("UTC hourly timestamp required")
    return t


def iso(t):
    return t.isoformat().replace("+00:00","Z")


def partition(hourly,start,end,stations):
    """Each label is a preceding-hour RR1 endpoint. Half-open label range.

    WET if any validated station >=1 mm/h, DRY only if all five validated
    stations <1. Missing or partial dry coverage is UNKNOWN. A wet block can
    close only after 48 consecutive complete DRY hours; gap/unknown prevents
    separation. IDs are snapshot-local; never claim independent events.
    """
    if len(set(stations))!=5 or start>=end or (end-start).total_seconds()%3600:
        raise ValueError("five stations and whole hours required")
    t=start
    state={}
    while t<end:
        vals=hourly.get(t,{})
        if any(k not in stations or type(v) not in (int,float) or not math.isfinite(v) or v<0 for k,v in vals.items()):
            raise ValueError("invalid hourly evidence")
        state[t]="WET" if any(v>=WET_MM for v in vals.values()) else "DRY" if set(vals)==set(stations) else "UNKNOWN"
        t+=HOUR
    blocks=[]
    active=None
    dry=0
    preceding_dry=0
    for t,s in state.items():
        if s=="WET":
            if active is None:
                active={"first_wet_label":iso(t),"last_wet_label":iso(t),"left_separated":preceding_dry>=DRY_HOURS,
                        "wet_labels":0,"unknown_labels":0}
            active["last_wet_label"]=iso(t)
            active["wet_labels"]+=1
            dry=0
            preceding_dry=0
        elif s=="DRY":
            preceding_dry+=1
            if active is not None:
                dry+=1
                if dry>=DRY_HOURS:
                    blocks.append({**active,"right_separated":True,"closed_at_label":iso(t)})
                    active=None
                    dry=0
        else:
            preceding_dry=0
            dry=0
            if active is not None:
                active["unknown_labels"]+=1
    if active is not None:
        blocks.append({**active,"right_separated":False,"closed_at_label":None})
    for b in blocks:
        b["block_id"]="rr-"+hashlib.sha256(json.dumps([sorted(stations),b["first_wet_label"],iso(start)],separators=(",",":")).encode()).hexdigest()[:20]
        b["separation_status"]="CLOSED_OBSERVED_DRY_GAPS" if b["left_separated"] and b["right_separated"] and not b["unknown_labels"] else "CENSORED_OR_INCOMPLETE"
    return {"kind":"A1_RR_BLOCK_DIAGNOSTIC","start_label_inclusive":iso(start),"end_label_exclusive":iso(end),
            "wet_threshold_mm_h":WET_MM,"dry_separation_hours":DRY_HOURS,
            "hour_counts":{s:sum(x==s for x in state.values()) for s in ("WET","DRY","UNKNOWN")},
            "blocks":blocks,"n_blocks":len(blocks),"independent_events":None,
            "campaign_started":False,"note":"Snapshot-local observed rain blocks, not statistically independent events; no skill inference."}


def from_observations(snapshot,stations):
    """Use source row strings; consistent duplicates across files allowed only."""
    from collections import Counter
    sidmap={s["provider_station_id"]:s for s in stations}
    allrows=defaultdict(list)
    for dept,d in snapshot["sources"].items():
        for f in d["files"]:
            local=defaultdict(list)
            for r in f["rows"]:
                if r["NUM_POSTE"] not in sidmap or not r["NUM_POSTE"].startswith(dept):
                    continue
                local[(r["NUM_POSTE"],r["AAAAMMJJHH"])].append(r)
            for key,rows in local.items():
                allrows[key].append(rows)
    hourly=defaultdict(dict)
    rejected=Counter()
    for (sid,label),entries in allrows.items():
        if any(len(x)!=1 for x in entries) or any(x[0]!=entries[0][0] for x in entries):
            rejected["AMBIGUOUS"]+=1
            continue
        r=entries[0][0]
        st=sidmap[sid]
        try:
            lat,lon,z,v=(float(r[k]) for k in ("LAT","LON","ALTI","RR1"))
            if not all(math.isfinite(x) for x in (lat,lon,z,v)):
                raise ValueError
            # Same 25m/2m tolerance as matcher; local spherical distance.
            a,b=math.radians(lat-st["lat"]),math.radians(lon-st["lon"])
            h=math.sin(a/2)**2+math.cos(math.radians(lat))*math.cos(math.radians(st["lat"]))*math.sin(b/2)**2
            distance=2*6371000*math.asin(min(1,math.sqrt(max(0,h))))
            if distance>25 or abs(z-st["alt_m"])>2 or v<0 or r["QRR1"].strip() not in ("0","1"):
                raise ValueError
            t=datetime.strptime(label,"%Y%m%d%H").replace(tzinfo=UTC)
        except (ValueError,TypeError,KeyError):
            rejected["QC_VALUE_OR_LOCATION"]+=1
            continue
        hourly[t][st["station_id"]]=v
    start=parse(snapshot["start"])
    asof=datetime.fromisoformat(snapshot["as_of"].replace("Z","+00:00"))
    if asof.utcoffset()!=timedelta(0):
        raise ValueError("UTC as_of required")
    # Include label exactly 48 h old only when matured; end exclusive.
    end=(asof-timedelta(hours=48)).replace(minute=0,second=0,microsecond=0)+HOUR
    result=partition(hourly,start,end,[s["station_id"] for s in stations])
    result["rejected_labels"]=dict(sorted(rejected.items()))
    return result
