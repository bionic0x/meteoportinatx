"""Explicit local HDF5 FCI reader and metadata-only native strip probe."""
import numpy as np
import li_fci_source as source


def require(ok,message):
    if not ok:
        raise ValueError(message)


def scalar(value):
    a=np.asarray(value)
    require(a.size==1,'invalid scalar projection metadata')
    x=a.item()
    return x.decode('ascii') if isinstance(x,bytes) else x


def strip(path):
    import h5py
    from pyresample.geometry import AreaDefinition
    with h5py.File(path,'r') as f:
        proj=f['data/mtg_geos_projection'].attrs
        h=float(scalar(proj['perspective_point_height']))
        a=float(scalar(proj['semi_major_axis']))
        b=float(scalar(proj['semi_minor_axis']))
        lon=float(scalar(proj['longitude_of_projection_origin']))
        sweep=scalar(proj['sweep_angle_axis'])
        require(scalar(proj['grid_mapping_name'])=='geostationary' and
                float(scalar(proj['latitude_of_projection_origin']))==0 and
                sweep=='y' and 3.5e7<h<3.7e7 and 6.3e6<b<=a<6.5e6 and
                -180<=lon<=180,'unsupported projection')
        channels=[]
        for c in source.CHANNELS:
            coords=[]
            for axis,sign in (('x',-1),('y',1)):
                d=f['data/'+c+'/measured/'+axis]
                require(d.ndim==1 and 2<=d.size<=5568 and d.dtype.kind in 'iu' and
                        scalar(d.attrs['units'])=='radian','unsupported coordinate layout')
                indices=d[:].astype(np.int64)
                require(np.array_equal(np.diff(indices),np.ones(d.size-1,dtype=np.int64)),
                        'noncontiguous native indices')
                scale=float(scalar(d.attrs['scale_factor']))
                offset=float(scalar(d.attrs['add_offset']))
                values=sign*h*(indices*scale+offset)
                require(np.isfinite(values).all() and (np.diff(values)>0).all(),'native coordinate order')
                coords.append((values,abs(scale*h)))
            channels.append(coords)
        for (x,dx),(y,dy) in zip(channels[0],channels[1]):
            require(dx==dy and np.array_equal(x,y),'channel native grid differs')
        (x,dx),(y,dy)=channels[0]
        require(abs(dx-2000)<20 and abs(dy-2000)<20,'unsupported native spacing')
        extent=(float(x[0]-dx/2),float(y[0]-dy/2),float(x[-1]+dx/2),float(y[-1]+dy/2))
        projection=dict(proj='geos',a=a,b=b,h=h,lon_0=lon,sweep=sweep,units='m')
        return AreaDefinition('fci_native_strip','native FCI strip','geos',
                              projection,len(x),len(y),extent)


def read(paths):
    import h5netcdf
    import h5py
    import hdf5plugin
    from satpy import Scene
    require(h5py.h5z.filter_avail(hdf5plugin.FciDecomp.filter_id),'FCIDECOMP unavailable')
    require(0<len(paths)<=8 and len(set(paths))==len(paths),'selected path identity')
    # Explicit local h5netcdf engine; no virtual file path or in-memory filesystem.
    scene=Scene(reader='fci_l1c_nc',filenames=[str(p) for p in paths],
                reader_kwargs={'engine':'h5netcdf'})
    for handlers in scene._readers['fci_l1c_nc'].file_handlers.values():
        for handler in handlers:
            source.cache_scalars(handler)
    scene.load(source.CHANNELS,calibration='brightness_temperature',resolution=2000,pad_data=False)
    require(all(scene[c].attrs.get('units')=='K' for c in source.CHANNELS) and
            scene['ir_105'].attrs['area']==scene['wv_63'].attrs['area'],'calibrated channel identity')
    return scene
