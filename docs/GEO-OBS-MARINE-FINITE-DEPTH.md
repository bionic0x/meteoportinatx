# Marine Intelligence: finite-depth research / investigación

Refs #501, #586, #587, #594. Standalone offline extension; does not replace operational wave_shoaling or src_bathy in src/portinatx_degen.py. Existing EMODnet WCS 2.0.1 and legacy Hunt shoaling remain intact. No provider fields, permissions, PORTUS, dashboard, ledger or production change.

## Physics

Solve dimensionless x*tanh(x)=omega^2*d/g by bracketed bisection. Group speed uses n=(1+2*x/sinh(2*x))/2 with stable deep-water limit. Period range 1–30 s and positive depth 0.1–6000 m are numerical design bounds, not provider validation. Signed incident propagation angle relative to the shoreward normal, not a meteorological from-bearing. Parallel straight depth contours, no current, stationary bathymetry, no dissipation, a narrow-band representative period explicitly confirmed by caller. Snell invariant sin(alpha)/c and normal flux E*cg*cos(alpha) are conserved. Hs energy proxy E=rho*g*Hs^2/16. This is not a full spectral transformation, and Te/Tp/Tm are never silently substituted.

The existing Hunt-based shoaling is an approximation without directional refraction. The new zero-incidence regression agrees with its documented coefficients within 0.01; exact dispersion residual and shallow/deep asymptotes tested separately. The geometric model cannot represent Portinatx diffraction, reflection, complex contours, breaking, currents, shelter or runup. Reject grazing/turning, potential breaking (Miche regular-wave proxy or Hs/depth >=0.78), and conservative small-amplitude screens Hs/d>0.2 or Hs/L>0.05. These screens are heuristic, not validated local hazard thresholds. At first invalid cell all subsequent heights and fluxes remain unknown; no clipping or reinitialization. Report residual before exclusion.

Sources: https://geo.libretexts.org/Bookshelves/Oceanography/Coastal_Dynamics_(Bosboom_and_Stive)/05%3A_Coastal_hydrodynamics/5.02%3A_Wave_transformation/5.2.02%3A_Shoaling ; https://ic-coast.com/tools/shoaling/ ; https://www.cambridge.org/core/books/abs/waves-in-oceanic-and-coastal-waters/linear-wave-theory-coastal-waters/58FE031C36AEA305329E91E10F3BD1EB .

## Bathymetry audit / next gate

Existing src_bathy estimates the georeference from requested bounds and dimensions; it resamples when larger than configured size and labels static raster acquisition time as data time. This is suitable only as a legacy contextual display pending stricter scientific contract. For research retain original GeoTIFF SHA and native affine/CRS, pixel-is-area/point, vertical datum and units, nodata, product version and source/quality layers. Compare native actual bounds vs requested bounds, reject ambiguous axes, do not infer offshore wet mask from nearest pixel or erase gaps. Freeze a transect with actual native wet support and orientation, assess parallel-contour assumption independently. No new EMODnet raster downloaded by this PR. Official service documentation https://emodnet.ec.europa.eu/en/emodnet-web-service-documentation ; existing coverageId emodnet__mean, WCS 2.0.1.

ES: los resultados son diagnósticos sintéticos, no altura ni riesgo previsto en la cala. La conservación de flujo prueba coherencia algebraica, no habilidad física real. Validación instrumental y batimetría original pendientes. Nunca publicar como estado del mar actual.
