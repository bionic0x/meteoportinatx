import hashlib
import io
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as ET
import sys
import importlib.util

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
HAS_SATELLITE_LIBS = all(importlib.util.find_spec(x) is not None for x in ["h5py","numpy","pyproj"])
if HAS_SATELLITE_LIBS:
    import h5py
    import numpy as np
    import geo_obs_li_sequence as s


def product(d, start, cycle, chunks, *, wrong_trailer=False):
    end=start+timedelta(seconds=600); a=start.strftime('%Y%m%d%H%M%S'); b=end.strftime('%Y%m%d%H%M%S')
    name=f'W_XX-EUMETSAT-Darmstadt,IMG+SAT,MTI1+LI-2-LFL--FD--x-x--ARC-x_C_EUMT_{b}_L2PF_OPE_{a}_{b}_N__O_{cycle:04d}_0000'
    epoch=(start-s.EPOCH).total_seconds(); members={}
    def h5(write):
        buf=io.BytesIO()
        with h5py.File(buf,'w') as f:
            for k,v in dict(source='LI',type='LFL',platform='MTI1',coverage='FD',repeat_cycle_in_day=f'{cycle:04d}',time_coverage_start=a,time_coverage_end=b).items():f.attrs[k]=np.bytes_(v)
            write(f)
        return buf.getvalue()
    bodies=[]
    for i, ids in enumerate(chunks):
        body=f'CHK-BODY-{i:04d}.nc';bodies.append(body)
        def write(f):
            n=len(ids)
            f.create_dataset('flash_id',data=np.array(ids,dtype='u4'))
            t=f.create_dataset('flash_time',data=np.arange(n,dtype='f8')+epoch-.5);t.attrs['units']=np.bytes_('seconds since 2000-01-01 00:00:00.0');t.attrs['time_standard']=np.bytes_('UTC')
            for k,v,unit,scale in [('latitude',3911,'degrees_north',.01),('longitude',152,'degrees_east',.01),('flash_filter_confidence',0,None,.004)]:
                x=f.create_dataset(k,data=np.full(n,v,dtype='i2'));x.attrs['scale_factor']=scale;x.attrs['add_offset']=0.
                if unit:x.attrs['units']=np.bytes_(unit)
            x=f.create_dataset('flash_duration',data=np.ones(n,dtype='u2'));x.attrs['units']=np.bytes_('ms')
            for k in ('number_of_groups','number_of_events'):f.create_dataset(k,data=np.ones(n,dtype='u2'))
            for k in ('l1b_geolocation_warning','l1b_missing_warning','l1b_radiometric_warning'):f.create_dataset(k,data=np.int8(0))
            f.create_dataset('auxiliary_dataset_status',data=np.zeros(2,dtype='i1'));f.create_dataset('truncated_flashes',data=np.empty(0,dtype='u2'))
        members[body]=h5(write)
    members['CHK-TRAIL.nc']=h5(lambda f:f.create_dataset('available_body_chunks',data=np.asarray(['absent.nc'] if wrong_trailer else bodies,dtype=h5py.string_dtype())))
    manifest=ET.Element('root')
    for k,v in members.items():
        x=ET.SubElement(manifest,'dataObject');ET.SubElement(x,'path').text=k;ET.SubElement(x,'size').text=str(len(v));ET.SubElement(x,'checksum',algorithm='md5').text=hashlib.md5(v).hexdigest()
    path=d/(name+'.zip')
    with zipfile.ZipFile(path,'w') as z:
        for k,v in members.items():z.writestr(k,v)
        z.writestr('manifest.xml',ET.tostring(manifest))
    p={'product':name,'md5':hashlib.md5(path.read_bytes()).hexdigest(),'start':start.isoformat(),'end':end.isoformat(),'cycle':f'{cycle:04d}'}
    return path,p


@unittest.skipUnless(HAS_SATELLITE_LIBS, "optional satellite libraries; required in dedicated satellite CI")
class LI(unittest.TestCase):
    def test_multi_and_adjacent(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);a=datetime(2026,12,20,12,tzinfo=timezone.utc)
            path,p=product(d,a,73,[[1,2],[3,4]])
            r,rows=s.audit_product(path,p);self.assertEqual(r['body_chunks'],2);self.assertEqual(r['flash_rows'],4);self.assertEqual(r['before_cycle'],2);self.assertEqual(r['strict_bbox'],2)
            path,p=product(d,a+timedelta(seconds=600),74,[[4,5]])
            _,other=s.audit_product(path,p);c=s.compare_adjacent(rows,other);self.assertEqual(c['shared_ids'],1);self.assertEqual(c['shared_ids_different_fields'],1);self.assertFalse(c['dedup_applied'])
            self.assertEqual(s.compare_adjacent(rows,rows)['identical_full_rows_with_shared_id'],4)
    def test_missing_chunk_and_duplicate(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);a=datetime(2026,12,20,12,tzinfo=timezone.utc)
            p,x=product(d,a,73,[[1]],wrong_trailer=True)
            with self.assertRaises(ValueError):s.audit_product(p,x)
            p,x=product(d,a,73,[[1],[1]])
            with self.assertRaises(ValueError):s.audit_product(p,x)
            x['md5']='0'*32
            with self.assertRaises(ValueError):s.audit_product(p,x)
    def test_missing_not_zero(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);a=datetime(2026,12,20,12,tzinfo=timezone.utc);p,x=product(d,a,73,[[1]])
            raw=json.dumps({'type':'FeatureCollection','totalResults':1,'startIndex':0,'queries':{'request':[{'eo:parentIdentifier':'EO:EUM:DAT:0691','time:start':'2026-12-20T12:00:00Z','time:end':'2026-12-20T13:00:00Z'}]},'features':[{'type':'Feature','id':x['product'],'properties':{'identifier':x['product'],'parentIdentifier':'EO:EUM:DAT:0691','date':'2026-12-20T12:00:00Z/2026-12-20T12:10:00Z','extraInformation':{'md5':x['md5']}}}]}).encode()
            p.unlink();r=s.replay(raw,d);self.assertFalse(r['sequence_native_complete']);self.assertEqual(r['products'][0]['state'],'MISSING_NOT_ZERO');self.assertNotIn('flash_rows',r['products'][0]);self.assertIsNone(r['physical_flash_density'])

if __name__=='__main__':unittest.main()
