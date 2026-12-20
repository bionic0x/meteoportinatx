#!/usr/bin/env python3
"""WFJ positive-runoff event inventory and conditional model contrasts (shadow only)."""
import argparse
import collections
import io
import json
import math
import subprocess
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from alp_h10_atmosphere_snow import advance as h10
from alp_surface_energy import CI, Pack
from geo_obs_h11_hydraulic_skin import step as h11, skin
from geo_obs_h11_mass_exchange import COEFFICIENT, totals
from geo_obs_spatial_operator import canonical, sha
from geo_obs_wfj_mod import parse
from geo_obs_wfj_replay import forcing, units, FIRST_RECEIPT

ARTIFACT = 17337384514
ZIP_SHA = "eafd4e67507e4010fe64072119374785ea2e5d0176bf366a3b87bf610df902f0"
SOURCE_SHA = "cd22c6a1bf8d4c72e8671a54bef66d0255877c155c20cbe9fffa61cbbbeaa2e0"
RECEIPT_SHA = "a473fa362dd6b7c9c02ede567d068c9a0dc0d34c815e594c442429416158c38a"
LOCAL = timezone(timedelta(hours=1))
STEP = timedelta(minutes=30)
NEEDED = ("TA", "RH", "VW", "ISWR", "ILWR", "PSUM", "HS")


def source(archive=None):
    raw = Path(archive).read_bytes() if archive else subprocess.run(
        ["gh", "api", f"repos/bionic0x/meteoportinatx/actions/artifacts/{ARTIFACT}/zip"],
        capture_output=True, check=True, timeout=120).stdout
    if len(raw) != 9848350 or sha(raw) != ZIP_SHA:
        raise ValueError("archive identity")
    p = "geo-obs-wfj-followup/"
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(set(z.namelist())) != len(z.namelist()):
            raise ValueError("ZIP CRC/duplicates")
        for name, pin in (("receipt.json", RECEIPT_SHA), ("first-rejected-receipt.json", FIRST_RECEIPT)):
            d = json.loads(z.read(p+name))
            claimed = d.pop("sha256_receipt")
            if claimed != pin or sha(canonical(d)) != pin:
                raise ValueError("original receipt identity")
        b = z.read(p+"wfj_optimaldataset_v7.smet")
    if len(b) != 35666937 or sha(b) != SOURCE_SHA:
        raise ValueError("source identity")
    return b


def observations(raw):
    head, fields, rows = parse(raw)
    if fields[0] != "timestamp" or float(head["tz"].split(";")[0]) != 1 or "LYSI" not in fields:
        raise ValueError("source time/field")
    mul, off = units(head, fields)
    no = float(head["nodata"].split(";")[0])
    out = []
    for row in rows:
        t = datetime.fromisoformat(row[0])
        if t.tzinfo is not None or (out and t <= out[-1][0]):
            raise ValueError("time order")
        values = {}
        for i, k in enumerate(fields[1:], 1):
            v = float(row[i])
            values[k] = None if v == no or not math.isfinite(v) else v*mul[i]+off[i]
        out.append((t, values))
    return head, fields, out


def utc(t):
    return t.replace(tzinfo=LOCAL).astimezone(timezone.utc).isoformat()


def episodes(rows):
    """Runs of strictly positive source values; no assumed accumulation convention."""
    result = []
    active = []
    for i, (t, v) in enumerate(rows):
        if active and (t-rows[active[-1]][0] != STEP or v["LYSI"] is None or v["LYSI"] <= 0):
            result.append(active)
            active = []
        if v["LYSI"] is not None and v["LYSI"] > 0:
            active.append(i)
    if active:
        result.append(active)
    return result


def season(t):
    return t.year + (t.month >= 9)


def support_qc(rows, fields):
    l = [v["LYSI"] for _, v in rows]
    return {"records": len(rows), "cadences_seconds": dict(collections.Counter(
        str((b[0]-a[0]).total_seconds()) for a,b in zip(rows, rows[1:]))),
        "lysi_counts": {"missing": l.count(None), "negative": sum(x is not None and x<0 for x in l),
                        "zero": l.count(0), "positive": sum(x is not None and x>0 for x in l)},
        "field_availability": {k: sum(v[k] is not None for _,v in rows) for k in fields[1:]}}


def albedo(v):
    # Explicit daylight screening; never use the observed outcome to drive either model.
    sw, osw = v.get("ISWR"), v.get("OSWR")
    return osw/sw if sw is not None and osw is not None and sw >= 50 and 0 <= osw <= sw else None


def metric(pairs):
    if not pairs:
        return {"n": 0, "status": "UNKNOWN"}
    e = [p-o for p,o in pairs]
    return {"n":len(e), "bias":math.fsum(e)/len(e), "mae":math.fsum(map(abs,e))/len(e),
            "rmse":math.sqrt(math.fsum(x*x for x in e)/len(e)), "status":"DESCRIPTIVE_ONLY"}


def replay(rows, alt):
    # All windows initialized from HS and, only if available, exact same-label SWE_M.
    # Temperature and moisture are explicitly unobserved, hence conditional.
    first = rows[0][1]
    h = first["HS"]
    if h is None or not .1 <= h <= 5:
        return {"status":"INITIAL_HS_UNSUPPORTED"}
    observed_swe = first.get("SWE_M")
    use_swe = observed_swe is not None and 50*h <= observed_swe <= 600*h
    mass = observed_swe if use_swe else 300*h
    initial = [{"mass_kg_m2":mass*f, "depth_m":h*f,
                "conductivity_w_m_k":k, "enthalpy_j_m2":-mass*f*CI*5}
               for f,k in ((.25,.2),(.75,.3))]
    out = []
    for phase in (1., .5, 0.):
        layers = initial
        pack = Pack(mass, 0., mass*CI*5)
        runoff = []
        h11_status = h10_status = "COMPLETE"
        points = []
        for (_,a),(end,b) in zip(rows, rows[1:]):
            try:
                fa,fb = forcing(a,alt),forcing(b,alt)
                if b["PSUM"] < 0:
                    raise ValueError("negative precipitation")
            except (ValueError,TypeError):
                h11_status = h10_status = "FORCING_REJECTED"
                break
            for s in range(0,1800,60):
                f = (s+30)/1800
                met = {k:fa[k]+(fb[k]-fa[k])*f for k in fa}
                sw = a["ISWR"]+(b["ISWR"]-a["ISWR"])*f
                lw = a["ILWR"]+(b["ILWR"]-a["ILWR"])*f
                if min(sw,lw)<0 or max(sw,lw)>1600:
                    h11_status = h10_status = "FORCING_REJECTED"
                    break
                p = b["PSUM"]/30
                if h11_status=="COMPLETE":
                    x=h11(layers,met,sw,lw,p*phase,p*(1-phase),60)
                    h11_status=x["status"]
                    if h11_status=="COMPLETE":
                        layers=x["layers"]
                        runoff.append(x["runoff"])
                if h10_status=="COMPLETE":
                    if p>0 or pack.ice<=0 or pack.liquid>0:
                        h10_status="OUTSIDE_DRY_H10_DOMAIN"
                    else:
                        try:
                            pack,ledger=h10(pack,**met,transfer_coefficient=COEFFICIENT,
                                             sw=sw,lw=lw,albedo=.8,ground=0.,dt=60)
                            if pack.ice<=0 or pack.liquid>0 or ledger["melt_kg_m2"]>0:
                                h10_status="DRY_PHASE_BOUNDARY"
                        except ValueError:
                            h10_status="H10_REJECTED"
            obs_t=b.get("TSS")
            obs_t=obs_t-273.15 if obs_t is not None and 223.15<=obs_t<=278.15 else None
            obs_a=albedo(b)
            obs_s=b.get("SWE_M")
            obs_s=obs_s if obs_s is not None and obs_s>=0 else None
            sk=skin(layers,fb,b["ISWR"],b["ILWR"],60) if h11_status=="COMPLETE" else None
            h10_ok=h10_status=="COMPLETE"
            h11_ok=h11_status=="COMPLETE"
            points.append({"utc":utc(end), "lysi_raw":b["LYSI"],
                "surface_c":{"obs":obs_t,"h11":sk["skin_c"] if sk else None,
                             "h10":-pack.cold/(pack.ice*CI) if h10_ok else None,
                             "persistence":first["TSS"]-273.15 if first.get("TSS") is not None and 223.15<=first["TSS"]<=278.15 else None},
                "albedo":{"obs":obs_a,"h11":.8 if h11_ok else None,"h10":.8 if h10_ok else None,
                          "persistence":albedo(first)},
                "swe_mm":{"obs":obs_s,"h11":totals(layers)[0] if h11_ok and use_swe else None,
                          "h10":pack.ice+pack.liquid if h10_ok and use_swe else None,
                          "persistence":observed_swe if use_swe else None}})
        out.append({"phase_snow_fraction":phase,"h11_status":h11_status,"h10_status":h10_status,
                    "h11_runoff_conditional_mm":math.fsum(runoff),"points":points})
    return {"status":"CONDITIONAL_ONLY","initial_swe_observed_same_label_candidate":use_swe,
            "initial_swe_mm":mass,"initial_temperature_c_assumed":-5.,"scenarios":out}


def run(raw):
    notes=raw.split(b"[DATA]",1)[0].decode("utf-8-sig")
    if "Version: 7" not in notes or "time zone UTC+1" not in notes or "LYSI     : snow lysimeter, measured snowpack runoff (mm w.e.)" not in notes:
        raise ValueError("source semantic header")
    head, fields, rows=observations(raw)
    if len(rows)!=365664 or rows[0][0].isoformat(timespec="minutes")!="1996-09-01T01:00" or rows[-1][0].isoformat(timespec="minutes")!="2017-07-11T00:30":
        raise ValueError("source inventory")
    groups=episodes(rows)
    inv=[]
    selected={}
    # Predeclared rule: first positive run per hydrological year with six contiguous
    # half-hour intervals of forcing, starting 90 minutes before first positive label.
    # All failures before the first eligible window are recorded; no post-model filtering.
    rejected=collections.Counter()
    for g in groups:
        i=g[0]
        t=rows[i][0]
        year=season(t)
        inv.append({"first_positive_utc":utc(t),"last_positive_utc":utc(rows[g[-1]][0]),
                    "positive_samples":len(g),"header_normalized_peak":max(rows[j][1]["LYSI"] for j in g),
                    "header_normalized_sum_not_certified_interval_amount":math.fsum(rows[j][1]["LYSI"] for j in g)})
        if year in selected:
            continue
        w=rows[max(0,i-3):i+4]
        if len(w)!=7 or any(b[0]-a[0]!=STEP for a,b in zip(w,w[1:])) or any(
                any(v.get(k) is None for k in NEEDED) for _,v in w):
            rejected["window_missing_or_forcing_gap"]+=1
            continue
        selected[year]={"hydrological_year_end":year,"window_start_utc":utc(w[0][0]),
                        "window_end_utc":utc(w[-1][0]),"replay":replay(w,float(head["altitude"].split(";")[0]))}
    scores={}
    for phase in (1.,.5,0.):
        pp=[p for q in selected.values() for case in q["replay"].get("scenarios",[])
            if case["phase_snow_fraction"]==phase for p in case["points"]]
        for target in ("surface_c","albedo","swe_mm"):
            all_points=[p[target] for p in pp]
            common=[v for v in all_points if all(v[k] is not None for k in ("obs","h11","h10","persistence"))]
            scores[f"{phase}:{target}"]={"attempted":len(all_points),"observed":sum(v["obs"] is not None for v in all_points),
                "common":len(common),"h11_vs_obs_available":metric([(v["h11"],v["obs"]) for v in all_points if v["h11"] is not None and v["obs"] is not None]),
                "common_metrics":{k:metric([(v[k],v["obs"]) for v in common]) for k in ("h11","h10","persistence")}}
    return {"schema":"geo-obs-wfj-positive-conditional/0.1","source_sha256":sha(raw),"source_archive_sha256":ZIP_SHA,
            "source_field_notes":[line for line in notes.splitlines() if any(k in line for k in ("LYSI","SWE_M","TSS","OSWR","ISWR","units_"))],
            "support":support_qc(rows,fields),"lysimeter":"UTC+1 corrected; source mm w.e.; exact half-hour accumulation endpoints UNKNOWN",
            "episodes":inv,"selection_rejections":dict(rejected),"selected_windows":list(selected.values()),"scores":scores,
            "limitations":["Positive sample runs are event candidates, not independently certified accumulation intervals. Source raw sums are NOT scored drainage.",
                "SWE_M/TSS exact labels and unit-vector conversion only; sensor time/footprint must be independently certified before scoring skill.",
                "H10 is its frozen dry-only path, not a wet substitute; H11 constant albedo 0.8; observed albedo only a daylight diagnostic. Phase scenarios are not chosen post hoc.",
                "Outcome-selected historic episodes and assumed cold dry initial state are descriptive, not prospective or independent skill."],
            "operational":False,"physical_validation":False,"ledger_eligible":False}



def run_snow(raw):
    """Second protocol: retain the original inventory; require snow before replay."""
    head, fields, rows=observations(raw)
    if len(rows)!=365664 or sha(raw)!=SOURCE_SHA:
        raise ValueError("source inventory")
    def snow(v):
        return v.get("HS") is not None and .1<=v["HS"]<=5
    def valid(v):
        return snow(v) and all(v.get(k) is not None for k in NEEDED) and (
            223.15<=v["TA"]<=313.15 and 0<v["RH"]<=1 and 0<=v["VW"]<=80
            and 0<=v["ISWR"]<=1600 and 0<=v["ILWR"]<=1600 and v["PSUM"]>=0)
    mask=[(t,{"LYSI":v["LYSI"] if snow(v) else None}) for t,v in rows]
    groups=episodes(mask)
    selected={}
    rejected=collections.Counter()
    eligible=collections.Counter()
    for g in groups:
        i=g[0]
        t=rows[i][0]
        y=season(t)
        regime="MAR_JUL" if 3<=t.month<=7 else "REST"
        w=rows[max(0,i-3):i+4]
        if len(w)!=7 or any(b[0]-a[0]!=STEP for a,b in zip(w,w[1:])) or not all(valid(v) for _,v in w):
            rejected["window_snow_or_forcing_support"]+=1
            continue
        key=(y,regime)
        eligible[key]+=1
        if key in selected:
            continue
        selected[key]={"hydrological_year_end":y,"calendar_regime":regime,
                       "window_start_utc":utc(w[0][0]),"window_end_utc":utc(w[-1][0]),
                       "observed_endpoints":{"surface_c":sum(v.get("TSS") is not None and 223.15<=v["TSS"]<=278.15 for _,v in w[1:]),
                       "albedo":sum(albedo(v) is not None for _,v in w[1:]),"swe_mm":0},
                       "replay":replay(w,float(head["altitude"].split(";")[0]))}
    scores={}
    for phase in (1.,.5,0.):
        for target in ("surface_c","albedo","swe_mm"):
            common=[]
            available=[]
            common_windows=0
            status=collections.Counter()
            for q in selected.values():
                for case in q["replay"].get("scenarios",[]):
                    if case["phase_snow_fraction"]!=phase:
                        continue
                    status["H11:"+case["h11_status"]]+=1
                    status["H10:"+case["h10_status"]]+=1
                    # Manual SWE is nominal biweekly, not an instantaneous endpoint.
                    pp=[p[target] for p in case["points"]] if target!="swe_mm" else []
                    cc=[v for v in pp if all(v[k] is not None for k in ("obs","h11","h10","persistence"))]
                    common.extend(cc)
                    common_windows+=bool(cc)
                    available.extend((v["h11"],v["obs"]) for v in pp if v["h11"] is not None and v["obs"] is not None)
            scores[f"{phase}:{target}"]={"planned":6*len(selected),"observed":sum(q["observed_endpoints"][target] for q in selected.values()),
                "common":len(common),"common_windows":common_windows,"statuses":dict(status),
                "h11_vs_obs_available":metric(available),
                "common_metrics":{k:metric([(v[k],v["obs"]) for v in common]) for k in ("h11","h10","persistence")}}
    swe=[(t,v) for t,v in rows if v.get("SWE_M") is not None]
    gaps=sorted((b[0]-a[0]).total_seconds()/3600 for a,b in zip(swe,swe[1:]))
    return {"schema":"geo-obs-wfj-positive-snow-conditional/0.2","source_sha256":sha(raw),"source_archive_sha256":ZIP_SHA,
            "source_receipt_sha256":RECEIPT_SHA,"support":support_qc(rows,fields),
            "positive_with_snow":sum(map(len,groups)),"snow_positive_runs":len(groups),
            "eligible_windows":sum(eligible.values()),"selection_rejections":dict(rejected),
            "selected_windows":list(selected.values()),"scores":scores,
            "swe_support":{"nominal_records":len(swe),"all_local_noon":all(t.hour==12 and t.minute==0 for t,_ in swe),
                "automatic_hs_same_label":sum(v.get("HS") is not None for _,v in swe),
                "manual_hs_same_label":sum(v.get("HS_M") is not None for _,v in swe),
                "minimum_gap_hours":gaps[0],"median_gap_hours":gaps[len(gaps)//2],
                "adjacent_pairs_le_72h":sum(g<=72 for g in gaps),"adjacent_pairs_le_3h":sum(g<=3 for g in gaps)},
            "selection":"first eligible positive-with-snow run per hydrological year and calendar stratum MAR_JUL or REST; all seven HS >=0.1 m and forcing domain; pre-model screening",
            "limitations":["Second exploratory protocol, not independent validation. No scoring LYSI before interval/footprint certification.",
                "SWE_M nominal local noon biweekly manual rescaled; no instantaneous comparison admitted.",
                "H11 fixed albedo, conditional cold dry initial state, H10 frozen dry domain; phase scenarios not independent."],
            "operational":False,"physical_validation":False,"ledger_eligible":False}


def self_test():
    t=datetime(2016,1,1)
    rows=[(t+i*STEP,{"LYSI":x}) for i,x in enumerate((0.,1.,2.,None,1.,-1.,1.))]
    assert episodes(rows)==[[1,2],[4],[6]]
    assert utc(t).startswith("2015-12-31T23:00")
    assert albedo({"ISWR":100,"OSWR":80})==.8
    assert albedo({"ISWR":0,"OSWR":0}) is None
    assert metric([])["status"]=="UNKNOWN"


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--archive")
    p.add_argument("--out",type=Path)
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--snow-present",action="store_true")
    a=p.parse_args()
    if a.self_test:
        self_test()
        return
    if not a.out:
        p.error("--out required")
    d=(run_snow if a.snow_present else run)(source(a.archive))
    d["sha256_receipt"]=sha(canonical(d))
    with a.out.open("x") as f:
        json.dump(d,f,allow_nan=False)
        f.write("\n")
    print("WFJ positive episodes",d.get("snow_positive_runs",len(d.get("episodes",[]))), "support",d["support"],
          "windows",len(d["selected_windows"]), "scores",d["scores"])
if __name__=="__main__":
    main()
