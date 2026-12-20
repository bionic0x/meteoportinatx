#!/usr/bin/env python3
"""Frozen strict SNO replay vs explicit nocturnal radiometer-zero hypothesis; nominal sensor support."""
import argparse,csv,io,json,math,subprocess,zipfile
from datetime import datetime
from pathlib import Path
import geo_obs_wfj_sno_initializer as s
from geo_obs_spatial_operator import canonical,sha

ART=17358872873
ZIP="9f9bfd2e545e1a06fcfede6121f56d7b0ea3405e4b41d06c780474c6c5c9a5d3"
RECEIPT="f30ff4befd1e2c4938ca84612fa2347255b85e6d3965a43dea85eb858974ed09"

def frozen(path=None):
    raw=Path(path).read_bytes() if path else subprocess.run(
        ["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],
        check=True,capture_output=True,timeout=90).stdout
    if len(raw)!=13503 or sha(raw)!=ZIP:raise ValueError("strict archive identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(set(z.namelist()))!=len(z.namelist()):raise ValueError("CRC")
        d=json.loads(z.read("wfj-sno-initializer-shadow.json"))
    h=d.pop("sha256_receipt")
    if h!=RECEIPT or sha(canonical(d))!=h:raise ValueError("strict receipt")
    return d

def sun(t):
    # NOAA fractional-year approximation, geometric solar centre (no terrain/refraction).
    # WFJ v7 fixed UTC+1 local civil label; never use time zone of machine.
    gamma=2*math.pi/365*(t.timetuple().tm_yday-1+(t.hour+t.minute/60-12)/24)
    eq=229.18*(.000075+.001868*math.cos(gamma)-.032077*math.sin(gamma)-.014615*math.cos(2*gamma)-.040849*math.sin(2*gamma))
    dec=.006918-.399912*math.cos(gamma)+.070257*math.sin(gamma)-.006758*math.cos(2*gamma)+.000907*math.sin(2*gamma)-.002697*math.cos(3*gamma)+.00148*math.sin(3*gamma)
    ha=math.radians((60*t.hour+t.minute+eq+4*9.80934-60)/4-180)
    lat=math.radians(46.82962)
    return math.degrees(math.asin(math.sin(lat)*math.sin(dec)+math.cos(lat)*math.cos(dec)*math.cos(ha)))

def night_copy(seq):
    out=[];audit=[]
    for t,v in seq:
        v=dict(v);sw=v.get("ISWR");osw=v.get("OSWR")
        if sw is not None and sw<0:
            elev=sun(t)
            q={"utc":s.utc(t),"raw_iswr_w_m2":sw,"raw_oswr_w_m2":osw,"solar_centre_deg_approx":elev,"applied":False}
            # Retrospective sensitivity after inspecting raw negative values; not an instrument correction.
            if -2<=sw<0 and osw is not None and -2<=osw<=0 and elev<0:
                v["ISWR"]=0.;q["applied"]=True
            audit.append(q)
        out.append((t,v))
    return out,audit

def support(rows,files,archive):
    idx=dict(rows)
    def data(name):
        for line in files[name].decode("utf-8-sig").splitlines()[1:]:
            a=line.split()
            if a:yield datetime.strptime(a[0],"%Y-%m-%d-%H-%M"),[float(x) for x in a[1:]]
    levels={str(h):{"finite":0,"nominal_hs_support":0,"outside_hs":0,"missing_hs":0} for h in range(0,101,20)}
    for t,vals in data("data/SnowTemperature/Tsnow_WFJ_20170301-20170415.txt"):
        hs=idx.get(t,{}).get("HS")
        for h,x in zip(range(0,101,20),vals):
            if not math.isfinite(x):continue
            q=levels[str(h)];q["finite"]+=1
            q["missing_hs" if hs is None else "nominal_hs_support" if hs>=h/100 else "outside_hs"]+=1
    front={"finite":0,"nominal_matches":0,"off_grid_or_missing_hs":[],"above_automatic_hs":[]}
    for t,vals in data("data/WaterFront/WaterFrontHeight_WFJ_20170304-20170408.txt"):
        x=vals[0]
        if not math.isfinite(x):continue
        front["finite"]+=1;hs=idx.get(t,{}).get("HS")
        row={"source_label":t.isoformat(),"front_m":x/100,"automatic_hs_m":hs}
        if hs is None:front["off_grid_or_missing_hs"].append(row)
        else:
            front["nominal_matches"]+=1
            if x/100>hs:front["above_automatic_hs"].append(row)
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        raw=z.read("wfj-complementary-originals/gps/002-gps-derived_snow_properties.csv")
    gps=[]
    for q in csv.DictReader(io.StringIO(raw.decode("latin1")),delimiter=";"):
        if q["Date (dd.mm.yyyy)"] in ("03.01.2017","04.01.2017"):
            gps.append(q)
    if len(gps)!=2:raise ValueError("GPS dates")
    return {"thermistors_nominal_label_geometry":levels,"gpr_nominal_label_geometry":front,"gps_nominal_daily_labels":gps,
        "clock":"UNKNOWN for thermistor/GPR; matching literal labels is only inventory, not certified temporal alignment.",
        "gps":"Daily GPS average vs pillow/scale nominal morning sample; no instantaneous comparison at SNO initialization or endpoint."}

def exact_forcing(v,alt):
    q=s.forcing(v,alt)
    if v["RH"]==1.:
        if abs(q["dewpoint_c"]-q["air_c"])>1e-12:
            raise ValueError("saturated inversion outside roundoff tolerance")
        q["dewpoint_c"]=q["air_c"]
    return q

def run(raw,files,archive,prior):
    layers,_,_=s.parse_sno(files[s.SNO])
    _,_,rows=s.observations(raw);idx={t:i for i,(t,_) in enumerate(rows)}
    i=idx[s.START];seq=rows[i:i+49];new,changes=night_copy(seq)
    if not changes:raise ValueError("no negative shortwave labels")
    results=[]
    for old in prior["replays"]:
        dt,phase=old["dt_seconds"],old["phase_snow_fraction"]
        q=s.replay(new,layers,dt,phase,forcing_fn=exact_forcing)
        # Compare prefix on strict admitted support only. No replacement of strict output.
        a={x["utc"]:x for x in old["points"]};pairs=[];new_pairs=[]
        for x in q["points"]:
            if x["skin_c"] is None or x["obs_tss_c"] is None:continue
            new_pairs.append((x["skin_c"],x["obs_tss_c"]))
            if x["utc"] in a and a[x["utc"]]["skin_c"] is not None:pairs.append((x["skin_c"],a[x["utc"]]["skin_c"]))
        first=seq[0][1]["TSS"]-273.15
        results.append({"strict_status":old["status"],"strict_elapsed_seconds":old["elapsed_seconds"],
            "new":q,"common_prefix_skin_difference":s.metric(pairs),
            "new_nominal_tss":s.metric(new_pairs),"new_nominal_persistence":s.metric([(first,o) for _,o in new_pairs])})
    return {"schema":"geo-obs-wfj-sno-nocturnal-shadow/0.1","strict_receipt_sha256":RECEIPT,
        "source_sha256":sha(raw),"changed_label_audit":changes,"saturated_endpoint_roundoff":[{"utc":s.utc(t),"raw_td_c":s.forcing(v,2540.)["dewpoint_c"],"air_c":s.forcing(v,2540.)["air_c"]} for t,v in seq if v["RH"]==1.],"results":results,
        "instrument_support":support(rows,files,archive),
        "limitations":["Retrospective sensitivity: negative ISWR in [-2,0), negative/nonpositive OSWR in [-2,0], geometric sun below horizon. Threshold chosen after inspection; no sensor calibration or operational QC.",
            "Unchanged raw source and strict receipt; no daylight correction, missing values or other QC relaxation. At RH=1 use exact dewpoint=air temperature only if inversion agrees within 1e-12 C; no RH clipping.",
            "Nominal instrument geometry only; no clock certification or physical forecast skill."],
        "operational":False,"physical_validation":False,"ledger_eligible":False}

def self_test():
    assert sun(datetime(2017,1,3,12))>0 and sun(datetime(2017,1,3,0))<0
    v={"ISWR":-1.,"OSWR":-1.}
    out,changes=night_copy([(datetime(2017,1,3,0),v),(datetime(2017,1,3,12),v)])
    assert v["ISWR"]==-1 and out[0][1]["ISWR"]==0 and out[1][1]["ISWR"]==-1 and len(changes)==2
    q=exact_forcing({"TA":264.95,"RH":1.,"VW":1.},2540.)
    assert q["dewpoint_c"]==q["air_c"]

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path);p.add_argument("--archive")
    p.add_argument("--instruments");p.add_argument("--strict");p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    if not a.out:p.error("--out required")
    archive,files=s.original(a.instruments)
    d=run(s.source(a.archive),files,archive,frozen(a.strict));d["sha256_receipt"]=sha(canonical(d))
    with a.out.open("x") as f:json.dump(d,f,allow_nan=False);f.write("\n")
    print("WFJ nocturnal labels",d["changed_label_audit"])
    print("WFJ nominal instrument support",d["instrument_support"])
    for q in d["results"]:print("WFJ nocturnal replay",{k:v for k,v in q.items() if k!="new"}, {k:v for k,v in q["new"].items() if k not in ("points","last_completed_state")})
    print("WFJ nocturnal receipt",d["sha256_receipt"])
if __name__=="__main__":main()
