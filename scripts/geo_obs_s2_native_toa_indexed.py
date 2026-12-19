#!/usr/bin/env python3
"""Exact indexed single-tile JP2 read. Derived decoder input, never a full-source hash."""
import argparse
import io
import json
import math
from pathlib import Path
import struct
import zipfile

from geo_obs_e1b_raster_probe import HTTP, canonical, now, safe_error, sha, s3_client
from geo_obs_s2_native_contrast import BOUNDS, RES, array_sha, xml_root, one_text
from geo_obs_s2_native_toa import catalogue, inventory, radiometry, preserve, TILE, PREFIX
from geo_obs_s2_quality_masks import TILE_TIME, TILE_SHA, PREFIX as QA_PREFIX, verify_tile
from geo_obs_transport import S3Asset, MAX_ASSET_BYTES

PINS = {
    "B03": (117180007, 95450178, 1062980, "944efa7bb74cafe13f9f3105f2206e317139d9adc62043ae2dd8af966ac51623"),
    "B11": (33731146, 27393288, 289081, "e23f89f04ca1ae4fa7296376635317b4ecfaecf2124c8ecf6b60b01d1cf41e57"),
}
XMLS = {
    "product_xml": ("dd88ec5249de6ae1feb79e8da29a92c3c23b2481697c35dbb05eb3f5b96c456c", "MTD_MSIL1C.xml"),
    "tile_xml": ("29fec073c8e8f4011ad6172f53256573fddd95e20f21635cfc5f846587bcc0b7", "L1C-MTD_TL.xml"),
}


def parse_header(raw, size):
    p=0;cs=None
    while p+8<=len(raw):
        n,t=struct.unpack_from(">I4s",raw,p);h=8
        if n==1:
            n=struct.unpack_from(">Q",raw,p+8)[0];h=16
        if t==b"jp2c":
            cs=p+h
            if (size if n==0 else p+n)!=size:
                raise ValueError("only final codestream supported")
            break
        if n<h:
            raise ValueError("invalid box")
        p+=n
    if cs is None or raw[cs:cs+2]!=b"\xff\x4f":
        raise ValueError("SOC missing")
    p=cs+2;markers=[];geom=None;tlm=None
    while p+4<=len(raw):
        marker,n=struct.unpack_from(">HH",raw,p)
        if marker==0xff90:
            break
        if n<2 or p+2+n>len(raw):
            raise ValueError("invalid marker size")
        seg=raw[p:p+2+n]
        if marker==0xff51:
            if geom is not None or len(seg)!=43:
                raise ValueError("single component SIZ")
            geom=struct.unpack_from(">H8IH",seg,4)
            if geom[9]!=1 or seg[-2:]!=b"\x01\x01":
                raise ValueError("component sampling")
        elif marker==0xff55:
            if tlm is not None or seg[4]!=0 or seg[5] not in (0x50,0x60):
                raise ValueError("TLM format")
            fmt=">BI" if seg[5]==0x50 else ">HI";step=struct.calcsize(fmt)
            if (len(seg)-6)%step:
                raise ValueError("TLM alignment")
            tlm=[struct.unpack_from(fmt,seg,i) for i in range(6,len(seg),step)]
        elif marker not in (0xff52,0xff5c,0xff64):
            raise ValueError("unsupported main marker")
        markers.append((marker,seg));p+=2+n
    if geom is None or tlm is None or raw[p:p+2]!=b"\xff\x90":
        raise ValueError("incomplete header")
    _,xs,ys,xo,yo,xt,yt,xto,yto,_=geom
    if min(xt,yt)<=0 or (xo,yo,xto,yto)!=(0,0,0,0):
        raise ValueError("unsupported origin")
    nx=math.ceil(xs/xt);ny=math.ceil(ys/yt)
    if len(tlm)!=nx*ny or [i for i,n in tlm]!=list(range(nx*ny)) or any(n<14 for i,n in tlm) or p+sum(n for i,n in tlm)+2!=size:
        raise ValueError("TLM closure")
    return {"geom":geom,"markers":markers,"tlm":tlm,"first_sot":p,"nx":nx}


def select(h,col,row,width,height):
    _,xs,ys,_,_,xt,yt,_,_,_=h["geom"]
    if not (0<=col<col+width<=xs and 0<=row<row+height<=ys):
        raise ValueError("outside image")
    i,j=col//xt,row//yt
    if (col+width-1)//xt!=i or (row+height-1)//yt!=j:
        raise ValueError("cross-tile window")
    idx=j*h["nx"]+i;n=h["tlm"][idx][1];o=h["first_sot"]+sum(v for _,v in h["tlm"][:idx])
    box=(i*xt,j*yt,min((i+1)*xt,xs),min((j+1)*yt,ys))
    return idx,o,n,box,(col-box[0],row-box[1],width,height)


def derive(h,part,selection,eoc):
    idx,_,n,(l,t,r,b),_=selection
    if eoc!=b"\xff\xd9" or len(part)!=n or struct.unpack_from(">HHHIBB",part)!=(0xff90,10,idx,n,0,1):
        raise ValueError("target SOT/EOC")
    out=bytearray(b"\xff\x4f")
    for m,seg in h["markers"]:
        if m==0xff55:
            continue
        if m==0xff51:
            s=bytearray(seg);v=list(h["geom"]);v[1:5]=[r,b,l,t];v[7:9]=[l,t]
            struct.pack_into(">H8IH",s,4,*v);seg=s
        out.extend(seg)
    q=bytearray(part);struct.pack_into(">H",q,4,0);out.extend(q);out.extend(eoc)
    return bytes(out)


def decode(raw,selection):
    from rasterio.io import MemoryFile
    from rasterio.windows import Window
    _,_,_,(l,t,r,b),win=selection
    with MemoryFile(raw) as f, f.open(driver="JP2OpenJPEG") as ds:
        if ds.count!=1 or (ds.width,ds.height)!=(r-l,b-t):
            raise ValueError("derived dimensions")
        a=ds.read(1,window=Window(*win));v=ds.read_masks(1,window=Window(*win))>0
    if a.shape!=(win[3],win[2]) or a.dtype.kind not in "iu":
        raise ValueError("derived window")
    return a,v


def fixture_with_tlm(data):
    """Test fixture only: older GDAL writers ignore TLM=YES. Build a deterministic
    index from the complete synthetic codestream; never call on acquired data."""
    cs=data.find(b"\xff\x4f\xff\x51")
    if cs<8 or data[cs-4:cs]!=b"jp2c":
        raise ValueError("synthetic JP2 box")
    declared=struct.unpack_from(">I",data,cs-8)[0]
    if declared not in (0,len(data)-cs+8):
        raise ValueError("synthetic box length")
    j=cs+2;main=bytearray(data[cs:j])
    while data[j:j+2]!=b"\xff\x90":
        marker,n=struct.unpack_from(">HH",data,j)
        if n<2 or j+2+n>len(data):
            raise ValueError("synthetic marker")
        if marker!=0xff55:
            main.extend(data[j:j+2+n])
        j+=2+n
    first=j;entries=[]
    while data[j:j+2]!=b"\xff\xd9":
        marker,n,i,length,part,total=struct.unpack_from(">HHHIBB",data,j)
        if (marker,n,part,total)!=(0xff90,10,0,1) or i!=len(entries) or length<14 or j+length>len(data)-2:
            raise ValueError("synthetic tilepart layout")
        entries.append((i,length));j+=length
    if j+2!=len(data):
        raise ValueError("synthetic EOC closure")
    payload=b"".join(struct.pack(">HI",i,n) for i,n in entries)
    main.extend(struct.pack(">HHBB",0xff55,4+len(payload),0,0x60)+payload)
    codestream=bytes(main)+data[first:]
    box=struct.pack(">I4s",len(codestream)+8,b"jp2c")
    return data[:cs-8]+box+codestream


def self_test():
    import numpy as np
    from rasterio.io import MemoryFile
    from rasterio.transform import from_origin
    a=((np.indices((1090,1310))[0]*73+np.indices((1090,1310))[1]*19)%16000).astype("uint16")
    with MemoryFile(filename="test.jp2") as f:
        with f.open(driver="JP2OpenJPEG",width=a.shape[1],height=a.shape[0],count=1,dtype="uint16",crs="EPSG:32631",transform=from_origin(300000,4800000,10,10),REVERSIBLE="YES",QUALITY=100,BLOCKXSIZE=512,BLOCKYSIZE=512,TLM="YES") as ds:
            ds.write(a,1)
        f.seek(0);data=f.read()
        with f.open() as ds:
            full=ds.read(1)
    assert np.array_equal(a,full)
    data=fixture_with_tlm(data)
    h=parse_header(data[:65536],len(data))
    for col,row,w,ht in [(720,770,20,20),(1250,1060,20,20),(2,2,20,20)]:
        s=select(h,col,row,w,ht);_,o,n,_,_=s
        d,v=decode(derive(h,data[o:o+n],s,data[-2:]),s)
        assert np.array_equal(d,full[row:row+ht,col:col+w]) and v.all()
    values=special_values(xml_root(b'<r><Special_Values><SPECIAL_VALUE_TEXT>NODATA</SPECIAL_VALUE_TEXT><SPECIAL_VALUE_INDEX>0</SPECIAL_VALUE_INDEX></Special_Values><Special_Values><SPECIAL_VALUE_TEXT>SATURATED</SPECIAL_VALUE_TEXT><SPECIAL_VALUE_INDEX>32767</SPECIAL_VALUE_INDEX></Special_Values></r>'))
    assert valid_dn(np.array([0,1,32766,32767,65535]),np.ones(5,dtype=bool),values).tolist()==[False,True,True,False,False]
    print("Exact indexed tile decode vs full synthetic original and L1C special values PASS")


def restore_xml(store, role):
    digest,name=XMLS[role];raw=store.get(f"{PREFIX}/{digest}-{name}")
    if sha(raw)!=digest:
        raise ValueError("original XML hash mismatch")
    return xml_root(raw)


def special_values(root):
    values={}
    for n in root.iter("Special_Values"):
        label=one_text(n,"SPECIAL_VALUE_TEXT")
        if label in values:
            raise ValueError("duplicate special value")
        values[label]=int(one_text(n,"SPECIAL_VALUE_INDEX"))
    if values.get("NODATA")!=0 or values.get("SATURATED")!=32767:
        raise ValueError("unexpected pinned L1C special values")
    return values


def valid_dn(dn,mask,values):
    return mask & (dn>values["NODATA"]) & (dn<values["SATURATED"])


def read_band(store,client,http,item,role,values):
    import numpy as np
    size,offset,length,header_sha=PINS[role]
    if item["size"]!=size or 65536+length+2>MAX_ASSET_BYTES:
        raise ValueError("asset pin/budget")
    a=S3Asset(client,"eodata",item["key"],size,http)
    header,_=a.get("",interval=(0,65535))
    if sha(header)!=header_sha:
        raise ValueError("first range differs from earlier original")
    h=parse_header(header,size);res=RES[role]
    if tuple(h["geom"][1:3])!=(109800//res,109800//res):
        raise ValueError("native SIZ dimensions")
    selection=select(h,(390840-300000)//res,(4800000-4711660)//res,200//res,200//res)
    if selection[:3]!=(96,offset,length):
        raise ValueError("pinned TLM selection")
    part,_=a.get("",interval=(offset,offset+length-1));eoc,_=a.get("",interval=(size-2,size-1))
    derived=derive(h,part,selection,eoc)
    dn,valid=decode(derived,selection)
    valid=valid_dn(dn,valid,values)
    data=np.asarray(dn,dtype="<i4",order="C").tobytes();mask=valid.astype("uint8").tobytes()
    meta={"asset":item,"selection":selection,"header_sha256":sha(header),"tilepart_sha256":sha(part),
          "eoc_sha256":sha(eoc),"derived_codestream_sha256":sha(derived),
          "native_window_sha256_i32le":array_sha(dn),"valid_sha256":sha(mask),
          "valid_cells":int(valid.sum()),"bytes_received":len(header)+len(part)+len(eoc),
          "full_asset_sha256":None,"status":"INDEXED_WINDOW_READ","native_resolution_m":res,
          "source_range_not_full_asset":True,"special_values":values}
    f=io.BytesIO()
    with zipfile.ZipFile(f,"w",compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("source-header.bin",header);z.writestr("source-tilepart.bin",part);z.writestr("source-eoc.bin",eoc)
        z.writestr("dn.i32le",data);z.writestr("valid.u8",mask);z.writestr("receipt.json",canonical(meta))
    meta["archive"]=preserve(store,role+"-indexed-window.zip",f.getvalue())
    return meta


def run(private):
    http=HTTP();r={"schema":"geo-obs-native-toa-indexed/1","executed_utc":now(),"status":"UNKNOWN",
                   "aoi_epsg32631":BOUNDS,"ledger_eligible":False,"physical_validation":False,
                   "openEO_processing_jobs":0,"assets":{}}
    try:
        p=catalogue(http);r["catalogue"]=p;r["status"]="CATALOGUE_ONLY"
        if private:
            from archive_store import GDriveStore
            store=GDriveStore()
            source=verify_tile(store.get(f"{QA_PREFIX}/{TILE_SHA}-MTD_TL.xml"))
            if one_text(source,"L1C_TILE_ID")!=TILE:
                raise ValueError("source L2A pointer")
            prod=restore_xml(store,"product_xml");tile=restore_xml(store,"tile_xml")
            if one_text(tile,"TILE_ID")!=TILE or one_text(tile,"SENSING_TIME")!=TILE_TIME or one_text(tile,"HORIZONTAL_CS_CODE")!="EPSG:32631":
                raise ValueError("source tile identity")
            # Verify geocoding in the original L1C XML before using the pixel offsets.
            geo=[g for g in tile.iter("Geoposition") if g.get("resolution") in ("10","20")]
            if len(geo)!=2 or {g.get("resolution") for g in geo}!={"10","20"}:
                raise ValueError("missing native geocoding")
            for g in geo:
                res=int(g.get("resolution"))
                if tuple(int(one_text(g,k)) for k in ("ULX","ULY","XDIM","YDIM"))!=(300000,4800000,res,-res):
                    raise ValueError("native geocoding mismatch")
            r["radiometry"]=radiometry(prod);r["source_tile_verified"]=True
            values=special_values(prod);r["special_values"]=values
            c=s3_client("official_default")
            if c is None:
                raise PermissionError("missing CDSE credentials")
            items=inventory(c,http,p)
            for role in ("B03","B11"):
                r["stage"]=role
                suffix=items[role]["key"].split("/GRANULE/")[1].removesuffix(".jp2")
                hits=[(n.text or "").strip() for n in prod.iter("IMAGE_FILE") if (n.text or "").strip().removesuffix(".jp2").endswith("GRANULE/"+suffix)]
                if len(set(hits))!=1:
                    raise ValueError("L1C XML band pointer")
                r["assets"][role]=read_band(store,c,http,items[role],role,values)
            r["status"]="NATIVE_TOA_INDEXED_WINDOWS_VERIFIED"
    except Exception as exc:
        r.update(status="PARTIAL_OR_BLOCKED",**safe_error(exc))
    r.update(http_bytes_received=http.transferred,http_requests=http.requests)
    r["sha256_receipt"]=sha(canonical(r));return r


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--self-test",action="store_true");p.add_argument("--private-archive",action="store_true");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:
        self_test();return 0
    if not a.out:
        p.error("--out required")
    r=run(a.private_archive)
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(r,f,indent=2,allow_nan=False);f.write("\n")
    print(r["status"],r.get("stage"))
    return 0 if r["status"]==("NATIVE_TOA_INDEXED_WINDOWS_VERIFIED" if a.private_archive else "CATALOGUE_ONLY") else 2


if __name__=="__main__":
    raise SystemExit(main())
