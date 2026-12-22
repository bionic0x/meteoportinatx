"""Bounded SNOWPACK 3.7/H11 observed-forcing pilot, no target leakage or skill claim."""
import argparse
import hashlib
import json
import os
import subprocess
from datetime import timedelta
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
import geo_obs_wfj_sno_initializer as h
from geo_obs_wfj_positive import source, observations, STEP, utc

PACKAGE="https://gitlabext.wsl.ch/api/v4/projects/32/packages/generic/snowpack/3.7.0/Snowpack-3.7.0-x86_64.deb"
TAG_COMMIT="349b857af07ddb090b3e7b36fb6a45ec87ec2338"

def sha(b):
    return hashlib.sha256(b).hexdigest()

def forcing_text(seq):
    # No measured HS, TSS, OSWR or SWE after initialization.
    fields="timestamp TA RH VW DW ISWR RSWR ILWR PSUM"
    rows=["SMET 1.1 ASCII","[HEADER]","station_id = WFJ2","station_name = Weissfluhjoch",
          "latitude = 46.82962","longitude = 9.80934","altitude = 2540","nodata = -999",
          "tz = 1","fields = "+fields,"[DATA]"]
    for t,v in seq:
        vals=[v[k] for k in ("TA","RH","VW","DW","ISWR")]
        vals.extend([.8*v["ISWR"] if v["ISWR"] is not None else None,v["ILWR"],v["PSUM"]])
        rows.append(t.isoformat(timespec="minutes")+" "+" ".join(str(x if x is not None else -999) for x in vals))
    return "\n".join(rows)+"\n"

def configure(raw):
    text=raw.decode("utf-8-sig")
    out=[];section=None;replaced=set()
    values={"ENFORCE_MEASURED_SNOW_HEIGHTS":"FALSE","MEAS_TSS":"FALSE","INCOMING_LONGWAVE":"TRUE"}
    for line in text.splitlines():
        q=line.strip()
        if q.startswith("["):
            section=q
        if "=" in q:
            key=q.split("=",1)[0].strip()
            if key in values and section=="[SNOWPACK]":
                line=key+" = "+values[key];replaced.add(key)
            if section=="[INPUT]" and key.startswith("PSUM::"):
                continue
            # Remove original wind clipping and all target-based filters.
            if section=="[FILTERS]" and key.startswith(("VW::","TSS::","HS::","TSG::")):
                continue
        out.append(line)
    if replaced!=set(values):
        raise ValueError("configuration identity")
    return "\n".join(out)+"\n"

def run(args):
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=False)
    report={"scope":"three-hour conditional comparison; model physics differ; no independent skill","tag_commit":TAG_COMMIT,
            "package_url":PACKAGE,"snowpack":{"status":"UNKNOWN"},"h11":{"status":"UNKNOWN"},"promotion":False}
    try:
        raw=source(args.wfj)
        archive,files=h.original(args.profile)
        h.verified(args.profile)
        layers,_,initial=h.parse_sno(files[h.SNO])
        _,_,rows=observations(raw)
        idx={t:i for i,(t,_) in enumerate(rows)}
        seq=rows[idx[h.START]:idx[h.START]+7]
        if len(seq)!=7 or any(b[0]-a[0]!=STEP for a,b in zip(seq,seq[1:])) or any(v["PSUM"]!=0 for _,v in seq):
            raise ValueError("frozen dry three-hour support")
        report.update(initial_state=initial,forcing_sha256=sha(raw),profile_sha256=sha(archive),
                      start_utc=utc(seq[0][0]),end_utc=utc(seq[-1][0]),native_nodes=len(seq))
        work=out/"case";(work/"input").mkdir(parents=True);(work/"output").mkdir()
        (work/"input"/"WFJ2.sno").write_bytes(files[h.SNO])
        subset=[(t,v) for t,v in rows if h.START-timedelta(days=2)<=t<=seq[-1][0]+timedelta(days=2)]
        met=forcing_text(subset)
        (work/"input"/"wfj_optimaldataset_v7.smet").write_text(met)
        ini=configure(files[h.INI]);(work/"io.ini").write_text(ini)
        report.update(derived_smet_sha256=sha(met.encode()),derived_ini_sha256=sha(ini.encode()),
                      caveats=["SNOWPACK soil and internal physics differ from H11; RSWR prescribed as 0.8*ISWR, not observed.",
                               "No measured TSS/HS supplied to SNOWPACK; native interpolation differs from H11 midpoint forcing.",
                               "Zero precipitation in comparison interval. Original configuration and states preserved by hashes."])
        try:
            q=h.replay(seq,layers,30,1.)
            (out/"h11.json").write_text(json.dumps(q,allow_nan=False)+"\n")
            report["h11"]={"status":q["status"],"elapsed_seconds":q["elapsed_seconds"],"points":len(q["points"]),
                           "mass_residual":q["mass_residual"],"energy_residual":q["energy_residual"]}
        except Exception as e:
            report["h11"]={"status":"UNKNOWN","error_type":type(e).__name__,"reason":str(e)[:250]}
        try:
            with urlopen(Request(PACKAGE,headers={"User-Agent":"MeteoPortinatx research"}),timeout=60) as r:
                if urlsplit(r.geturl()).hostname not in ("gitlabext.wsl.ch","git.wsl.ch","code.wsl.ch"):
                    raise ValueError("unexpected binary host")
                b=r.read(100_000_001)
                if len(b)>100_000_000 or not b.startswith(b"!<arch>\n"):
                    raise ValueError("package signature or cap")
            pkg=out/"Snowpack-3.7.0-x86_64.deb";pkg.write_bytes(b)
            report["snowpack"].update(package_sha256=sha(b),package_bytes=len(b),package_signature="DEB_ARCHIVE_NOT_SIGNATURE_VERIFIED")
            extract=out/"package";extract.mkdir()
            subprocess.run(["dpkg-deb","-x",str(pkg),str(extract)],check=True,timeout=90)
            candidates=[p for p in extract.rglob("snowpack") if p.is_file() and os.access(p,os.X_OK)]
            if len(candidates)!=1:
                raise ValueError("ambiguous executable")
            binary=candidates[0]
            libs=sorted({str(p.parent) for p in extract.rglob("*.so*") if p.is_file()})
            env={"PATH":"/usr/bin:/bin","LD_LIBRARY_PATH":":".join(libs),"HOME":str(work),"LANG":"C.UTF-8"}
            cmd=[str(binary),"-c","io.ini","-e",seq[-1][0].isoformat(timespec="minutes")]
            report["snowpack"].update(binary_sha256=sha(binary.read_bytes()),command=cmd[1:])
            proc=subprocess.run(cmd,cwd=work,env=env,capture_output=True,timeout=180)
            (out/"snowpack-stdout.txt").write_bytes(proc.stdout)
            (out/"snowpack-stderr.txt").write_bytes(proc.stderr)
            outputs=[{"name":str(p.relative_to(work)),"bytes":p.stat().st_size,"sha256":sha(p.read_bytes())}
                     for p in (work/"output").rglob("*") if p.is_file()]
            report["snowpack"].update(exit_code=proc.returncode,outputs=outputs,
                                      status="EXECUTED_OUTPUT_UNVALIDATED" if proc.returncode==0 and outputs else "EXECUTION_FAILED")
        except Exception as e:
            report["snowpack"].update(status="UNKNOWN",error_type=type(e).__name__,reason=str(e)[:250])
    except Exception as e:
        report["error"]={"type":type(e).__name__,"reason":str(e)[:250]}
    (out/"manifest.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps(report,indent=2,allow_nan=False))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--wfj",type=Path,required=True)
    p.add_argument("--profile",type=Path,required=True)
    run(p.parse_args())
