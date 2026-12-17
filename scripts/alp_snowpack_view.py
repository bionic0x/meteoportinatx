#!/usr/bin/env python3
"""Build a standalone HTML from exact H9 evidence."""
import argparse
import hashlib
import json
from pathlib import Path


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("mesh","snowpack","topology","out"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    mesh=a.mesh.read_bytes()
    snow=json.loads(a.snowpack.read_bytes())
    topo=json.loads(a.topology.read_bytes())
    if snow["source_sha256"]["mesh"]!=hashlib.sha256(mesh).hexdigest():
        raise ValueError("snowpack/mesh mismatch")
    names={w["osm_id"]:w["name"] for w in topo["ways"]}
    if any(set(m["paths"])!=set(names) for m in snow["models"]):
        raise ValueError("snowpack path identity mismatch")
    data=json.dumps({"mesh":json.loads(mesh),"snowpack":snow,"names":names},ensure_ascii=False,allow_nan=False,separators=(",",":")).replace("<","\\u003c")
    root=Path(__file__).resolve().parents[1]
    template=(root/"src/alp_snowpack.html").read_text(encoding="utf-8")
    if template.count("/*__DATA__*/null")!=1:
        raise ValueError("missing template marker")
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(template.replace("/*__DATA__*/null",data),encoding="utf-8")


if __name__=="__main__":
    main()
