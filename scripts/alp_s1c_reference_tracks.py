"""Same-track Sentinel-1C reference inventory; no physical dry-snow attribution."""
import argparse
import base64
import tempfile
import datetime as dt
import hashlib
import json
from pathlib import Path
import urllib.parse
import urllib.request
import uuid
import zipfile
import unittest

from shapely.geometry import shape, box
from shapely.ops import transform
from pyproj import Transformer
import alp_s1c_march_inventory as initial

ZIP_SHA = "7ba4bf0777d8aabba2ca24a90b4d72764d710b4eda3fefd3d2bb94a4deff46b4"
SOURCE_SHA = "6d04e8f62aa6473f7985b2ea8c66f59f5385d0baf6e8ab2a3cf3de2cbc88beba"
START, END = "2026-02-14T00:00:00Z", "2026-04-16T00:00:00Z"
BOXES = {"cerdanya":(1.80,42.28,2.04,42.48), "andorra":(1.42,42.44,1.80,42.66), "capcir":(1.96,42.48,2.22,42.68)}
ANCHORS = {"cf63185f-3b0e-493f-a7ac-657870260e49":(110,"DESCENDING"),
           "6d84a9cc-ae91-47da-9bce-28e4613b7cce":(132,"ASCENDING")}
TOP, LIMIT = 100, 2*1024*1024
FILTER = initial.FILTER.replace(initial.START,START).replace(initial.END,END)
URL = initial.BASE+"?"+urllib.parse.urlencode({"$filter":FILTER,"$expand":"Attributes",
                                      "$orderby":"ContentDate/Start asc","$top":TOP,"$count":"true"})
PROJECT = Transformer.from_crs("EPSG:4326","EPSG:3035",always_xy=True).transform


def sha(b):
    return hashlib.sha256(b).hexdigest()


def restore(path):
    if sha(path.read_bytes()) != ZIP_SHA:
        raise ValueError("original ZIP mismatch")
    with zipfile.ZipFile(path) as z:
        if set(z.namelist()) != {"inventory.json","request.json","catalogue.json","source.sha256"} or len(z.namelist())!=4 or z.testzip() is not None:
            raise ValueError("original ZIP roster or CRC mismatch")
        raw = z.read("catalogue.json")
        frozen = json.loads(z.read("inventory.json"))
        if sha(raw)!=SOURCE_SHA or frozen["source_sha256"]!=SOURCE_SHA:
            raise ValueError("original catalogue mismatch")
        replay=initial.parse(json.loads(raw))
        replay["source_sha256"]=SOURCE_SHA
        if replay!=frozen:
            raise ValueError("original catalogue replay mismatch")
    anchors={}
    for x in frozen["items"]:
        if x["id"] in ANCHORS:
            if (x["relative_orbit"],x["orbit_direction"])!=ANCHORS[x["id"]]:
                raise ValueError("anchor metadata mismatch")
            anchors[x["id"]]=x
    if set(anchors)!=set(ANCHORS):
        raise ValueError("missing anchor")
    return anchors


def footprint(g):
    geom=shape(g)
    if geom.is_empty or not geom.is_valid or geom.geom_type not in ("Polygon","MultiPolygon"):
        raise ValueError("invalid footprint")
    return {k:float(transform(PROJECT,geom.intersection(box(*b))).area/
                    transform(PROJECT,box(*b)).area) for k,b in BOXES.items()}


def parse_page(obj):
    values=obj["value"]
    if (not isinstance(values,list) or type(obj.get("@odata.count")) is not int
            or obj["@odata.count"]!=len(values) or len(values)>TOP or obj.get("@odata.nextLink")):
        raise ValueError("incomplete catalogue")
    groups,ids={},set()
    for x in values:
        id_=str(uuid.UUID(x["Id"]))
        name=x["Name"]
        fields=name.split("_")
        if id_ in ids or fields[:4]!=["S1C","IW","GRDH","1SDV"] or len(fields) not in (9,10):
            raise ValueError("unexpected identity or polarization")
        ids.add(id_)
        start,end=x["ContentDate"]["Start"],x["ContentDate"]["End"]
        ts,te=initial.time(start),initial.time(end)
        if not initial.time(START)<=ts<initial.time(END) or te<ts:
            raise ValueError("invalid sensing interval")
        if ts.strftime("%Y%m%dT%H%M%S")!=fields[4] or te.strftime("%Y%m%dT%H%M%S")!=fields[5]:
            raise ValueError("name/time mismatch")
        attrs={}
        for a in x.get("Attributes",[]):
            k,v=a["Name"],a["Value"]
            if k in attrs and attrs[k]!=v:
                raise ValueError("conflicting metadata")
            attrs[k]=v
        orbit=attrs.get("relativeOrbitNumber")
        direction=attrs.get("orbitDirection")
        pol=attrs.get("polarisationChannels")
        product=attrs.get("productType")
        if type(orbit) is not int or not 1<=orbit<=175 or direction not in ("ASCENDING","DESCENDING") or pol!="VV&VH":
            raise ValueError("missing or unexpected orbital metadata")
        if product not in ("IW_GRDH_1S","IW_GRDH_1S-COG"):
            raise ValueError("unexpected product type")
        if str(attrs.get("orbitNumber")).zfill(6)!=fields[6]:
            raise ValueError("absolute orbit mismatch")
        key="_".join(fields[:8])
        rec=dict(sensing_start=start,sensing_end=end,relative_orbit=orbit,orbit_direction=direction,
                 polarisation=pol,absolute_orbit=attrs["orbitNumber"])
        cov=footprint(x["GeoFootprint"])
        group=groups.setdefault(key,dict(acquisition_key=key,**rec,products=[]))
        if any(group[k]!=v for k,v in rec.items()) or any(p["product_type"]==product for p in group["products"]):
            raise ValueError("ambiguous acquisition representation")
        group["products"].append(dict(id=id_,name=name,product_type=product,coverage=cov))
    return list(groups.values())


def select(groups, anchors):
    out={}
    for id_,a in anchors.items():
        ta=initial.time(a["sensing_start"])
        rows=[]
        for g in groups:
            if (g["relative_orbit"],g["orbit_direction"],g["polarisation"])!=(a["relative_orbit"],a["orbit_direction"],a["polarisation"]):
                continue
            delta=(initial.time(g["sensing_start"])-ta).total_seconds()
            if abs(delta)<60:
                continue
            products=[p for p in g["products"] if min(p["coverage"].values())>=.999]
            if not products:
                continue
            # Prefer COG only as a candidate for bounded range transport, not as RTC.
            products.sort(key=lambda p:(p["product_type"]!="IW_GRDH_1S-COG",p["id"]))
            rows.append(dict(acquisition_key=g["acquisition_key"],sensing_start=g["sensing_start"],
                             relative_orbit=g["relative_orbit"],orbit_direction=g["orbit_direction"],
                             offset_seconds=delta,preferred_product=products[0],
                             formats=len(products),dry_reference_verified=False,
                             rtc_verified=False,wet_snow=None))
        out[id_]=sorted(rows,key=lambda x:(abs(x["offset_seconds"]),x["sensing_start"]))
    return out


def run(original,out):
    anchors=restore(original)
    out.mkdir(parents=True,exist_ok=True)
    (out/"request.json").write_text(json.dumps({"url":URL,"max_bytes":LIMIT,"issued_utc":dt.datetime.now(dt.timezone.utc).isoformat()}))
    with urllib.request.urlopen(urllib.request.Request(URL,headers={"Accept":"application/json"}),timeout=30) as resp:
        if urllib.parse.urlsplit(resp.geturl()).hostname!=urllib.parse.urlsplit(initial.BASE).hostname:
            raise ValueError("unexpected redirect")
        raw=resp.read(LIMIT+1)
        if len(raw)>LIMIT:
            raise ValueError("byte ceiling exceeded")
    (out/"catalogue.json").write_bytes(raw)
    (out/"source.sha256").write_text(sha(raw)+"  catalogue.json\n")
    obj=json.loads(raw)
    groups=parse_page(obj)
    candidates=select(groups,anchors)
    receipt=dict(source_sha256=sha(raw),original_zip_sha256=ZIP_SHA,original_catalogue_sha256=SOURCE_SHA,
                 catalogue_complete=True,products=obj["@odata.count"],acquisitions=len(groups),
                 candidates=candidates,operational=False,physical_validation=False)
    (out/"reference-inventory.json").write_text(json.dumps(receipt,sort_keys=True,allow_nan=False))
    print("S1C reference products",receipt["products"],"acquisitions",receipt["acquisitions"])
    for id_,rows in candidates.items():
        print("TRACK",ANCHORS[id_], "candidates",len(rows),[(x["sensing_start"],x["offset_seconds"]) for x in rows])


class Tests(unittest.TestCase):
    def test_frozen_original(self):
        fixture = Path(__file__).resolve().parents[1] / 'tests/fixtures/s1c-march-public-metadata.zip.b64'
        raw = base64.b64decode(fixture.read_text().strip(), validate=True)
        self.assertEqual(len(raw), 3846)
        self.assertEqual(sha(raw), ZIP_SHA)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'frozen.zip'
            p.write_bytes(raw)
            self.assertEqual(set(restore(p)), set(ANCHORS))
    def item(self):
        return {"Id":"12345678-1234-1234-1234-123456789abc",
                "Name":"S1C_IW_GRDH_1SDV_20260303T174607_20260303T174632_006600_00DB20_F033_COG.SAFE",
                "ContentDate":{"Start":"2026-03-03T17:46:07Z","End":"2026-03-03T17:46:32Z"},
                "Attributes":[{"Name":k,"Value":v} for k,v in {"relativeOrbitNumber":132,"orbitDirection":"ASCENDING","polarisationChannels":"VV&VH","productType":"IW_GRDH_1S-COG","orbitNumber":6600}.items()],
                "GeoFootprint":{"type":"Polygon","coordinates":[[[1,42],[3,42],[3,43],[1,43],[1,42]]]}}
    def test_select(self):
        g=parse_page({"value":[self.item()],"@odata.count":1})
        a={"a":{"relative_orbit":132,"orbit_direction":"ASCENDING","polarisation":"VV&VH","sensing_start":"2026-03-15T17:46:07Z"}}
        row=select(g,a)["a"][0]
        self.assertEqual(row["offset_seconds"],-12*86400)
        self.assertIsNone(row["wet_snow"])
        a["a"]["relative_orbit"]=110
        self.assertEqual(select(g,a)["a"],[])
    def test_pagination(self):
        with self.assertRaises(ValueError): parse_page({"value":[],"@odata.count":0,"@odata.nextLink":"next"})
    def test_count(self):
        with self.assertRaises(ValueError): parse_page({"value":[],"@odata.count":1})
    def test_duplicate(self):
        with self.assertRaises(ValueError): parse_page({"value":[self.item(),self.item()],"@odata.count":2})
    def test_missing_orbit(self):
        x=self.item(); x["Attributes"]=[]
        with self.assertRaises(ValueError): parse_page({"value":[x],"@odata.count":1})
    def test_geometry(self):
        x=self.item(); x["GeoFootprint"]={"type":"Polygon","coordinates":[[[1,42],[3,43],[1,43],[3,42],[1,42]]]}
        with self.assertRaises(ValueError): parse_page({"value":[x],"@odata.count":1})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--original",type=Path)
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    if a.self_test:
        raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful())
    if not a.original or not a.output: p.error("--original and --output required")
    run(a.original,a.output)
