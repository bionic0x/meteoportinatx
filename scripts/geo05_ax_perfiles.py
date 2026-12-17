#!/usr/bin/env python3
"""AX-E6f: longitudinal piste profiles and strict descending DEM paths, offline."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path


def finite(z):
    return isinstance(z, (int, float)) and not isinstance(z, bool) and math.isfinite(z)


def profile(edges, nodes):
    if not edges:
        raise ValueError("Empty way")
    seq = [edges[0]["u"]]
    dist = [0.0]
    for e in edges:
        if e["u"] != seq[-1] or not finite(e["length_m"]) or e["length_m"] <= 0:
            raise ValueError("Invalid ordered way geometry")
        seq.append(e["v"])
        dist.append(dist[-1] + e["length_m"])
    z = [nodes[n]["z_m"] for n in seq]
    points = [{"distance_m": d, "z_m": h if finite(h) else None, "node": n}
              for n,d,h in zip(seq,dist,z)]
    result = {"points": points, "length_m": dist[-1], "complete": all(map(finite,z)),
              "valid_points": sum(map(finite,z)), "min_z_m": None, "max_z_m": None,
              "endpoint_drop_m": None, "gross_ascent_m": None, "gross_descent_m": None,
              "mean_endpoint_grade_pct": None, "orientation_hint": "UNKNOWN"}
    if not result["complete"]:
        return result
    delta = [b-a for a,b in zip(z,z[1:])]
    drop = z[0]-z[-1]
    result.update(min_z_m=min(z), max_z_m=max(z), endpoint_drop_m=drop,
                  gross_ascent_m=sum(max(0,d) for d in delta),
                  gross_descent_m=sum(max(0,-d) for d in delta),
                  mean_endpoint_grade_pct=100*drop/dist[-1],
                  orientation_hint=("forward" if drop>=10 else "reverse" if drop<=-10 else "UNKNOWN"))
    return result


def descending(nodes, edges, threshold=0.0):
    """Strictly descending DAG: no flat, uphill, or missing edges.
    Maximum endpoint drop among reachable nodes; not a skiability metric.
    """
    if not finite(threshold) or threshold < 0:
        raise ValueError("Invalid minimum edge drop")
    adj = defaultdict(list)
    for e in edges:
        u,v = e["u"],e["v"]
        a,b = nodes[u]["z_m"], nodes[v]["z_m"]
        if not finite(a) or not finite(b) or abs(a-b)<=threshold:
            continue
        if a<b:
            u,v=v,u
        adj[u].append((v,e["way"],e["length_m"]))
    ordered=sorted((n for n in nodes if finite(nodes[n]["z_m"])),
                   key=lambda n:(-nodes[n]["z_m"],n))
    origin={n:n for n in ordered}
    prev={}
    for u in ordered:
        for v,w,length in adj[u]:
            if nodes[origin[u]]["z_m"]>nodes[origin[v]]["z_m"]:
                origin[v]=origin[u]
                prev[v]=(u,w,length)
    best=max(ordered,key=lambda n:nodes[origin[n]]["z_m"]-nodes[n]["z_m"],default=None)
    if best is None or best not in prev:
        return {"threshold_m":threshold,"eligible_edges":sum(map(len,adj.values())),
                "max_strict_descent_m":None,"path":None}
    path=[]
    cur=best
    while cur in prev:
        u,w,length=prev[cur]
        path.append({"u":u,"v":cur,"way":w,"length_m":length})
        cur=u
    path.reverse()
    return {"threshold_m":threshold,"eligible_edges":sum(map(len,adj.values())),
            "max_strict_descent_m":nodes[cur]["z_m"]-nodes[best]["z_m"],
            "start_z_m":nodes[cur]["z_m"],"end_z_m":nodes[best]["z_m"],
            "path_length_m":sum(e["length_m"] for e in path),"path":path}


def build(graph):
    nodes={n["id"]:n for n in graph["nodes"]}
    if len(nodes)!=len(graph["nodes"]):
        raise ValueError("Duplicate graph vertices")
    ways=defaultdict(list)
    for e in graph["edges"]:
        if e["u"] not in nodes or e["v"] not in nodes:
            raise ValueError("Dangling graph edge")
        ways[e["way"]].append(e)
    profiles={w:profile(edges,nodes) for w,edges in ways.items()}
    descents=[descending(nodes,graph["edges"],t) for t in (0.0,2.0,10.0)]
    return {"profiles":profiles,"strict_descent_sensitivity":descents,
            "summary":{"ways":len(profiles),"complete_profiles":sum(p["complete"] for p in profiles.values()),
                       "total_horizontal_length_m":sum(p["length_m"] for p in profiles.values()),
                       "strict_descents_m":{str(d["threshold_m"]):d["max_strict_descent_m"] for d in descents},
                       "operational_skiable_vertical_m":None},
            "limitations":["Profiles use existing OSM vertices sampled on a 30m DSM, not surveyed piste surface",
                           "Cumulative ascent/descent depend on vertex density and DSM noise",
                           "Strict descending paths exclude flat and uphill edges, even if traversable on skis",
                           "Threshold sensitivity is diagnostic, not a physical minimum ski gradient",
                           "Exact coordinate graph connections are candidates, not verified route permissions",
                           "No lift integration, no opening inference, no official piste length",
                           "ODbL; © OpenStreetMap contributors"]}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graph",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    raw=args.graph.read_bytes()
    report=build(json.loads(raw))
    if report["summary"]["ways"]!=109:
        raise ValueError("Unexpected frozen inventory")
    report["source_sha256"]=hashlib.sha256(raw).hexdigest()
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(report,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print(json.dumps(report["summary"]))


if __name__=="__main__":
    main()
