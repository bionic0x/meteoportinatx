#!/usr/bin/env python3
"""Read-only forensic OOXML inventory; no spreadsheet recalculation or macros."""
import argparse,io,json,math,posixpath,re,subprocess,zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from geo_obs_caaml_structural import ARTIFACT,ZIP_SHA,RECEIPT_SHA,SOURCES
from geo_obs_spatial_operator import canonical,sha

NS={"s":"http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL="{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
LABELS={"LWC":"LWC_RAW","Mean LWC":"LWC_AGGREGATE","Mean LWC a":"LWC_AGGREGATE","Mean LWC b":"LWC_AGGREGATE",
 "Delta (lwc)":"LWC_UNCERTAINTY_RAW","Mean( Delta(lwc))":"LWC_UNCERTAINTY_AGGREGATE",
 "Specific surface area (SSA m2/kg)":"SSA_EXPLICIT_UNIT","Specific surface area (SSA)":"SSA_UNIT_UNRESOLVED"}

def xml(z,name):
    b=z.read(name)
    if len(b)>10_000_000 or b"<!DOCTYPE" in b.upper() or b"<!ENTITY" in b.upper():raise ValueError("XML cap")
    return ET.fromstring(b)

def workbook(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(set(z.namelist()))!=len(z.namelist()) or sum(x.file_size for x in z.infolist())>100_000_000:raise ValueError("workbook ZIP")
        ss=["".join(t.text or "" for t in s.findall(".//s:t",NS)) for s in xml(z,"xl/sharedStrings.xml")] if "xl/sharedStrings.xml" in z.namelist() else []
        paths={x.get("Id"):x.get("Target") for x in xml(z,"xl/_rels/workbook.xml.rels")};sheets=[]
        for s in xml(z,"xl/workbook.xml").findall(".//s:sheet",NS):
            path=paths[s.get(REL)];path=path.lstrip("/") if path.startswith("/") else posixpath.normpath("xl/"+path)
            if not path.startswith("xl/worksheets/") or path not in z.namelist():raise ValueError("worksheet relationship")
            cells={}
            for c in xml(z,path).findall(".//s:c",NS):
                coord=c.get("r");kind=c.get("t","n");v=c.find("s:v",NS);f=c.find("s:f",NS);val=v.text if v is not None else None
                if kind=="s" and val is not None:val=ss[int(val)]
                elif kind=="inlineStr":val="".join(t.text or "" for t in c.findall(".//s:t",NS))
                elif kind=="n" and val is not None:
                    val=float(val)
                    if not math.isfinite(val):raise ValueError("nonfinite numeric")
                cells[coord]={"value":val,"formula":f.text if f is not None else None,"type":kind}
            sheets.append((s.get("name"),cells))
    return sheets

def inspect(raw):
    sheets=workbook(raw);out=[];headers=[];byname=dict(sheets);errors=0
    for name,cells in sheets:
        errors+=sum(v["type"]=="e" for v in cells.values())
        for address,cell in cells.items():
            label=cell["value"]
            if not isinstance(label,str) or label not in LABELS:continue
            category=LABELS[label];col,row=re.fullmatch(r"([A-Z]+)(\d+)",address).groups();row=int(row)
            headers.append({"sheet":name,"cell":address,"label":label,"category":category})
            # Read contiguous cached numeric cells only, stop at the next nonnumeric row.
            for rn in range(row+1,row+10000):
                ref=col+str(rn);q=cells.get(ref)
                if q is None or type(q["value"]) is not float:break
                v=q["value"];record={"sheet":name,"cell":ref,"category":category,"header":address,"raw_value":v,
                    "formula_cached":q["formula"] is not None,"negative":v<0}
                if category=="LWC_RAW":
                    hs=[(k,c) for k,c in cells.items() if k.endswith(str(row)) and re.fullmatch(r"[A-Z]+"+str(row),k) and c["value"]=="Heigth (cm)"]
                    if len(hs)==1:
                        hc=re.match(r"[A-Z]+",hs[0][0]).group()+str(rn);hv=cells.get(hc,{})
                        if type(hv.get("value")) is float:record.update(height_cm_raw=hv["value"],height_cell=hc)
                if category=="LWC_UNCERTAINTY_RAW" and q["formula"]:
                    links=re.findall(r"Profil!\$?[A-Z]+\$?(\d+)",q["formula"])
                    profile=byname.get("Profil",{})
                    ph=[k for k,c in profile.items() if c["value"]=="LWC" and k.endswith("1") and re.fullmatch(r"[A-Z]+1",k)]
                    if links and set(links)=={str(rn)} and len(ph)==1:
                        ref2=re.match(r"[A-Z]+",ph[0]).group()+str(rn)
                        target=profile.get(ref2,{})
                        if type(target.get("value")) is float:record.update(formula_linked_profile_cell=ref2,profile_raw_lwc=target["value"])
                if category=="SSA_EXPLICIT_UNIT":
                    refs=[cells.get(k+str(rn),{}).get("value") for k in ("A","B")]
                    if all(type(v) is float for v in refs):record["candidate_height_interval_cm_raw"]=refs
                out.append(record)
    return {"sheets":len(sheets),"headers":headers,"values":out,"spreadsheet_error_cells":errors}

def run(archive=None):
    raw=Path(archive).read_bytes() if archive else subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ARTIFACT}/zip"],capture_output=True,check=True,timeout=90).stdout
    if sha(raw)!=ZIP_SHA:raise ValueError("CAAML archive identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None:raise ValueError("CRC")
        d=json.loads(z.read("geo-obs-caaml/receipt.json"));h=d.pop("sha256_receipt")
        if h!=RECEIPT_SHA or sha(canonical(d))!=h:raise ValueError("receipt")
        inner=z.read("geo-obs-caaml/rain_on_snow.zip")
    if sha(inner)!=SOURCES["rain_on_snow"][0]:raise ValueError("source ZIP")
    rows=[]
    with zipfile.ZipFile(io.BytesIO(inner)) as z:
        if z.testzip() is not None or len(set(z.namelist()))!=len(z.namelist()):raise ValueError("inner CRC")
        for name in sorted(n for n in z.namelist() if n.lower().endswith(".xlsx")):
            b=z.read(name);rows.append({"member":name,"sha256":sha(b),"bytes":len(b),**inspect(b)})
    allv=[x for w in rows for x in w["values"]]
    summary={}
    for cat in sorted(set(LABELS.values())):
        a=[x for x in allv if x["category"]==cat];v=[x["raw_value"] for x in a]
        summary[cat]={"numeric_cached_cells":len(a),"formula_cached":sum(x["formula_cached"] for x in a),
            "negative":sum(x<0 for x in v),"zero":sum(x==0 for x in v),"raw_range":[min(v),max(v)] if v else None,
            "formula_linked":sum("formula_linked_profile_cell" in x for x in a),"height_candidate":sum("height_cm_raw" in x or "candidate_height_interval_cm_raw" in x for x in a)}
    return {"schema":"geo-obs-envidat-ooxml-measurement-audit/0.1","source_doi":"10.16904/envidat.186","source_zip_sha256":SOURCES["rain_on_snow"][0],"license":"ODbL-1.0; retain source attribution and individual content rights","workbooks":rows,"summary":summary,
        "operational":False,"physical_validation":False,"ledger_eligible":False,
        "limitations":["Cached numeric cells, not distinct independent measurements. Stop contiguous read at first missing/nonnumeric cell; no recalculation, no formulas executed.",
            "Negative LWC raw retained, uncertainty formulas may be zero by dry flag; no normal distribution/CI claim. Formula row references are candidate provenance, not metrological certification.",
            "SSA explicit m2/kg header distinguished from unspecified IceCube output; support, time, temperature and bulk vs dry density not jointly verified. No calibration or H11 initialization."]}

def self_test():
    assert LABELS["Specific surface area (SSA m2/kg)"]!=LABELS["Specific surface area (SSA)"]
    assert LABELS["LWC"]!=LABELS["Mean LWC"]

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path);p.add_argument("--archive",type=Path);p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    if not a.out:p.error("--out required")
    d=run(a.archive);d["sha256_receipt"]=sha(canonical(d))
    with a.out.open("x") as f:json.dump(d,f,allow_nan=False);f.write("\n")
    print("Instrument audit",len(d["workbooks"]),sum(x["sheets"] for x in d["workbooks"]),d["summary"])
if __name__=="__main__":main()
