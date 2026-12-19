#!/usr/bin/env python3
"""Deterministic, local-only HTML research preview from a canonical conditional receipt."""
import argparse
from html import escape
import json
from pathlib import Path
from geo_obs_spatial_operator import canonical,sha


def build(raw,expected_sha):
    if sha(raw)!=expected_sha:
        raise ValueError("receipt bytes mismatch")
    d=json.loads(raw)
    claim=d.pop("sha256_receipt")
    if sha(canonical(d))!=claim or d["schema"]!="geo-obs-native-dem-conditional-replay/0.1" or any(d.get(k) is not False for k in ("operational","ledger_eligible","physical_validation")):
        raise ValueError("invalid research receipt")
    def esc(x):return escape(str(x),quote=True)
    def num(x,digits=2):return "UNKNOWN" if x is None else format(x,f",.{digits}f")
    lines=[]
    for row in d["rows"]+d.get("short_window_rows",[]):
        for name,m in row["modes"].items():
            lines.append("<tr>"+"".join("<td>"+esc(x)+"</td>" for x in (row["site"],row.get("duration_seconds",d.get("window_seconds",10800))//3600,name,row["grid_cells"],row["native_full_cells"],m["complete_cells"],num(m["coverage_pct_domain"]),num(m["area_weighted_h10_bulk_c"]),num(m["area_weighted_h11_top_layer_c"])))+"</tr>")
    pins="".join("<li>"+esc(x["key"])+": "+esc(x["artifact_id"])+" · <code>"+esc(x["sha256"])+"</code></li>" for x in d["provenance"]["original_archives"])
    limits="".join("<li>"+esc(x)+"</li>" for x in d["limitations"])
    return ('<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>MeteoPortinatx · research preview</title><style>body{font:16px/1.5 system-ui,sans-serif;max-width:1080px;margin:36px auto;padding:0 20px;color:#192631;background:#f8fafc}h1{font-size:30px}h2{font-size:20px}table{border-collapse:collapse;width:100%;font-size:14px;background:white}td,th{padding:10px;border-bottom:1px solid #d5dce1;text-align:left}th{background:#e8eef3}code{overflow-wrap:anywhere}.scroll{overflow:auto}.note{border-left:4px solid #9a6c22;padding:12px;background:#fff9ed}small{color:#53606b}</style>'
            '<h1>MeteoPortinatx · GEO-OBS research preview</h1><p class="note"><strong>NO GO public alpha / investigación exclusivamente.</strong> Conditional simulation, not observed or operational snow forecast. Sin asimilación, sin alertas y sin pesos operativos.</p>'
            '<p>IFS cycle '+esc(d["cycle_utc"])+' · interval '+esc(d["window_start_utc"])+' · 3 h benchmark and 1 h sensitivity · DSM and three original native grid nodes. Execution: '+esc(d.get("execution_status","UNKNOWN"))+'. Synthetic initial SWE '+esc(d["initial_swe_kg_m2"])+' kg/m².</p>'
            '<h2>Common-support results / Resultados</h2><div class="scroll"><table><thead><tr><th>Resort</th><th>Hours</th><th>Scenario</th><th>Grid cells</th><th>Native full cells</th><th>Complete</th><th>Coverage %</th><th>H10 bulk °C</th><th>H11 top layer °C</th></tr></thead><tbody>'+''.join(lines)+'</tbody></table></div>'
            '<h2>Native input inventory / Nodos IFS</h2><p>Exact target nodes: '+esc(d.get("target_native_nodes_latlon",[]))+' · resampled field messages: '+esc(d["provenance"].get("native_grib_messages_resampled","UNKNOWN"))+' · node-field samples: '+esc(d["provenance"].get("native_node_field_samples","UNKNOWN"))+'</p><h2>Scope and limitations / Alcance</h2><ul>'+limits+'</ul>'
            '<h2>Evidence / Evidencia</h2><p>Canonical receipt SHA-256: <code>'+esc(claim)+'</code></p><p>File SHA-256: <code>'+esc(expected_sha)+'</code></p><ul>'+pins+'</ul>'
            '<p><small>© OpenStreetMap contributors — ODbL. Copernicus DEM GLO-30, source tiles pinned; ECMWF IFS archived open data. Research output only; product/output licence review pending. This page embeds derived summaries, no original GRIB or DSM bytes. No external scripts, fonts or requests.</small></p></html>\n')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--receipt",type=Path,required=True)
    p.add_argument("--sha256",required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    page=build(a.receipt.read_bytes(),a.sha256)
    with a.out.open("x",encoding="utf-8") as f:f.write(page)


if __name__=="__main__":
    main()
