"""Bounded native NOAA GFS surface pilot, independent of Open-Meteo and operational ALP."""
from datetime import datetime, timedelta, timezone
import json
import math
import os
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from alp_operate import put, quota_gate
from archive_store import GDriveStore

# Match the archived RC4 GFS cycle. Three explicit 3-hour samples, NOT hourly means.
CYCLE = datetime(2026, 12, 19, 6, tzinfo=timezone.utc)
LEADS = (12, 15, 18)
LIMIT = 1_000_000
URL = "https://nomads.ncep.noaa.gov/cgi-bin/filter_gfs_0p25.pl"
STATIONS = {"DP": (42.38603, 1.86639),
            "Z3": (42.46605, 1.7785),
            "Z9": (42.29265, 1.71498)}
GRID = {(lat/4, lon/4) for lat in range(168,173) for lon in range(4,11)}
FIELDS = {
    (0,0,0,"heightAboveGround",2): ("temperature_k","K"),
    (0,1,1,"heightAboveGround",2): ("relative_humidity_pct","%"),
    (0,3,0,"surface",0): ("surface_pressure_pa","Pa"),
    (0,3,5,"surface",0): ("geopotential_height_gpm","gpm"),
    (0,2,2,"heightAboveGround",10): ("u10_ms","m s**-1"),
    (0,2,3,"heightAboveGround",10): ("v10_ms","m s**-1"),
}


def request_url(lead):
    if lead not in LEADS:
        raise ValueError("outside fixed pilot")
    q = {"dir": "/gfs.20261219/06/atmos",
         "file": f"gfs.t06z.pgrb2.0p25.f{lead:03}",
         "subregion": "", "leftlon": 1, "rightlon": 2.5,
         "bottomlat": 42, "toplat": 43,
         "lev_surface": "on", "lev_2_m_above_ground": "on",
         "lev_10_m_above_ground": "on"}
    q.update({"var_"+v:"on" for v in ("TMP","RH","PRES","HGT","UGRD","VGRD")})
    return URL + "?" + urlencode(q)


def get(url):
    with urlopen(Request(url, headers={"User-Agent":"MeteoPortinatx-GFS025-research/0.1"}), timeout=40) as r:
        raw = r.read(LIMIT+1)
    if not raw or len(raw)>LIMIT:
        raise ValueError("empty or oversized response")
    return raw


def decode(raw, lead):
    import eccodes as e
    if not raw.startswith(b"GRIB") or not raw.endswith(b"7777"):
        raise ValueError("not a complete GRIB response")
    expected = (CYCLE + timedelta(hours=lead))
    values, meta, extras = {}, {}, []
    # Decode each message using its exact GRIB length; no silently ignored trailing bytes.
    cursor = 0
    while cursor < len(raw):
        if raw[cursor:cursor+4] != b"GRIB" or raw[cursor+7] != 2:
            raise ValueError("non-GRIB2 message")
        length = int.from_bytes(raw[cursor+8:cursor+16],"big")
        message = raw[cursor:cursor+length]
        if length<20 or len(message)!=length or not message.endswith(b"7777"):
            raise ValueError("truncated GRIB2 message")
        cursor += length
        gid = e.codes_new_from_message(message)
        try:
            def k(name):
                return e.codes_get(gid,name)
            key = (k("discipline"), k("parameterCategory"), k("parameterNumber"),
                   k("typeOfLevel"), k("level"))
            if (e.codes_get_long(gid,"centre")!=7 or k("dataDate")!=20261219 or k("dataTime")!=600
                    or k("stepType")!="instant" or k("stepUnits")!=1
                    or k("startStep")!=lead or k("endStep")!=lead
                    or k("validityDate")!=int(expected.strftime("%Y%m%d"))
                    or k("validityTime")!=int(expected.strftime("%H%M"))):
                raise ValueError("centre, cycle or lead mismatch")
            if key not in FIELDS:
                extras.append(list(key))
                continue
            name, unit = FIELDS[key]
            actual_unit = k("units")
            # ecCodes may expose surface HGT via its orography concept (m)
            # rather than the WMO geopotential-height concept (gpm). The
            # GRIB parameter identity above remains mandatory.
            accepted_units = {unit}
            if name == "geopotential_height_gpm":
                accepted_units.add("m")
            if name in ("u10_ms", "v10_ms"):
                accepted_units.update(("m/s", "m s-1"))
            if name in values:
                raise ValueError(f"duplicate field {name}")
            if actual_unit not in accepted_units:
                raise ValueError(f"{name}: unit {actual_unit!r}, expected {sorted(accepted_units)!r}")
            if k("gridType") != "regular_ll":
                raise ValueError(f"{name}: unexpected grid {k('gridType')!r}")
            if (abs(k("iDirectionIncrementInDegrees")-.25)>1e-8
                    or abs(k("jDirectionIncrementInDegrees")-.25)>1e-8):
                raise ValueError("not 0.25 degree native grid")
            if name in ("u10_ms","v10_ms") and k("uvRelativeToGrid")!=0:
                raise ValueError("wind reference not earth-relative")
            lats = e.codes_get_array(gid,"latitudes")
            lons = e.codes_get_array(gid,"longitudes")
            nums = e.codes_get_values(gid)
            field = {(round(float(a),6),round(float(b)%360,6)):float(v)
                     for a,b,v in zip(lats,lons,nums,strict=True)}
            if len(nums)!=len(GRID) or set(field)!=GRID or k("numberOfMissing")!=0:
                raise ValueError("grid inventory or missing values")
            if not all(math.isfinite(v) for v in field.values()):
                raise ValueError("nonfinite values")
            values[name] = field
            meta[name] = {"identity": list(key), "units":unit, "decoded_units":actual_unit, "shortName":k("shortName")}
        finally:
            e.codes_release(gid)
    if set(values)!={v[0] for v in FIELDS.values()}:
        raise ValueError("required surface field absent")
    samples = {}
    for sid, (lat,lon) in STATIONS.items():
        cell = min(GRID,key=lambda p:((p[0]-lat)**2+((p[1]-lon)*math.cos(math.radians(lat)))**2,p))
        row = {n:field[cell] for n,field in values.items()}
        t,rh,p,z,u,v = (row[n] for n in ("temperature_k","relative_humidity_pct",
                                        "surface_pressure_pa","geopotential_height_gpm","u10_ms","v10_ms"))
        if not (173.15<t<333.15 and 0<=rh<=100 and 20000<p<110000 and -500<z<5000 and math.hypot(u,v)<150):
            raise ValueError("surface value outside pilot QC")
        samples[sid] = {"native_cell":list(cell),**row, "temperature_c":t-273.15,
                        "wind_speed_ms":math.hypot(u,v),
                        "wind_from_deg":(math.degrees(math.atan2(-u,-v))%360 if u or v else None)}
    return {"valid_at_utc":expected.isoformat(),"required_fields":meta,
            "extra_fields":extras,"samples":samples}


def capture(store, getter=get, decoder=decode, sleep=time.sleep):
    quota_gate(store)
    receipt = {"schema":"alp-gfs025-native-surface-pilot/1",
               "cycle":CYCLE.isoformat(),"budget":len(LEADS),"attempts":[],
               "operational":False,"calibrated":False,"hourly_mean":False,
               "independent_prospective_time_verified":False,
               "provider":"NOAA NOMADS","source_product":"gfs.pgrb2.0p25",
               "scope":"native grid surface availability only; no local wind/Tw or skill"}
    for i,lead in enumerate(LEADS):
        if i:
            sleep(10)
        entry = {"lead_hours":lead,"url":request_url(lead),"state":"UNKNOWN"}
        receipt["attempts"].append(entry)
        try:
            raw=getter(entry["url"])
            if not raw or len(raw)>LIMIT:
                raise ValueError("empty or oversized response")
            entry["raw_sha256"]=put(store,raw)
            entry["raw_bytes"]=len(raw)
            entry["readback_verified"]=True
            entry["decoded"]=decoder(raw,lead)
            entry["state"]="DECODED"
        except Exception as exc:
            entry["error_type"]=type(exc).__name__
            if isinstance(getattr(exc,"code",None),int):
                entry["http_status"]=exc.code
            # Stop the campaign after any failure. No fallback or automatic retry.
            break
    receipt["complete"]=len(receipt["attempts"])==len(LEADS) and all(
        a["state"]=="DECODED" for a in receipt["attempts"])
    payload=(json.dumps(receipt,sort_keys=True,allow_nan=False)+"\n").encode()
    h=put(store,payload)
    path="alp/runs/gfs025-native-surface/"+h+".json"
    store.put(path,payload)
    if store.get(path)!=payload:
        raise ValueError("receipt readback differs")
    return receipt,h,path


def main():
    if (os.environ.get("GITHUB_REPOSITORY")!="bionic0x/meteoportinatx"
            or os.environ.get("GITHUB_REF")!="refs/heads/main"
            or os.environ.get("GITHUB_EVENT_NAME")!="workflow_dispatch"):
        raise PermissionError("manual trusted main only")
    receipt,h,path=capture(GDriveStore())
    print(json.dumps({"complete":receipt["complete"],"attempts":len(receipt["attempts"]),
                      "results":[{k:v for k,v in a.items() if k not in ("decoded","url")}
                                 for a in receipt["attempts"]],
                      "receipt_sha256":h,"receipt_path":path,"readback_verified":True}))
    return 0 if receipt["complete"] else 1


if __name__=="__main__":
    raise SystemExit(main())
