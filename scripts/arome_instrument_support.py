"""Audit actual French nivo rows against frozen AROME target/time support, no skill."""
import argparse
from datetime import datetime,timedelta,timezone
from hashlib import sha256
import json
from pathlib import Path

from arome_native_snow_series import CYCLE,INIT,POINTS
from regional_grid_mf_nivo_replay import dist,stamp

CANDIDATES={"font_romeu":"66124402","les_angles":"66004401"}


def audit(doc,now):
    if doc.get("schema")!="regional-mf-nivo-replay/1":
        raise ValueError("unexpected observation replay")
    result={"schema":"arome-instrument-support/1","cycle":CYCLE,"operational":False,
            "skill_verified":False,"scores":None,"source_sha256":doc.get("source_sha256"),
            "source_captured_at":doc.get("captured_at"),"points":{}}
    cutoff=stamp(doc["captured_at"])
    for p,target in POINTS.items():
        candidate=CANDIDATES.get(p)
        rows=[(wid,s) for wid,s in doc["stations"].items() if candidate and s.get("inventory_candidate")==candidate
              and s.get("crosswalk")=="GEOGRAPHIC_MATCH_CANDIDATE"]
        point={"target":list(target),"station_candidate":candidate,"windows":[],"station":None}
        result["points"][p]=point
        if len(rows)==1:
            wid,s=rows[0]
            loc=s["location"]
            point["station"]={"wigos":wid,"location":loc,"distance_km":dist(target,loc),
                              "recent_records":[{k:r[k] for k in ("observed_at","inserted_at","values","qc",
                                 "fresh_period_raw","raw_row_sha256")} for r in s["records"] if INIT-timedelta(hours=24)<=stamp(r["observed_at"])<=cutoff],
                              "latest":s["latest"]}
        for lead in (3,24,48):
            end=INIT+timedelta(hours=lead)
            mature=end+timedelta(hours=48)
            # Archive parser supplies candidate identity and range-screened values,
            # not admitted QC or duration units; never use pack-depth change as new snow.
            reason="NOT_MATURE" if now<mature else "OBSERVATION_ADMISSION_PENDING"
            point["windows"].append({"lead":lead,"start":INIT.isoformat(),"end":end.isoformat(),
                                     "eligible_after":mature.isoformat(),"state":reason,
                                     "direct_mass_observation":None,"score":None})
        if not candidate:
            point["reason"]="XEMA_OR_LOCAL_NIVOMETER_REQUIRED"
        elif not point["station"]:
            point["reason"]="NO_UNIQUE_VERIFIED_CROSSWALK"
        else:
            point["reason"]="STATION_TERRAIN_QC_AND_FRESH_SNOW_PERIOD_REQUIRED"
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    raw=a.source.read_bytes()
    report=audit(json.loads(raw),datetime.now(timezone.utc))
    report["replay_sha256"]=sha256(raw).hexdigest()
    a.out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps(report,allow_nan=False))
