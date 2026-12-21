# ALP RC4 · Explicit station-grid sampling
Stacked on #384/#370. The two original GDAL warp extents gave TPI
differences of -0.112 and +0.314 m at Z9 and ZD. Do not waive that
review threshold or replace the frozen reports. Proposed independent
method: project the absolute UTM pixel centres to the native source CRS
and compute bilinear interpolation explicitly from four finite source
pixels. Compare separately sampled 67x67 and 335x335 windows over
the common 4,489 cells; 1e-8 m is a proposed numerical reproducibility
threshold, not DEM accuracy. Record GDAL/PROJ versions. A new
sampling method is not proof of byte-identical historical V3.
Recompute five TPI and four Sx descriptors, with no automatic approval,
coefficient changes or new NWP requests. Single pinned static DEM
request on internal PR open, manual main only thereafter.
