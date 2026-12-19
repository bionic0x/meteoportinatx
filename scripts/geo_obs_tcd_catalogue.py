#!/usr/bin/env python3
"""Public E1a inventory: 2024 target and 2023 same-year contingency, no raster access."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlencode
from geo_obs_e1b_raster_probe import HTTP, CATALOGUE, canonical, sha, now, safe_error

DATASETS={
    "density":"clms_vlcc_tree-cover-density_europe_10m_yearly_v1",
    "confidence":"clms_vlcc_tree-cover-density-confidence-layer_europe_10m_yearly_v1",
}
AOI="POLYGON((1.50 42.24,2.08 42.24,2.08 42.68,1.50 42.68,1.50 42.24))"
def query(dataset,year):
    if year not in (2023,2024):
        raise ValueError("unapproved reference year")
    f=(f"Collection/Name eq 'CLMS' and Attributes/OData.CSC.StringAttribute/any(att:att/Name eq 'datasetIdentifier' and att/OData.CSC.StringAttribute/Value eq '{dataset}') "
       f"and ContentDate/Start ge {year}-01-01T00:00:00Z and ContentDate/Start lt {year+1}-01-01T00:00:00Z "
       f"and OData.CSC.Intersects(area=geography'SRID=4326;{AOI}')")
    return CATALOGUE+"/odata/v1/Products?"+urlencode({"$filter":f,"$expand":"Attributes","$top":50})
def audit(data,dataset):
    if not isinstance(data.get("value"),list):
        raise ValueError("unexpected catalogue result")
    rows=[]
    for p in data["value"]:
        ids=[a.get("Value") for a in p.get("Attributes",[]) if a.get("Name")=="datasetIdentifier"]
        if ids!=[dataset]:
            raise ValueError("dataset identity mismatch")
        rows.append({"id":p.get("Id"),"name":p.get("Name"),"s3path":p.get("S3Path"),"online":p.get("Online"),
                     "content_date":p.get("ContentDate"),"publication_date":p.get("PublicationDate"),
                     "modification_date":p.get("ModificationDate"),"footprint":p.get("GeoFootprint")})
    truncated=bool(data.get("@odata.nextLink") or data.get("@OData.nextLink")) or len(rows)>=50
    return {"status":"TRUNCATED" if truncated else "FOUND" if rows else "EMPTY","products":rows}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path);p.add_argument("--self-test",action="store_true")
    args=p.parse_args()
    if args.self_test:
        assert audit({"value":[]},DATASETS["density"])["status"]=="EMPTY"
        assert audit({"value":[],"@odata.nextLink":"next"},DATASETS["density"])["status"]=="TRUNCATED"
        try:
            audit({"value":[{"Attributes":[]}]},DATASETS["density"])
        except ValueError:
            pass
        else:
            raise AssertionError("incorrect dataset accepted")
        from urllib.parse import unquote
        assert "2023-01-01T00:00:00Z" in unquote(query(DATASETS["density"],2023))
        print("TCD catalogue synthetic checks PASS")
        return 0
    if not args.out:
        p.error("--out required")
    http=HTTP()
    report={"schema":"geo-obs-tcd-catalogue/0.1","executed_utc":now(),"reference_year":2024,
            "aoi_wkt":AOI,"observation_class":"metadata_diagnostic","ledger_eligible":False,
            "source_attribution":"European Union Copernicus Land Monitoring Service (CLMS), accessed through CDSE",
            "source_data_policy":"https://land.copernicus.eu/en/data-policy","datasets":{}}
    for year in (2024,2023):
        for role,dataset in DATASETS.items():
            row={"dataset_id":dataset,"reference_year":year};report["datasets"][f"{role}_{year}"]=row
            try:
                raw,_=http.get(query(dataset,year))
                row.update(audit(json.loads(raw),dataset),response_sha256=sha(raw),response_bytes=len(raw))
                # Preserve exact public catalogue response alongside the receipt.
                args.out.with_name(f"tcd-{role}-{year}-odata.json").write_bytes(raw)
            except Exception as e:
                row.update(status="ERROR",**safe_error(e))
    def found(role,year):
        return report["datasets"][f"{role}_{year}"]["status"]=="FOUND"
    report["same_year_pairs_available"]=[year for year in (2024,2023) if found("density",year) and found("confidence",year)]
    report["gate"]="DENSITY_2024_FOUND" if found("density",2024) else "DENSITY_2023_FALLBACK_CANDIDATE" if found("density",2023) else "PARTIAL"
    report["policy"]="No mixing density and confidence vintages; catalogue membership not native raster coverage; publication dates still require verification."
    report["http_requests"]=http.requests;report["http_bytes_received"]=http.transferred
    report["sha256_receipt"]=sha(canonical(report))
    with args.out.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2,allow_nan=False);f.write("\n")
    print("TCD catalogue="+report["gate"])
    return 0 if report["gate"]!="PARTIAL" else 2
if __name__=="__main__":
    raise SystemExit(main())
