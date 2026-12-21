"""MEDSEA storage proxy on fixed native layer support, not a closed heat budget."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import unittest
import numpy as np
import geo_obs_72_pair_provenance as provenance

CP0 = 3991.86795711963
GSW_VERSION = '3.6.20'

def check(ok, msg):
    if not ok:
        raise ValueError(msg)

def verified(path, digest):
    return provenance.verify(path, digest)

def unpack(ds):
    check('_FillValue' in ds.attrs and 'scale_factor' not in ds.attrs and 'add_offset' not in ds.attrs, 'unpacked fill contract')
    a = np.asarray(ds[:], float)
    f = float(np.asarray(ds.attrs['_FillValue']).reshape(-1)[0])
    check(np.isfinite(f), 'fill value')
    return a, np.isfinite(a) & (a != f)

def layer(z, values, valid, lo, hi):
    """Integrate linearly between native nodes, with fixed support for all dates."""
    z, a, v = np.asarray(z,float), np.asarray(values,float), np.asarray(valid)
    check(z.ndim == 1 and len(z)>=2 and np.isfinite(z).all() and (np.diff(z)>0).all(), 'depth')
    check(a.ndim>=3 and a.shape==v.shape and v.dtype.kind=='b' and a.shape[1]==len(z), 'shape')
    check(np.isfinite(lo) and np.isfinite(hi) and lo<hi, 'layer')
    mask=np.zeros(a.shape[2:],bool)
    if lo<z[0] or hi>z[-1]: return mask, None
    l=int(np.searchsorted(z,lo,side='right')-1); h=int(np.searchsorted(z,hi,side='left'))
    mask=v[:,l:h+1].all(axis=(0,1))
    if not mask.any(): return mask,None
    q=a[:,l:h+1,mask]; check(np.isfinite(q).all(),'invalid values')
    zn=z[l:h+1]; zz=np.r_[lo,z[(z>lo)&(z<hi)],hi]
    # Native boundary interpolation only, never across missing samples.
    inds=np.clip(np.searchsorted(zn,zz,side='right')-1,0,len(zn)-2)
    f=(zz-zn[inds])/(zn[inds+1]-zn[inds]); qq=q[:,inds,:]*(1-f[None,:,None])+q[:,inds+1,:]*f[None,:,None]
    return mask,np.sum((qq[:,1:,:]+qq[:,:-1,:])*.5*np.diff(zz)[None,:,None],axis=1)

def flux_kernel(interval_a, interval_b, edges):
    """Exact mean of the storage-difference kernel over each flux bin.

    Time arguments in common seconds, explicit nonoverlapping verified daily
    intervals. Integrate F(t) against ramp/plateau/ramp, not a boxcar.
    """
    a,b=map(lambda x:np.asarray(x,float),(interval_a,interval_b)); e=np.asarray(edges,float)
    check(a.shape==b.shape==(2,) and np.isfinite(a).all() and np.isfinite(b).all() and a[0]<a[1]<=b[0]<b[1], 'intervals')
    check(e.ndim==1 and len(e)>=2 and np.isfinite(e).all() and (np.diff(e)>0).all() and e[0]<=a[0] and e[-1]>=b[1], 'flux coverage')
    def primitive(x):
        p=lambda y:np.maximum(y,0.)**2
        return .5*((p(x-a[0])-p(x-a[1]))/(a[1]-a[0])-(p(x-b[0])-p(x-b[1]))/(b[1]-b[0]))
    return np.diff(primitive(e))/np.diff(e)

def replay(paths,hashes):
    import h5py, gsw
    check(gsw.__version__==GSW_VERSION,'gsw version')
    check(len(paths)==len(hashes)==2,'two files and hashes required')
    raws=tuple(verified(p,h) for p,h in zip(paths,hashes))
    with h5py.File(io.BytesIO(raws[0]), 'r') as t,h5py.File(io.BytesIO(raws[1]), 'r') as s:
        for k in ('time','depth','latitude','longitude'):
            check(np.array_equal(t[k][:],s[k][:]),'coordinate mismatch')
            for attr in ('units','calendar'): check(t[k].attrs.get(attr)==s[k].attrs.get(attr),'coordinate metadata')
        check(t['thetao'].attrs.get('units')=='degrees_C' and s['so'].attrs.get('units')=='0.001','units')
        check(t['thetao'].attrs.get('standard_name')=='sea_water_potential_temperature' and s['so'].attrs.get('standard_name')=='sea_water_salinity','variable')
        check(t['time'].attrs.get('units')=='minutes since 1900-01-01' and t['time'].attrs.get('calendar')=='standard','time contract')
        tm=np.asarray(t['time'][:],float); check(len(tm)>=2 and (np.diff(tm)==1440).all(),'daily labels')
        z=np.asarray(t['depth'][:],float); lat,lon=np.meshgrid(t['latitude'][:],t['longitude'][:],indexing='ij')
        a,va=unpack(t['thetao']); b,vb=unpack(s['so']);check(a.shape==b.shape==(len(tm),len(z),*lat.shape) and np.array_equal(va,vb),'shape/masks')
        check(((a[va]>-3)&(a[va]<45)).all() and ((b[vb]>0)&(b[vb]<45)).all(),'ranges')
        attrs=['source','bulletin_date','bulletin_type','field_type']; equal=all(t.attrs.get(k) is not None and t.attrs[k]==s.attrs.get(k) for k in attrs)
        has_bounds=bool(t['time'].attrs.get('bounds') and s['time'].attrs.get('bounds'))
    # Field derived from daily means: not daily mean of instantaneous enthalpy.
    q=np.full(a.shape,np.nan)
    for i in range(len(tm)):
        k,j,l=np.nonzero(va[i]); p=gsw.p_from_z(-z[k],lat[j,l]); sa=gsw.SA_from_SP(b[i,k,j,l],p,lon[j,l],lat[j,l]); ct=gsw.CT_from_pt(sa,a[i,k,j,l]);q[i,k,j,l]=gsw.rho(sa,ct,p)*CP0*ct
    check(np.isfinite(q[va]).all(),'thermodynamics'); full=va.all(axis=(0,1)); w=np.cos(np.deg2rad(lat)); check(np.isfinite(w).all() and (w>0).all(),'weights')
    layers={}
    for lo,hi in [(z[0],25.),(25.,50.),(50.,z[-1]),(z[0],z[-1]),(0.,25.),(0.,100.)]:
        mask,h=layer(z,q,va,lo,hi); row={'cells':int(mask.sum()),'full_cells':int((mask&full).sum())}
        for name,m in [('layer',mask),('full',mask&full)]:
            if h is None or not m.any(): row[name]=None;continue
            v=np.average(h[:,m[mask]],axis=1,weights=w[m]); row[name]={'storage_J_m2':v.tolist(),'delta_J_m2':np.diff(v).tolist(),'endpoint_delta_J_m2':float(v[-1]-v[0]),'label_equivalent_W_m2':(np.diff(v)/(np.diff(tm)*60)).tolist(),'endpoint_label_equivalent_W_m2':float((v[-1]-v[0])/((tm[-1]-tm[0])*60))}
        layers[f'{lo:.6f}:{hi:.6f}']=row
    return {'schema':'medsea-storage-proxy/1','source_sha256':list(hashes),'gsw_version':GSW_VERSION,'time_labels_minutes_since_1900':tm.tolist(),'time_bounds_declared_both':has_bounds,'time_support_verified':False,'declared_metadata_equal':bool(equal),'same_cycle_verified':False,'salinity_assumption':'SP PSS-78 conditional','storage_definition':'rho*cp0*CT derived from daily-mean T/S, native nodal integration','flux_closure':'HOLD_UNVERIFIED_TIME_SUPPORT_AND_MISSING_FLUX_TERMS','surface_flux':None,'advection':None,'mixing_and_boundary_fluxes':None,'operational':False,'physical_validation':False,'layers':layers}

class Tests(unittest.TestCase):
    def test_linear(self):
        z=[1.,3.,5.]; a=np.broadcast_to(np.array(z)[None,:,None],(2,3,2));v=np.ones(a.shape,bool);m,h=layer(z,a,v,2,4);np.testing.assert_allclose(h,6);self.assertEqual(m.sum(),2)
    def test_fixed_gap(self):
        a=np.ones((2,3,2));v=np.ones(a.shape,bool);v[1,1,1]=False;m,h=layer([1,3,5],a,v,1,5);np.testing.assert_array_equal(m,[True,False]);np.testing.assert_allclose(h,4)
    def test_no_extrapolation(self):
        a=np.ones((2,3,1));m,h=layer([1,3,5],a,np.ones(a.shape,bool),0,3);self.assertIsNone(h);self.assertFalse(m.any())
    def test_adjacent_kernel(self):
        np.testing.assert_allclose(flux_kernel([0,2],[2,4],np.arange(5)),[.25,.75,.75,.25])
    def test_separated_kernel(self):
        k=flux_kernel([0,2],[4,6],np.arange(7));np.testing.assert_allclose(k,[.25,.75,1,1,.75,.25]);self.assertAlmostEqual(k.sum(),4)
    def test_incomplete_flux(self):
        with self.assertRaises(ValueError): flux_kernel([0,2],[2,4],[1,2,3,4])

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--self-test',action='store_true');p.add_argument('--files',nargs=2,type=Path);p.add_argument('--sha256',nargs=2);p.add_argument('--out',type=Path);a=p.parse_args()
    if a.self_test: raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful())
    if not(a.files and a.sha256 and a.out): p.error('two files, hashes and output required')
    r=replay(a.files,a.sha256);raw=json.dumps(r,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    with a.out.open('xb') as f:f.write(raw)
    print(json.dumps({'status':'STORAGE_PROXY_REPLAY','sha256':hashlib.sha256(raw).hexdigest(),'operational':False}))
