#!/usr/bin/env python3
"""Experimental 5D grid acquisition, evidence archive and terrain-backed SVG maps.
No spatial interpolation, no ensemble claims, no operational publication.
"""
import argparse
import base64
import datetime as dt
import hashlib
import html
import json
import math
from pathlib import Path
import time
from urllib.parse import urlencode
from urllib.request import urlopen, Request
from urllib.error import URLError, HTTPError
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
MODELS = {"ecmwf_ifs025": 5, "icon_eu": 5, "meteofrance_arome_france": 2}
SURFACE = ("snowfall", "precipitation", "wind_gusts_10m", "freezing_level_height")
LEVELS = (1000, 925, 850, 700, 600, 500)
PROFILE = ("temperature_2m", "relative_humidity_2m", "surface_pressure",
           "wind_speed_700hPa", "wind_direction_700hPa") + tuple(
    f"{v}_{p}hPa" for p in LEVELS for v in ("temperature", "relative_humidity", "geopotential_height"))
POINTS = [(round(42.25+j*.1, 2), round(1.35+i*.1, 2)) for j in range(6) for i in range(10)]
ZONE = ZoneInfo("Europe/Paris")
COLORS = ("#eaf3f8","#bdd9e7","#75aed0","#3a8bb8","#23659b","#304b86","#6d3686")
SPECS = {"snowfall": ("Nieve nueva", "cm", (0,1,5,10,20,40,70)),
         "precipitation": ("Precipitacion", "mm", (0,1,5,10,20,40,70)),
         "wind_gusts_10m": ("Racha a 10 m", "km/h", (0,20,40,60,80,100,120)),
         "freezing_level_height": ("Isocero medio", "m", (0,500,1000,1500,2000,2500,3000))}

def finite(x):
    return isinstance(x, (int,float)) and not isinstance(x,bool) and math.isfinite(x)

def write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")

def expected_hours(day):
    start = dt.datetime.fromisoformat(day).replace(tzinfo=ZONE).astimezone(dt.timezone.utc)
    end = (dt.datetime.fromisoformat(day)+dt.timedelta(days=1)).replace(tzinfo=ZONE).astimezone(dt.timezone.utc)
    return int((end-start).total_seconds()/3600)

def daily(row, day, key):
    """Previous-hour accumulations and gust maxima: (local midnight,next midnight].
    Instantaneous freezing level: [local midnight,next midnight).
    Input axis is UTC, including during local daylight-saving transitions.
    """
    if key not in SURFACE or not row:
        return None
    h=row.get("hourly", {})
    ts,vs=h.get("time", []),h.get(key, [])
    if row.get("utc_offset_seconds")!=0 or not isinstance(ts,list) or not isinstance(vs,list) or len(ts)!=len(vs):
        return None
    if not all(isinstance(t,str) for t in ts) or len(set(ts))!=len(ts):
        return None
    if row.get("hourly_units",{}).get(key)!=SPECS[key][1]:
        return None
    start=dt.datetime.fromisoformat(day).replace(tzinfo=ZONE).astimezone(dt.timezone.utc)
    shift=0 if key=="freezing_level_height" else 1
    expected=[(start+dt.timedelta(hours=i+shift)).strftime("%Y-%m-%dT%H:%M") for i in range(expected_hours(day))]
    index={t:i for i,t in enumerate(ts)}
    if any(t not in index for t in expected):
        return None
    values=[vs[index[t]] for t in expected]
    if any(not finite(v) or v<0 for v in values):
        return None
    if key=="wind_gusts_10m":return max(values)
    if key=="freezing_level_height":return sum(values)/len(values)
    return sum(values)

def read_with_retry(url, rec):
    # Transport-only recovery; record every attempt, no replacement of archived runs.
    rec["attempts"]=[]
    for i in range(3):
        a={"start_utc":dt.datetime.now(dt.timezone.utc).isoformat()}
        rec["attempts"].append(a)
        try:
            with urlopen(Request(url,headers={"User-Agent":"MeteoPortinatx-research/0.1"}),timeout=30) as resp:
                data=resp.read(20_000_001)
            a["status"]="OK"
            return data
        except (URLError, TimeoutError, OSError) as exc:
            a.update(status="ERROR",error=str(exc))
            retryable=not isinstance(exc,HTTPError) or exc.code in (408,429,500,502,503,504)
            if i==2 or not retryable: raise
            time.sleep(2**(i+1))
        finally:
            a["end_utc"]=dt.datetime.now(dt.timezone.utc).isoformat()

def capture(out, model, hours, fields, tag):
    rows = [None]*len(POINTS)
    receipts=[]
    for start in range(0,len(POINTS),10):
        batch=POINTS[start:start+10]
        q=urlencode({"latitude":",".join(str(p[0]) for p in batch),
                     "longitude":",".join(str(p[1]) for p in batch),
                     "elevation":",".join("nan" for _ in batch),
                     "hourly":",".join(fields),"forecast_days":hours,
                     "timezone":"GMT","past_days":1,"wind_speed_unit":"kmh","models":model})
        url="https://api.open-meteo.com/v1/forecast?"+q
        rec={"requested_utc":dt.datetime.now(dt.timezone.utc).isoformat(),
             "model":model,"tag":tag,"start":start,"url":url,"cycle_utc":None}
        try:
            data=read_with_retry(url,rec)
            if len(data)>20_000_000: raise ValueError("response too large")
            file=f"{model}-{tag}-{start:02}.json"
            (out/file).write_bytes(data)
            rec.update(file=file,sha256=hashlib.sha256(data).hexdigest())
            a=json.loads(data)
            if not isinstance(a,list) or len(a)!=len(batch): raise ValueError("wrong batch length")
            for j,r in enumerate(a):
                if isinstance(r,dict) and isinstance(r.get("hourly",{}).get("time"),list):
                    rows[start+j]=r
            rec["status"]="OK" if all(rows[start+j] is not None for j in range(len(batch))) else "PARTIAL"
        except Exception as exc:
            rec.update(status="UNKNOWN",error=str(exc))
        rec["retrieved_utc"]=dt.datetime.now(dt.timezone.utc).isoformat()
        receipts.append(rec)
        time.sleep(0.5)
    return rows,receipts

def merc(lat,lon,z=10):
    return (lon+180)/360*2**z, (1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*2**z

def map_svg(out,model,day,key,values):
    title,unit,bins=SPECS[key]
    w,n=merc(42.80,1.30);e,s=merc(42.20,2.30)
    width,height=900,650
    def xy(lat,lon):
        x,y=merc(lat,lon)
        return 55+(x-w)/(e-w)*790,65+(y-n)/(s-n)*505
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
           '<rect width="900" height="650" fill="white"/>',
           '<defs><clipPath id="map"><rect x="55" y="65" width="790" height="505"/></clipPath></defs>',
           f'<text x="55" y="26" font-size="21" font-family="sans-serif" font-weight="bold">{html.escape(title)} · {day}</text>',
           f'<text x="55" y="48" font-size="13" font-family="sans-serif">{model} | experimental | valores puntuales, sin interpolar</text>',
           '<g clip-path="url(#map)"><rect x="55" y="65" width="790" height="505" fill="#eee"/>']
    # Use the repository's genuine Terrarium tiles as a raster terrain backdrop.
    # Terrarium is encoded elevation, not natural colors; low opacity retains point legibility.
    tiles=0
    for x in range(math.floor(w),math.floor(e)+1):
        for y in range(math.floor(n),math.floor(s)+1):
            path=ROOT/f"lab/terrain/data/dem/10/{x}/{y}.png"
            if not path.is_file(): continue
            b64=base64.b64encode(path.read_bytes()).decode()
            parts.append(f'<image x="{55+(x-w)/(e-w)*790}" y="{65+(y-n)/(s-n)*505}" width="{790/(e-w)}" height="{505/(s-n)}" opacity=".22" href="data:image/png;base64,{b64}"/>')
            tiles+=1
    for (lat,lon),v in zip(POINTS,values):
        x,y=xy(lat,lon)
        c=COLORS[max(i for i,b in enumerate(bins) if v>=b)] if finite(v) else "#b8bec4"
        label=f"{v:.1f}" if finite(v) else "—"
        parts.append(f'<circle cx="{x}" cy="{y}" r="22" fill="{c}" stroke="white" stroke-width="1.5"/><text x="{x}" y="{y+4}" text-anchor="middle" font-family="sans-serif" font-size="11" fill="{"white" if c in COLORS[3:] else "#172c3c"}">{label}</text>')
    parts.append('</g>')
    count=sum(finite(v) for v in values)
    for i,b in enumerate(bins):
        x=55+i*102
        parts.append(f'<rect x="{x}" y="589" width="16" height="12" fill="{COLORS[i]}"/><text x="{x+20}" y="599" font-size="11" font-family="sans-serif">{b} {unit}</text>')
    parts.append(f'<text x="55" y="620" font-size="12" font-family="sans-serif">Cobertura {count}/{len(POINTS)} | gris = UNKNOWN | {tiles} teselas GLO-30 codificadas (no sombreado)</text>')
    parts.append('<text x="55" y="638" font-size="10" font-family="sans-serif">DEM: © DLR 2010–2014 y Airbus 2014–2018, Copernicus UE/ESA. Datos: Open-Meteo. Sin correccion orografica.</text></svg>')
    (out/f"{model}-{key}-{day}.svg").write_text("".join(parts),encoding="utf-8")

def main(out):
    out.mkdir(parents=True,exist_ok=True)
    today=dt.datetime.now(ZONE).date()
    dates=[(today+dt.timedelta(days=i)).isoformat() for i in range(5)]
    manifest={"schema":2,"dates_local":dates,"timezone":"Europe/Paris","points":POINTS,
              "daily_interval_semantics":{"snowfall":"(start,end]","precipitation":"(start,end]","wind_gusts_10m":"(start,end]","freezing_level_height":"[start,end)"},
              "requested_spacing_deg":.1,"models":{},"experimental":True,"receipts":[]}
    for model,horizon in MODELS.items():
        rows,receipts=capture(out,model,horizon,SURFACE,"surface")
        manifest["receipts"]+=receipts
        model_summary={"native_horizon_days":horizon,"responses":sum(r is not None for r in rows),"daily":{}}
        for day in dates:
            model_summary["daily"][day]={}
            for key in SURFACE:
                values=[daily(r,day,key) for r in rows]
                model_summary["daily"][day][key]={"valid":sum(finite(v) for v in values),"values":values}
                if any(finite(v) for v in values): map_svg(out,model,day,key,values)
        manifest["models"][model]=model_summary
    profiles,receipts=capture(out,"ecmwf_ifs025",5,PROFILE,"profile")
    manifest["receipts"]+=receipts
    manifest["profile_coverage"]={k:sum(sum(finite(v) for v in (r or {}).get("hourly",{}).get(k,[])) for r in profiles) for k in PROFILE}
    manifest["profile_note"]="Raw profile evidence only; no below-ground extrapolation or Tw map yet."
    manifest["cycle_note"]="API latest plus one past UTC day for local-day boundaries; cycles unknown, not a single frozen model run."
    manifest["state"]="AVAILABLE" if any(k["valid"] for m in manifest["models"].values() for d in m["daily"].values() for k in d.values()) else "UNKNOWN"
    write_json(out/"manifest.json",manifest)
    return manifest["state"]!="UNKNOWN"

def selftest():
    for day,n in (("2026-12-19",24),("2026-10-25",25),("2026-03-29",23)):
        start=dt.datetime.fromisoformat(day).replace(tzinfo=ZONE).astimezone(dt.timezone.utc)
        ts=[(start+dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(n+1)]
        r={"utc_offset_seconds":0,
           "hourly_units":{"snowfall":"cm","precipitation":"mm","wind_gusts_10m":"km/h","freezing_level_height":"m"},
           "hourly":{"time":ts,"snowfall":[100]+[1]*n,"precipitation":[100]+[2]*n,
                     "wind_gusts_10m":[999]+[1]*(n-1)+[50],"freezing_level_height":[1000]*n+[9999]}}
        assert expected_hours(day)==n
        assert daily(r,day,"snowfall")==n
        assert daily(r,day,"precipitation")==2*n
        assert daily(r,day,"wind_gusts_10m")==50
        assert daily(r,day,"freezing_level_height")==1000
        r["hourly"]["snowfall"][-1]=None
        assert daily(r,day,"snowfall") is None
        r["hourly"]["time"][-1]=r["hourly"]["time"][-2]
        assert daily(r,day,"precipitation") is None
        assert daily({**r,"utc_offset_seconds":3600},day,"precipitation") is None
    assert daily(None,"2026-12-19","snowfall") is None
    assert len(POINTS)==60
    assert merc(42.2,1.3)[1]>merc(42.8,1.3)[1]
    print("selftest OK: preceding-hour intervals, instantaneous level, winter and DST")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("regional-grid-evidence"))
    p.add_argument("--selftest",action="store_true")
    args=p.parse_args()
    if args.selftest: selftest()
    else: raise SystemExit(0 if main(args.out) else 2)
