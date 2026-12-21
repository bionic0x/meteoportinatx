"""Research-only Sentinel-1 SAFE member streaming; exact March pilot.

Frozen catalogue witness #746, artifact 17468402330. Original SAFE members
are not the provider's packaged ZIP. No claim of ZIP identity or RTC.
"""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import tempfile
import unittest
from urllib.parse import urlparse
from urllib.request import build_opener, Request
import xml.etree.ElementTree as ET

from alp_xema_sar_march import NoRedirect, canon, sha
from alp_xema_march_protected import ROOT_SHA

CATALOGUE_SHA = "313b4a15703be589db3a1871ae79a34224843b8a1a17c772cc21a8aa2912f536"
CATALOGUE_ZIP_SHA = "88ad14f31f59057b3f78fbae8b258970ded610e69a18e513f2f8600d9b2b4ba8"
# UUID, exact SAFE name, size of provider catalogue representation, catalogue MD5.
ROWS = (
("f018a61a-887a-4f7d-a9a5-739abb31038d","S1C_IW_GRDH_1SDV_20260314T060008_20260314T060033_006756_00DA65_0BC3.SAFE",1787783191,"3bac70032b5da2e2f634d565bf3e6fef"),
("b3d27eef-7a68-4b0f-b44a-f5d2abbf9ed9","S1C_IW_GRDH_1SDV_20260302T060008_20260302T060033_006581_00D465_979E.SAFE",1787735585,"faed326f4248acef82612342338bba7b"),
("4804546e-ee0a-4b71-b8cc-9fb98b40b071","S1C_IW_GRDH_1SDV_20260326T060009_20260326T060034_006931_00E063_E977.SAFE",1787760708,"e01ea2fb788cbb5f31b1bd1b1ae217b7"),
("9975458a-ca93-478b-979f-3fd4fb2c0b62","S1C_IW_GRDH_1SDV_20260315T174607_20260315T174632_006778_00DB20_C944.SAFE",1759466771,"0903cdf657e8aec288664895aa53f193"),
("a3416997-a398-4f14-be79-848078f5e2b6","S1C_IW_GRDH_1SDV_20260303T174607_20260303T174632_006603_00D51E_CC96.SAFE",1759412241,"e9abf761dafb0e4162079cbf1938e527"),
("65b41098-9e53-4284-b174-13ced0a52fa1","S1C_IW_GRDH_1SDV_20260327T174607_20260327T174632_006953_00E115_0C48.SAFE",1759441527,"ed5a8a35cbb78f25eb46ae3f30e1ad97"),
)
PILOT = ROWS[0][0]
PREFIX = "alp/runs/s1c-safe-march-20261221"
CATALOGUE = "https://catalogue.dataspace.copernicus.eu/odata/v1/Products"
BLOCK = 8 * 1024 * 1024
SMALL = 2 * 1024 * 1024
SCENE_CAP = 2_200_000_000
MARGIN = 512 * 1024 * 1024


def require(ok, message):
    if not ok:
        raise ValueError(message)


def safe_path(name):
    require(isinstance(name,str) and not any(c in name for c in ("\\","\x00",":","?","#","%")), "unsafe member")
    p = PurePosixPath(name)
    require(not p.is_absolute() and ".." not in p.parts and p.parts, "unsafe member")
    return p.as_posix()


def s3_prefix(name):
    day = name.split("_")[4][:8]
    require(re.fullmatch(r"20260[234][0-3][0-9]",day), "unexpected day")
    return "Sentinel-1/SAR/IW_GRDH_1S/"+day[:4]+"/"+day[4:6]+"/"+day[6:]+"/"+name+"/"


def verify_catalogue(raw,row):
    pid,name,size,md5=row
    p=json.loads(raw)
    require(p["Id"]==pid and p["Name"]==name and p["ContentLength"]==size and p["Online"] is True, "live product identity")
    require(p["S3Path"]=="/eodata/"+s3_prefix(name).rstrip("/"), "S3 identity")
    require([c["Value"].lower() for c in p["Checksum"] if c["Algorithm"]=="MD5"]==[md5], "catalogue checksum changed")
    return p


def small_http(url):
    with build_opener(NoRedirect()).open(Request(url,headers={"Accept":"application/json"}),timeout=45) as r:
        require(r.status==200 and r.geturl()==url,"catalogue transport")
        raw=r.read(SMALL+1)
    require(0<len(raw)<=SMALL,"catalogue byte cap")
    return raw


def manifest(raw):
    require(0<len(raw)<=SMALL and b"<!DOCTYPE" not in raw.upper() and b"<!ENTITY" not in raw.upper(),"manifest XML cap")
    root=ET.fromstring(raw)
    objects={}
    for obj in root.findall(".//{*}dataObject"):
        bs=obj.find("{*}byteStream")
        require(bs is not None,"missing byteStream")
        loc=bs.find("{*}fileLocation")
        ck=bs.find("{*}checksum")
        require(loc is not None and ck is not None and ck.text and ck.attrib.get("checksumName","").upper()=="MD5","manifest checksum")
        rel=safe_path(loc.attrib["href"])
        n=int(bs.attrib["size"])
        md5=ck.text.strip().lower()
        require(rel!="manifest.safe" and rel not in objects and 0<n<=SCENE_CAP and re.fullmatch(r"[a-f0-9]{32}",md5),"manifest member")
        objects[rel]={"size":n,"md5":md5}
    require(len(objects)==13,"expected 13 manifest objects; inspect different roster")
    for pol in ("vv","vh"):
        require(sum(p.startswith("measurement/") and ("-"+pol+"-") in p and p.endswith(".tiff") for p in objects)==1,"missing or ambiguous polarization")
    require(sum(v["size"] for v in objects.values())+len(raw)<=SCENE_CAP,"scene cap")
    return objects


def inventory(client,prefix):
    r=client.list_objects_v2(Bucket="eodata",Prefix=prefix,MaxKeys=40)
    require(r.get("ResponseMetadata",{}).get("HTTPStatusCode")==200 and not r.get("IsTruncated"),"incomplete SAFE listing")
    result={}
    for item in r.get("Contents",[]):
        k=item["Key"]
        require(k.startswith(prefix) and type(item["Size"]) is int and 0<item["Size"]<=SCENE_CAP,"unexpected S3 object")
        rel=safe_path(k[len(prefix):])
        require(k==prefix+rel and rel not in result,"duplicate or noncanonical S3 key")
        result[rel]=item["Size"]
    require(0<len(result)<=40 and 0<result.get("manifest.safe",0)<=SMALL,"manifest absent")
    return result


def stream_digest(stream,size,out=None):
    h,m=hashlib.sha256(),hashlib.md5()
    n=0
    while True:
        chunk=stream.read(BLOCK)
        if not chunk:break
        n+=len(chunk)
        require(n<=size,"stream exceeds declared size")
        h.update(chunk);m.update(chunk)
        if out is not None:out.write(chunk)
    require(n==size,"short stream")
    return {"size":n,"sha256":h.hexdigest(),"md5":m.hexdigest()}


def s3_read(client,key,size,out=None):
    r=client.get_object(Bucket="eodata",Key=key)
    with contextlib.closing(r["Body"]) as body:
        require(r.get("ResponseMetadata",{}).get("HTTPStatusCode")==200 and r["ContentLength"]==size,"S3 length")
        return stream_digest(body,size,out)


def check_listing(listing,objects,manifest_size):
    require(listing=={"manifest.safe":manifest_size,**{k:v["size"] for k,v in objects.items()}},"SAFE listing differs from manifest")


def private_small(store,path,raw):
    store.put(path,raw)
    require(store.get(path)==raw,"small object readback")
    return {"sha256":sha(raw),"bytes":len(raw)}


def drive_read(store,rel,size,md5,expected_sha=None):
    meta=store.stat(rel)
    require(meta is not None and meta["size"]==size and re.fullmatch(r"[a-f0-9]{64}",meta["sha256"] or ""),"Drive metadata")
    require(re.fullmatch(r"[A-Za-z0-9_-]+",meta["id"]),"Drive file ID")
    url=f"{store.API}/files/{meta['id']}?alt=media"
    with build_opener(NoRedirect()).open(Request(url,headers=store._auth()),timeout=120) as r:
        require(r.status==200 and r.geturl()==url,"Drive readback transport")
        actual=stream_digest(r,size)
    require(actual["sha256"]==meta["sha256"] and actual["md5"]==md5 and (expected_sha is None or actual["sha256"]==expected_sha),"Drive content readback")
    return actual


def session_url(url):
    p=urlparse(url)
    require(p.scheme=="https" and p.netloc=="www.googleapis.com" and p.path=="/upload/drive/v3/files" and not p.fragment,"unexpected resumable upload URL")
    return url


def upload_file(store,rel,path,record):
    require(store.stat(rel) is None,"existing destination; do not overwrite")
    size=record["size"]
    parent,_,name=rel.rpartition("/")
    folder=store._folder(parent,create=True)
    st,headers,_=store._json("POST",store.UPLOAD,{"name":name,"parents":[folder]},
           {"X-Upload-Content-Length":str(size),"X-Upload-Content-Type":"application/octet-stream"})
    require(st==200,"Drive upload initiation")
    url=session_url({k.lower():v for k,v in headers.items()}["location"])
    offset=0
    # Deliberately no retries or resumption of an unverified upload session.
    # Completed members are independently read back on the next approved run.
    with path.open("rb") as f:
        while offset<size:
            chunk=f.read(min(BLOCK,size-offset))
            require(bool(chunk),"short staged file")
            end=offset+len(chunk)-1
            st,hd,raw=store.http("PUT",url,{**store._auth(),"Content-Length":str(len(chunk)),
                             "Content-Range":f"bytes {offset}-{end}/{size}"},chunk)
            if end+1<size:
                require(st==308 and {k.lower():v for k,v in hd.items()}.get("range")==f"bytes=0-{end}","upload offset mismatch")
            else:
                require(st in (200,201),"upload completion")
                meta=json.loads(raw)
                require(int(meta["size"])==size and meta["sha256Checksum"]==record["sha256"],"upload checksum mismatch")
            offset=end+1
        require(not f.read(1),"staged file grew")
    return drive_read(store,rel,size,record["md5"],record["sha256"])


def run(store,client,stage):
    report=dict(schema="alp-s1c-safe-stream-pilot/1",catalogue_sha256=CATALOGUE_SHA,
                catalogue_zip_sha256=CATALOGUE_ZIP_SHA,products={},pilot=PILOT,
                packaged_zip_verified=False,rtc_verified=False,physical_validation=False,operational=False,ledger_eligible=False)
    prepared={}
    for row in ROWS:
        pid,name,_,_=row
        rec={"name":name,"status":"HOLD"}
        report["products"][pid]=rec
        try:
            raw=small_http(CATALOGUE+"("+pid+")")
            verify_catalogue(raw,row)
            root=f"{PREFIX}/{pid}"
            rec["catalogue"]=private_small(store,root+"/catalogue/"+sha(raw)+".json",raw)
            prefix=s3_prefix(name)
            listing=inventory(client,prefix)
            listing_raw=canon(listing)
            rec["listing"]=private_small(store,root+"/listing/"+sha(listing_raw)+".json",listing_raw)
            import io
            f=io.BytesIO()
            s3_read(client,prefix+"manifest.safe",listing["manifest.safe"],f)
            raw=f.getvalue()
            rec["manifest"]=private_small(store,root+"/manifest/"+sha(raw)+".safe",raw)
            objects=manifest(raw)
            check_listing(listing,objects,len(raw))
            rec.update(status="MANIFEST_ROSTER_VERIFIED",objects=len(objects),member_bytes=sum(v["size"] for v in objects.values())+len(raw))
            prepared[pid]=(prefix,raw,objects)
        except Exception as e:
            rec.update(error_type=type(e).__name__)
    rec=report["products"][PILOT]
    try:
        require(PILOT in prepared,"pilot preflight not verified")
        prefix,raw,objects=prepared[PILOT]
        root=f"{PREFIX}/{PILOT}/{rec['name']}"
        quota=store.quota()
        require(quota is not None,"Drive quota unavailable")
        free=quota.get("libre_bytes")
        require(free is None or free>=rec["member_bytes"]+MARGIN,"Drive free space")
        require(shutil.disk_usage(stage).free>=max(v["size"] for v in objects.values())+MARGIN,"staging free space")
        rec["members"]={}
        private_small(store,root+"/manifest.safe",raw)
        # One member at a time; the next does not start until byte-level remote readback passes.
        for rel,v in sorted(objects.items()):
            dest=root+"/"+rel
            if store.stat(dest) is not None:
                actual=drive_read(store,dest,v["size"],v["md5"])
            else:
                with tempfile.TemporaryDirectory(dir=stage) as tmp:
                    p=Path(tmp)/"member"
                    with p.open("xb") as f:actual=s3_read(client,prefix+rel,v["size"],f)
                    require(actual["md5"]==v["md5"],"original member MD5 mismatch")
                    actual=upload_file(store,dest,p,actual)
            rec["members"][rel]=actual
        require(set(rec["members"])==set(objects),"incomplete member readback")
        rec["status"]="SAFE_MEMBERS_ARCHIVED"
    except Exception as e:
        rec.update(status="HOLD",error_type=type(e).__name__)
    report["status"]="PILOT_SAFE_MEMBERS_ARCHIVED" if rec["status"]=="SAFE_MEMBERS_ARCHIVED" else "HOLD"
    report["sha256_receipt"]=sha(canon(report))
    private_small(store,PREFIX+"/receipts/"+report["sha256_receipt"]+".json",canon(report))
    return report


class Tests(unittest.TestCase):
    def sample(self):
        names=["measurement/s1-vv-a.tiff","measurement/s1-vh-a.tiff"]+[f"annotation/a{i}.xml" for i in range(11)]
        raw=("<root>"+"".join(f'<dataObject><byteStream size="3"><fileLocation href="./{n}"/><checksum checksumName="MD5">900150983cd24fb0d6963f7d28e17f72</checksum></byteStream></dataObject>' for n in names)+"</root>").encode()
        return raw
    def test_roster(self):
        self.assertEqual(len({r[0] for r in ROWS}),6)
        self.assertEqual(sum(r[2] for r in ROWS),10641600023)
        self.assertTrue(s3_prefix(ROWS[0][1]).endswith(ROWS[0][1]+"/"))
    def test_manifest(self):
        raw=self.sample();o=manifest(raw)
        self.assertEqual(len(o),13)
        check_listing({"manifest.safe":len(raw),**{k:3 for k in o}},o,len(raw))
        with self.assertRaises(ValueError):check_listing({"manifest.safe":len(raw)},o,len(raw))
    def test_paths_and_xml(self):
        for bad in ("../x","/x","a/../x","a\\x"):
            with self.assertRaises(ValueError):safe_path(bad)
        with self.assertRaises(ValueError):manifest(b"<!DOCTYPE a><a/>")
    def test_stream(self):
        import io
        self.assertEqual(stream_digest(io.BytesIO(b"abc"),3)["sha256"],sha(b"abc"))
        for size in (2,4):
            with self.assertRaises(ValueError):stream_digest(io.BytesIO(b"abc"),size)
    def test_session_host(self):
        self.assertTrue(session_url("https://www.googleapis.com/upload/drive/v3/files?upload_id=test"))
        for url in ("http://www.googleapis.com/upload/drive/v3/files","https://www.googleapis.com.evil.invalid/upload/drive/v3/files"):
            with self.assertRaises(ValueError):session_url(url)
    def test_upload_chunks(self):
        from unittest.mock import patch
        import io
        payload=b"abcdefg"
        record=stream_digest(io.BytesIO(payload),len(payload))
        class FakeStore:
            UPLOAD="unused"
            def stat(self,rel):return None
            def _folder(self,parent,create):return "parent"
            def _auth(self):return {}
            def _json(self,*a):return 200,{"Location":"https://www.googleapis.com/upload/drive/v3/files?upload_id=test"},b""
            def __init__(self):self.calls=[]
            def http(self,method,url,headers,chunk):
                self.calls.append((headers["Content-Range"],chunk))
                end=sum(len(c[1]) for c in self.calls)-1
                if end+1<len(payload):return 308,{"Range":f"bytes=0-{end}"},b""
                return 200,{},canon({"size":len(payload),"sha256Checksum":record["sha256"]})
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"test"
            p.write_bytes(payload)
            s=FakeStore()
            with patch(__name__+".BLOCK",3),patch(__name__+".drive_read",return_value=record) as rd:
                self.assertEqual(upload_file(s,"root/a",p,record),record)
                rd.assert_called_once_with(s,"root/a",7,record["md5"],record["sha256"])
            self.assertEqual(s.calls,[("bytes 0-2/7",b"abc"),("bytes 3-5/7",b"def"),("bytes 6-6/7",b"g")])
    def test_upload_wrong_offset(self):
        from unittest.mock import patch
        import io
        class BadStore:
            UPLOAD="unused"
            def stat(self,rel):return None
            def _folder(self,parent,create):return "parent"
            def _auth(self):return {}
            def _json(self,*a):return 200,{"Location":"https://www.googleapis.com/upload/drive/v3/files?upload_id=test"},b""
            def http(self,*a):return 308,{"Range":"bytes=0-1"},b""
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"test"
            p.write_bytes(b"abcdefg")
            record=stream_digest(io.BytesIO(b"abcdefg"),7)
            with patch(__name__+".BLOCK",3):
                with self.assertRaises(ValueError):upload_file(BadStore(),"root/a",p,record)
    def test_catalogue(self):
        row=ROWS[0]
        d=dict(Id=row[0],Name=row[1],ContentLength=row[2],Online=True,S3Path="/eodata/"+s3_prefix(row[1]).rstrip("/"),Checksum=[dict(Algorithm="MD5",Value=row[3])])
        verify_catalogue(canon(d),row)
        d["Online"]=False
        with self.assertRaises(ValueError):verify_catalogue(canon(d),row)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test",action="store_true")
    parser.add_argument("--out",type=Path)
    parser.add_argument("--stage",type=Path)
    args=parser.parse_args()
    if args.self_test:
        raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful())
    if not args.out or not args.stage:parser.error("--out and --stage required")
    require(os.environ.get("ARCHIVE_ENABLED")=="activo" and sha(os.environ["GDRIVE_FOLDER_ID"].encode())==ROOT_SHA,"archive guard")
    from archive_store import GDriveStore
    from geo_obs_e1b_raster_probe import s3_client
    try:
        with open(os.devnull,"w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            client=s3_client("official_default")
            require(client is not None,"CDSE unavailable")
            result=run(GDriveStore(),client,args.stage)
    except Exception as e:
        raise SystemExit("SAFE pilot blocked "+type(e).__name__) from None
    with args.out.open("xb") as f:f.write(canon(result))
    print(result["status"])
    raise SystemExit(0 if result["status"]=="PILOT_SAFE_MEMBERS_ARCHIVED" else 2)
