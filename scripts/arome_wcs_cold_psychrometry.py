"""Frozen phase sensitivity; compare unchanged weather_core with AROME diagnostic."""
import argparse
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import zipfile

from alp_microclimate import dew,wet_bulb_psychro
from arome_wcs_profile_qc import frozen,PRESSURE,pressure_decode,compare_errors
from arome_wcs_qc_reconcile import HEIGHTS,CYCLE
from alp_radiation_preserve import download_original

PROFILE_QC=(17447172677,149068,"4a62299d8066afbf0a5b0045444216fc71f7bd0dfe304f45ea4a14289a66dbef","c336a92b0dfb78dfe92e7d50bf228a5ea6f9709cda35c2d2e1bd7535d6d7c29b")
P_LEVELS=(17445879947,16158,"9e52676b564ed39a53624c0eb36ba1447696b5c6ac61d75296016b303687ccba","6b02e2f8a5a2d747d0b1eb08fe6b0cc942ec73a8442ce8d7494f17a81b0522a2")
THRESHOLDS=(-2.,-4.)
METHODS=("operational","rh_ice_adjusted_liquid","ice_bulb")
SOURCE="https://doi.org/10.5194/nhess-25-429-2025"

def es(t,ice=False):
    """Appendix A saturation pressure (Pa); explicitly selected phase."""
    k=t+273.15;rv=461.525;tt=273.16
    latent,heat=(2834500.,2106.) if ice else (2500800.,4218.)
    gamma=(heat-4*rv)/rv;beta=latent/rv+gamma*tt
    return 611.14*math.exp(beta*(1/tt-1/k)+gamma*math.log(tt/k))

def liquid_dew_from_e(e):
    lo,hi=-100.,60.
    if not es(lo)<=e<=es(hi):return None
    for _ in range(60):
        m=(lo+hi)/2
        if es(m)<e:lo=m
        else:hi=m
    return (lo+hi)/2

def psychro(t,rh,p):
    if not all(math.isfinite(x) for x in (t,rh,p)) or not (-60<t<50 and 0<rh<=100 and 45000<p<110000):return None
    td=dew(t,rh)
    op=wet_bulb_psychro(t,td,p/100)
    vap=rh/100*es(t,ice=t<.01)
    # Operational algorithm with dew point converted to its own Magnus water convention.
    g=math.log(vap/611.2)
    td_water=243.5*g/(17.67-g)
    adjusted=wet_bulb_psychro(t,td_water,p/100)
    ice=None
    if t<0:
        lo,hi=-80.,t
        def residual(x):return es(x,ice=True)-.000584*p*(t-x)-vap
        if residual(lo)<=0<=residual(hi)+1e-8:
            for _ in range(60):
                mid=(lo+hi)/2
                if residual(mid)<0:lo=mid
                else:hi=mid
            ice=(lo+hi)/2
    return {"operational":op,"rh_ice_adjusted_liquid":adjusted,"ice_bulb":ice}

def pressure_level(raw,height):
    import eccodes as e
    gid=e.codes_new_from_message(raw)
    try:
        g=lambda k:e.codes_get(gid,k)
        n=lambda k:e.codes_get_long(gid,k)
        if (n("edition"),g("centre"),n("discipline"),n("parameterCategory"),n("parameterNumber"),n("typeOfFirstFixedSurface"),n("level"),n("dataDate"),n("dataTime"),n("endStep"),g("stepType"),g("gridType"),n("generatingProcessIdentifier"),g("units"),n("bitmapPresent"))!=(2,"lfpw",0,3,0,103,height,20261220,1200,0,"instant","regular_ll",204,"Pa",0):raise ValueError("pressure metadata")
        if any(abs(g(k)-.025)>1e-8 for k in ("iDirectionIncrementInDegrees","jDirectionIncrementInDegrees")):raise ValueError("grid")
        coords=[(round(float(y),6),round((float(x)+180)%360-180,6)) for y,x in zip(e.codes_get_array(gid,"latitudes"),e.codes_get_array(gid,"longitudes"))]
        v=[float(x) for x in e.codes_get_values(gid)]
        if len(coords)!=143 or len(set(coords))!=143 or len(v)!=143 or not all(45000<x<110000 for x in v):raise ValueError("pressure values")
        return dict(zip(coords,v))
    finally:e.codes_release(gid)

def qc_receipt():
    aid,size,h,rh=PROFILE_QC;raw=download_original(aid)
    if len(raw)!=size or sha256(raw).hexdigest()!=h:raise ValueError("QC ZIP identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or z.namelist()!=["receipt.json"]:raise ValueError("QC ZIP roster")
        b=z.read("receipt.json")
    if sha256(b).hexdigest()!=rh:raise ValueError("QC receipt identity")
    d=json.loads(b)
    if d["schema"]!="arome-wcs-profile-qc/1" or d["cycle"]!=CYCLE or len(d["records"])!=4524:raise ValueError("QC schema")
    return d

def summarize(rows):
    out={}
    for m in METHODS:
        common=[r for r in rows if all(r["methods"].get(x) is not None for x in METHODS[:2]) and r["methods"].get(m) is not None]
        errors=[r["methods"][m]-r["native_tw_c"] for r in common]
        out[m]={**compare_errors(errors),"thresholds":{str(t):{"agree":sum((r["methods"][m]<=t)==(r["native_tw_c"]<=t) for r in common),"false_eligible":sum(r["methods"][m]<=t<r["native_tw_c"] for r in common),"false_ineligible":sum(r["native_tw_c"]<=t<r["methods"][m] for r in common)} for t in THRESHOLDS}}
    return out

def replay():
    d=qc_receipt();p={}
    z,pr=frozen(P_LEVELS)
    with z:
        if pr["captured"]!=25 or len(pr["rows"])!=25:raise ValueError("pressure roster")
        for r in pr["rows"]:
            h=r["height_m"]
            if r["grid"]!="0025" or r["field"]!="p" or h in p:raise ValueError("duplicate pressure level")
            p[h]=pressure_level(z.read(r["file"]),h)
    if set(p)!=set(HEIGHTS[1:]):raise ValueError("pressure heights")
    z,pr=frozen(PRESSURE)
    with z:
        surf={}
        for r in pr["rows"]:
            if r.get("field")=="surface":
                coords,values=pressure_decode(z.read(r["file"]),r["grid"])
                surf[r["grid"]]=dict(zip(coords,values))
    if any(set(v)!=set(surf["0025"]) for v in p.values()):raise ValueError("pressure geometry")
    if any(not all(a>b for a,b in zip([surf["0025"][c]]+[p[h][c] for h in HEIGHTS[1:]], [p[h][c] for h in HEIGHTS[1:]])) for c in surf["0025"]):raise ValueError("pressure monotonicity")
    rows=[]
    for r in d["records"]:
        if r["qc"]["state"]!="VALID":continue
        h=r["height_agl_m"];g=r["grid"];c=tuple(r["cell"]);rh=r["qc"]["rh_qc"]
        pressure=(surf[g] if h==2 else p[h])[c]
        methods=psychro(r["t_c"],rh,pressure)
        if methods is None:continue
        rows.append({"grid":g,"height_agl_m":h,"cell":c,"t_c":r["t_c"],"rh_qc":rh,"pressure_pa":pressure,"pressure_support":"SURFACE_PROXY" if h==2 else "NATIVE_LEVEL","native_tw_c":r["tw_c"],"methods":methods})
    stats=[]
    for g,s in (("001","SURFACE_PROXY"),("0025","SURFACE_PROXY"),("0025","NATIVE_LEVEL")):
        for phase in ("COLD","WARM"):
            a=[r for r in rows if r["grid"]==g and r["pressure_support"]==s and (r["t_c"]<0)==(phase=="COLD")]
            stats.append({"grid":g,"pressure_support":s,"phase":phase,"metrics":summarize(a)})
    return {"schema":"arome-wcs-cold-psychrometry/1","cycle":CYCLE,"stats":stats,"records":rows,"pressure_levels":25,"pressure_monotonic_columns":143,"phase_source":SOURCE,"operational_algorithm":"weather_core.wet_bulb_psychro via alp_microclimate.dew","calibrated":False,"scientific_skill_verified":False,"note":"Published AROME assimilation RH convention is an ice/water hypothesis for exported WCS fields, not proof of export or native Tw definition. Ice bulb is a different physical observable and is not interchangeable with liquid wet bulb. Surface pressure proxy at 2m. Native reference is not instrument validation."}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    d=replay();a.out.mkdir(parents=True,exist_ok=False)
    raw=json.dumps(d,sort_keys=True,allow_nan=False,indent=2)+"\n";(a.out/"receipt.json").write_text(raw)
    print(json.dumps({"stats":d["stats"],"pressure_levels":25,"receipt_sha256":sha256(raw.encode()).hexdigest()}))
