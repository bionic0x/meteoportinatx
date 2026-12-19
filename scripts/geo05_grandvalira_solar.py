#!/usr/bin/env python3
"""Archived same-response Sx/TPI and solar sensitivity; no actual snow energy balance."""
import argparse
import csv
import hashlib
import json
import math
import statistics
import zipfile
from collections import Counter
from datetime import timedelta
from pathlib import Path

from alp_microclimate import interpolate, finite, utc, wet_bulb_psychro
from geo05_grandvalira_native_coverage import verify_plan, sha, sample_column
from geo05_grandvalira_forcing import forcing
from geo05_microclima import factor_viento, enfriamiento_micro, sol_bajo

FRACTIONS = (0., .5, 1.)  # hypothetical direct-horizontal fraction of GHI
ALBEDOS = (.3, .8)  # hypothetical surrounding ground reflectance only
CSV_BLOB = "9697ba1f1ec7fd827e23e1fe4fc6991870b524b1"


def solar_geometry(lat, lon, end, slope, aspect):
    """Integrate preceding hour at 5-min midpoints; no terrain horizon or refraction."""
    phi,beta,az = map(math.radians,(lat,slope,aspect))
    horizontal=tilted=0.
    for i in range(12):
        t=end-timedelta(minutes=57.5-5*i)
        day=t.timetuple().tm_yday
        g=2*math.pi/365*(day-1+(t.hour+t.minute/60-12)/24)
        eq=229.18*(.000075+.001868*math.cos(g)-.032077*math.sin(g)-.014615*math.cos(2*g)-.040849*math.sin(2*g))
        dec=.006918-.399912*math.cos(g)+.070257*math.sin(g)-.006758*math.cos(2*g)+.000907*math.sin(2*g)-.002697*math.cos(3*g)+.00148*math.sin(3*g)
        h=math.radians((t.hour*60+t.minute+t.second/60+eq+4*lon)/4-180)
        east=-math.cos(dec)*math.sin(h)
        north=math.cos(phi)*math.sin(dec)-math.sin(phi)*math.cos(dec)*math.cos(h)
        up=math.sin(phi)*math.sin(dec)+math.cos(phi)*math.cos(dec)*math.cos(h)
        if up>0:
            horizontal+=up
            tilted+=max(0.,up*math.cos(beta)+math.sin(beta)*(north*math.cos(az)+east*math.sin(az)))
    return horizontal/12,tilted/12


def transpose(ghi, slope, geometry, beam, ground_albedo):
    """Hypothetical isotropic diffuse + beam projection + ground reflection."""
    if not finite(ghi) or ghi<0:
        return None
    h,t=geometry
    if ghi==0:
        return 0.
    if h<=0:  # positive solar flux in geometric night: unsupported
        return None
    if beam and h<.05:  # low-sun guard, explicit design choice
        return None
    # Reject a beam scenario incompatible with conservative extraterrestrial DNI ceiling.
    if beam and ghi*beam/h>1415:
        return None
    c=math.cos(math.radians(slope))
    return ghi*((beam*t/h if beam else 0.)+(1-beam)*(1+c)/2+ground_albedo*(1-c)/2)


def relief(path, assets):
    raw=path.read_bytes()
    blob=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
    if blob!=CSV_BLOB:
        raise ValueError("Frozen terrain CSV changed")
    rows=list(csv.DictReader(raw.decode("utf-8").splitlines()))
    by={r["osm_id"]:r for r in rows}
    if len(rows)!=len(by) or set(by)!={s["osm_id"] for s in assets}:
        raise ValueError("Terrain inventory mismatch")
    for s in assets:
        r=by[s["osm_id"]]
        for k,v in (("lon","lon"),("lat","lat"),("dem_z","z_m")):
            if abs(float(r[k])-s[v])>1e-7:
                raise ValueError("Terrain coordinate mismatch")
        slope,aspect=float(r["dem_pendiente"]),float(r["dem_orientacion"])
        if not (0<=slope<=90 and 0<=aspect<=360):
            raise ValueError("Invalid terrain slope/aspect")
        s.update(slope=slope,aspect=aspect)
    return sha(raw)


def apply_sx(v,s,w,d,t):
    f,flag=factor_viento(s["sx"],d)
    if flag or w is None or v is None:
        return None
    def tw(speed):
        cooling=enfriamiento_micro(1.,s["tpi"],speed,sol_bajo(s["lat"],s["lon"],t.isoformat()))
        temp=v["t_c"]-cooling
        return wet_bulb_psychro(temp,min(temp,v["td_c"]),v["p_hpa"])
    return tw(w),tw(w*f)


def evaluate(forcing_zip, thermal_zip, terrain):
    with zipfile.ZipFile(forcing_zip) as nz,zipfile.ZipFile(thermal_zip) as tz:
        if nz.testzip() is not None or tz.testzip() is not None:
            raise ValueError("CRC mismatch")
        receipt=json.loads(nz.read("receipt.json"))
        raw=tz.read("thermal-plan.json")
        groups=verify_plan(raw,receipt)
        assets=[s for ss in groups.values() for s in ss if s["kind"]=="cannon"]
        if len(assets)!=573:
            raise ValueError("Frozen cannon count")
        terrain_sha=relief(terrain,assets)
        times=[utc(receipt["start_utc"])+timedelta(hours=i) for i in range(receipt["hours"])]
        geometries={s["id"]:[solar_geometry(s["lat"],s["lon"],t,s["slope"],s["aspect"]) for t in times] for s in assets}
        keys=[(b,a) for b in FRACTIONS for a in ALBEDOS]
        out={"source_sha256":{"forcing":sha(forcing_zip.read_bytes()),"thermal":sha(thermal_zip.read_bytes()),
             "plan":sha(raw),"terrain":terrain_sha},"start_utc":receipt["start_utc"],"hours":len(times),
             "operational":False,"models":{},"longwave":None,"actual_melt":None,
             "method":"Uncalibrated Sx/TPI; preceding-hour solar geometry, hypothetical beam and ground reflection; no terrain shadow, no longwave or snow state"}
        for model,rec in receipt["models"].items():
            counts=Counter()
            scenarios={k:{"known":0,"horizontal_mj_m2_sum":0.,"tilted_mj_m2_sum":0.} for k in keys}
            for cell,ss in groups.items():
                c=rec["cells"].get(cell,{})
                if "response_sha256" not in c:
                    continue
                payload=nz.read(f"{model}-{cell.replace(':','-')}.json")
                if sha(payload)!=c["response_sha256"]:
                    raise ValueError("Response hash mismatch")
                row=json.loads(payload)
                if row.get("utc_offset_seconds")!=0:
                    raise ValueError("Non UTC response")
                axis=[utc(t) for t in row["hourly"]["time"]]
                if axis!=sorted(set(axis)):
                    raise ValueError("Invalid source axis")
                idx={t:i for i,t in enumerate(axis)}
                for j,t in enumerate(times):
                    if t not in idx:
                        continue
                    i=idx[t]
                    pts=sample_column(row,model,i)
                    ghi=forcing(row,model,"shortwave_radiation",i)
                    w=forcing(row,model,"wind_speed_10m",i)
                    d=forcing(row,model,"wind_direction_10m",i)
                    for s in ss:
                        if s["kind"]!="cannon":
                            continue
                        # Radiation sensitivity is separately supported, even if Tw is missing.
                        if ghi is not None:
                            counts["horizontal_radiation_known"]+=1
                            geo=geometries[s["id"]][j]
                            for k,acc in scenarios.items():
                                sw=transpose(ghi,s["slope"],geo,*k)
                                if sw is not None:
                                    acc["known"]+=1
                                    acc["horizontal_mj_m2_sum"]+=ghi*.0036
                                    acc["tilted_mj_m2_sum"]+=sw*.0036
                        v=interpolate(pts,s["z_m"]+2)
                        if v is None or not finite(v["tw_c"]):
                            continue
                        counts["tw_known"]+=1
                        if w is not None and d is not None and ghi is not None:
                            counts["tw_wind_solar_known"]+=1
                        pair=apply_sx(v,s,w,d,t)
                        if pair is None:
                            continue
                        counts["sx_known"]+=1
                        for k in (-2,-4):
                            counts[f"added_cold_hours_{k}"]+=int(pair[1]<=k<v["tw_c"])
                            counts[f"sx_class_changes_{k}"]+=int((pair[0]<=k)!=(pair[1]<=k))
            for acc in scenarios.values():
                if not acc["known"]:
                    acc["horizontal_mj_m2_sum"]=acc["tilted_mj_m2_sum"]=None
                acc["ratio_on_own_support"]=(acc["tilted_mj_m2_sum"]/acc["horizontal_mj_m2_sum"]
                    if acc["horizontal_mj_m2_sum"] else None)
            out["models"][model]={"expected_cannon_hours":len(assets)*len(times),
                "coverage":dict(counts),"solar_scenarios":{f"beam_{k[0]}_ground_{k[1]}":v for k,v in scenarios.items()}}
        return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("forcing-zip","thermal-zip","terrain","out"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    result=evaluate(a.forcing_zip,a.thermal_zip,a.terrain)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v["coverage"] for k,v in result["models"].items()}))


if __name__=="__main__":
    main()
