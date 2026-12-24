"""Baqueira terrain screening on published 0.004-degree DEM, not LiDAR."""
import argparse
import base64
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import statistics
import struct
import tarfile
import zipfile
from alp_radiation_preserve import download_original

PAGES=(17440264780,1917371,"657e71d15b186f24b7d3905ebd337c4d2b77603f5a73fb710741e8854da2d9fa")
DEM_SHA="597315c82ad7f6ffc3202b39955f9652fac4dfeaedc8c7a1763b1db1a2916f26"
ASSETS=(17453859959,18541,"c4c9a7dee7f56faf6040fffe11def847eff7979bfb5905439adc8bd1277df3d6")
ASSET_SHA="11368f73114d3a951ed145d310822b6b64a867745ec57673237f289d39d4d52c"
WCS=(17455842842,29110,"5f629be91f24f16e0881a537bef60bb09142fde5c49700a00cf482d4e84837e3")
WCS_SHA="7e9ef1614170a3f6ae63aadb21534a4f8ffddb184b4d62f19d4a3da8ef29c3d2"

def archive(pin):
    aid,n,h=pin;raw=download_original(aid)
    if len(raw)!=n or sha256(raw).hexdigest()!=h:raise ValueError("archive identity")
    z=zipfile.ZipFile(io.BytesIO(raw))
    if z.testzip() is not None or len(z.namelist())!=len(set(z.namelist())):raise ValueError("archive CRC")
    return z

def checked(raw,h):
    if sha256(raw).hexdigest()!=h:raise ValueError("member identity")
    return raw

def decode(raw):
    """Fixed simple-packed GRIB2 geometry and terrain; reject other templates."""
    u=lambda b,i,n=4:int.from_bytes(b[i:i+n],"big")
    if raw[:4]!=b"GRIB" or raw[6:8]!=bytes([0,2]) or raw[-4:]!=b"7777" or u(raw,8,8)!=len(raw):raise ValueError("framing")
    pos=16;secs={}
    while pos<len(raw)-4:
        n=u(raw,pos)
        if n<5 or pos+n>len(raw)-4:raise ValueError("section")
        b=raw[pos:pos+n]
        if b[4] in secs:raise ValueError("duplicate section")
        secs[b[4]]=b;pos+=n
    if pos!=len(raw)-4 or set(secs)!={1,3,4,5,6,7}:raise ValueError("sections")
    s,g,p,r=secs[1],secs[3],secs[4],secs[5]
    if (u(s,5,2),u(s,12,2),tuple(s[14:19]),p[9],p[10],p[22],u(p,18),u(g,12,2),g[-1],u(r,9,2),r[19],secs[6][-1])!=(85,2026,(12,20,12,0,0),3,6,1,0,0,0,0,16,255):raise ValueError("physical metadata")
    nx,ny=u(g,30),u(g,34)
    if u(g,38)!=0 or u(g,6)!=nx*ny or u(r,5)!=nx*ny:raise ValueError("grid")
    y,x,dy,dx=u(g,46)/1e6,u(g,50)/1e6,u(g,67)/1e6,u(g,63)/1e6
    if dx!=dy or dx not in (.01,.025):raise ValueError("spacing")
    ref=struct.unpack(">f",r[11:15])[0]
    def sm(v):return -(v&32767) if v&32768 else v
    E,D=sm(u(r,15,2)),sm(u(r,17,2))
    values=struct.unpack(">"+str(nx*ny)+"H",secs[7][5:])
    cells=[(round(y-i*dy,6),round(x+j*dx,6),(ref+values[i*nx+j]*2**E)*10**(-D)) for i in range(ny) for j in range(nx)]
    if not all(-500<z<9000 for _,_,z in cells):raise ValueError("terrain")
    return cells,dx

def replay():
    with archive(PAGES) as z:
        with tarfile.open(fileobj=io.BytesIO(z.read("artifact.tar"))) as t:
            d=json.loads(checked(t.extractfile("./pirineo/api/dem.json").read(),DEM_SHA))
    nl,no=d["nlat"],d["nlon"];lat,lon,step=d["lat_n"],d["lon_w"],d["step"]
    if (nl,no,step,d["enc"])!=(131,444,.004,"uint16le_base64"):raise ValueError("DEM contract")
    dem=struct.unpack("<"+str(nl*no)+"H",base64.b64decode(d["data"],validate=True))
    def sample(y,x):
        i,j=(lat-y)/step,(x-lon)/step;u,v=math.floor(i),math.floor(j);p,q=i-u,j-v
        if not (0<=u<nl-1 and 0<=v<no-1):raise ValueError("outside DEM")
        a=[dem[u*no+v],dem[u*no+v+1],dem[(u+1)*no+v],dem[(u+1)*no+v+1]]
        if 65535 in a:raise ValueError("DEM missing")
        return (1-p)*((1-q)*a[0]+q*a[1])+p*((1-q)*a[2]+q*a[3])
    with archive(ASSETS) as z:
        assets=json.loads(checked(z.read("receipt.json"),ASSET_SHA))["domains"]["baqueira"]["assets"]
    if len(assets)!=531 or len({a["osm_id"] for a in assets})!=531:raise ValueError("asset roster")
    result={}
    with archive(WCS) as z:
        rec=json.loads(checked(z.read("receipt.json"),WCS_SHA))
        for r in rec["rows"]:
            if r["domain"]!="aran" or r["field"]!="terrain":continue
            if r["state"]!="GRIB_CAPTURED" or r["cycle"]!="2026-12-20T12:00:00Z" or r["lead_h"]!=0:raise ValueError("terrain receipt")
            b=checked(z.read(r["file"]),r["sha256"])
            if len(b)!=r["bytes"]:raise ValueError("length")
            grid,dx=decode(b);rows=[];spreads={}
            for a in assets:
                y,x=a["lat"],a["lon"]
                gy,gx,gz=min(grid,key=lambda v:(v[0]-y)**2+((v[1]-x)*math.cos(math.radians(y)))**2)
                if (gy,gx) not in spreads:
                    vals=[dem[i*no+j] for i in range(nl) if abs(lat-i*step-gy)<=dx/2+1e-8 for j in range(no) if abs(lon+j*step-gx)<=dx/2+1e-8 and dem[i*no+j]!=65535]
                    if not vals:raise ValueError("no DEM cell samples")
                    spreads[gy,gx]=(len(vals),max(vals)-min(vals))
                h=sample(y,x);n,spread=spreads[gy,gx]
                rows.append({"osm_id":a["osm_id"],"lat":y,"lon":x,"dem_interpolated_m":h,"native_terrain_m":gz,"delta_dem_minus_native_m":h-gz,"cell":[gy,gx],"cell_dem_samples":n,"cell_sample_range_m":spread})
            deltas=[v["delta_dem_minus_native_m"] for v in rows]
            result[r["grid"]]={"rows":rows,"n":len(rows),"unique_cells":len(spreads),"mae_m":statistics.mean(map(abs,deltas)),"bias_m":statistics.mean(deltas),"max_abs_m":max(map(abs,deltas)),"median_cell_range_m":statistics.median(s[1] for s in spreads.values()),"max_cell_range_m":max(s[1] for s in spreads.values())}
    if set(result)!={"001","0025"}:raise ValueError("grid roster")
    return {"schema":"baqueira-subgrid-dem-shadow/1","results":result,"dem_step_deg":step,"operational":False,"lidar_verified":False,"note":"Published DEM sample lattice; bilinear interpolation is a proxy, not surveyed gun height. Nominal rectangular cell footprints, sparse sample range only, not full fine-resolution terrain distribution."}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    d=replay();a.out.write_text(json.dumps(d,sort_keys=True,allow_nan=False,indent=2)+"\n")
    print(json.dumps({g:{k:v for k,v in r.items() if k!="rows"} for g,r in d["results"].items()}))
