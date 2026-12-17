"""Observed precipitation clusters for exploratory episode audits, not independence."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta

import a1_references as refs
import nwp_station_probe as p

HOUR=timedelta(hours=1)
LAG=timedelta(hours=48)
DRY_HOURS=48
WET_MM=1.0


def classify(index,stations,t):
    """Any valid wet station supports wet. Dry needs all five valid and <1 mm."""
    values=[]
    for s in stations:
        item=refs.unique_row(index.get((s["provider_station_id"],t.strftime("%Y%m%d%H")),[]))
        if item is None:
            continue
        row,_=item
        loc=[refs.num(row[k]) for k in ("LAT","LON","ALTI")]
        val=refs.num(row["RR1"])
        if any(v is None for v in loc) or p.distance_m(loc,(s["lat"],s["lon"]))>25 or abs(loc[2]-s["alt_m"])>2:
            continue
        if row["QRR1"].strip() in ("0","1") and val is not None and val>=0:
            values.append(val)
    if any(v>=WET_MM for v in values):
        return "WET"
    return "BELOW_THRESHOLD" if len(values)==len(stations) and stations else "UNKNOWN"


def clusters(timeline):
    """Require 48 consecutive complete below-threshold hours between wet clusters.
    Unknown hours break the separating dry sequence. Edges remain censored."""
    episodes=[]
    dry=0
    active=None
    for t,state in timeline:
        if state=="BELOW_THRESHOLD":
            dry+=1
            if active is not None and dry>=DRY_HOURS:
                active["right_censored"]=False
                episodes.append(active)
                active=None
        elif state=="UNKNOWN":
            dry=0
            if active is not None:
                active["unknown_hours_inside"]+=1
        elif state=="WET":
            if active is None:
                active={"first_wet_label":p.iso(t),"last_wet_label":p.iso(t),
                        "wet_hours":0,"unknown_hours_inside":0,
                        "left_censored":dry<DRY_HOURS,"right_censored":True}
            active["last_wet_label"]=p.iso(t)
            active["wet_hours"]+=1
            dry=0
        else:
            raise ValueError("unknown timeline state")
    if active is not None:
        episodes.append(active)
    return episodes


def audit(obs,stations):
    index=refs.index_rows(obs)
    start=refs.dt(obs["start"])
    end=min(refs.dt(obs["end"]),refs.dt(obs["as_of"])-LAG).replace(minute=0,second=0,microsecond=0)
    # Label at t represents rainfall in [t-1h,t); exclude the first boundary.
    t=start+HOUR
    timeline=[]
    while t<=end:
        timeline.append((t,classify(index,stations,t)))
        t+=HOUR
    episodes=clusters(timeline)
    return {"kind":"A1_EXPERIMENTAL_EPISODE_AUDIT","as_of":obs["as_of"],"label_start":p.iso(start+HOUR),
            "label_end":p.iso(end),"threshold_mm_h":WET_MM,"separator_hours":DRY_HOURS,
            "hour_counts":dict(sorted(Counter(state for _,state in timeline).items())),
            "clusters":episodes,"closed_clusters":sum(not e["left_censored"] and not e["right_censored"] for e in episodes),
            "independent_events":None,"campaign_started":False,
            "note":"Rolling observed wet clusters, not independent episodes; no null-case or regime certification."}
