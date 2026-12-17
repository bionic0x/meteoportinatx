#!/usr/bin/env python3
"""Build a historical ALP laboratory bundle, never a live resort report."""
import argparse
import hashlib
import json
from pathlib import Path

from alp_reports import parse, URLS
from alp_fgc_report import parse_probe


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def report_snapshot(folder):
    """Verify archived bytes and independently reparse; no live label promotion."""
    manifest_raw=(folder/"manifest.json").read_bytes()
    m=json.loads(manifest_raw)
    if m.get("schema")!="alp-operator-capture/1":
        raise ValueError("invalid reports manifest")
    records=[]
    seen=set()
    for r in m["records"]:
        d=r["domain"]
        if d in seen or d not in URLS or r["source_url"]!=URLS[d]:
            raise ValueError("invalid report identity")
        seen.add(d)
        if r.get("raw_file")!=d+".html":
            raise ValueError("invalid report filename")
        raw=(folder/r["raw_file"]).read_bytes()
        if digest(raw)!=r["raw_sha256"]:
            raise ValueError("report hash mismatch")
        actual=parse(d,raw.decode("utf-8",errors="replace"))
        if actual!=r.get("report"):
            raise ValueError("report parser mismatch")
        records.append({"domain":d,"source_url":r["source_url"],"retrieved_at":r["retrieved_at"],
                        "raw_sha256":r["raw_sha256"],"state":r["state"],"report":actual})
    if seen!=set(URLS):
        raise ValueError("incomplete report manifest")
    return {"semantic":"historical_daily_declaration_not_live","manifest_sha256":digest(manifest_raw),"records":records}


def bundle(raw):
    data={k:json.loads(v) for k,v in raw.items()}
    terrain,topo,snow,opening,wind=(data[k] for k in ("terrain","topology","snow","opening","wind"))
    expected={"terrain":"alp-terrain/1","topology":"alp-topology-candidates/1",
              "snow":"alp-snowmaking/1","opening":"alp-opening-diagnostic/1",
              "wind":"alp-wind-sensitivity/1"}
    for k,schema in expected.items():
        if data[k].get("schema")!=schema:
            raise ValueError(f"invalid {k} schema")
    checks=((terrain["source"]["topology_sha256"],"topology"),
            (snow["source_sha256"]["terrain"],"terrain"),
            (opening["source_sha256"]["snow"],"snow"),
            (opening["source_sha256"]["topology"],"topology"),
            (wind["source_sha256"]["terrain"],"terrain"))
    if any(h!=digest(raw[k]) for h,k in checks):
        raise ValueError("inconsistent evidence lineage")
    names={w["osm_id"]:w for w in topo["ways"]}
    if len(names)!=len(topo["ways"]):
        raise ValueError("duplicate topology ID")
    profiles=[]
    for r in terrain["profiles"]:
        n=names.get(r["osm_id"],{})
        profiles.append({"id":r["osm_id"],"kind":r["kind"],
                         "name":n.get("name",r["osm_id"]),"domains":n.get("domains",[]),
                         "samples":[[v["x"],v["y"],v["distance_m"],v["elevation_m"]] for v in r["samples"]],
                         "min_m":r["min_sampled_m"],"max_m":r["max_sampled_m"],
                         "slope_deg":r["median_sampled_slope_deg"],"coverage":r["elevation_coverage"]})
    return {"schema":"alp-dashboard/1","mode":"historical_experimental",
            "source_sha256":{k:digest(v) for k,v in raw.items()},
            "forecast_issued_at":snow["forecast_issued_at"],"diagnostic_valid_at":opening["valid_at"],
            "profiles":profiles,"snow":{"sample_guns":snow["sample_guns"],
                "unallocated_guns":snow["unallocated_guns"],"candidate_pistes":snow["candidate_pistes"],
                "hours":snow["hours"],"scenarios":{k:{"known_water_m3":round(sum(r["known_hours_water_m3"] for r in rows),3),
                    "missing_gun_hours":sum(r["missing_gun_hours"] for r in rows)}
                    for k,rows in snow["scenarios"].items()}},
            "opening_counts":opening["counts"],"wind":wind,
            "official_status":None,"operational_graph_ready":False}


def forecast_snapshot(forecast_raw,micro_raw,terrain_raw,topology_raw):
    f,m=json.loads(forecast_raw),json.loads(micro_raw)
    if (f.get("schema")!="alp-forecast/1" or m.get("schema")!="alp-microclimate/1"
            or f["source_sha256"]["microclimate"]!=digest(micro_raw)
            or m["source_sha256"]["terrain"]!=digest(terrain_raw)
            or m["source_sha256"]["topology"]!=digest(topology_raw)
            or f.get("calibrated") is not False or f.get("opening_probability") is not None):
        raise ValueError("forecast lineage mismatch")
    return f


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("terrain","topology","snow","opening","wind","out"):
        p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--reports",type=Path)
    p.add_argument("--fgc-probe",type=Path)
    p.add_argument("--forecast",type=Path)
    p.add_argument("--microclimate",type=Path)
    a=p.parse_args()
    raw={k:getattr(a,k).read_bytes() for k in ("terrain","topology","snow","opening","wind")}
    result=bundle(raw)
    result["tariff_snapshot"]=json.loads((Path(__file__).resolve().parents[1]/"docs/datos/alp/tariffs-20261217.json").read_bytes())
    result["operator_snapshot"]=report_snapshot(a.reports) if a.reports else None
    result["fgc_rendered_snapshot"]=parse_probe(a.fgc_probe.read_bytes()) if a.fgc_probe else None
    if bool(a.forecast)!=bool(a.microclimate):
        raise ValueError("forecast and microclimate required together")
    result["nwp_snapshot"]=None
    if a.forecast:
        forecast_raw,micro_raw=a.forecast.read_bytes(),a.microclimate.read_bytes()
        result["nwp_snapshot"]=forecast_snapshot(forecast_raw,micro_raw,raw["terrain"],raw["topology"])
        result["source_sha256"].update(forecast=digest(forecast_raw),microclimate=digest(micro_raw))
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({"profiles":len(result["profiles"]),"wind_profiles":len(result["wind"]["profiles"]),
                      "opening_counts":result["opening_counts"]}))


if __name__=="__main__":
    main()
