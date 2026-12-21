"""Exact-cell support audit of the GLO-30 roster against native AROME profiles."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile

from alp_radiation_preserve import download_original
from subgrid_thermodynamic_profile import PIN, RECEIPT, LEVELS, site_envelope

TERRAIN=(17463857080,44272,"0eef9144e2ae0b5c558976017a4c9d816a945bb38e1537f6d8eef41bed086b90")
TERRAIN_RECEIPT="f39bb765978137d8f5e75262cdeb7c61ced28d06bdde92d8f05982572a622a24"
EXPECTED={"ax":141,"baqueira":531}


def checked(raw,pin,member):
    if len(raw)!=pin[1] or sha256(raw).hexdigest()!=pin[2]:
        raise ValueError("archive identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.namelist()!=["receipt.json"] or z.testzip() is not None:
            raise ValueError("archive roster or CRC")
        b=z.read("receipt.json")
    if sha256(b).hexdigest()!=member:
        raise ValueError("receipt identity")
    return json.loads(b)


def join(terrain,profile):
    if (terrain["schema"]!="geo05-glo30-672-shadow/1" or terrain["operational"]
        or profile["calibrated"] or profile["scientific_skill_verified"]
        or profile["cycle"]!="2026-12-20T12:00:00Z"):
        raise ValueError("source contract")
    columns=defaultdict(dict)
    for r in profile["records"]:
        if r["pressure_support"]!="NATIVE_LEVEL":continue
        if r["grid"]!="0025" or r["height_agl_m"] not in LEVELS:
            raise ValueError("profile identity")
        k=(r["grid"],tuple(r["cell"]))
        h=r["height_agl_m"]
        if h in columns[k]:raise ValueError("duplicate level")
        columns[k][h]=r
    if len(columns)!=143:raise ValueError("profile roster")
    seen=set()
    totals=Counter()
    rows=[]
    for r in terrain["rows"]:
        ident=r["osm_id"]
        if ident in seen:raise ValueError("duplicate candidate")
        seen.add(ident)
        totals[r["site"]]+=1
        output={"osm_id":ident,"site":r["site"],"grids":{}}
        for grid in ("001","0025"):
            t=r["models"][grid]
            key=(grid,tuple(t["cell"]))
            matched=key in columns
            # EGM2008 is documented for the DSM, not yet proven equivalent
            # to the native model orography. No inferred datum offset.
            e=site_envelope(columns[key] if matched else {},
                            t["native_terrain_m"],r["dem"]["z_m"],0,
                            datum_verified=False)
            reasons=["DATUM_NOT_VERIFIED"]
            if not matched:reasons.append("NO_EXACT_NATIVE_PROFILE")
            if t["delta_dsm_minus_native_m"]<min(LEVELS):
                reasons.append("NOMINAL_BELOW_FIRST_PROFILE_LEVEL")
            output["grids"][grid]={"cell":list(key[1]),"profile_matched":matched,
                                    "state":e["state"],"reasons":reasons,
                                    "nominal_dsm_minus_model_m":t["delta_dsm_minus_native_m"],
                                    "temperature_c":None,"wet_bulb_c":None}
        rows.append(output)
    if dict(totals)!=EXPECTED or len(rows)!=672:raise ValueError("candidate roster")
    support={}
    for site,n in EXPECTED.items():
        support[site]={}
        for grid in ("001","0025"):
            rr=[r["grids"][grid] for r in rows if r["site"]==site]
            support[site][grid]={"n":n,"matched":sum(r["profile_matched"] for r in rr),
                                  "unknown":sum(r["state"]=="UNKNOWN" for r in rr),
                                  "nominal_below_first_level":sum("NOMINAL_BELOW_FIRST_PROFILE_LEVEL" in r["reasons"] for r in rr)}
    return {"schema":"geo05-native-profile-support/1","operational":False,
            "absolute_datum_verified":False,"dem_vertical_reference":"EGM2008",
            "model_vertical_reference":"UNVERIFIED","candidate_count":len(rows),
            "native_columns":len(columns),"support":support,"rows":rows,
            "note":"No cross-domain borrowing, no extrapolation, no numerical correction. Nominal differences are not verified AGL heights."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--terrain",type=Path)
    p.add_argument("--profile",type=Path)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    if bool(a.terrain)!=bool(a.profile):raise ValueError("both local ZIPs required")
    t=checked(a.terrain.read_bytes() if a.terrain else download_original(TERRAIN[0]),TERRAIN,TERRAIN_RECEIPT)
    r=checked(a.profile.read_bytes() if a.profile else download_original(PIN[0]),PIN,RECEIPT)
    result=join(t,r)
    with a.out.open("x",encoding="utf-8") as f:json.dump(result,f,sort_keys=True,allow_nan=False,indent=2);f.write("\n")
    print(json.dumps({k:v for k,v in result.items() if k!="rows"},sort_keys=True))


if __name__=="__main__":main()
