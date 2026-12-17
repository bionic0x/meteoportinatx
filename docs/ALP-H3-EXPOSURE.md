# ALP-H3 — Mountain physics: terrain-only exposure

Independent layer using frozen ALP-02c profiles (run 49999326529)
and the exact GLO-30 tile hash from that run. No mutation of historical
snowmaking or wind results. Projected 30 m bilinear grid; calculations
at nearest pixel center, reused across samples. Surface model, not cable
height. True north vector computed per cell using a geographic meridian
step and projected into UTM, then used for both upwind and solar azimuth.

Winstral-style Sx: 16 wind-from directions, 7 rays across ±15 degrees,
300 m radius, 30 m steps. Positive means upwind terrain rises; negative
means it falls away. No conversion to wind speed or deposition factor.
Horizon: 36 azimuth rays, 90 m steps, final 5000 m point, circular linear
interpolation for solar calculation. Finite sampling may miss ridges;
not an exact shadow map. Missing any ray sample invalidates that ray,
missing any of 36 rays invalidates shaded radiation for that point.

Direct clear-sky solar index: 21 Dec, 15 Feb, 20 Mar (non-leap calendar);
10 minute solar-time integration, Cooper declination, tau=0.75, no
cloud/diffuse/reflected radiation or terrain longwave. Unshaded and
shaded values in MJ/m2/day; ratio only when unshaded positive.
Surface slope/aspect via Horn stencil. Summary medians sample-weighted,
not piste area-weighted; incomplete coverage is reported explicitly.

Single DEM tile may be insufficient at eastern boundary; missing values
stay null; additional tiles must be separately hashed and a new lineage
issued if necessary. No temperature corrections, snowmelt forecasts,
wind closures or scientific calibration. Separate workflow, no deployment.
Eight synthetic tests. Actual exposure coverage requires successful replay.

Next: elevation correction using NWP pressure-level profiles, cold pools
only with observations and explicit stability regime; compare to baseline.
