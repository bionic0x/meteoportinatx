"""Contemporary cross-variable diagnostic of exported AROME vertical reference."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import tempfile
from urllib.request import Request, urlopen
from urllib.parse import urlparse
import zipfile

from arome_contemporary_orography import CYCLE, URL, targets
from arome_terrain_discrepancy import stats
from arome_xema_native_m2 import valid
from alp_radiation_preserve import download_original

SP2_ARTIFACT=17426817837
SP2_ZIP_SHA="a554b8ccd428e3259f937f6e2e567bd58197e088c72bd187d3ccbbccce3a51dd"
SP2_RECEIPT_SHA="c04ba707a7df1c88d5a08c2f99b7983c11af4750be0ecc88c4b8a613aa53d364"
HP2_URL=URL.replace("SP2","HP2")
MAX_BYTES=900*1024**2
LEVELS=(20,50,100)
G0=9.80665
R=6356766.0
TOLERANCE=1.0


def read_sp2(download=download_original):
    raw=download(SP2_ARTIFACT)
    if len(raw)!=41012837 or sha256(raw).hexdigest()!=SP2_ZIP_SHA:raise ValueError("SP2 ZIP identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None:raise ValueError("SP2 CRC")
        receipt=z.read("receipt.json")
    if sha256(receipt).hexdigest()!=SP2_RECEIPT_SHA:raise ValueError("SP2 receipt identity")
    report=json.loads(receipt)
    fields=report["fields"]
    if report["comparison_cycle"]!=CYCLE or len(fields)!=1 or fields[0]["metadata"]["parameterNumber"]!=6:
        raise ValueError("SP2 source identity")
    field=fields[0]
    points={tuple(x["key"]):x for x in field["samples"]}
    if set(points)!=set(targets()):raise ValueError("SP2 cell roster")
    return field,points


def fetch_hp2(path):
    digest=sha256();n=0
    with urlopen(Request(HP2_URL,headers={"User-Agent":"MeteoPortinatx bounded HP2 audit/1"}),timeout=120) as response:
        final=response.geturl()
        if urlparse(final).scheme!="https" or urlparse(final).hostname!=urlparse(HP2_URL).hostname:
            raise ValueError("unexpected provider redirect")
        declared=response.headers.get("Content-Length")
        if declared and int(declared)>MAX_BYTES:raise ValueError("size exceeds budget")
        with path.open("xb") as out:
            while block:=response.read(1024**2):
                n+=len(block)
                if n>MAX_BYTES:raise ValueError("byte limit")
                digest.update(block);out.write(block)
        info={"etag":response.headers.get("ETag"),"last_modified":response.headers.get("Last-Modified")}
    if not n or (declared and n!=int(declared)):raise ValueError("incomplete HP2")
    return {"url":HP2_URL,"resolved_url":final,"bytes":n,"sha256":digest.hexdigest(),**info}


def diagnostic_height(z,agl,terrain):
    if not all(valid(v) for v in (z,agl,terrain)) or not 0<agl<=3000:raise ValueError("invalid height")
    gp=z/G0
    if not -500<gp<12000:raise ValueError("geopotential QC")
    geo=R*gp/(R-gp)
    return {"geopotential_height_m":gp,"nominal_reference_m":gp-agl,
            "spherical_reference_m":geo-agl,"nominal_delta_m":gp-agl-terrain,
            "spherical_delta_m":geo-agl-terrain}


def decode(path,sp2,points,out):
    import eccodes as e
    inventory={};fields={}
    with path.open("rb") as stream:
        while True:
            start=stream.tell()
            gid=e.codes_grib_new_from_file(stream)
            if gid is None:break
            try:
                key=tuple(e.codes_get(gid,k) for k in ("discipline","parameterCategory","parameterNumber","typeOfLevel"))
                inventory[str(key)]=inventory.get(str(key),0)+1
                if key!=(0,3,4,"heightAboveGround"):continue
                h=e.codes_get(gid,"level")
                if h not in LEVELS or e.codes_get(gid,"endStep")!=0:continue
                if h in fields:raise ValueError("duplicate HP2 geopotential field")
                meta={k:e.codes_get(gid,k) for k in ("centre","subCentre","dataDate","dataTime","validityDate",
                      "validityTime","stepType","stepUnits","gridType","generatingProcessIdentifier","units",
                      "typeOfFirstFixedSurface","tablesVersion","localTablesVersion")}
                if (meta["centre"]!="lfpw" or meta["dataDate"]!=20261220 or meta["dataTime"]!=1200
                        or meta["validityDate"]!=20261220 or meta["validityTime"]!=1200
                        or meta["stepType"]!="instant" or meta["stepUnits"]!=1 or meta["gridType"]!="regular_ll"
                        or meta["generatingProcessIdentifier"]!=sp2["metadata"]["generatingProcessIdentifier"]
                        or e.codes_get(gid,"md5GridSection")!=sp2["grid_sha"]
                        or meta["units"].replace(" ","") not in ("m**2s**-2","m2s-2","m^2s^-2")):
                    raise ValueError("HP2/SP2 metadata mismatch")
                raw=e.codes_get_message(gid)
                filename=f"HP2-Z-{h}m-lead0.grib2"
                (out/filename).write_bytes(raw)
                values=[]
                for k,ref in sorted(points.items()):
                    pt=e.codes_grib_find_nearest(gid,*ref["cell"])[0]
                    cell=(round(float(pt["lat"]),6),round((float(pt["lon"])+180)%360-180,6))
                    if tuple(ref["cell"])!=cell:raise ValueError("HP2 cell mismatch")
                    v=float(pt["value"])
                    values.append({"key":list(k),"cell":list(cell),"sp2_m":ref["height_m"],"z_m2_s2":v,
                                   **diagnostic_height(v,h,ref["height_m"])})
                fields[h]={"height_agl_m":h,"metadata":meta,"source_offset":start,
                           "filename":filename,"bytes":len(raw),"sha256":sha256(raw).hexdigest(),
                           "values":values}
            finally:e.codes_release(gid)
    return fields,inventory


def replay(out):
    sp2,points=read_sp2()
    out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"HP2.grib2"
        source=fetch_hp2(path)
        fields,inventory=decode(path,sp2,points,out)
    summary={}
    for h,f in sorted(fields.items()):
        a=[x["nominal_delta_m"] for x in f["values"]]
        b=[x["spherical_delta_m"] for x in f["values"]]
        summary[h]={"nominal":stats(a),"spherical":stats(b),
                    "nominal_within_1m":sum(abs(x)<=TOLERANCE for x in a),
                    "spherical_within_1m":sum(abs(x)<=TOLERANCE for x in b)}
    complete=set(fields)==set(LEVELS)
    report={"schema":"arome-hp2-vertical-witness/1","cycle":CYCLE,"source":source,
            "sp2_artifact":SP2_ARTIFACT,"sp2_field_sha256":sp2["field_sha256"],
            "inventory":inventory,"expected_levels_m":list(LEVELS),"fields":fields,"summary":summary,
            "complete":complete,"full_hp2_package_archived":False,"selected_native_messages_archived":True,
            "official_vertical_datum_verified":False,"internal_terrain_verified":False,
            "m2s_enabled":False,"calibrated":False,
            "note":"Cross-variable output-grid consistency diagnostic. Nominal geopotential conversion and conventional spherical conversion are both reported without threshold tuning. No internal terrain or observed datum proof. Entire HP2 hashed, only exact selected source messages retained."}
    raw=json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n"
    (out/"receipt.json").write_text(raw,encoding="utf-8")
    print(json.dumps({"source":source,"complete":complete,"summary":summary,
                      "receipt_sha256":sha256(raw.encode()).hexdigest(),"m2s_enabled":False}))
    if not complete:raise ValueError("incomplete fixed HP2 level support")
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    replay(p.parse_args().out)
