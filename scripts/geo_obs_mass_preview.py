#!/usr/bin/env python3
"""Standalone research preview of canonical H11 mass replay; separate observation capture."""
import argparse
from html import escape
import json
from pathlib import Path
from geo_obs_spatial_operator import canonical,sha

def read(path):
    raw=path.read_bytes();d=json.loads(raw);h=d.pop("sha256_receipt")
    if sha(canonical(d))!=h:raise ValueError("canonical receipt mismatch")
    return d,h,sha(raw)

def build(replay,output,capture=None,radiation=None):
    d,h,raw=read(replay)
    if d["schema"]!="geo-obs-h11-open-mass-replay/0.1" or any(d[k] is not False for k in ("operational","physical_validation","ledger_eligible")):raise ValueError("scope")
    e=lambda x:escape(str(x),quote=True)
    lines=[]
    for site in d["rows"]:
        for label,s in site["scenarios"].items():
            lines.append("<tr>"+"".join("<td>"+e(x)+"</td>" for x in (site["site"],label,s["complete"],s["attempted"],round(s["coverage_pct_domain"],2),round(s["max_abs_mass_residual_kg"],9),round(s["max_abs_energy_residual_j"],6)))+"</tr>")
    obs="<p>Current capture not supplied; no observed initial state.</p>"
    if capture:
        c,ch,_=read(capture/"receipt.json")
        rawobs=(capture/"xema/manifest.json").read_bytes()
        if sha(rawobs)!=c["xema_manifest_sha256"]:raise ValueError("observation manifest hash")
        x=json.loads(rawobs)
        obs="<p>XEMA capture "+e(x["started_utc"])+" · "+e(x["state"])+"; observed depth only, initialization UNKNOWN.</p><ul>"
        for k,v in x.get("stations",{}).items():
            obs+="<li>"+e(k)+": "+e(v["latest_validated_depth"])+"</li>"
        obs+="</ul><p>ICON separate capture: "+e(sum(z["status"]=="DECODED" for z in c["icon"]["rows"]))+"/4 decoded fields. Capture receipt "+e(ch)+"</p>"
    if radiation:
        q,qh,_=read(radiation/"receipt.json")
        if q["schema"]!="geo-obs-radiation-catalogue-followup/0.1" or q["prior_capture"]["canonical_capture_sha256"]!=ch:
            raise ValueError("followup receipt identity")
        for x in q["gfs_sflux_index"]:
            if x["status"]!="INDEX_CAPTURED" or sha((radiation/x["file"]).read_bytes())!=x["sha256"]:raise ValueError("GFS index hash")
        obs+="<h3>Native radiation followup / Inventario nativo</h3><p>ICON 18 UTC: catalogue retrieval failed (HTTP 404); availability unknown. GFS sflux 18 UTC: 2/2 index files, surface visible and near-IR beam/diffuse plus mean DSWRF. No GRIB values decoded. AROME direct/diffuse pair unverified.</p><p>GFS nested means 12–15 and 12–18 h; reconstruct target 15–18 only after identical-support GRIB validation. No cross-cycle substitution.</p><p>Followup receipt <code>"+e(qh)+"</code></p>"
    html='<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>MeteoPortinatx research preview</title><style>body{font:16px/1.5 system-ui,sans-serif;max-width:1100px;margin:35px auto;padding:0 20px;color:#183044;background:#f8fafc}table{border-collapse:collapse;width:100%;font-size:14px;background:white}td,th{padding:10px;border-bottom:1px solid #cdd7df;text-align:left}th{background:#e2ebf0}.note{border-left:4px solid #9a6c22;padding:12px;background:#fff9ed}code{overflow-wrap:anywhere}</style><h1>GEO-OBS-10 · H11 mass & energy</h1><p class="note"><strong>Research only / NO GO public alpha.</strong> Synthetic initial snow; no observed melt or operational forecast.</p><h2>Replay histórico / Frozen 18 Dec cycle</h2><div style="overflow:auto"><table><tr><th>Site</th><th>Scenario</th><th>Complete</th><th>Attempted</th><th>Area %</th><th>Mass residual kg</th><th>Energy residual J</th></tr>'+''.join(lines)+'</table></div><h2>Current independent evidence / Observaciones</h2>'+obs+'<h2>Limitations / Limitaciones</h2><ul>'+''.join('<li>'+e(x)+'</li>' for x in d["limitations"])+'</ul><h2>Traceability</h2><p>Canonical SHA-256 <code>'+e(h)+'</code></p><p>File SHA-256 <code>'+e(raw)+'</code></p><p>© OpenStreetMap contributors — ODbL. Copernicus DEM GLO-30, ECMWF IFS; Meteocat / DWD for separate capture when present. Output licence review pending.</p></html>\n'
    with output.open("x",encoding="utf-8") as f:f.write(html)
def main():
    p=argparse.ArgumentParser();p.add_argument("--replay",type=Path,required=True);p.add_argument("--capture",type=Path);p.add_argument("--radiation",type=Path);p.add_argument("--out",type=Path,required=True);a=p.parse_args();build(a.replay,a.out,a.capture,a.radiation)
if __name__=="__main__":main()
