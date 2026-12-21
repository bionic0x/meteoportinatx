import hashlib
import importlib.util
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
HAS_LIBS=all(importlib.util.find_spec(x) is not None for x in ('numpy','h5py','pyproj'))
if HAS_LIBS:
    import h5py
    import numpy as np
    import li_v3_af_afa_geometry as v


@unittest.skipUnless(HAS_LIBS,'optional scientific libraries; required in dedicated CI')
class NativeGeometry(unittest.TestCase):
    def fixture(self,tmp,kind,wrong_trail=False,shift=False,wrong_md5=False):
        root=Path(tmp);bn=kind+'-CHK-BODY-synthetic.nc';tn=kind+'-CHK-TRAIL-synthetic.nc'
        start='20261221125000';end='20261221130000'
        cf=dict(perspective_point_height=35786400.,semi_major_axis=6378137.,
                semi_minor_axis=6356752.31424518,latitude_of_projection_origin=0.,
                longitude_of_projection_origin=0.,grid_mapping_name='geostationary',sweep_angle_axis='y')
        with h5py.File(root/bn,'w') as h:
            h.attrs.update(type=kind,source='LI',time_coverage_start=start,time_coverage_end=end)
            t=(datetime(2026,12,21,12,50,tzinfo=timezone.utc)-v.EPOCH).total_seconds()
            h.create_dataset('accumulation_start_times',data=t+np.arange(20)*30).attrs['units']='seconds since 2000-01-01 00:00:00.0'
            h.create_dataset('accumulation_offsets',data=[0]+[2]*19)
            for axis,values,scale,offset in [('x',[2721+int(shift),1],-5.58871526e-5,.15561778),
                                             ('y',[4702,5568],5.58871526e-5,-.15561778)]:
                d=h.create_dataset(axis,data=np.array(values,dtype='i2'))
                d.attrs.update(units='radian',axis=axis.upper(),valid_range=[1,5568],scale_factor=scale,add_offset=offset)
            h.create_dataset(v.sparse.FIELDS[kind],data=[1,3]).attrs['grid_mapping']='mtg_geos_projection'
            h.create_dataset('mtg_geos_projection',data=0).attrs.update(cf)
            for key in v.sparse.WARNINGS:h.create_dataset(key,data=np.zeros(20,dtype='i1'))
            h.create_dataset('auxiliary_dataset_status',data=[0,0])
        with h5py.File(root/tn,'w') as h:
            h.attrs.update(type=kind,data_source='LI',component1='CHK',component2='TRAIL',
                           time_coverage_start=start,time_coverage_end=end,
                           count_in_repeat_cycle='0002',processed_count_in_repeat_cycle='0002')
            h.attrs['source']=h5py.Empty('S1')
            h.create_dataset('available_body_chunks',data=[bn if not wrong_trail else 'different.nc'],
                             dtype=h5py.string_dtype())
        raw={n:(root/n).read_bytes() for n in (bn,tn)}
        manifest='<informationPackage xmlns="http://www.eumetsat.int/sip"><dataSection>'
        for n,b in raw.items():
            md5='0'*32 if wrong_md5 else hashlib.md5(b,usedforsecurity=False).hexdigest()
            manifest+=f'<dataObject><path>{n}</path><size>{len(b)}</size><checksum algorithm="md5">{md5}</checksum></dataObject>'
        if kind=='AFA':
            jpg='AFA-QCK-IMAGE-synthetic.jpg';png='quicklooks/AFA-QCK-IMAGE-synthetic.png'
            manifest+=f'<dataObject><fileType>Browse</fileType><format>JPEG</format><size>3</size><path>{jpg}</path></dataObject>'
            manifest+='<dataObject><fileType>Other</fileType><format>FILESYSTEM</format><size>6</size><path>quicklooks</path></dataObject>'
        manifest+='</dataSection></informationPackage>'
        path=root/(kind+'.zip')
        with zipfile.ZipFile(path,'w') as z:
            for n,b in raw.items():z.writestr(n,b)
            z.writestr('manifest.xml',manifest);z.writestr('EOPMetadata.xml','<fixture/>')
            if kind=='AFA':z.writestr(jpg,b'jpg');z.writestr(png,b'png')
        return path,v.sha(path.read_bytes())

    def test_exact_native_pair_and_unresolved_limb(self):
        with tempfile.TemporaryDirectory() as tmp:
            a,b=self.fixture(tmp,'AF'),self.fixture(tmp,'AFA')
            r=v.audit(*a,*b)
            self.assertEqual(r['matched_sparse_rows'],2)
            self.assertEqual(r['projectable_rows'],1)
            self.assertEqual(r['unresolved_geometry_rows'],1)
            self.assertEqual(r['site_geometry']['site_grid_column'],2721)
            self.assertEqual(r['site_geometry']['site_grid_row'],4702)
            self.assertAlmostEqual(r['site_geometry']['site_pixel_area_m2']/1e6,6.18,places=1)
            self.assertEqual(r['windows'][0]['projectable_centres_within_50km'],1)
            self.assertFalse(r['local_exposure_verified'])
            self.assertIsNone(r['physical_flash_density'])
            self.assertFalse(r['operational'])

    def test_manifest_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            p,h=self.fixture(tmp,'AF',wrong_md5=True)
            with self.assertRaises(ValueError):v.decode(p,h,'AF')

    def test_wrong_trailer(self):
        with tempfile.TemporaryDirectory() as tmp:
            p,h=self.fixture(tmp,'AF',wrong_trail=True)
            with self.assertRaises(ValueError):v.decode(p,h,'AF')

    def test_external_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            p,_=self.fixture(tmp,'AF')
            with self.assertRaises(ValueError):v.decode(p,'0'*64,'AF')

    def test_pair_grid_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            a,b=self.fixture(tmp,'AF'),self.fixture(tmp,'AFA',shift=True)
            with self.assertRaises(ValueError):v.audit(*a,*b)


if __name__=='__main__':unittest.main()
