#!/usr/bin/env python3
"""Independent Jan/Apr B08 and B8A pilot. One scene per invocation, original ranges only."""
import argparse
import io
import json
import subprocess
import zipfile
from pathlib import Path
from urllib.parse import urlencode

import numpy as np
from scipy.ndimage import maximum_filter, minimum_filter
import geo_obs_41_l1c_toa as l
import geo_obs_53_independent_toa as c
from geo_obs_25_targeted_jp2 import restored
from geo_obs_s2_morphology_holdout import read_window
from geo_obs_e1b_raster_probe import HTTP, canonical, sha, safe_error, s3_client
from geo_obs_transport import MAX_TOTAL_BYTES

ART = 17368782084
ZIP_SHA = "e1607c75ea2e4de184a32d4ff984377abfb74147acc033ced5982e56a00e4621"
RECEIPT_SHA = "572271d8219aa91a166232d915b3460a4889063c47b4afdedfbf0e89d39d56a7"
CASES = {
    "T31TCH_01": ("9e23368f-4862-4b1e-b0dc-c0aecd032941", "4622a0525366e9ee1f87721bb424671d9405fca30279157ad511cd3e14823bad", "S2A_OPER_MSI_L1C_TL_2APS_20250101T142131_A049769_T31TCH_N05.11", 219, 2140),
    "T31TDG_04": ("9b7177c1-7a48-4d04-b2b2-beaab42f9e91", "208df7e82a3043cef40d032311ab07e09c7bffd956563ca0e5455653e25cf6b5", "S2C_OPER_MSI_L1C_TL_2CPS_20250401T141933_A002981_T31TDG_N05.11", 45, 1021),
}
BANDS = {"B08": (7, 10), "B8A": (8, 20)}

def catalogue_receipt():
    raw = subprocess.run(["gh", "api", f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"], stdout=subprocess.PIPE, check=True, timeout=30).stdout
    assert len(raw) == 1680 and sha(raw) == ZIP_SHA
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.namelist() == ["independent-toa-catalogue.json"] and z.testzip() is None
        d = json.loads(z.read(z.namelist()[0]))
    assert d.pop("sha256_receipt") == RECEIPT_SHA == sha(canonical(d))
    assert d["status"] == "CATALOGUE_CANDIDATES_VERIFIED" and d["source_receipt_sha256"] == c.RECEIPT_SHA
    assert not any(d[k] for k in ("physical_validation", "ledger_eligible", "native_pixels_acquired", "exact_l1c_parent_verified"))
    assert set(d["cases"]) == set(CASES)
    frozen = {x["case"]: x for x in c.source()}
    for key, row in d["cases"].items():
        uid, digest, _, fn, tp = CASES[key]
        x = frozen[key]
        assert row["l2a"] == x["parent"]["name"] and row["bounds"] == x["parent"]["case"][5] and row["sensing_time"] == x["sensing_time"]
        assert len(row["candidates"]) == 1 and row["candidates"][0]["Id"] == uid
        assert row["selection_sha256"] == digest == sha(canonical(row["candidates"]))
        q = x["diagnostic"]["thresholds"]["20"]["scl_and_clear_halo"]
        assert (q["fn"], q["tp"]) == (fn, tp)
    return d, frozen

def masks(store, x, tile):
    bounds = x["parent"]["case"][5]
    origin = l.m.origin(tile, 20)
    snw, vs = read_window(restored(store, x["assets"]["SNW"]), bounds, origin, 1)
    scl, vc = read_window(restored(store, x["assets"]["SCL"]), bounds, origin, 0)
    cld, vd = read_window(restored(store, x["assets"]["CLD"]), bounds, origin, 1)
    h = {"SNW": l.array_sha(snw), "SCL": l.array_sha(scl), "CLD": l.array_sha(cld),
         "SNW_valid": sha(vs.astype("uint8").tobytes()), "SCL_valid": sha(vc.astype("uint8").tobytes()), "CLD_valid": sha(vd.astype("uint8").tobytes())}
    assert h == x["window_hashes"]
    center = lambda a: a[1:-1, 1:-1]
    halo = lambda a: center(minimum_filter(a.astype("uint8"), size=3, mode="constant", cval=0)).astype(bool)
    pred = center(maximum_filter(snw, size=3, mode="constant", cval=0)) >= 80
    gate = halo(vs & (snw >= 0) & (snw <= 100)) & vc & np.isin(scl, [4,5,11]) & halo(vd & (cld >= 0) & (cld < 20))
    fn = gate & (scl == 11) & ~pred
    tp = gate & (scl == 11) & pred
    assert (int(fn.sum()), int(tp.sum())) == CASES[x["case"]][3:]
    return {"FN": fn, "TP": tp}, h

def pair(arr, q, offsets, groups):
    a, b = arr["B08"], arr["B8A"]
    assert a.shape == (100,100) and b.shape == (50,50) and q == 10000
    valid = ((a != 0) & (a != 65535)).reshape(50,2,50,2).all(axis=(1,3)) & (b != 0) & (b != 65535)
    a = (a.reshape(50,2,50,2).mean(axis=(1,3)) + offsets["B08"]) / q
    b = (b.astype(float) + offsets["B8A"]) / q
    valid &= (a >= 0) & (b >= 0)
    out = {}
    def stat(x):
        return {"median": float(np.median(x)), "p25": float(np.quantile(x,.25)), "p75": float(np.quantile(x,.75))} if x.size else None
    for name, mask in groups.items():
        use = mask & valid
        row = {"n": int(mask.sum()), "common": int(use.sum()), "B08": stat(a[use]), "B8A": stat(b[use]), "B08_minus_B8A": stat((a-b)[use]), "threshold_transitions": {}}
        for cut in (.15,.35):
            x,y = a >= cut,b >= cut
            v = [int((use & m).sum()) for m in (x&y,x&~y,~x&y,~x&~y)]
            assert sum(v) == row["common"]
            row["threshold_transitions"][str(cut)] = dict(zip(("both_pass","B08_only","B8A_only","both_fail"),v))
        out[name] = row
    return out

def acquire(case, expected):
    http = HTTP()
    out = {"schema": "geo-obs55-independent-wide-nir/1", "case": case, "source_catalogue_receipt_sha256": RECEIPT_SHA, "source_mask_receipt_sha256": c.RECEIPT_SHA, "status": "PARTIAL_OR_BLOCKED", "assets": {}, "exact_l1c_parent_verified": False, "native_pixels_acquired": False, "physical_validation": False, "ledger_eligible": False, "full_fallback": False, "wide_nir_substitutes_narrow": False, "snw_exact_reconstruction": False}
    try:
        cat, frozen = catalogue_receipt()
        row, x = cat["cases"][case], frozen[case]
        uid,digest,expected_tile,_,_ = CASES[case]
        assert digest == expected == row["selection_sha256"]
        p = row["candidates"][0]
        raw,_ = http.get(c.CATALOGUE+"/odata/v1/Products("+uid+")?"+urlencode({"$select":"Id,Name,S3Path,ContentDate,Online"}))
        current = json.loads(raw)
        assert all(current[k] == p[k] for k in ("Id","Name","S3Path","ContentDate","Online")) and current["Online"] is True
        out.update(selection_sha256=digest, exact_candidate=p, live_catalogue_sha256=sha(raw))
        from archive_store import GDriveStore
        store = GDriveStore()
        client = s3_client("official_default")
        if client is None:
            raise PermissionError("missing authorized CDSE credentials")
        product = l.m.xml_root(restored(store,x["assets"]["product_xml"]))
        l2t = l.m.xml_root(restored(store,x["assets"]["tile_xml"]))
        assert l.m.one_text(product,"PRODUCT_URI") == x["parent"]["name"]+".SAFE"
        assert l.m.one_text(product,"PROCESSING_BASELINE") == "05.11"
        assert l.m.one_text(l2t,"L1C_TILE_ID") == expected_tile
        l.PREFIX = "geo/runs/s2-independent-wide-nir-20261220/"+case
        l.m.BOUNDS = tuple(row["bounds"])
        l.BANDS = BANDS.copy()
        root,tile,meta = l.metadata(http,client,store,p)
        out["l1c_metadata"] = meta
        assert meta["tile_id"] == expected_tile == l.m.one_text(l2t,"L1C_TILE_ID")
        assert meta["sensing_time"] == x["sensing_time"] == l.m.one_text(l2t,"SENSING_TIME")
        assert l.m.one_text(tile,"HORIZONTAL_CS_CODE") == l.m.one_text(l2t,"HORIZONTAL_CS_CODE") == "EPSG:32631"
        assert all(l.m.origin(tile,res)==l.m.origin(l2t,res) for res in (10,20))
        groups,hashes = masks(store,x,l2t)
        q,offsets = l.radiometry(root)
        assert offsets == {"B08":-1000,"B8A":-1000}
        out.update(exact_l1c_parent_verified=True, mask_window_hashes=hashes, l2a_metadata={k:x["assets"][k]["sha256"] for k in ("product_xml","tile_xml")}, bounds=row["bounds"], radiometry={"quantification":q,"offsets":offsets})
        arr = {}
        for band in BANDS:
            a, rec = l.extract(http,client,store,p,root,tile,band)
            out["assets"][band] = rec
            if a is None:
                break
            arr[band] = a
        if set(arr) == set(BANDS):
            out.update(status="REAL_NATIVE_INDEPENDENT_NIR_PAIR",native_pixels_acquired=True,statistics=pair(arr,q,offsets,groups),support="B08/B8A pair only, not eight-band intersection; all four native 10m cells required")
    except Exception as e:
        out.update(status="PARTIAL_OR_BLOCKED",**safe_error(e))
    out.update(provider_requests=http.requests,provider_bytes=http.transferred)
    assert http.requests<=180 and http.transferred<=MAX_TOTAL_BYTES
    out["sha256_receipt"]=sha(canonical(out))
    return out

def selftest():
    l.m.selftest()
    a=np.full((100,100),4500,np.uint16)
    b=np.full((50,50),4499,np.uint16)
    a[0,0]=0
    a[2,2]=65535
    use=np.ones((50,50),bool)
    d=pair({"B08":a,"B8A":b},10000,{"B08":-1000,"B8A":-1000},{"FN":use,"TP":~use})
    assert d["FN"]["common"]==2498 and d["FN"]["threshold_transitions"]["0.35"]["B08_only"]==2498
    assert d["TP"]["common"]==0 and d["TP"]["B08"] is None

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--catalogue-contract",action="store_true")
    p.add_argument("--case",choices=CASES)
    p.add_argument("--expected-selection-sha")
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.self_test:
        selftest()
    elif a.catalogue_contract:
        catalogue_receipt()
        print("PASS immutable original catalogue and masks receipt identity")
    else:
        if not a.case or not a.out or not a.expected_selection_sha:
            p.error("case/output/protected frozen selection required")
        d=acquire(a.case,a.expected_selection_sha)
        with a.out.open("xb") as f:
            f.write(canonical(d))
        print(d["status"],d["provider_requests"],d["provider_bytes"])
        raise SystemExit(0 if d["status"]=="REAL_NATIVE_INDEPENDENT_NIR_PAIR" else 2)
