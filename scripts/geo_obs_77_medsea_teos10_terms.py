"""Research-only TEOS-10 N2 decomposition on exact native interface support.
No network or extrapolation; no certification of provider cycle or SP semantics.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import unittest
import numpy as np
import geo_obs_75_medsea_vertical_support as support

GSW_VERSION = "3.6.20"

def terms(sa, ct, p, lat):
    import gsw
    if gsw.__version__ != GSW_VERSION:
        raise ValueError("GSW version mismatch")
    sa, ct, p = np.broadcast_arrays(sa, ct, p)
    if sa.ndim != 2 or sa.shape[0] != 2 or not all(np.isfinite(x).all() for x in (sa, ct, p)):
        raise ValueError("two finite endpoints required")
    lat = np.asarray(lat, dtype=float)
    if lat.shape != (sa.shape[1],) or not np.isfinite(lat).all() or (np.abs(lat)>90).any():
        raise ValueError("invalid latitude support")
    dp = np.diff(p, axis=0)
    if not (dp > 0).all():
        raise ValueError("pressure must increase")
    sm, tm, pm = (x.mean(axis=0) for x in (sa, ct, p))
    v, alpha, beta = gsw.specvol_alpha_beta(sm, tm, pm)
    g = gsw.grav(lat, p).mean(axis=0)
    fac = g*g/(v*dp[0]*1.e4)
    thermal = -fac*alpha*(ct[1]-ct[0])
    haline = fac*beta*(sa[1]-sa[0])
    ref, pm_ref = gsw.Nsquared(sa, ct, p, lat=lat, axis=0)
    ref = ref[0]
    residual = thermal + haline - ref
    if not all(np.isfinite(x).all() for x in (thermal,haline,ref,pm_ref)):
        raise ValueError("nonfinite thermodynamics")
    np.testing.assert_allclose(pm, pm_ref[0], rtol=0, atol=1e-12)
    np.testing.assert_allclose(thermal+haline, ref, rtol=2e-12, atol=1e-15)
    return thermal, haline, ref, residual

def replay(paths, hashes):
    import h5py
    import gsw
    raws = support.snapshots(paths, hashes)
    checked = support.replay_bytes(raws, hashes)
    with h5py.File(io.BytesIO(raws[0]), "r") as t, h5py.File(io.BytesIO(raws[1]), "r") as s:
        a, va = support.read_valid(t["thetao"])
        b, vb = support.read_valid(s["so"])
        z = np.asarray(t["depth"][:], float)
        lat, lon = np.meshgrid(t["latitude"][:], t["longitude"][:], indexing="ij")
    fixed = (va & vb).all(axis=0)
    full = fixed.all(axis=0)
    rows = []
    maxerr = 0.
    count = 0
    for i in range(len(z)-1):
        mask = fixed[i] & fixed[i+1]
        row = dict(depth_mid_m=float((z[i]+z[i+1])/2), cells=int(mask.sum()), series=[])
        if mask.any():
            la, lo = lat[mask], lon[mask]
            w = np.cos(np.deg2rad(la))
            p = gsw.p_from_z(-z[i:i+2,None], la)
            f = full[mask]
            for at, bt in zip(a,b):
                sa = gsw.SA_from_SP(bt[i:i+2,mask], p, lo, la)
                ct = gsw.CT_from_pt(sa, at[i:i+2,mask])
                nt, ns, nr, err = terms(sa, ct, p, la)
                count += len(nr)
                maxerr = max(maxerr, float(np.max(np.abs(err))))
                def agg(v, m):
                    return float(np.average(v[m], weights=w[m])) if m.any() else None
                allm = np.ones(len(w), bool)
                row["series"].append(dict(thermal=agg(nt,allm), haline=agg(ns,allm), n2=agg(nr,allm),
                    thermal_full=agg(nt,f),haline_full=agg(ns,f),n2_full=agg(nr,f),
                    negative_fraction=agg(nr<0,allm)))
        rows.append(row)
    return dict(schema="medsea-teos10-interface-terms/1", source_sha256=list(hashes), gsw_version=GSW_VERSION,
                rows=rows, comparisons=count, max_abs_closure_s2_inverse=maxerr,
                declared_metadata_equal=checked["declared_metadata_equal"],
                salinity_assumption="SP PSS-78 conditional",same_cycle_verified=False,
                physical_validation=False,operational=False,calibration_eligible=False)

class Tests(unittest.TestCase):
    def test_temperature_and_salinity(self):
        p=np.array([[10.,10.],[20.,20.]])
        sa=np.array([[37.,37.],[37.,37.1]])
        ct=np.array([[18.,18.],[17.,18.]])
        nt,ns,nr,e=terms(sa,ct,p,np.array([39.,40.]))
        self.assertGreater(nt[0],0.)
        self.assertEqual(ns[0],0.)
        self.assertEqual(nt[1],0.)
        self.assertGreater(ns[1],0.)
        np.testing.assert_allclose(nt+ns,nr,atol=1e-15)
    def test_unstable(self):
        nt,ns,nr,e=terms([[37.],[37.]],[[17.],[18.]],[[10.],[20.]],[39.])
        self.assertLess(nr[0],0.)
    def test_bad_pressure(self):
        with self.assertRaises(ValueError):
            terms([[37.],[37.]],[[17.],[18.]],[[20.],[10.]],[39.])
    def test_nonfinite(self):
        with self.assertRaises(ValueError):
            terms([[37.],[np.nan]],[[17.],[18.]],[[10.],[20.]],[39.])

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--files",nargs=3,type=Path)
    p.add_argument("--sha256",nargs=3)
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.self_test:
        raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful())
    if not (a.files and a.sha256 and a.out):
        p.error("three files, hashes, output required")
    r=replay(a.files,a.sha256)
    raw=json.dumps(r,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    with a.out.open("xb") as f: f.write(raw)
    print(json.dumps(dict(status="TEOS10_CLOSURE",comparisons=r["comparisons"],max_abs_closure=r["max_abs_closure_s2_inverse"],sha256=hashlib.sha256(raw).hexdigest(),operational=False)))
