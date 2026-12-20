#!/usr/bin/env python3
"""Offline, bounded request plan for the consolidated ALP station pilot.

No networking, no credentials, no scheduling. A plan is not authorization.
"""
import argparse
import hashlib
import json

from alp_rc4 import STATIONS, META_COMPONENT
from alp_xema_station_profile import MODELS, GFS
from alp_xema import STATIONS as ORIGINAL_STATIONS
from alp_single_run_probe import FIELDS

WIND_FIELDS = ("wind_speed_10m", "wind_direction_10m")
CAPS = {"regional": 10, "regional-gfs": 15, "unified": 23}
COMPONENTS = {**META_COMPONENT, **MODELS}


def plan(scope="regional", *, budget=10):
    if scope not in CAPS or type(budget) is not int or budget != CAPS[scope]:
        raise ValueError("explicit scope-specific attempt budget required")
    # Keep the existing regional default and explicit optional GFS behavior.
    regional = tuple(ORIGINAL_STATIONS)
    if scope == "unified":
        targets = {model: tuple(STATIONS) for model in META_COMPONENT}
        targets["meteofrance_arome_france"] = regional
    else:
        targets = {model: regional for model in MODELS}
        if scope == "regional-gfs":
            targets[GFS] = regional
    fields = (*FIELDS, *WIND_FIELDS)
    if len(set(fields)) != len(fields):
        raise ValueError("duplicate requested fields")
    requests = []
    profiles = set()
    for model, stations in targets.items():
        component = COMPONENTS[model]
        requests.append({"kind":"metadata_before","model":model,"component":component})
        for sid in stations:
            st = STATIONS[sid]
            identity = (model, st["lat"], st["lon"])
            if identity in profiles:
                raise ValueError("duplicate model/coordinate request")
            profiles.add(identity)
            requests.append({"kind":"profile","model":model,"station_id":sid,
                             "latitude":st["lat"],"longitude":st["lon"],
                             "station_ground_elevation_m":st["elevation_m"],
                             "evaluation_height_m":st["elevation_m"]+2,
                             "elevation":"nan","cell_selection":"nearest",
                             "cycle_policy":"explicit_cycle_from_metadata_before",
                             "timezone":"UTC","forecast_days":3,"wind_speed_unit":"ms",
                             "fields":list(fields)})
        requests.append({"kind":"metadata_after","model":model,"component":component})
    if len(requests) != budget:
        raise ValueError("request matrix differs from the explicit budget")
    result={"schema":"alp-rc4-request-plan/1","scope":scope,"max_attempts":budget,
            "profile_attempts":len(profiles),"metadata_attempts":budget-len(profiles),
            "requests":requests,"network_enabled":False,"acquisition_authorized":False,
            "target_height_basis":"nominal station ground plus 2m; sensor height not verified",
            "requested_fields_not_live_verified":True,
            "provider_weighted_quota_verified":False,"operational_release_ready":False}
    result["plan_sha256"]=hashlib.sha256(json.dumps(result,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scope",choices=CAPS,default="regional")
    p.add_argument("--budget",type=int,default=10)
    args=p.parse_args()
    print(json.dumps(plan(args.scope,budget=args.budget),indent=2,allow_nan=False))


if __name__=="__main__":
    main()
