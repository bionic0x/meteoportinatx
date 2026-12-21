"""Frozen territorial evidence audit. No provider requests, no operational promotion."""
import argparse
from collections import Counter
from datetime import datetime, timedelta
from hashlib import sha1, sha256
import io
import json
import math
from pathlib import Path
import zipfile

from alp_radiation_preserve import download_original

AX = (17107559785, 237581, "28c1571c3f0032ec429ee032f8485bed56c2eefbdec43966721b2299f4367665")
ERA = "880550b022d0526ae7601221ae36143fecb5b188"
ORO = "8ae38bcd1ce11c42a50a6ded367fed06a795ec2e"
PILOT = (1.70, 42.60, 2.12, 42.82)
REFERENCE = {"Ax": (1.8139, 42.7008), "Ascou": (1.9569, 42.7289), "Mijanes": (2.0164, 42.7279), "Camurac": (1.9155, 42.7986)}
POINTS = ("ax3d_esqui", "ascou_esqui", "mijanes_esqui", "camurac_esqui", "baqueira", "cerler", "boi_taull", "espot", "port_aine", "tavascan", "masella", "arcalis")

def git_blob(raw):
    return sha1(("blob %d\0" % len(raw)).encode() + raw).hexdigest()

def in_bbox(p, b):
    return b[0] <= p[0] <= b[2] and b[1] <= p[1] <= b[3]

def points(geometry):
    g = geometry["coordinates"]
    if geometry["type"] == "Point":
        return [g]
    if geometry["type"] == "LineString":
        return g
    if geometry["type"] == "Polygon":
        return [p for ring in g for p in ring]
    raise ValueError("unreviewed geometry")

def ax_report(g):
    features = g["features"]
    pistes = {f["properties"]["osm_id"]: f for f in features if f["properties"]["capa"] == "pista"}
    assets = [f for f in features if f["properties"]["capa"] == "canon"]
    boundaries = [f for f in features if f["properties"]["capa"] == "limite"]
    if (len(pistes), len(assets), len(boundaries)) != (109, 141, 1):
        raise ValueError("inventory")
    boundary = points(boundaries[0]["geometry"])
    bbox = [min(p[0] for p in boundary), min(p[1] for p in boundary), max(p[0] for p in boundary), max(p[1] for p in boundary)]
    all_points = [p for f in features for p in points(f["geometry"])]
    if not all(in_bbox(p, PILOT) for p in all_points) or not all(in_bbox(p, PILOT) for p in REFERENCE.values()):
        raise ValueError("pilot coverage")
    ambiguity = []
    for f in assets:
        a = f["properties"]
        if a["pista_estado"] != "ambigua":
            continue
        ids = a["pista_candidatas"]
        if len(ids) != 2 or not all(k in pistes for k in ids):
            raise ValueError("candidate identity")
        x, y = [pistes[k] for k in ids]
        px, py = [set(map(tuple, points(i["geometry"]))) for i in (x, y)]
        # Shared geometry is a clue, not physical equipment service proof.
        names = [i["properties"].get("nombre") or None for i in (x, y)]
        ambiguity.append({"id": a["osm_id"], "candidates": ids, "names": names, "reason": a["pista_motivo"],
                          "shared_vertices": len(px & py), "identical_vertex_sets": px == py,
                          "distance_gap_m": a["pista_d2_m"] - a["pista_d1_m"], "verified_assignment": None})
    if len(ambiguity) != 86:
        raise ValueError("ambiguity count")
    return {"ax_boundary_bbox": bbox, "pilot_bbox_lonlat": PILOT, "ax_all_geometry_covered": True,
            "other_reference_points_covered": True, "ascou_mijanes_camurac_full_boundaries_verified": False,
            "ambiguity_reasons": dict(Counter(a["reason"] for a in ambiguity)),
            "ambiguous": ambiguity, "resolved_physical": 0, "operational": False}

def era_report(winds, oro):
    expected = []
    for y in range(2009, 2026):
        t = datetime(y, 11, 1)
        while t < datetime(y + 1, 5, 1):
            expected.append(t.strftime("%Y-%m-%dT%H"))
            t += timedelta(hours=12)
    if set(expected) != set(winds) or len(expected) != 6162:
        raise ValueError("temporal support")
    directions = []
    normalized = []
    for t in expected:
        d, speed = winds[t]
        if not all(math.isfinite(v) for v in (d, speed)) or not 0 <= d <= 360 or speed <= 0:
            raise ValueError("wind")
        if d == 360:
            normalized.append(t)
        directions.append(d % 360)
    sector = Counter(int((d + 22.5) / 45) % 8 for d in directions)
    out = {}
    for p in POINTS:
        v = oro["puntos"][p]["p_oro_mmh"]
        if len(v) != 16 or not all(math.isfinite(x) and x >= 0 for x in v):
            raise ValueError("orography")
        vals = []
        for d in directions:
            i = int(d / 22.5)
            a = d / 22.5 - i
            vals.append(v[i] * (1 - a) + v[(i + 1) % 16] * a)
        out[p] = {"mean_directional_proxy_mmh": sum(vals) / len(vals), "positive_samples": sum(x > 0 for x in vals)}
    return {"records": len(expected), "normalized_360": normalized, "sector_counts_N_NE_E_SE_S_SW_W_NW": [sector[i] for i in range(8)],
            "directional_proxy": out, "wind_area": [43.05, 1.20, 42.15, 2.60],
            "note": "Fixed directional table at reference wind speed, not observed rain; eastern ERA5 area not representative of western domains. No skill or recalibration."}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--era", type=Path, required=True)
    parser.add_argument("--oro", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    e, o = args.era.read_bytes(), args.oro.read_bytes()
    if git_blob(e) != ERA or git_blob(o) != ORO:
        raise ValueError("source Git blob")
    aid, n, h = AX
    raw = download_original(aid)
    if len(raw) != n or sha256(raw).hexdigest() != h:
        raise ValueError("AX source")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(z.namelist()) != len(set(z.namelist())):
            raise ValueError("AX ZIP")
        a = ax_report(json.loads(z.read("ax-3-domaines.geojson")))
    r = {"schema": "multidomain-territory-shadow/1", "ax": a, "era5": era_report(json.loads(e), json.loads(o)),
         "source_blobs": [ERA, ORO], "ax_artifact": aid, "calibrated": False, "operational": False}
    args.out.write_text(json.dumps(r, sort_keys=True, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"ambiguity": a["ambiguity_reasons"], "era5_count": r["era5"]["records"], "pilot": PILOT}))

if __name__ == "__main__":
    main()
