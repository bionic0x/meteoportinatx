#!/usr/bin/env python3
"""Tilted-plane isotropic sky visibility and paired archived shortwave sensitivity."""
import argparse
import json
import math
import statistics
import zipfile
from datetime import timedelta
from pathlib import Path

from alp_microclimate import finite, utc
from geo05_grandvalira_native_coverage import verify_plan, sha
from geo05_grandvalira_forcing import forcing
from geo05_grandvalira_solar import relief, transpose
from geo05_grandvalira_shadow import solar_terms, horizon_at, RADII, METHODS, EXPECTED_AZ, GROUND

BEAMS=(0.,.5,1.)


def elevation_integral(a,b,h):
    """Integral of positive incidence times cos(elevation) above horizon, to zenith."""
    lo=math.radians(h)
    if b<0:
        lo=max(lo,math.atan2(-b,a))
    return max(0.,a*.5*math.cos(lo)**2+b*(math.pi/4-lo/2-math.sin(2*lo)/4))


def tilted_view(slope, aspect, angles, method="linear", step=2.5):
    """Normalized isotropic sky factor relative to horizontal unobstructed irradiance."""
    if not finite(slope) or not 0<=slope<=90 or not finite(aspect) or not 0<=aspect<=360:
        raise ValueError("Invalid slope/aspect")
    if len(angles)!=72 or any(x is not None and (not finite(x) or not 0<=x<=90) for x in angles):
        raise ValueError("Invalid horizon")
    if method not in METHODS or not finite(step) or step<=0 or 360/step!=int(360/step):
        raise ValueError("Invalid quadrature")
    if any(x is None for x in angles):
        return None
    beta=math.radians(slope)
    a=math.cos(beta)
    full=visible=0.
    for i in range(int(360/step)):
        az=(i+.5)*step
        b=math.sin(beta)*math.cos(math.radians(az-aspect))
        h=horizon_at(angles,az,method)
        full+=elevation_integral(a,b,0)
        visible+=elevation_integral(a,b,h)
    # Normalize numerical azimuth integration to exact unobstructed tilted factor.
    open_view=(1+a)/2
    if not full>0 or visible>full+1e-10:
        raise ValueError("Invalid sky integration")
    return open_view*min(1.,visible/full)


def paired(ghi,slope,terms,beam,views):
    """Common support: baseline, direct-only shade, direct + diffuse obstruction."""
    h,base,shaded=terms
    u=transpose(ghi,slope,(h,base),beam,GROUND)
    if u is None or any(v is None for v in shaded.values()) or any(v is None for v in views.values()):
        return None
    sky=(1+math.cos(math.radians(slope)))/2
    out={"unshadowed":u}
    for key,v in shaded.items():
        direct=transpose(ghi,slope,(h,v),beam,GROUND)
        corrected=direct-ghi*(1-beam)*(sky-views[key])
        if not -1e-8<=corrected<=direct+1e-8 or direct>u+1e-8:
            raise ValueError("Invalid radiation correction")
        out[key+"_direct"]=direct
        out[key+"_direct_diffuse"]=max(0.,corrected)
    return out


def evaluate(forcing_zip, thermal_zip, horizon_zip, terrain):
    with zipfile.ZipFile(forcing_zip) as nz,zipfile.ZipFile(thermal_zip) as tz,zipfile.ZipFile(horizon_zip) as hz:
        if any(z.testzip() is not None for z in (nz,tz,hz)):
            raise ValueError("CRC mismatch")
        rec=json.loads(nz.read("receipt.json"))
        raw=tz.read("thermal-plan.json")
        groups=verify_plan(raw,rec)
        assets=[s for ss in groups.values() for s in ss if s["kind"]=="cannon"]
        if len(assets)!=573:
            raise ValueError("Unexpected cannon inventory")
        terrain_sha=relief(terrain,assets)
        horizons=json.loads(hz.read("horizons.json"))
        if horizons["source_sha256"]["terrain"]!=terrain_sha or horizons["azimuth_deg"]!=EXPECTED_AZ or horizons["radii_m"]!=list(RADII):
            raise ValueError("Horizon provenance mismatch")
        hr={s["osm_id"]:s for s in horizons["assets"]}
        if len(hr)!=len(horizons["assets"]) or set(hr)!={s["osm_id"] for s in assets}:
            raise ValueError("Horizon inventory mismatch")
        keys=[f"{r}_{m}" for r in RADII for m in METHODS]
        views={}
        records=[]
        for s in assets:
            row=hr[s["osm_id"]]
            if any(abs(s[k]-row[k])>1e-7 for k in ("lat","lon")) or abs(s["z_m"]-row["archived_relief_z_m"])>1e-7:
                raise ValueError("Horizon coordinate mismatch")
            a,b=(row["radii"][str(r)]["horizon_deg"] for r in RADII)
            if any(finite(x) and finite(y) and x>y+1e-9 for x,y in zip(a,b)):
                raise ValueError("Radius monotonicity failed")
            v={f"{r}_{m}":tilted_view(s["slope"],s["aspect"],row["radii"][str(r)]["horizon_deg"],m)
                for r in RADII for m in METHODS}
            fine=tilted_view(s["slope"],s["aspect"],b,"linear",1.25)
            views[s["id"]]=v
            sky=(1+math.cos(math.radians(s["slope"])))/2
            records.append({"osm_id":s["osm_id"],"slope_deg":s["slope"],"aspect_deg":s["aspect"],
                            "open_tilted_view":sky,"visible_view":v,"10km_linear_1p25deg":fine})
        sky_summary={}
        for k in keys:
            vals=[x["visible_view"][k] for x in records if x["visible_view"][k] is not None]
            loss=[1-x["visible_view"][k]/x["open_tilted_view"] for x in records if x["visible_view"][k] is not None]
            sky_summary[k]={"known_assets":len(vals),"min_view":min(vals,default=None),
                            "median_view":statistics.median(vals) if vals else None,
                            "median_relative_diffuse_loss":statistics.median(loss) if loss else None,
                            "max_relative_diffuse_loss":max(loss,default=None)}
        diffs=[abs(x["10km_linear_1p25deg"]-x["visible_view"]["10000_linear"]) for x in records
               if x["10km_linear_1p25deg"] is not None and x["visible_view"]["10000_linear"] is not None]
        times=[utc(rec["start_utc"])+timedelta(hours=i) for i in range(rec["hours"])]
        geo={s["id"]:[solar_terms(s,t,hr[s["osm_id"]]["radii"]) for t in times] for s in assets}
        output_keys=["unshadowed"]+[k+suffix for k in keys for suffix in ("_direct","_direct_diffuse")]
        out={"schema":"geo05-grandvalira-tilted-sky/1","operational":False,
             "source_sha256":{"forcing":sha(forcing_zip.read_bytes()),"thermal":sha(thermal_zip.read_bytes()),
             "horizons":sha(horizon_zip.read_bytes()),"plan":sha(raw),"terrain":terrain_sha},
             "start_utc":rec["start_utc"],"hours":len(times),"cannons":len(assets),"ground_albedo":GROUND,
             "geometry":{"summary":sky_summary,"quadrature_2p5_vs_1p25_max_abs":max(diffs,default=None),"assets":records},
             "models":{},"longwave":None,"actual_melt":None,
             "limitations":["Isotropic diffuse sky only; circumsolar and horizon brightening not modeled",
               "Ground-reflected term unchanged, no terrain multiple scattering or actual snow albedo",
               "Hypothetical direct fractions, common support within each fraction, diagnostic sample sums only",
               "No measured local irradiance, snow energy balance or operational use"]}
        for model,m in rec["models"].items():
            stats={str(b):{"known":0,"positive_ghi_known":0,"sample_energy_sum_mj_m2":{k:0. for k in output_keys}} for b in BEAMS}
            for cell,ss in groups.items():
                c=m["cells"].get(cell,{})
                if "response_sha256" not in c:
                    continue
                payload=nz.read(f"{model}-{cell.replace(':','-')}.json")
                if sha(payload)!=c["response_sha256"]:
                    raise ValueError("Response digest mismatch")
                row=json.loads(payload)
                if row.get("utc_offset_seconds")!=0:
                    raise ValueError("Non UTC response")
                axis=[utc(t) for t in row["hourly"]["time"]]
                if axis!=sorted(set(axis)):
                    raise ValueError("Invalid time axis")
                idx={t:i for i,t in enumerate(axis)}
                for j,t in enumerate(times):
                    if t not in idx:
                        continue
                    ghi=forcing(row,model,"shortwave_radiation",idx[t])
                    for s in ss:
                        if s["kind"]!="cannon":
                            continue
                        for b in BEAMS:
                            p=paired(ghi,s["slope"],geo[s["id"]][j],b,views[s["id"]])
                            if p is None:
                                continue
                            acc=stats[str(b)]
                            acc["known"]+=1
                            acc["positive_ghi_known"]+=int(ghi>0)
                            for k,v in p.items():
                                acc["sample_energy_sum_mj_m2"][k]+=v*.0036
            for acc in stats.values():
                energy=acc["sample_energy_sum_mj_m2"]
                u=energy["unshadowed"]
                acc["relative_reduction"]={k:1-energy[k]/u if u>0 else None for k in output_keys[1:]}
                if not acc["known"]:
                    acc["sample_energy_sum_mj_m2"]=None
            out["models"][model]={"expected_cannon_hours":len(assets)*len(times),"beam_scenarios":stats}
        return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("forcing-zip","thermal-zip","horizon-zip","terrain","out"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    d=evaluate(a.forcing_zip,a.thermal_zip,a.horizon_zip,a.terrain)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({"geometry":{k:v for k,v in d["geometry"].items() if k!="assets"},"models":d["models"]}))


if __name__=="__main__":
    main()
