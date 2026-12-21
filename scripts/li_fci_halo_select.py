"""Bounded selective FCI chunks with a native-grid halo, not geographic padding."""
import math
import li_fci_source as source

HALO = 17
MAX_PROBES = 8


def require(ok, message):
    if not ok:
        raise ValueError(message)


def compatible(a, b):
    tolerance = min(abs(a.pixel_size_y), abs(a.pixel_size_x)) * 1e-5
    return (a.crs == b.crs and a.width == b.width and
            abs(a.pixel_size_x-b.pixel_size_x) <= tolerance and
            abs(a.pixel_size_y-b.pixel_size_y) <= tolerance and
            abs(a.area_extent[0]-b.area_extent[0]) <= tolerance and
            abs(a.area_extent[2]-b.area_extent[2]) <= tolerance)


def covered(hits):
    if not hits:
        return False
    ids=sorted(hits)
    if ids[-1]-ids[0]+1 != len(ids):
        return False
    ordered=sorted((hits[i][0] for i in ids), key=lambda a:max(a.area_extent[1],a.area_extent[3]), reverse=True)
    ref=ordered[0]
    require(all(compatible(ref,a) for a in ordered), 'incompatible native grids')
    tolerance=abs(ref.pixel_size_y)*1e-5
    for north,south in zip(ordered,ordered[1:]):
        require(abs(min(north.area_extent[1],north.area_extent[3])-max(south.area_extent[1],south.area_extent[3]))<=tolerance,
                'native chunk gap or overlap')
    # Both ends of the padded geographic union must be inside the actual
    # contiguous strips. The final assembled scene is checked separately.
    return (any(y0>=0 for _,y0,y1 in hits.values()) and
            any(y1<a.height for a,y0,y1 in hits.values()))


def select(names, get_area, bounds=source.bounds):
    require(bool(names) and len(set(names))==len(names),'unique ordered catalogue')
    boxes=list(source.BOXES.values())
    box=(min(b[0] for b in boxes),min(b[1] for b in boxes),
         max(b[2] for b in boxes),max(b[3] for b in boxes))
    first=round(.85*(len(names)-1))
    hits={}
    reference=None
    for index in sorted(range(len(names)), key=lambda j:abs(j-first))[:MAX_PROBES]:
        area=get_area(names[index])
        require(area.width>0 and area.height>0 and
                all(math.isfinite(x) for x in area.area_extent) and
                area.pixel_size_x>0 and abs(area.pixel_size_y)>0,'invalid native area')
        if reference is None:
            reference=area
        else:
            require(compatible(reference,area),'incompatible native grids')
        x0,y0,x1,y1=bounds(area,box)
        require(0<=x0-HALO<=x1+HALO<area.width,'native x halo unavailable')
        low,high=y0-HALO,y1+HALO
        if high>=0 and low<area.height:
            hits[index]=(area,low,high)
        if covered(hits):
            return [names[i] for i in sorted(hits)]
    raise ValueError('full native halo unavailable within eight probes')


def validate_scene(scene):
    # Import locally to avoid an import cycle in the legacy native entrypoint.
    import li_fci_halo as halo
    require(halo.HALO==HALO,'halo contract mismatch')
    arrays=halo.extract(scene)
    regions=halo.summarize(arrays)
    require(all(r['state']=='NATIVE_HALO_COMPLETE' for r in regions.values()),
            'assembled native halo incomplete')
    return dict(halo_pixels=HALO,regions=regions,
                geometry='NATIVE_GRID_NO_RESAMPLING')
