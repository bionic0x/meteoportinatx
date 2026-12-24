#!/usr/bin/env python3
"""Frozen real CAAML profile readback and independent structural mass inventory."""
import argparse,io,json,math,subprocess,zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from geo_obs_caaml_inventory import inspect
from geo_obs_spatial_operator import canonical,sha

ARTIFACT=17335249714
ZIP_SHA="6d2c644259acdfdde8ec7e495e0a294d8cc8229a7c9469aa74a73242e38ffc8e"
RECEIPT_SHA="ec3b93ec7c50facefabf1e2a219bce2bd34125cc0ec5307f9049fba9f07b0911"
SOURCES={"rain_on_snow":("fd0943cedaa0ea381ffbdc4b6065acf3e405a174a098dcc9ff67e2781e488bd7","ODbL-1.0","10.16904/envidat.186"),
         "pst_profile":("0e1bf205f3955bc6c21922d986e1a4817ba784c002f451da5fbeb4dff0bdb67c","CC-BY-4.0","10.16904/envidat.679")}

def value(x,parent,attribute,unit):
    if x is None or x.get("uom",parent.get(attribute))!=unit:raise ValueError("unverified unit")
    v=float(x.text)
    if not math.isfinite(v):raise ValueError("nonfinite")
    return v

def structural(raw):
    root=ET.fromstring(raw);ns=root.tag.split("}")[0]+"}"
    m=root.find(".//"+ns+"SnowProfileMeasurements")
    if m is None:raise ValueError("missing measurement context")
    depth=m.find(ns+"profileDepth");h=value(depth,m,"uomDepth","cm")
    if h<=0 or m.get("dir")!="top down":raise ValueError("unsupported depth axis")
    slope=root.find(".//"+ns+"SlopeAnglePosition")
    sl=None
    if slope is not None and slope.get("uom")=="deg":
        try:sl=float(slope.find(ns+"position").text)
        except (ValueError,TypeError,AttributeError):pass
    if sl is not None and (not math.isfinite(sl) or not 0<=sl<90):sl=None
    hs=m.find(ns+"hS")
    hh=[float(x.text) for x in hs.iter() if x.tag in (ns+"height",ns+"snowHeight") and x.get("uom")=="cm" and x.text] if hs is not None else []
    dp=m.find(ns+"densityProfile");rows=[];reason=None
    try:
        if dp is None:raise ValueError("missing density profile")
        for l in dp.findall(ns+"Layer"):
            z=value(l.find(ns+"depthTop"),dp,"uomDepthTop","cm")
            dz=value(l.find(ns+"thickness"),dp,"uomThickness","cm")
            rho=value(l.find(ns+"density"),dp,"uomDensity","kgm-3")
            if z<0 or dz<=0 or not 0<rho<=1000:raise ValueError("density geometry or domain")
            rows.append([z,dz,rho])
        if not rows:raise ValueError("empty density profile")
    except (ValueError,TypeError,AttributeError):reason="DENSITY_INVALID"
    rows.sort();end=0.;full=reason is None
    for z,dz,rho in rows:
        if abs(z-end)>1e-6:full=False
        end=z+dz
    if abs(end-h)>1e-6:full=False
    status=reason or ("FULL_PROFILE_DEPTH" if full else "PARTIAL_OR_OVERLAP")
    hs_match=len(hh)==1 and math.isfinite(hh[0]) and abs(hh[0]-h)<=1e-6
    mass=math.fsum(dz*rho/100 for z,dz,rho in rows) if full else None
    flat=full and sl==0 and hs_match
    tp=m.find(ns+"tempProfile");temps=[];tstatus="ABSENT"
    if tp is not None:
        try:
            for o in tp.findall(ns+"Obs"):
                z=value(o.find(ns+"depth"),tp,"uomDepth","cm")
                t=value(o.find(ns+"snowTemp"),tp,"uomTemp","degC")
                if not 0<=z<=h or not -50<=t<=0:raise ValueError("temperature domain")
                temps.append([z,t])
            if not temps or len({x[0] for x in temps})!=len(temps):raise ValueError("temperature support")
            temps.sort();tstatus="VALID_POINTS"
        except (ValueError,TypeError,AttributeError):tstatus="INVALID_POINTS";temps=[]
    return {"profile_depth_cm":h,"reported_hs_cm":hh,"hs_match":hs_match,"slope_deg":sl,
        "density_status":status,"density_layers_depth_cm_thickness_cm_bulk_kg_m3":rows,
        "integrated_bulk_mass_per_profile_area_kg_m2":mass,"flat_whole_pack_swe_kg_m2":mass if flat else None,
        "temperature_status":tstatus,"temperature_points_depth_cm_c":temps,
        "complete_h11_initialization":False,"physical_validation":False,
        "reason":"Measured bulk density not solid density; quantitative liquid, conductivity, uncertainties and forcing/availability not jointly verified. No state extrapolation."}

def run(archive=None):
    raw=Path(archive).read_bytes() if archive else subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ARTIFACT}/zip"],capture_output=True,check=True,timeout=120).stdout
    if len(raw)!=4506049 or sha(raw)!=ZIP_SHA:raise ValueError("CAAML source ZIP identity")
    prefix="geo-obs-caaml/"
    rows=[]
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if len(set(z.namelist()))!=len(z.namelist()) or z.testzip() is not None:raise ValueError("archive CRC")
        d=json.loads(z.read(prefix+"receipt.json"));h=d.pop("sha256_receipt")
        if h!=RECEIPT_SHA or sha(canonical(d))!=h:raise ValueError("source receipt")
        for name,pin in (("first-rejected-receipt.json",d["first_rejected_receipt_sha256"]),("second-rejected-receipt.json",d["second_rejected_receipt_sha256"])):
            q=json.loads(z.read(prefix+name));hh=q.pop("sha256_receipt")
            if hh!=pin or sha(canonical(q))!=hh:raise ValueError("prior rejection altered")
        notice=z.read(prefix+"LICENSE-ATTRIBUTION.txt")
        if any(s.encode() not in notice for s in ("10.16904/envidat.186","10.16904/envidat.679","ODbL","CC BY")):raise ValueError("attribution")
        for s in d["sources"]:
            key=s["source"];pin,lic,doi=SOURCES[key];meta=s["metadata"]
            b=z.read(prefix+s["file"])
            if sha(b)!=pin or s["sha256"]!=pin or len(b)!=s["bytes"] or sha(z.read(prefix+meta["metadata_file"]))!=meta["metadata_sha256"]:raise ValueError("original source identity")
            members={}
            if key=="rain_on_snow":
                with zipfile.ZipFile(io.BytesIO(b)) as inner:
                    if len(set(inner.namelist()))!=len(inner.namelist()) or inner.testzip() is not None:raise ValueError("inner archive CRC")
                    members={n:inner.read(n) for n in inner.namelist() if n.lower().endswith((".caaml",".xml"))}
            else:members[s["file"]]=b
            if set(members)!={x["member"] for x in s["profiles"]}:raise ValueError("profile inventory")
            for x in s["profiles"]:
                n=x["member"];p=members[n]
                row={"source":key,"member":n,"sha256":sha(p),"source_doi":doi,"inventory_license":lic}
                try:prior=inspect(p)
                except (ValueError,ET.ParseError) as exc:
                    if x.get("rejected")!=type(exc).__name__:raise ValueError("source rejection changed")
                    rows.append({**row,"status":"ORIGINAL_XML_REJECTED","original_error":type(exc).__name__});continue
                if prior!={k:v for k,v in x.items() if k!="member"}:raise ValueError("frozen profile inventory changed")
                try:info=structural(p)
                except (ValueError,AttributeError,TypeError) as exc:
                    rows.append({**row,"status":"STRUCTURAL_REJECTED","error_type":type(exc).__name__});continue
                rows.append({**row,"status":"STRUCTURAL_INVENTORY",**info})
    valid=[x for x in rows if x["status"]=="STRUCTURAL_INVENTORY"]
    flat=[x for x in valid if x["flat_whole_pack_swe_kg_m2"] is not None]
    summary={"xml_members":len(rows),"xml_parsed":sum(x["status"]!="ORIGINAL_XML_REJECTED" for x in rows),
        "full_density_support":sum(x["density_status"]=="FULL_PROFILE_DEPTH" for x in valid),
        "flat_whole_pack_swe_profiles":len(flat),"flat_with_valid_temperature_points":sum(x["temperature_status"]=="VALID_POINTS" for x in flat),
        "flat_swe_range_kg_m2":[min(x["flat_whole_pack_swe_kg_m2"] for x in flat),max(x["flat_whole_pack_swe_kg_m2"] for x in flat)] if flat else None,
        "complete_h11_initialization":0}
    return {"schema":"geo-obs-caaml-frozen-structural/0.1","source_zip_sha256":ZIP_SHA,"source_receipt_sha256":RECEIPT_SHA,
            "source_attribution_sha256":sha(notice),"source_citations":{"rain_on_snow":"Capelli et al. (2020), EnviDat DOI 10.16904/envidat.186, ODbL 1.0 https://opendatacommons.org/licenses/odbl/1-0/","pst_profile":"Bergfeld & van Herwijnen (2025), EnviDat DOI 10.16904/envidat.679, CC BY 4.0 https://creativecommons.org/licenses/by/4.0/"},
            "summary":summary,"rows":rows,"operational":False,"physical_validation":False,"ledger_eligible":False,
            "limitations":["Historical independent observations, no paired H11 forecast verification yet. Flat full depth and explicit units only for observed bulk mass integral; nonflat axis not converted.",
            "Density is observed bulk, not solid. Temperature points not interpolated, qualitative LWC never numeric, no conductivity/uncertainty imputation.",
            "ODbL-derived source inventory remains ODbL, CC BY source separate, no mixed relicensing."]}

def self_test():
    b=b'<SnowProfile xmlns="http://caaml.org/test"><SlopeAnglePosition uom="deg"><position>0</position></SlopeAnglePosition><SnowProfileMeasurements dir="top down"><profileDepth uom="cm">10</profileDepth><hS><height uom="cm">10</height></hS><densityProfile uomDepthTop="cm" uomThickness="cm" uomDensity="kgm-3"><Layer><depthTop>0</depthTop><thickness>10</thickness><density>300</density></Layer></densityProfile></SnowProfileMeasurements></SnowProfile>'
    assert structural(b)["flat_whole_pack_swe_kg_m2"]==30
    assert structural(b.replace(b"<depthTop>0",b"<depthTop>1"))["flat_whole_pack_swe_kg_m2"] is None
    assert structural(b.replace(b"<position>0",b"<position>35"))["flat_whole_pack_swe_kg_m2"] is None

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--archive",type=Path);p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:self_test();return
    if not a.out:p.error("--out required")
    d=run(a.archive);d["sha256_receipt"]=sha(canonical(d))
    with a.out.open("x",encoding="utf-8") as f:json.dump(d,f,allow_nan=False);f.write("\n")
    print("Frozen CAAML",d["summary"])
if __name__=="__main__":main()
