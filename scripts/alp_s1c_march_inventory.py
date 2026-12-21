"""Bounded public CDSE metadata inventory for the March snow discrepancy.

No raster download, credentials, inference of wet snow, or production scoring.
"""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import urllib.parse
import urllib.request
import unittest
import uuid

BASE = "https://catalogue.dataspace.copernicus.eu/odata/v1/Products"
START = "2026-03-14T00:00:00Z"
END = "2026-03-17T00:00:00Z"
BBOX = [1.42, 42.28, 2.22, 42.68]
MAX_BYTES = 2*1024*1024
TOP = 100
FILTER = ("Collection/Name eq 'SENTINEL-1' and contains(Name,'S1C_IW_GRDH') "
          "and ContentDate/Start ge "+START+" and ContentDate/Start lt "+END+
          " and OData.CSC.Intersects(area=geography'SRID=4326;"
          "POLYGON((1.42 42.28,2.22 42.28,2.22 42.68,1.42 42.68,1.42 42.28))')")
URL = BASE+"?"+urllib.parse.urlencode({"$filter":FILTER,"$expand":"Attributes",
                                      "$orderby":"ContentDate/Start asc","$top":TOP,"$count":"true"})


def time(s):
    t = dt.datetime.fromisoformat(s.replace("Z","+00:00"))
    if t.utcoffset() != dt.timedelta(0):
        raise ValueError("non-UTC or missing timezone")
    return t


def parse(obj):
    values = obj["value"]
    count = obj.get("@odata.count")
    if (not isinstance(values,list) or type(count) is not int or count < 0
            or count != len(values) or len(values)>TOP or obj.get("@odata.nextLink")):
        raise ValueError("incomplete or ambiguous catalogue page")
    result, ids = [], set()
    for x in values:
        id_ = str(uuid.UUID(x["Id"]))
        name = x["Name"]
        if id_ in ids or not name.startswith("S1C_IW_GRDH_"):
            raise ValueError("unexpected identity")
        ids.add(id_)
        start,end = x["ContentDate"]["Start"],x["ContentDate"]["End"]
        if not time(START)<=time(start)<time(END) or time(end)<time(start):
            raise ValueError("out-of-window or reversed sensing time")
        attrs={}
        for a in x.get("Attributes",[]):
            key = a["Name"]
            value = a["Value"]
            if key in attrs and attrs[key] != value:
                raise ValueError("conflicting metadata")
            attrs[key]=value
        relative = attrs.get("relativeOrbitNumber")
        direction = attrs.get("orbitDirection")
        try:
            orbit = int(relative)
            if not 1<=orbit<=175 or isinstance(relative,bool):
                orbit=None
        except (ValueError,TypeError):
            orbit=None
        direction = str(direction).upper() if direction is not None else None
        if direction not in ("ASCENDING","DESCENDING"):
            direction=None
        footprint=x.get("GeoFootprint")
        has_geometry=isinstance(footprint,dict) and footprint.get("type") in ("Polygon","MultiPolygon") and bool(footprint.get("coordinates"))
        result.append(dict(id=id_,name=name,sensing_start=start,sensing_end=end,
                           relative_orbit=orbit,orbit_direction=direction,
                           absolute_orbit=attrs.get("orbitNumber"),polarisation=attrs.get("polarisationChannels"),
                           product_type=attrs.get("productType"),geo_footprint=footprint,
                           metadata_candidate=orbit is not None and direction is not None and has_geometry,
                           raster_verified=False,wet_snow=False))
    return dict(count=count,items=result,query_bbox=BBOX,query_start=START,query_end_exclusive=END,
                catalogue_complete=True,spatial_support_verified=False,operational=False)


def run(out):
    out.mkdir(parents=True,exist_ok=True)
    (out/"request.json").write_text(json.dumps({"url":URL,"max_bytes":MAX_BYTES,"issued_utc":dt.datetime.now(dt.timezone.utc).isoformat()}))
    with urllib.request.urlopen(urllib.request.Request(URL,headers={"Accept":"application/json"}),timeout=30) as resp:
        if urllib.parse.urlsplit(resp.geturl()).hostname != urllib.parse.urlsplit(BASE).hostname:
            raise ValueError("unexpected catalogue redirect")
        raw=resp.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:
            raise ValueError("metadata byte ceiling exceeded")
    (out/"catalogue.json").write_bytes(raw)
    (out/"source.sha256").write_text(hashlib.sha256(raw).hexdigest()+"  catalogue.json\n")
    result=parse(json.loads(raw))
    result["source_sha256"]=hashlib.sha256(raw).hexdigest()
    (out/"inventory.json").write_text(json.dumps(result,sort_keys=True,allow_nan=False))
    print("S1C catalogue items:",result["count"],"metadata candidates:",sum(x["metadata_candidate"] for x in result["items"]))


class Tests(unittest.TestCase):
    def item(self):
        return {"Id":"12345678-1234-1234-1234-123456789abc","Name":"S1C_IW_GRDH_1SDV_TEST",
                "ContentDate":{"Start":"2026-03-15T06:00:00Z","End":"2026-03-15T06:00:25Z"},
                "Attributes":[{"Name":"relativeOrbitNumber","Value":42},{"Name":"orbitDirection","Value":"ASCENDING"}],
                "GeoFootprint":{"type":"Polygon","coordinates":[[[1.42,42.28],[2.22,42.28],[2.22,42.68],[1.42,42.28]]]}}
    def test_empty(self):
        self.assertEqual(parse({"value":[],"@odata.count":0})["count"],0)
    def test_candidate(self):
        self.assertTrue(parse({"value":[self.item()],"@odata.count":1})["items"][0]["metadata_candidate"])
    def test_unknown(self):
        x=self.item(); x["Attributes"]=[]
        self.assertFalse(parse({"value":[x],"@odata.count":1})["items"][0]["metadata_candidate"])
    def test_incomplete(self):
        for obj in ({"value":[],"@odata.count":1},{"value":[],"@odata.count":0,"@odata.nextLink":"next"}):
            with self.assertRaises(ValueError): parse(obj)
    def test_date(self):
        x=self.item(); x["ContentDate"]["Start"]="2026-03-17T00:00:00Z"
        with self.assertRaises(ValueError): parse({"value":[x],"@odata.count":1})
    def test_duplicate(self):
        with self.assertRaises(ValueError): parse({"value":[self.item(),self.item()],"@odata.count":2})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    if a.self_test:
        raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful())
    if a.output is None: p.error("--output required")
    run(a.output)
