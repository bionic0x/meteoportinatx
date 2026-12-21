"""Historical LI + FCI replay, HOUR 4, 5 or 6 (CEST)."""

def main():
    import os,json,tempfile,fsspec,eumdac,io,zipfile
    import numpy as np
    from pathlib import Path
    import sat02_fci as f
    import sat01_li as li
    from sat_cells import analyze
    from sat_dana import download
    from netCDF4 import Dataset
    from sat_peak import start,slots,timedelta,LOCAL
    h=int(os.environ['HOUR'])
    ds=eumdac.DataStore(f.oauth_token())
    c=ds.get_collection("EO:EUM:DAT:0662")
    t=start(h)
    blocks=[]
    for p in ds.get_collection(li.COLLECTION).search(dtstart=t-timedelta(minutes=12),dtend=t+timedelta(minutes=62)):
        with zipfile.ZipFile(io.BytesIO(download(p))) as z:
            for i in z.infolist():
                if 'BODY' in i.filename and i.filename.endswith('.nc'):
                    if i.file_size>64*1024**2: raise ValueError("LI member too large")
                    with Dataset('li',memory=z.read(i)) as nc:
                        blocks.append(li.decode(nc))
    events={(i,u):(a,b) for _,_,rows in blocks for i,u,a,b in rows if li.distance(39.11,1.52,a,b)<=10}
    print('BINS',h,[sum(t.timestamp()+600*k<=u<t.timestamp()+600*(k+1) for i,u in events) for k in range(6)])
    prev=None
    BOX=(.62,38.43,2.42,39.8)
    for hour in ([h-1,h] if h>4 else [h]):
        t=start(hour)
        scans=slots(c.search(dtstart=t-timedelta(minutes=11),dtend=t+timedelta(hours=1)),hour)
        for k in ([5] if hour<h else range(6)):
            end,p=scans[k]
            for attempt in range(2):
                try:
                    with tempfile.TemporaryDirectory() as tmp:
                        d=Path(tmp)
                        info=f.process(p,d)
                        ir=f.read([str(d/Path(n).name) for n in info["selected"]])["ir_105"]
                        area=ir.attrs["area"]
                        l,b,r,u=f.bounds(area,BOX)
                        if min(l,b,area.width-r-1,area.height-u-1)<17: raise ValueError("Missing margin")
                        region=np.s_[b-17:u+18,l-17:r+18]
                        lon,lat=area.get_lonlats(data_slice=region)
                        field=ir[region].values.copy()
                        u=end.timestamp()
                        if prev:
                            cursor=prev[3]
                            for a,b,_ in sorted(blocks):
                                if a<=cursor: cursor=max(cursor,b)
                            if cursor<u: raise ValueError("Incomplete LI coverage")
                            flashes=[(s,a,b) for (_,s),(a,b) in events.items() if prev[3]<=s<u]
                            result=analyze(prev,field,lon,lat,u,flashes)
                            print('CELLS',end.astimezone(LOCAL).isoformat(),json.dumps(result,allow_nan=False),flush=True)
                        prev=field,lon,lat,u
                    break
                except Exception as e:
                    print("RETRY",hour,k,type(e).__name__)
                    if attempt: raise SystemExit(1)
                finally:
                    fs=fsspec.filesystem("memory")
                    if fs.exists("/sat02"): fs.rm("/sat02",recursive=True)


if __name__ == "__main__":
    main()
