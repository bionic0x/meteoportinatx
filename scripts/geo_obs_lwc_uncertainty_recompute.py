#!/usr/bin/env python3
"""Independent numerical audit of two source LWC uncertainty formula variants."""
import argparse,io,json,math,subprocess,zipfile
from pathlib import Path
from geo_obs_envidat_instrument_audit import workbook
from geo_obs_caaml_structural import ARTIFACT,ZIP_SHA,SOURCES
from geo_obs_spatial_operator import canonical,sha

def audit(raw):
    if sha(raw)!=ZIP_SHA:raise ValueError("outer archive")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None:raise ValueError("CRC")
        b=z.read("geo-obs-caaml/rain_on_snow.zip")
    if sha(b)!=SOURCES["rain_on_snow"][0]:raise ValueError("inner pin")
    rows=[];means=[]
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        if z.testzip() is not None:raise ValueError("inner CRC")
        for name in sorted(n for n in z.namelist() if n.lower().endswith(".xlsx")):
            wb=z.read(name);s=dict(workbook(wb))
            if "Fehlerrechnung" not in s:continue
            e=s["Fehlerrechnung"];p=s["Profil"];a,b1,k,rho=[e[c+"2"]["value"] for c in "ABCD"]
            for rn in range(2,10000):
                cell=e.get("F"+str(rn),{});v=cell.get("value")
                if type(v) is not float:break
                formula=cell["formula"] or "";factor=.22 if "0.44/2*Profil!" in formula else .44 if "0.44*Profil!" in formula else None
                r={"workbook":name,"workbook_sha256":sha(wb),"cell":"F"+str(rn),"source_formula":formula,"cached_delta_lwc":v,"density_term_coefficient":factor}
                try:
                    d,l,m,flag=[p[c+str(rn)]["value"] for c in "DLMK"];ep=abs(1-l)*k+d*(a+b1)
                    ee=e["E"+str(rn)]["value"]
                    if factor is None:raise ValueError("unrecognized formula")
                    f=0. if flag!=1 else ((1.92+factor*m/1000)*rho+ep)/math.sqrt(.187**2-4*(1+1.92*m/1000+.44*m*m/1e6-l)*.0046)
                    r.update(status="REPRODUCED" if abs(f-v)<1e-10 and abs(ee-ep)<1e-10 else "DIFFERENT",absolute_delta=abs(f-v),epsilon_delta=abs(ee-ep))
                except (ValueError,TypeError,KeyError) as exc:r.update(status="UNRESOLVED_SOURCE_INPUT",error_type=type(exc).__name__)
                rows.append(r)
            cells=[e.get("F"+str(i),{}).get("value") for i in range(2,120)];cells=[v for v in cells if type(v) is float];v=e["G2"]["value"]
            means.append({"workbook":name,"relative_inputs":[a,b1,k,rho],"mean_formula":e["G2"]["formula"],"mean_cached":v,"mean_abs_delta":abs(v-math.fsum(cells)/len(cells))})
    return {"schema":"geo-obs-lwc-uncertainty-recompute/0.1","source_zip_sha256":SOURCES["rain_on_snow"][0],"source_doi":"10.16904/envidat.186","license":"ODbL-1.0; retain source attribution and individual content rights",
        "rows":rows,"means":means,"summary":{"rows":len(rows),"reproduced":sum(x["status"]=="REPRODUCED" for x in rows),"unresolved":sum(x["status"]!="REPRODUCED" for x in rows),
            "variants":{str(k):sum(x["density_term_coefficient"]==k for x in rows) for k in (.22,.44)},
            "max_reproduced_delta":max(x["absolute_delta"] for x in rows if x["status"]=="REPRODUCED"),"max_mean_delta":max(x["mean_abs_delta"] for x in means)},
        "operational":False,"physical_validation":False,"ledger_eligible":False,"limitations":["Mathematical recomputation of selected source expressions, no spreadsheet recalculation. Different density terms retained, not metrological validation; no H11 uncertainty weighting."]}

def main():
    p=argparse.ArgumentParser();p.add_argument("--archive",type=Path);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    b=a.archive.read_bytes() if a.archive else subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ARTIFACT}/zip"],capture_output=True,check=True,timeout=90).stdout
    d=audit(b);d["sha256_receipt"]=sha(canonical(d))
    with a.out.open("x") as f:json.dump(d,f,allow_nan=False);f.write("\n")
    print("Uncertainty recompute",d["summary"])
if __name__=="__main__":main()
