#!/usr/bin/env python3
"""Frozen observed snow-depth candidate: interval radiation and conditional energy demand."""
import argparse
import json
import math
import statistics
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

from geo05_warm_episode_screen import digest, metadata, records, qc, screen

PIN="3335cec84f118bd45cd8fd5483fa16bc1fcdd615f4c4e2f3b5c6becaefb14ce9"
START=datetime(2026,11,9)
END=START+timedelta(hours=12)
MONTH_START=datetime(2026,11,1)
MONTH_END=datetime(2026,12,1)
LF=334000.
CI=2100.
DENSITIES=(100,200,300,400)
ALBEDOS=(.5,.8,.9)
TEMPERATURES=(0.,-5.)
STATIONS={"Z9":{"name":"Cadí Nord - Prat d'Aguiló","lat":42.29265,"lon":1.71498,"elevation_m":2145},
          "Z3":{"name":"Malniu","lat":42.46605,"lon":1.77850,"elevation_m":2229}}
SOURCE_TIME="DATA_LECTURA start of SH interval, UTC; no shift"


def diagnose(values,start=START,end=END):
    if (end-start)!=timedelta(hours=12):
        raise ValueError("Unexpected interval")
    labels=[start+timedelta(minutes=30*i) for i in range(25)]
    if not all(all(k in values.get(t,{}) for k in ("32","33","35","36","38")) for t in labels):
        raise ValueError("Incomplete simultaneous observations")
    rows=[values[t] for t in labels]
    # Source labels are interval starts. End label is excluded from flux sums.
    interval=rows[:-1]
    solar=sum(v["36"]*1800 for v in interval)
    first=next((i for i,v in enumerate(interval) if v["36"]>0),None)
    return {"start_depth_mm":rows[0]["38"],"end_label_depth_mm":rows[-1]["38"],
            "decline_mm":rows[0]["38"]-rows[-1]["38"],"mean_t_c":statistics.mean(v["32"] for v in interval),
            "min_t_c":min(v["32"] for v in interval),"max_t_c":max(v["32"] for v in interval),
            "mean_rh_pct":statistics.mean(v["33"] for v in interval),
            "precipitation_mm":sum(v["35"] for v in interval),
            "ghi_energy_j_m2":solar,"mean_ghi_w_m2":solar/43200,
            "first_positive_ghi_label_utc":labels[first].isoformat()+"Z" if first is not None else None,
            "depth_at_first_positive_ghi_mm":rows[first]["38"] if first is not None else None,
            "valid_flux_intervals":len(interval),"valid_depth_labels":len(rows)}


def demand(depth_mm,ghi_j_m2,density,alpha,t0):
    if not all(math.isfinite(x) for x in (depth_mm,ghi_j_m2,density,alpha,t0)) or depth_mm<0 or ghi_j_m2<0 or density<=0 or not 0<=alpha<=1 or not -50<=t0<=0:
        raise ValueError("Invalid scenario")
    mass=depth_mm/1000*density
    latent=mass*LF
    cold=mass*CI*(-t0)
    absorbed=ghi_j_m2*(1-alpha)
    return {"initial_swe_mm_assumed":mass,"fusion_energy_j_m2":latent,"cold_content_j_m2":cold,
            "absorbed_shortwave_j_m2":absorbed,
            "required_net_nonshortwave_j_m2":latent+cold-absorbed,
            "required_net_nonshortwave_mean_w_m2":(latent+cold-absorbed)/43200}


def run(archive):
    if archive.stat().st_size>8*1024*1024 or digest(archive.read_bytes())!=PIN:
        raise ValueError("Frozen archive mismatch")
    with zipfile.ZipFile(archive) as z:
        if sum(i.file_size for i in z.infolist())>16*1024*1024 or z.testzip() is not None:
            raise ValueError("Archive size or CRC mismatch")
        rec=json.loads(z.read("receipt.json"))
        meta=z.read("variables.json")
        if digest(meta)!=rec["metadata_sha256"]:
            raise ValueError("Metadata digest mismatch")
        metadata(meta)
        sites={}
        for station in STATIONS:
            vals={}
            chunks=rec["stations"][station]["chunks"]
            expected=MONTH_START
            for chunk in chunks:
                a=datetime.fromisoformat(chunk["start"])
                b=datetime.fromisoformat(chunk["end_exclusive"])
                if a!=expected or b-a!=timedelta(days=10) or chunk["status"]!="CAPTURED" or chunk["file"]!=f"{station}-{a:%Y%m%d}.json":
                    raise ValueError("Capture interval mismatch")
                expected=b
                raw=z.read(chunk["file"])
                if digest(raw)!=chunk["sha256"]:
                    raise ValueError("Raw digest mismatch")
                rows=records(raw)
                if len(rows)!=chunk["raw_rows"]:
                    raise ValueError("Raw count mismatch")
                v,_=qc(rows,station,a,b)
                if set(vals)&set(v):
                    raise ValueError("Duplicate observation labels")
                vals.update(v)
            if expected!=MONTH_END:
                raise ValueError("Incomplete month capture")
            s=screen(vals,MONTH_START,MONTH_END)
            for k in ("counts","overlapping_candidates","nonoverlapping_candidates"):
                if s[k]!=rec["stations"][station][k]:
                    raise ValueError("Selection reproduction mismatch")
            sites[station]={**STATIONS[station],**diagnose(vals),"selection_counts":s["counts"]}
        candidates=rec["stations"]["Z9"]["nonoverlapping_candidates"]
        if len(candidates)!=1 or candidates[0]["start_label"]!=START.isoformat() or candidates[0]["end_label"]!=END.isoformat():
            raise ValueError("Candidate interval changed")
        c=sites["Z9"]
        if c["start_depth_mm"]<=0 or c["end_label_depth_mm"]!=0 or c["precipitation_mm"]!=0:
            raise ValueError("Unexpected candidate")
        scenarios={}
        for rho in DENSITIES:
            for alpha in ALBEDOS:
                for t0 in TEMPERATURES:
                    scenarios[f"rho={rho};alpha={alpha:g};t0={t0:g}"]=demand(c["start_depth_mm"],c["ghi_energy_j_m2"],rho,alpha,t0)
        return {"schema":"geo05-cadi-energy-audit/1","operational":False,"source_sha256":PIN,
                "interval_utc":[START.isoformat()+"Z",END.isoformat()+"Z"],"time_semantics":SOURCE_TIME,
                "stations":sites,"scenarios":scenarios,"actual_swe":None,"actual_melt":None,"actual_runoff":None,
                "limitations":["Point snow depth is not SWE; snow density and initial temperature are scenarios.",
                    "Demand assumes all initial snow mass melted; no deposition, redistribution, sublimation or compaction.",
                    "Shortwave integral from 24 mean SH intervals; albedo constant scenario, not measured.",
                    "Nonshortwave residual is conditional energy demand, not measured energy or model prediction.",
                    "Missing wind, pressure, LW, ground heat and local snow-state measurements. No piste-scale inference."]}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    d=run(a.archive)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print(json.dumps(d["stations"]))
