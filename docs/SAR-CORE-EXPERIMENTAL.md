# SAR-CORE experimental sprint / Sprint experimental

Target: release/0.8.0-dev, research-only. No deployment, no change to main, no automatic acquisition.

## Acquisition
- Run scripts/sar_core_acquire.py in plan mode before --execute. Requires existing original VV ZIPs and extracted SAR_VV SAFE directories, plus the frozen catalog.
- Verify archive SHA-256, byte-identical manifest and all existing manifest data objects (size and MD5). Download only missing VH measurement through CDSE OData; never alter a manifest or overwrite an invalid file.
- Archive the three exact POEORB ZIPs identified in SNAP logs, test CRC, parse validity interval and state vectors, preserve raw bytes and SHA-256. A local archive is not remote persistence.
- Credentials are entered interactively, not stored. Do not commit raw imagery, credentials, or private Drive references.
- The 13 manifest data objects are not proof that all auxiliary SAFE schema/support files are present.
- The acquisition output directory contains orbital originals and receipts; upload VH measurement originals separately and verify cloud readback.

## Dual graphs
scripts/sar_core_dual_graph.py creates new VV,VH candidate graphs from the already exercised VV RD/RTC graphs. It does not execute SNAP. Keep linear power, common grid, sea coverage, fail-closed orbit retrieval and no double normalization. Run the 18 October pilot first. Compare VV against the existing VV-only chain before processing the remaining dates. Check both VV and VH bands and all auxiliary masks. Preserve invalid/nonpositive/noise-floor flags. A ratio is only valid on common positive support; use 10 log10(VV/VH), not division of dB values.

## Marine context
Retrospective wave dataset: cmems_mod_med_wav_my_4.2km_PT1H-i.
Secondary wave dataset: cmems_mod_med_wav_anfc_4.2km_PT1H-i.
Wind: cmems_obs-wind_glo_phy_nrt_l4_0.125deg_PT1H.
Request small hourly subsets for 2026-09-24, 2026-10-06, 2026-10-18, 2026-10-30, 2026-11-11. Verify actual time/coordinates, sea-only support, data units and provider version. Wind L4 is bias-corrected model data with scatterometer information, not an instantaneous independent observation. Do not extrapolate into the cala. Preserve raw files and hashes. Archive observations and scientific replay separately.

## Current VV diagnostic, candidate coastal mask
Common support 83,980 candidate land cells. Symmetric +/-3 dB threshold, other dates within +/-1 dB. On RTC, counts dark/bright: 06 Oct 2045/952; 18 Oct 1082/3572; 30 Oct 2863/785.
With GLO-30 DSM 0-50 m, slope <=10 degrees, 13,817 cells: 331/137; 146/718; 508/106 respectively.
With 0-25 m, slope <=5 degrees, 267 cells: 9/2; 2/10; 10/1.
Diagnostic only: the coastal buffer excludes low-lying cells; these controls are not labeled flood observations.

## HYDRO and ALP transfer
Separate MARINE Sigma0, HYDRO RTC and ALP RTC diagnostics. Use VV/VH and terrain flags, independent antecedent rain or snow evidence, and explicit unknown state. ALP wet-snow change is not a direct observation of SWE, liquid water content or basal drainage. Validate by elevation/aspect, independent snow observations, melt/refreeze episodes and held-out control scenes. GLO-30 is DSM, not a bare-earth DTM. Do not use SNAP elevation for flood levels before verifying vertical datum. No production flag until prospective validation.

## Gates
operational=false, ledger_eligible=false. Original receipts and main preserved. Full authenticated acquisition, dual SNAP execution, independent truth labels, orbital readback and recurring cloud restore remain pending.

## Five-date retrospective replay — 2026-12-21

Scope: five descending Sentinel-1C acquisitions (20260924, 20261006, 20261018, 20261030, 20261111), relative orbit 37. This section records a numerical replay against archived originals; it supersedes the earlier pending dual-execution/orbital-readback status, not the original receipts.

- Five precise orbit ZIPs opened and CRC checked, 9,361 state vectors each (46,805 total); SHA-256 recomputed. The two control hashes match the newly archived checksum manifest; the three October hashes match the acquisition receipt. This does not certify the orbit file internally selected by every SNAP execution.
- Ten dual-pol GeoTIFFs have a common 565 x 529 EPSG:32631 grid (10 m spacing, affine origin 369405 / 4333405). DIMAP tag 65000 identifies VH, VV, elevation, local incidence angle and layover/shadow flag; never assume band order for other products. All six available October VV-only arrays are exactly equal to their corresponding dual VV and auxiliary arrays.
- Common validity: finite bands, positive VV and VH, incidence strictly between 0 and 90 degrees, zero terrain flag, intersection across five dates and both chains: 297,572/298,885 cells. Nearest-neighbor alignment of the experimental SAR07 100 m coastal consensus mask: 83,980 candidate land, 86,354 candidate sea, 31,715 indeterminate, 95,523 without coastal support.
- Pixelwise event minus median of four controls in dB: RD sea VV +12.0818, VH +6.4296, VV/VH ratio +4.6830; RTC land VV +0.8857, VH +1.0266, ratio -0.1211. Median of ratios and ratio of medians are not interchangeable. This is not a flood label.
- RTC terrestrial dual +/-3 dB anomaly and four-control range <=2 dB in both polarizations: 2,039 eligible land cells, 4 dark, 50 bright. At range <=4 dB: 32,599 eligible, 71 dark, 856 bright. At <=6 dB: 69,974 eligible, 126 dark, 2,049 bright. Do not select thresholds on the event alone. No independently labeled skill estimate.

### Geometry and marine support

Interpolate ECEF positions of the archived POEORB state vectors at the subset first-line UTC time, transform the ground points (ellipsoidal height zero) into ECEF, then project the ground-to-satellite vector onto east/north/up. The single first-line time is an approximation, not a pixelwise zero-Doppler solution. Event first line 05:53:08.539997 UTC; median sea look bearing ground-to-satellite 97.0165 deg, ellipsoidal incidence 44.5225 deg, SNAP local incidence 44.4998 deg. Across all dates median ellipsoidal incidence spans 44.5189–44.5225 deg.

Native nearest-cell mapping with linear temporal interpolation of wind components and Hs at each subset first-line time, no missing-value filling. The 86,354 sea cells map to only four 0.125-degree wind cells. Wind valid at all sea cells, wave Hs valid on 33,272/86,354 (38.53%); scatterometer observation-count field has no valid values on this mapped support. Not independent observations and not a resolved cala forecast.

Date | median wind (m/s) | median Hs (m)
--- | ---: | ---:
20260924 | 0.6792 | 0.1732
20261006 | 1.0877 | 0.5944
20261018 | 6.6103 | 0.9483
20261030 | 1.1027 | 0.3439
20261111 | 4.4810 | 0.3221

CF time coordinates: all ten files contain the expected 48 hourly samples in 2026; global metadata are inconsistent: all five wave files bulletin_date=2025-10-20, all five wind files time_coverage_start/end=2020-07-01T00:00:00. Preserve the originals; do not silently rewrite metadata. Provider provenance unresolved.

Next GMF: compare observed linear Sigma0 VV with CMOD7 (stress-equivalent 10 m wind) using ellipsoidal incidence and explicit radar/wind relative-direction convention. Reference https://scatterometer.knmi.nl/cmod7/ ; Sentinel-1 CMOD5.N comparison https://scatterometer.knmi.nl/cmod5/. CMOD7 table not yet retrieved or validated. Do not fit a substitute and call it CMOD7; do not apply CMOD to Gamma0 RTC or VH. Compare on matched native meteorological support and aggregate linear radar power before conversion to dB. Model residual cannot establish a causal mechanism or an observation of marine winds.

### Vertical datum guard

GLO-30 native tile reprojected bilinearly onto the RD grid: SNAP elevation minus GLO-30 median 49.1150 m over 298,885 cells; P05/P95 49.0385/49.2065 m. Over 86,354 candidate sea cells with GLO-30 exactly zero, SNAP elevation median 49.1160 m. Over 83,980 land candidates median offset 49.1298 m. This is compatible with a geoid/ellipsoid conversion but does not identify the exact vertical reference or certify conversion. No hydrological height or drainage inference from SNAP elevation. Preserve source DSM, verify geoid transformation and compare independent DTM.

### Status

Experimental only: operational=false, ledger_eligible=false, independent_hydrological_validation=false, noise_floor_verified=false, datum_verified=false, recurring_restore_verified=false, cmod7_executed=false. Full original VH remote readback remains pending. ALP-SAR requires a separate snow-specific validation design; do not transfer the flood thresholds. No deployment or main modification.

## CMOD7 official lookup replay — 2026-12-21

KNMI archive SHA-256 a3a690c42b28da8a5717f4f85b4ba7f9960c8164911ea8d6dd20eb50489b8c85; archive checksum matches archived manifest and Drive metadata. Both endian tables contain identical 930750 positive finite float32 values; Fortran record markers equal 3723000 bytes. Grid (speed, relative direction, incidence): 0.2–50 m/s / 0.2, 0–180 deg / 2.5, 16–66 deg / 1. Fortran order. Trilinear interpolation in linear Sigma0, no extrapolation. Provider: https://scatterometer.knmi.nl/cmod7/ . No provider code executed.

Replay against five RD and five RTC dual products, DIMAP band names, common finite positive VV/VH, incidence (0,90), zero terrain flags, nearest-neighbor experimental coastal mask. Independently reproduced support 297572 total, 86354 candidate sea and 83980 candidate land. For each sea cell and date: use cubic spline interpolation of archived ECEF orbit positions at subset first-line UTC, ground ellipsoid height zero, local ENU line of sight; interpolate packed CMEMS east/north stress-equivalent wind after decoding fill and scale, from nearest native cell with temporal bracketing. Direction scenario A = folded angle between wind flow-to and ground-to-satellite bearing; scenario B = 180 minus A. The exact upwind/downwind convention still needs independent verification against provider reference test vectors; neither scenario is optimized on the event. All 86354 cells in bounds each date, but only 4 native meteorological cells per date, not independent samples. Aggregate linear observed and modeled Sigma0 over identical support, then take 10log10(mean(power)); do not apply CMOD to Gamma0 or VH.

Date | observed dB | CMOD7 A dB | CMOD7 B dB
--- | ---: | ---: | ---:
20260924 | -26.24444 | -32.12587 | -32.12325
20261006 | -26.71917 | -29.24650 | -29.00160
20261018 | -14.55147 | -18.43849 | -17.71549
20261030 | -27.55215 | -29.91344 | -30.00183
20261111 | -23.97614 | -21.99284 | -22.57628

Event minus median of four control date aggregates: observed +11.93033 dB, modeled +11.14148 dB (A) or +11.78623 dB (B). Difference of increments +0.78885/+0.14410 dB; this is not explained variance. Median control observed-minus-model bias +2.44431/+2.36606 dB, estimated excluding event. Event raw residual +3.88701/+3.16402 dB; after control-only additive bias +1.44270/+0.79796 dB. Control leave-one-date-out residuals A: +3.520,+0.166,-0.166,-4.511 dB; B: +3.596,-0.167,+0.167,-3.850 dB. Event residual is within control LOO error range. Event native cell A residuals +1.484,+4.356,+2.986,+4.212 dB (B +0.754,+3.637,+2.262,+3.488). No causal claim; CMEMS metadata/provenance and independent truth remain unresolved; no direct scatterometer observation count at mapped support. No independent atmospheric validation or coastal operational wind inversion. Five dates are a pilot, not climatology. 
Status: cmod7_executed=true (retrospective experimental replay), operational=false, ledger_eligible=false, independent_validation=false, datum_verified=false, recurring_restore_verified=false.

### Direction convention and numerical gate — follow-up

OSI SAF PenWP Top Level Design v4.0.02 (August 2022), section 3.3, defines relative direction zero for wind flowing toward the antenna. Source: https://nwp-saf.eumetsat.int/site/download/documentation/scatterometer/penwp/NWPSAF-KN-DS-001_PenWP_TopLevelDesign_v4.0.pdf . For east/north flow-to vectors and ground-to-satellite bearing this supports scenario A. Scenario B remains sensitivity only. The original KNMI plotting script specifies table axes and order, but does not state the azimuth sign itself. An independent end-to-end Sentinel-1/CMOD7 reference case is still required.

Local numerical gate: 9/9 unittest cases passed using NumPy 2.3.5 and SciPy 1.17.0, including the archived original KNMI table (SHA-256 pinned). Eight synthetic/offline tests cover nodes, trilinear interpolation, out-of-bounds/NaN, invalid table, angle folding, linear aggregation, empty support and wrong hash. The ninth is an opt-in real-table test using CMOD7_ARCHIVE; it is skipped when the original archive is absent. Reference linear powers directly read from binary table at (speed, relative direction, incidence): (8,0,45) 0.02297244593501091; (8,90,45) 0.007423591334372759; (8,180,45) 0.019438112154603004. No provider program executed. These tests are numerical, not independent geophysical validation; the full five-date replay has not been rerun in this follow-up.

## Parallel MARINE / HYDRO / ALP sprint — 2026-12-21

This numerical replay used the ten existing dual-pol rasters, original coastal candidate mask, five orbit ZIPs, original KNMI tables and five CMEMS wind NetCDF files. The independently recalculated common support is 297572 cells, including 86354 candidate sea cells. The data are retrospective experimental inputs, not operational validation.

### MARINE: common-support CMOD5.N / CMOD7 comparison

CMOD5.N coefficients and formulation: KNMI/ECMWF, https://scatterometer.knmi.nl/cmod5/ and https://www.ecmwf.int/en/elibrary/74795-cmod5n-c-band-geophysical-model-function-equivalent-neutral-wind . The comparative calculation deliberately uses the same stress-equivalent wind as CMOD7, as a proxy for equivalent neutral wind. That proxy is not a certified neutral-wind conversion. Use RD Sigma0 VV, not RTC Gamma0 or VH. Cubic-spline ECEF orbit positions at the subset first-line time, WGS84 ellipsoidal ground height zero, convention A, nearest native wind cell and time interpolation, linear power means then dB. The repeated geometry calculation yields median incidence 44.515925–44.519350 degrees (slightly different from earlier documented geometry estimates; no material change to aggregates).

Date | observed dB | CMOD7 dB | CMOD5.N dB
--- | ---: | ---: | ---:
20260924 | -26.244439 | -32.125866 | -32.285639
20261006 | -26.719165 | -29.246495 | -28.624021
20261018 | -14.551472 | -18.438486 | -18.697331
20261030 | -27.552148 | -29.913436 | -29.878035
20261111 | -23.976143 | -21.992843 | -22.370864

Event increment against median four control date aggregates: observed +11.930330 dB, CMOD7 +11.141480 dB, CMOD5.N +10.553697 dB. Raw event residual +3.887013/+4.145858 dB, event residual after subtracting median control-only bias +1.442705/+2.030487 dB, respectively. Neither model independently validated. Only four native wind cells per acquisition.

CMOD7 sensitivity: perturb speed by -1/0/+1 m/s and the folded relative angle by -15/0/+15 degrees (design scenarios, not a probability distribution). Reapply the fold at boundaries, no extrapolation. For the event all 86354 cells remain valid in all nine scenarios; modeled dB matrix rows speed, columns angle:
- [-20.285891, -19.680776, -19.408246]
- [-19.116786, -18.438486, -18.135337]
- [-18.031629, -17.289296, -16.959923]
At some controls the -1 m/s perturbation removes support: minimum valid cells 0/33272/86354/33272/86354 in chronological order. Do not compare unequal supports without explicitly reporting coverage. Both wind-component SDD fields lack jointly valid mapped values on all five dates. No probabilistic confidence interval. Archived EMODnet coastal lines are not bathymetric depths. EMODnet 2024 DTM is approximately 115 m nominal; distinguish LAT/MSL, source quality and high-resolution bathymetry. See https://emodnet.ec.europa.eu/en/bathymetry . Independent PORTUS/ASCAT validation still pending.

### HYDRO: geoid diagnostic and causal timing

GLO30 input SHA-256 fc55a7492d1eddfd4f2775f601bd246deff55c297a4b59e14837eb1ebd70b137; event dual RD SHA-256 5b401e4ed2612169298f2e1908e94fefdfd7df5f83cb745b6446e8e7046be82a; local PROJ EGM96 15 arcminute GTX SHA-256 c02a6eb70a7a78efebe5adf3ade626eb75390e170bb8b3f36136a2c28f5326a0. Bilinear GLO30 warp to RD grid; pixel centers transformed to lon/lat and local N96 evaluated with PROJ vgridshift multiplier +1. Median N96 49.103689 m; range 49.048600–49.157596 m. Residual e = SNAP elevation minus warped GLO30 minus N96.

Domain | n | median e (m) | P05/P95 (m) | RMSE (m)
--- | ---: | ---: | --- | ---:
all | 298885 | 0.020793 | -0.091163 / 0.076343 | 0.764616
GLO30 exactly zero | 179095 | 0.021923 | 0.014559 / 0.034421 | 0.047929
GLO30 > 0 | 119786 | 0.011513 | -0.169149 / 0.136537 | 1.206369

Strong evidence of EGM96-like correction, not proof of implementation identity. Copernicus GLO30 orthometric heights are EGM2008, so correct WGS84 ellipsoidal height uses N2008. Provider: https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/DEM.html . Independent EGM2008 grid not retrieved (network DNS unavailable); compare official PROJ grid us_nga_egm08_25.tif from https://cdn.proj.org/ . Before changing SNAP graphs, test external ellipsoidal DEM with automatic geoid correction disabled and independently verify geolocation, terrain flags and radiometry. No blanket 49 m subtraction, no flood elevations from DSM.

ERA5 surface archive SHA-256 ff051b6c95eb0b091f093bd460a81d5ca4bdbbc10a0d12fcfa242bf05d92a541. ZIP contains instantaneous and accumulated NetCDF; 96 hourly valid times 17–20 October, expver 0005 (ERA5T). Nearest 0.25-degree cell at 39.0N, 1.5E. Event SAR subset first line 05:53 UTC; use only completed hourly precipitation periods ending 05:00 UTC, never 06:00 UTC or later. Sum tp in meters times 1000, no ERA5-Land deaccumulation assumption. 1/3/6/12/24 hour totals 0.531197/3.143311/3.796577/4.417896/4.662037 mm. Coarse meteorological context, not local rain gauge measurements. Prior 72 h incomplete; soil moisture absent in original variables; no hydrological truth labels. M3/M4 remain unvalidated; missing data must be UNKNOWN. Source on ERA5 hourly accumulation: https://confluence.ecmwf.int/pages/viewpage.action?pageId=177485882 .

### ALP: preselection protocol

scripts/alp_sar_catalog.py creates an immutable timestamped catalog receipt, preserves raw paginated responses and checksums, and groups non-COG dual-pol IW GRDH candidates by platform, relative orbit, pass and slice. Window 2026-10-01 to 2026-12-22 exclusive, regional candidate AOIs Cerdanya (1.78,42.24,2.15,42.55) and Andorra (1.40,42.40,1.80,42.68). Intersection only, not verified complete coverage. Verify footprint overlap, incidence, IPF and actual snow evidence before selecting scenes. Live catalog not retrieved in this environment; no actual snow-state assignments. Query documentation https://documentation.dataspace.copernicus.eu/APIs/OData.html .

Freeze reference candidates before examining radar anomalies: snow-free, dry snow, melting wet snow, refreeze (requires observed thermal history, not radar sign alone); unknown if insufficient evidence. Use snow-free/dry references from same geometry, separate ascending/descending. Sensitivity -2/-2.5/-3 dB, not operational thresholds. Compare optical snow coverage from NASA VIIRS VNP10A1 (375 m), MODIS MOD10A1 (500 m snow cover/albedo), QC and actual overpass/age; SWS/WDS CLMS 60 m comparison is algorithm intercomparison, not independent truth because derived from S1. Station temperature/snow observations and withheld H10/H11 simulations on identical temporal support, elevation/aspect strata and spatial blocks. SAR wet snow is not a direct measurement of SWE/LWC/drainage or refreeze. No imagery acquired in this sprint.

Status: CMOD5.N comparative replay executed, CMOD7 repeated, EGM96 diagnostic executed, EGM2008/datum certification pending, ERA5 antecedent context extracted, ALP catalog planner implemented not live executed, independent marine/hydrological validation and recurring restore pending. operational=false; ledger_eligible=false. No original receipts rewritten or main/deployment changed.

## EGM2008 and ALP catalog readback — 2026-12-21

Actual remote readback of the supplied catalog receipt, both raw catalog pages, planner source and PROJ EGM2008 GeoTIFF. Recomputed all five SHA-256 entries in the two original manifests: 5/5 match. No original file modified.

### Geoid numerical cross-check

EGM2008 grid SHA-256 4191d471eefebf24091b56dbc604353cb3b8cf8cc70e448bb9ae56a272bef17a. Raster 8640 x 4321, 2.5 arcminute geographic point grid, band geoid_undulation in metres; metadata target EPSG:3855. The EGM96 grid and original DEM and SNAP inputs are the same as the earlier diagnostic. Rasterio bilinear warp of GLO30 onto the event RD grid and PROJ vgridshift multiplier +1 at all 298885 pixel centers.

N96 median 49.103689 m; N2008 median 49.571414 m. Pixelwise N2008-N96 median 0.467812 m, min/max 0.430170/0.504122 m, P05/P95 0.436867/0.491558 m.

Domain | n | residual median EGM96 (m) | RMSE EGM96 (m) | residual median EGM2008 (m) | RMSE EGM2008 (m)
--- | ---: | ---: | ---: | ---: | ---:
all | 298885 | 0.020793 | 0.764616 | -0.438215 | 0.896773
GLO30 == 0 | 179095 | 0.021923 | 0.047929 | -0.431751 | 0.435454
GLO30 > 0 | 119786 | 0.011513 | 1.206369 | -0.472487 | 1.312668

Residual = SNAP elevation minus warped GLO30 minus candidate geoid undulation. Strong numerical support for EGM96-like correction; does not establish exact SNAP internals or certify flood elevation. Correct external DEM candidate must use h = H_EGM2008 + N2008, including sea reference; preserve original native grid and nodata. External DEM must cover full processing extent plus required overlap; a single coastal tile with current subset-after-terrain graphs is not automatically sufficient. Explicit externalDEMApplyEGM=false in each relevant operator, inspect installed operator parameters; test corrected DEM and compare output geometry, masks and VV/VH before promotion. SNAP issue reports describe external DEM parameter problems: https://forum.step.esa.int/t/external-dem-handling-in-snap-consolidated-findings-on-geocoding-terrain-flattening-pixel-alignment-and-vertical-datum/46074 . No corrected SNAP graph executed yet; datum_verified=false.

### ALP catalog geometry gate

Catalog receipt SHA-256 fd7cbee3010dc927838b3e46ffad3fd844abbf9413719114654e773c7688b2eb. Raw page hashes: Cerdanya 16831c2454e498744a2e6a30eeba1eacba24dcfeae882bdcc97ec0d1a70c8d2f; Andorra 399ac219a75177771f635531089e5e366e8ed2e16ae2776c946b2284c7c8b341. Both pages terminal, no nextLink. 38 Cerdanya, 51 Andorra, 51 unique product IDs, all Online=true. Shapely covers() on original GeoFootprint polygons and both AOI boxes leaves 25 products covering both completely (geographic footprint only, not verified usable radar pixels). Group by platform, relative orbit, pass, slice, processorVersion. S1C 110 descending slice22 IPF004.03 n=5; S1C 132 ascending slice6 IPF004.03 n=5; S1D 110 descending slice22 IPF004.03 n=6; S1D 132 ascending slice6 IPF004.03 n=7; two S1C controls IPF004.11 kept separate. Orbit37 and orbit30 groups excluded from full-both-AOI pilot.

Frozen candidate series S1D 132 ascending slice6 IPF004.03:

Date UTC | CDSE product UUID
--- | ---
2026-10-06 17:46:27 | 3ecfa438-504f-4861-8f7e-20fba89cb561
2026-10-18 17:46:27 | b094ff09-6c99-4c89-bb35-11803efe7d65
2026-10-30 17:46:26 | 4db3ef6a-7da1-4e6e-9142-4414071884f9
2026-11-11 17:46:26 | d5d12fed-fa2c-4915-9808-d4a519df2b8a
2026-11-23 17:46:26 | 9c218532-1a84-4687-a076-544f92b6d7ee
2026-12-05 17:46:25 | eb11b3db-c335-4044-9dea-2bbc07f2e27f
2026-12-17 17:46:25 | cc95dbec-0015-4bf4-ab0f-193b36e5bc9e

All snow labels UNKNOWN. Selection based on geometry and processor homogeneity, not radar anomaly or weather hindsight. Freeze independent optical QC and station thermal/snow evidence before selecting expensive downloads. NASA CMR metadata search https://cmr.earthdata.nasa.gov/search/site/docs/search/api.html ; VIIRS snow product family https://viirsland.gsfc.nasa.gov/Products/NASA/SnowESDR.html . Daily optical products are not direct snow wetness measurements and may be earlier than evening SAR; check overpass time and cloud QC. No mountain SAR data or independent validation acquired yet.

operational=false; ledger_eligible=false; recurring_restore_verified=false. No deployment.

## Native ellipsoidal tile and exact-day optical selection — 2026-12-21

### ALP optical v2 readback
Receipt SHA-256 6cde878ce5ee61ebf6996399dc2893067f4d05ce7789e491b78ac80bae9783cb matches archived manifest. Receipt reports 42 queries (26 CATALOGUED, 16 NO_MATCH), all four collection identities verified and historical controls positive. Target-date bbox result counts for VNP10A1 / MOD10A1 / MYD10A1 / VNP10: 2/2/2/2, 2/2/2/2, 2/2/2/1, 0/2/2/0, 0/2/2/0, 0/0/2/0, 0/0/1/0 in frozen date order. These are raw counts, not exact-day observations. Recomputed SHA-256 for seven target-date MYD10A1 bbox responses: all match manifest. Six include next-day granules due to inclusive CMR temporal interval. Retain exactly one same-day h18v04 granule per target date; all seven metadata polygons cover bounding box 1.40,42.24,2.15,42.68. Sum of catalog sizes 50,384,436 bytes (48.0503 MiB), interpreting CMR granule_size in MiB. Seven exact URLs and IDs frozen in scripts/alp_sar_myd10a1_acquire.py. No authenticated HDF download, HDF decoding or cloud/quality certification yet. Other raw query responses not individually read back in this sprint. Do not equate NDSI with fractional snow cover or label wetness directly from optical snow detection. Provider: https://nsidc.org/data/myd10a1/versions/61 .

### EGM2008 candidate tile
Executed scripts/sar_ellipsoidal_dem.py logic on archived GLO30 N39E001 source (SHA-256 fc55a7492d1eddfd4f2775f601bd246deff55c297a4b59e14837eb1ebd70b137) and verified NGA EGM2008 grid (SHA-256 4191d471eefebf24091b56dbc604353cb3b8cf8cc70e448bb9ae56a272bef17a). Explicit PROJ vgridshift +1 at original pixel centers, h=H+N. 3600x3600, EPSG:4326 geographic horizontal grid, original affine and AREA_OR_POINT preserved. All 12,960,000 pixels valid, correction 47.899105–49.766466 m, float32 rounding max 0.0000152588 m (numerical precision only). Output GeoTIFF local SHA-256 b0941d7839d3e77c46a7fc43aef8f5ab8c990eec6666392fddc061f8121f508e; no remote archive of this derived tile verified. Reopened and checked identical affine, dimensions and horizontal CRS; all finite. Local negative checks rejected wrong source hash and pre-existing output. 12,627,673 source-zero cells converted to ellipsoidal heights, not treated as nodata. Scene catalog footprint for 18 October Portinatx S1C acquisition bounds (0.999709,38.36869,4.387591,40.28376) versus tile bounds (0.9998611111,39.0001388889,1.9998611111,40.0001388889). Tile cannot satisfy existing graph's terrain-before-subset extent. No corrected SNAP graph run or modified; full-scene DEM mosaic and valid overlap/water handling required. The exact extent of padding and operator semantics remain to be verified against installed SNAP version. No fabricated zero-fill for unknown terrain or ocean.

Status: local candidate tile generated, full_scene_coverage_verified=false, datum_verified=false, optical_acquisition_executed=false, snow_state_verified=false, operational=false, ledger_eligible=false. Original inputs/receipts preserved.

## MYD10A1 acquisition readback and optical QA abstention — 2026-12-21

All seven exact-date Aqua HDF4s downloaded by the user and independently read back from Drive; recomputed manifest 8/8 (seven files plus original receipt). Total 50,384,436 bytes; receipt SHA256 ec0b9e80d4272c38646a3b87cf243b8fd308fb240f2480930119356d113cff1e. No provider checksum independently obtained. All seven files opened using system GDAL HDF4-EOS (the rasterio bundled GDAL lacks HDF4), with seven SDS per file. Internal LOCALGRANULEID, SHORTNAME, VERSIONID and date checked. Native sinusoidal sphere R=6371007.181 m, 2400x2400, 463.3127165279 m pixel spacing, origin x=0 y=5559752.598333. Regional pixel-center masks in geographic coordinates, no category resampling: Cerdanya 4853, Andorra 4743 pixels. Reference: Hall and Riggs (2021), MODIS/Aqua Snow Cover Daily L3 Global 500m SIN Grid, Version 61, h18v04, seven dates October–December 2026, NASA NSIDC DAAC, https://doi.org/10.5067/MODIS/MYD10A1.061, accessed 2026-12-21; user guide https://nsidc.org/sites/default/files/myd10a1-v061-userguide_0.pdf .

Two experimental gates: permissive = cover code 0–100, basic QA 0–2, inland-water bit 0 clear; conservative = cover 0–100, basic QA 0–1, bits 0,5,7 clear (inland water, probably cloudy, low illumination). The conservative gate gives 0 pixels on all dates in both regions; no common valid support across seven dates even for permissive gate. These are investigator-selected gates, not a provider mandate. NDSI>0 and >=40 counts are detection sensitivity, not physical fractional snow cover. Albedo 0–100 only within permissive positive-NDSI pixels, not accepted as reliable with low illumination.

Date | region | cloud | permissive | NDSI>0 | NDSI>=40 | albedo n | albedo median %
--- | --- | ---: | ---: | ---: | ---: | ---: | ---:
20261006 | Cerdanya | 4806 | 47 | 47 | 27 | 47 | 32
20261006 | Andorra | 4743 | 0 | 0 | 0 | 0 | NA
20261018 | Cerdanya | 4853 | 0 | 0 | 0 | 0 | NA
20261018 | Andorra | 4743 | 0 | 0 | 0 | 0 | NA
20261030 | Cerdanya | 345 | 4288 | 1227 | 387 | 1216 | 5
20261030 | Andorra | 29 | 4079 | 1416 | 429 | 1403 | 4
20261111 | Cerdanya | 4853 | 0 | 0 | 0 | 0 | NA
20261111 | Andorra | 4743 | 0 | 0 | 0 | 0 | NA
20261123 | Cerdanya | 3578 | 1275 | 504 | 2 | 349 | 14
20261123 | Andorra | 3219 | 1524 | 1074 | 98 | 804 | 24
20261205 | Cerdanya | 4109 | 744 | 347 | 64 | 308 | 17
20261205 | Andorra | 4743 | 0 | 0 | 0 | 0 | NA
20261217 | Cerdanya | 3970 | 883 | 883 | 883 | 647 | 34
20261217 | Andorra | 4143 | 600 | 600 | 600 | 386 | 26

All permissive pixels on 30 Oct, 23 Nov, 5 and 17 Dec carry bit 7; all 47 permissive pixels on 6 Oct carry bit 5. Granule pointer mapping to GRANULEPOINTERARRAY and time arrays gives single 5-minute swath window for permissive pixels on each available date: 6 Oct 14:15–14:20, 30 Oct 14:40–14:45, 23 Nov 15:05–15:10, 5 Dec 14:30–14:35, 17 Dec 15:30–15:35 UTC. Not pixelwise observation timestamps. Several hours before evening radar. No physical snow-state assignments, no independent H10/H11 validation. No evidence that cloud/no decision means snow-free.

Eight additional positive CMR bbox responses (five Terra MOD10A1, three VIIRS VNP10A1) read back; their hashes match original optical v2 manifest 8/8. Select one same-day h18v04 product from each: Terra 6/18/30 Oct and 11/23 Nov; VIIRS 6/18/30 Oct. Total expected 65,826,487 bytes. Acquisition script pins filenames, URLs, IDs and sizes and checks HDF4/HDF5 signatures and local hashes. Not yet executed. December alternatives not present in this inventory; explore additional optical sensors and age-qualified references, never silently substitute dates. Aqua originals stay immutable. No release/main changes.

Status: optical_acquisition_executed=true (Aqua), remote_readback_verified=true, hdf_decoded=true, optical_conservative_coverage=false, snow_state_verified=false, operational=false, ledger_eligible=false.

## Terra/VIIRS readback and first snow-free reference candidate — 2026-12-21

All eight alternative optical products and the receipt independently recovered from Drive. SHA-256 manifest 9/9 exact matches, receipt SHA-256 88c028f20f04573e9b38e1dfbaedb16522a9a945920e7e4b9ccae127fa4abda3. Five MOD10A1 HDF4 decoded with system GDAL, three VNP10A1 HDF5 decoded with h5py. Internal product name, version and day match each filename. MODIS grid 2400 x 2400, 463.3127 m; VIIRS grid 3000 x 3000, 370.6502 m, native sinusoidal sphere R=6371007.181 m; pixel centers from native grid bounds (not a common resampled grid). Same candidate regional boxes and quality gates as Aqua: permissible NDSI snow-cover code 0–100, QA <=2, water bit clear; conservative additionally QA <=1, probable-cloud bit 5 and low-illumination bit 7 clear. VIIRS native field names and flag masks checked from HDF5 attributes.

Date | sensor | Cerdanya permissible/conservative | Andorra permissible/conservative
--- | --- | ---: | ---:
20261006 | Terra | 2649/2070 | 2080/1128
20261018 | Terra | 0/0 | 0/0
20261030 | Terra | 3896/0 | 4347/0
20261111 | Terra | 0/0 | 0/0
20261123 | Terra | 3416/0 | 1863/0
20261006 | VIIRS | 0/0 | 0/0
20261018 | VIIRS | 0/0 | 0/0
20261030 | VIIRS | 7561/7159 | 7420/6905

MODIS denominators 4853/4743; VIIRS denominators 7619/7426. Terra Oct 6 conservative positive NDSI 19/0, NDSI>=40 0/0. VIIRS Oct 30 conservative positive NDSI 1/0, NDSI>=40 0/0. All other conservative counts zero (including prior Aqua). Terra Oct6 granule pointer maps to candidate swath window 09:05–09:10 UTC; VIIRS Oct30 pointer 2 at index 3 maps to 12:54–13:00 UTC. Source-window approximation only, not pixel observation time. No snow wetness inference. Coverage across sensors not summed.

Native VIIRS Oct30 pixel-center heights sampled from archived GLO30 N42E001, SHA-256 dc92fae94fa1e78dedd5da1ec4864763baeeae67d6e11c7d5d3d26d1d2fe2bad, geographic 3600x3600, no nodata declared. Nearest center DSM sample, not average/max footprint elevation; only available tile, no extrapolation. Cerdanya covered 4529/7619, conservative with DEM 4322; Andorra covered 7426/7426, conservative 6905. All these conservative DSM-supported cells have NDSI snow-cover code zero. Stratification:

Elevation m | Cerdanya DEM covered / conservative | Andorra DEM covered / conservative
--- | ---: | ---:
<1500 | 2279/2223 | 767/711
1500–1999 | 1428/1325 | 2088/1873
2000–2499 | 752/704 | 3520/3319
2500–2999 | 70/70 | 1049/1001
3000–3999 | 0/0 | 2/1

Select Oct30 as first **candidate** snow-free radar reference based on independent optical QA and partial elevation support, not radar anomalies. Oct6 secondary candidate. No whole-region snow-free certification; missing N42E002 tile and subpixel topographic/thermal evolution remain relevant. Frozen CDSE ID 4db3ef6a-7da1-4e6e-9142-4414071884f9, S1D_IW_GRDH_1SDV_20261030T174626_20261030T174651_005248_009F87_B5F0.SAFE, catalog ContentLength 1759458367, MD5 5b5a5f16f5860de537ba2f2e198cdc48. SAR at 17:46 UTC, optical about 4h46 earlier. Acquire only this reference first; station/snow history and later winter truth still required. No H10/H11 validation and no operational or release changes. operational=false; ledger_eligible=false; snow_state_verified=false.

## ALP-REF-01 archive readback and mountain graph preparation — 2026-12-21

Frozen S1D Oct30 archive in Drive: 1,759,458,367 bytes, SHA-256 5b5b99f038996044f5b752b0d8e03bef42dedaf466f02c06fa97bf11d2ae2025 and MD5 5b5a5f16f5860de537ba2f2e198cdc48 match the original local acquisition receipt and remote provider metadata; MD5 and length match the CDSE catalog. Original receipt downloaded and independently rehashed: da4634b1699b6e5e40d6393df60c70dfafeedb1ffc68b020aae742fafc3b18f1, matches original SHA256SUMS and Drive metadata. Receipt reports 13/13 manifest objects and CRC pass locally. Remote ZIP not downloaded/reopened in this sprint; remote metadata readback is not a second bytewise archive replay.

Rechecked original catalog footprint covers the full pilot rectangle 1.40–2.15 E, 42.24–42.68 N. Projected AOI area approximately 3013.43 km2, about 7.53 million 20m cells (not actual raster shape or valid-cell count). Pilot 20 m spacing rather than 10 m reduces nominal cell count by factor four; this is a sampling design, not instrument resolution. New generator scripts/alp_sar_reference_replay.py uses the two byte-hash-pinned original Portinatx dual-pol graphs, preserves operator order, linear calibration, precise orbit fail-closed, terrain correction and layover/shadow output, changes only graph ID, geographic subset and spacing. Local XML comparison after undoing the three changes passes both RD/RTC; tampered template and overwrite attempts rejected. Generated graph hashes RD 72b2bce209638e19877766fc0289f26965c2fc4bd99047f88726c47405859f1d; RTC 871af92bfa15a21fe807095e6083c9256bb8e9b4bf55c93fcd5a7caabe67bfb5. SNAP execution not available locally. Built-in GLO30 retained for baseline; unresolved EGM96/2008 diagnosis prohibits certifying vertical datum or hydrological use. Next: execute both on identical SAFE and archive graph/log/output hashes plus actual precise orbit; verify named bands, common grids, positive linear power, finite incidence, layover/shadow, external DEM and elevation/aspect strata before interpreting snow. No snow-free or wet-snow certification; no H10/H11 validation. No main/release changes. operational=false; ledger_eligible=false; snap_replay_verified=false.

## ALP-REF-01 RD/RTC mountain replay — 2026-12-21

All seven result files independently downloaded and rehashed against the original manifest (7/7 match), including both ~163 MB GeoTIFFs. Manifest SHA-256 07d54e3067037e27c00fe5b6d91eefe018f131ebf66fc176da8e23365264526e; RD SHA-256 0f146b1e9fdb48f62ddcbadd58ebca9b445ea64c2129b634968224ef6d3ca471; RTC SHA-256 8c3cfe19ed0b0524d51fe77b83749bd2d01d3febe6d27a7c81c47b340e1511ab. Original graph receipt preserved; it predates execution and still reports snap_replay_verified=false. Both logs finish done. RD log records retrieval of S1D_OPER_AUX_POEORB_OPOD_20261119T071427_V20261029T225942_20261031T005942.EOF.zip; RTC log does not independently name the orbit. Embedded orbit_state_vector_file is "-", precise orbit bytes not yet archived/replayed. No independent rerun of SNAP here.

Embedded DIMAP band names/index: RD Sigma0_VH, Sigma0_VV, elevation, localIncidenceAngle, layoverShadowMask; RTC Gamma0_VH, Gamma0_VV and the same three auxiliary bands. Both shape 2488 rows x 3120 columns, EPSG:32631 affine (20,0,367970,0,-20,4726530); auxiliary bands exactly equal. Subset first/last line time 17:46:35.836666/17:46:41.620294 UTC. Common valid mask = all finite, positive linear VV/VH, local incidence strictly (0,90), terrain mask zero in both products. Whole raster 7,762,560 cells, valid RD 7,400,993, RTC 7,386,928, common 7,386,928 (95.161%). Mask raw codes 0/1/2 count 7,402,250/348,649/11,661; RTC nonpositive in at least one polarization 25,418 (overlapping exclusions). Geographic pixel-center AOI 7,533,632 cells, 7,174,538 common valid (95.233%). Cerdanya 2,570,838/2,620,988 (98.087%), Andorra 2,356,746/2,553,832 (92.283%). Regions overlap and must not be added as a unique domain.

Median per-pixel dB and paired delta on common support (not dB of mean linear power):
Region | RD VH | RD VV | RTC VH | RTC VV | paired RTC-RD VV median | paired RTC-RD VV P05/P95
--- | ---: | ---: | ---: | ---: | ---: | ---:
all raster | -17.5178 | -11.3367 | -16.2352 | -9.9625 | 1.0339 | -4.7398/5.8607
Cerdanya | -17.7741 | -11.6657 | -16.5292 | -10.3429 | 0.9776 | -3.9703/5.0715
Andorra | -18.0660 | -11.3677 | -16.6771 | -9.9322 | 1.1596 | -5.4108/6.5771

Whole-raster paired change in VV/VH log ratio P05/median/P95 = -0.1417/-0.0005/+0.1339 dB. This near cancellation is not a proof of wet-snow sensitivity. Slope diagnostic from centered differences of SNAP elevation in projected 20 m grid; center and four cardinal neighbors common-valid, no edge wrapping. Paired VV RTC-RD P05/median/P95 on slope 0–15/15–30/30–45/45–90 deg: Cerdanya [-0.684,0.9942,2.7143]/[-3.9014,0.8979,4.8064]/[-6.3946,1.3731,7.2392]/[-4.2766,2.3573,9.9560]; Andorra [-1.1817,1.0102,2.8633]/[-4.5444,0.8071,4.8553]/[-6.7744,2.4585,7.6947]/[-3.8812,4.4013,10.1183]. Datum unverified, slopes/elevation bins diagnostic only. No causal inference or validation against independent ground truth.

Native optical overlap: verified earlier VIIRS 30 Oct HDF5 SHA-256 8c45f8f9ac8df28edfa6ee7a7fc9b6bf76594b3e6bfaaa06ee6616e15908a916. Map SAR pixel centers to containing VIIRS sinusoidal native cell using HDF grid edge bounds and R=6371007.181 m; require both centers inside same regional rectangle and common valid SAR, VIIRS cover code 0–100, QA<=1, flags & 161 ==0. Code zero is optical candidate snow-free, not a physical snow-state certificate. No resampling optical classification or treating radar pixels as independent truth. Cerdanya paired optical QA 2,406,809 SAR centers, 2,406,457 code zero, 352 positive, 7,158 unique zero-code optical cells. Andorra 2,177,784 paired QA and zero-code SAR centers, 6,891 unique optical cells (14 fewer than center-only conservative optical count because no valid radar pairing). Native optical-cell linear power aggregation over paired zero-code SAR centers then convert to dB: median RD VH/VV, RTC VH/VV Cerdanya -16.5507/-10.4091/-15.7456/-9.6509; Andorra -16.4220/-9.2023/-15.9966/-9.1853. Cell SAR count medians 341/338, minimum 22/1, so edge/partial support must be tracked; not area-overlap exact weights. At SNAP elevation 2500–2999 m: matched code-zero SAR centers Cerdanya 87,794/94,952 common; Andorra 412,395/432,849. At 3000–3999 m Andorra 663/986. Optical time 12:54–13:00 UTC, radar 17:46 UTC; thermal history and independent winter truth remain necessary. No wet-snow, SWE, LWC or H10/H11 certification.

CI: unified regression run 50869948327 failed on Python 3.10 and 3.11 (jobs 157013880929 and 157013879937), macOS portability passed, stacked GEO-OBS gate 50869948034 passed. Both Linux logs show three import errors: requests missing in test_alp_sar_optical_catalog_v2, numpy missing in test_sar_core_cmod7 and test_sar_core_parallel. Workflow .github/workflows/ci.yml adds pinned NumPy 1.26.4, SciPy 1.13.1 and Requests 2.32.5 before unified selftest in branch commit 43c82714d009177d1311a62ef5ad80371175c13a. No tests disabled, browser requirement unchanged, no protection or production changes. Await CI evidence on final head, not a certified fix yet.

Status: reference raster readback and experimental paired analysis executed; precise orbit archive pending, datum_verified=false, independent_replay_verified=false, snow_state_verified=false, operational=false, ledger_eligible=false.

## S1D orbit recovery, aspect dependence and full-scene DEM inventory — 2026-12-21

Recovered original S1D_OPER_AUX_POEORB_OPOD_20261119T071427_V20261029T225942_20261031T005942.EOF.zip from Drive. SHA-256 5520c89539bc6f1d65b67ee3e34a79464fd7335aac4db2d711392f17b5a8bfb8 matches original manifest and Drive metadata; CRC passes; exactly one EOF member. Mission Sentinel-1D, AUX_POEORB, 9361 OSVs, 10 s nominal spacing; validity UTC 2026-10-29 22:59:42 to 2026-10-31 00:59:42. Acquisition 17:46:26–51 UTC on Oct30 bracketed by OSVs 17:46:22 and 17:46:52; subset first/last 17:46:35.836666/41.620294 bracketed by 17:46:32/42. RD log names this file; RTC actual orbit choice and full SNAP repeat still not independently proven.

Aspect diagnostic executed on rehashed original ALP-REF-01 RD/RTC rasters. Common validity as prior section. Centered differences on 20 m grid: east derivative (z[r,c+1]-z[r,c-1])/40, north derivative (z[r-1,c]-z[r+1,c])/40; slope atan(hypot(dx,dy)), downslope aspect atan2(-dx,-dy) modulo 360 relative to grid north; require common-valid center plus four cardinal neighbors. Exclude slope <5 degrees from aspect classes, use 45-degree bins centered N/NE/E/SE/S/SW/W/NW. Region membership by transformed pixel centers. No true-north correction, no independent DEM/aspect validation.

Region | gradient-supported | slope <5 deg excluded | N/NE/E/SE/S/SW/W/NW counts
--- | ---: | ---: | ---
Cerdanya | 2543677 | 319371 | 265769/293339/251212/284069/399391/304394/201480/224652
Andorra | 2286986 | 55177 | 290836/280236/300072/323549/322572/241846/202047/270651

Paired VV RTC-RD medians in dB, N/NE/E/SE/S/SW/W/NW: Cerdanya 1.421841/3.551586/3.784542/2.484605/0.541403/-1.776174/-2.493841/-0.720228; Andorra 1.411148/3.996644/4.728388/3.257546/0.312255/-2.602275/-3.431103/-1.495810. East minus west median contrast 6.278382/8.159491 dB. Median paired VV/VH-ratio changes by aspect all below 0.001 dB absolute, but not proof of snow-wetness sensitivity. Terrain slope, aspect, incidence and snow history remain confounded; no wetness classification.

CI on ba9c5c797b884a8d660b03bb377773009e20760e: unified run 50881425963 success (Python 3.11 job 157053751039, 3.10 job 157053751357, macOS job 157053751545 all success); GEO-OBS stacked gate 50881425832 success; integration gate 50881425860 skipped. Python 3.11 logs show 2714 tests, 110 skips, no errors; original KNMI table optional test skipped because archive not present in runner; synthetic SAR tests passed. PR comparison against release base f102d8c6742fa9957d0d474c712d70aad13a3b83: diverged, 29 ahead/15 behind for tested head. Mergeable flag changed from false to true on readback; not a certified branch reconciliation. No branch protection or release changes.

DEM: exact original event product catalog hash verified, selected CDSE ID 7eb36193-785a-4226-a173-7ca058e7eea1. Footprint bbox 0.999709,38.36869,4.387591,40.28376. Initial rectangular margin 0.25 degrees yields 0.749709,38.11869,4.637591,40.53376; candidate tiles N38–N40 × E000–E004, 15 candidates, plus N42E002 for eastern Cerdanya. Margin is experimental, not certified SNAP overlap. New script scripts/sar_dem_scene_inventory.py queries original GLO30/GLO90 inventories, preserves byte hashes, optionally acquires listed GLO30 tiles with native grid checks, and distinguishes GLO90-only vs absent-both unresolved. Provider https://copernicus-dem-30m.s3.amazonaws.com/readme.html and https://registry.opendata.aws/copernicus-dem/ explicitly distinguish ocean absence from some unreleased GLO30 land tiles. No implicit water fill or GLO90 substitution. DNS prevented execution of live inventory here; plan calculated from original catalog, script published but not live tested. Need prove ocean-only missing cells with independent land/water geometry and archive mask; use EGM2008 geoid on explicit sea-zero orthometric cells. A/B/C replay proposed: internal DEM baseline vs external EGM96 (control for external sampling) vs external EGM2008 (datum change), identical graph parameters otherwise. Installed SNAP externalDEMApplyEGM=false and actual output elevation must be verified; see https://forum.step.esa.int/t/external-dem-handling-in-snap-consolidated-findings-on-geocoding-terrain-flattening-pixel-alignment-and-vertical-datum/46074 . No mosaic or corrected replay executed. No winter SAR scenes acquired or H10/H11 validation, no soil moisture or bathymetry result added.

operational=false; ledger_eligible=false; datum_verified=false; recurring_restore_verified=false.

## Full-scene B/C DEM candidates and Cerdanya eastern tile — 2026-12-21/22 UTC

Downloaded original inventory receipt, GLO30/GLO90 inventories and 11 listed tiles from Drive DATA folder 1E1NbXRhDQWDb2B_A5Mh6j7dMAc09s5B6. Recomputed 14/14 SHA-256 manifest entries. Receipt hash 5191a9f5bac76b74dc727445450355cf19c93044c72fbf588c76f66474778548; GLO30 list 10604e3052c98a09e9216f1a8f0a555a04148419757575f783d4937fd44316dc; GLO90 list e5a5efe088e70506bc1007d22006bdcb09b0ec03177b62f9652363c13f49ed97. Ten Portinatx source tiles all 3600x3600, EPSG:4326, valid finite data, 129600000 original elevations. Five absent in both inventory lists: N38E002/003/004, N40E001/002. Using the original scene polygon and actual tile footprints, EPSG:6933 equal-area intersection gives 32257.411 of 45117.790 km2 (71.49599%); rectangular candidate domain with 0.25 degree margin 57304.168 of 89879.861 km2 (63.7564%). This is raster extent coverage, not land fraction.

Independent GSHHS intermediate land polygon diagnostic using installed basemap-data 2.0.0 (gshhs_i.dat SHA ad5e6fcb424b9d6bf86c396d4d982ddf0392fcb9d568b3716e3434f04a733e5d; gshhsmeta_i.dat SHA 7fded55ecd6c2467a93ed9900410524539588193b9e48141e97fa46aa5da9aa4). Parsed level-1 polygons, clipped to -2..7 E and 36..43 N, projected EPSG:32631. All five absent tile rectangles have zero overlap with represented land; minimum distances respectively 13881.976, 14397.275, 77513.756, 3899.393, 7765.171 m. Diagnostic is independent of DEM zero values, but not high-resolution coastline truth. Adopted a 1 km minimum distance design gate for experimental candidate ocean fill; selected after inspecting results, not a prospective validated threshold. No operational water certification; full-resolution GSHHG cross-check pending.

Implemented and actually executed scripts/sar_dem_ab_candidates.py (commit 5a4b53fb48af164627f8a2ba9056ad1b865ab784, Git blob 4dc3fc242f8b83f1ad08a518c6b7fc73c19b67ea matches local source). Pinned original inventory, source tiles, both geoid grids and GSHHS files. All 15 tiles share native center lattice; no elevation resampling. B counterfactual H_EGM2008 + N96, C candidate correct H_EGM2008 + N2008; both add respective geoid to orthometric zero for five candidate ocean tiles. Output geographic bounds (-0.0001388889,38.0001388889,4.9998611111,41.0001388889); shape 10800 x 18000; 194400000 cells each. Provenance code 1 original GLO30 129600000, code 2 candidate ocean 64800000, no unknown cells in these experimental mosaics. All cells read back finite with matching affine/shape; 1215 independently sampled source-plus-geoid locations per mosaic (including tile seams) matched expected float32 exactly; maximum rounding 0.000054239 m B, 0.000050379 m C. N2008-N96 extrema across all native centers -0.515635808 to +0.881341298 m. Example point 1.52 E 39.12 N sample 49.096226 m B, 49.559837 m C. No elevation accuracy claim implied by rounding.

Local derived files, not yet remotely persisted: PORTINATX_DEM_B.tif 55976443 bytes SHA b769897ff2f72d5f98be4c20c8c632d6787daded62a787210a19bb950337ce8c; PORTINATX_DEM_C.tif 65057876 bytes SHA e0a2179dbeeabb1295e48fe11df2d5490c38203e670deee25237228c88f7f1aa; PORTINATX_DEM_provenance.tif 318292 bytes SHA 28c2b9ae6d1e51e4d3923c263206568f83f7ca029bd683e5d4a34d4d9456f73f; mosaic_receipt.json SHA 54f66a67c66f65c29efa9a51e994acf59286a1570f813b4010f2b9c4690b38f6; SHA256SUMS SHA 15c347b508ab16b8af3e5f387d267ff7435eccbf570c6263c01669f93d9a8e98. 4/4 manifest independently rehashed. BigTIFF compression/output compatibility with installed SNAP not tested; if needed prepare separate classic TIFF export and compare all pixels. Need actual installed operator parameter check, high-resolution coastline verification, full operator extent and A/B/C SNAP execution. No terrain correction graph changed.

ALP: N42E002 SHA 327c8c5fc6c630a89df61b17e84003b5fda1e169aff83824f1eece1509e0524d, 3600x3600. Rechecked VIIRS 30 Oct SHA 8c45f8f9ac8df28edfa6ee7a7fc9b6bf76594b3e6bfaaa06ee6616e15908a916. Use pixel centers from StructMetadata edge bounds, not raw XDim/YDim (those start at edges); both N42E001/002 nearest-center sample, all 7619 Cerdanya cells covered (4529 western/3090 eastern). Same optical QA gate. Elevation bins <1500,1500–1999,2000–2499,2500–2999 m: total 3150/2920/1347/202, conservative 3056/2695/1216/192, positive snow code 0/1/0/0. No >=3000 m cells. Total conservative 7159; no code >=40. Independent optical reference remains candidate; no snow state at evening SAR certified.

CI 50902295867 failed both Linux versions; job 157125591932 shows browser test test_v2_ski_tab_and_unknown_semantics matches Spanish Tuesday date 'mar, 22 dic' as marine 'Mar'. Base and head already contained a weekday filter which handles 'mar 22' but not comma after weekday. Corrected only the date-normalization regex plus three positive/negative fixture checks in branch commit 529db1812f2a2151c8f736e847fa932882c5422d. Nine focused Node assertions passed locally, not full browser regression. macOS cancelled, stacked gate 50902295968 passed. Await fresh full CI on final head. No feature or protections disabled. No main/Render/release writes, no original receipt changes.

operational=false; ledger_eligible=false; high_resolution_coast_verified=false; datum_verified=false; snap_replay_verified=false; recurring_restore_verified=false.

## Cross-platform mosaic readback and controlled SNAP A/B/C preparation — 2026-12-21

Recovered all four manifest entries from Drive folder 1qiYa48AbXKo7_6mZwHzXGoVJNh0Vtskb; 4/4 independent SHA-256 matches. Mac B 53607580 bytes SHA 237c02eca6d76aa388cd39808d4d52e0d0bb3901094c799718aca1ea2ea79217; C 62228338 bytes SHA 494dcc351f7dbccda5e1a6250cbbf49e1474b291ebc4dcb4586f9edd47f3d5df; provenance 316546 bytes SHA 74b107289c3dee4a1925dd5da744c6da2f9cad0209440d474acd39b7033645d5; original Mac receipt SHA 6b8c070d841aa519a59069ff6c18823284bf329b5cf3eaa86747effb3781e9a4. Compared all 194400000 cells per mosaic against previous Linux derived outputs, same dimensions, affine, horizontal CRS and dtypes. B 877 unequal floating values, max absolute 0.0000152587890625 m; C 55618 unequal, max 0.00006103515625 m; no nonfinite values. Provenance identical at every cell: 129600000 original, 64800000 candidate ocean. Not bytewise parity across platforms, and not physical elevation accuracy. Both Mac DEMs are BigTIFF (magic II+). Remote one-time readback verified; recurrent restore not certified.

Rasterio bilinear reprojection of each archived Mac mosaic to original 18 Oct RD grid, all 298885 centers: A elevation minus B P05/median/P95 -0.0911684/0.02078867/0.07633637 m, RMSE 0.76461559 m; A minus C -0.57407614/-0.43822516/-0.40359411 m, RMSE 0.89677657 m. B/C expected difference C-B median 0.46781477 m, min/max 0.43017156/0.50412744 m. This is a GDAL diagnostic, not SNAP external-DEM processing. Source scene catalog SHA and prior original archive SHA a5ac43c4193e2340f3dbf298bb0e766eff14864c79d88e15b6c13c83ef281243 unchanged. Archived event orbit SHA ecc7a8159951ac1fda2500062d1ae0ea6b89e1bbcc24d4c9d7a37089a7062cbb.

Published scripts/sar_dem_snap_abc.py at 02d4bf48595c1205cdac9ef7e8931a59ec2e2aea. It pins Mac mosaic and receipt bytes, original RD/RTC template hashes, checks full-resolution GSHHS level-1 geometry over the five missing tiles and requires no land intersection and >=1 km mapped land separation, retains the coast data hashes, and checks installed operator help for external DEM parameters. Full-resolution coast files not present here, DNS prevents download; full-resolution gate unexecuted. Package basemap-data-hires 2.0.0 candidate source https://pypi.org/project/basemap-data-hires/. Same GSHHG family as prior intermediate mask, not a fully independent second coastline source. For each of RD/RTC, A byte-identical original graph, B/C change only graph identifier and DEM selection in Terrain-Correction and (RTC) Terrain-Flattening, explicit externalDEMApplyEGM=false, nodata=-32768. Focused local test of reproduced graph transformation logic on both original XMLs confirms A exact, B/C reversible to original structure, tampered template rejected; not full module, installed SNAP, or coastal test. Known external-DEM concerns https://forum.step.esa.int/t/external-dem-handling-in-snap-consolidated-findings-on-geocoding-terrain-flattening-pixel-alignment-and-vertical-datum/46074. Need actual SNAP execution and output geometry/DEM comparison; operator help alone cannot prove effective use.

CI on ffe77d117009c4f937c67ee166f06b1fa3b8c7cc: stacked gate 50910550203 success, integration 50910550208 skipped, unified 50910550210 queued at last check. Latest commits require fresh CI. No merge or release/main/Render write; winter SAR, H10/H11, antecedent soil moisture and bathymetry not advanced this turn. operational=false; ledger_eligible=false; high_resolution_coast_verified=false; datum_verified=false; recurring_restore_verified=false.

## Infrastructure blocker recovery — 2026-12-22

Prior unified CI 50910550210 initially had both Linux jobs success and macOS cancelled. Requested retry of cancelled job 157154002044; subsequent run readback all three jobs success and overall success. This is CI on ffe77d117009c4f937c67ee166f06b1fa3b8c7cc, not latest head. Latest PR #755 remained draft/nonmergeable; base f102d8c6742fa9957d0d474c712d70aad13a3b83. Comparison at soil-recovery head 74749e9184e1ae90213d3d4903d78bf1f422ec0d against common ancestor 60edfc4bb7f427f608ab4218459dcf783146e5a9: nine base-changed paths, no overlap with SAR branch changed paths. No merge tree constructed or branch ref rewritten; actual mergeability not certified.

Direct local DNS and binary download attempts failed. Branch commit 9a535e967e104ba22c9d730ed1853e6ee1782b0d enabled actual runner coastline gate; run 51020147758 job 157517815531 success. PyPI published wheel SHA d38c431e9ab348bfda72bc8cfef6b45814c1e5cec69f4aff0754ebb10fedcf43 verified before use. Full GSHHS data SHA ad4e7edd7ff820ccb5feee4ffeb66e781fbfacac002c3eafe12a605270585e45; metadata SHA 6bc0e4a9c02b8df51fe67077740cfae5493ddfb0a1a285c6d55237b82c4c500e. Parsed 251 land polygons; all five candidate ocean tiles zero land intersection, distances N38E002/003/004, N40E001/002 = 13787.9002/14214.4094/77477.6666/3932.0377/7405.1852 m. All pass experimental 1 km gate. Original artifact 17530243565, 152926818 bytes SHA 3d120addd317ccd1b335b762a003ad47f46c17a241d4786d00a91cc26f80e1bf independently downloaded, CRC and 4/4 manifest verified. Drive connector rejected transfer above 100 MiB. Compact artifact (commit f616408be4f326dae9f1fde748ab70ed002ff031, run 51020660861, artifact 17531032284) contains original wheel, receipt and manifests without duplicate extracted data; 90834951 bytes SHA a0454bd9357cee741a59b92e99df02b9f1b2d47123dd9645405a91aa9d6f5fa5. CRC, 3/3 outer hashes and both nested coast hashes independently checked; archived in Drive file 1HdOcxQnx7ydkqUT8GA6qHlhEnVSKBX5r with same provider-reported byte size and SHA. Full-resolution cartographic gate passed, not definitive shoreline truth or physical DEM validation.

Classic TIFF alternative: generated uncompressed strip-based classic TIFFs from hash-verified Mac B/C. Preserved CRS, affine, dimensions, nodata, dataset tags, float32; independently compared all cells bitwise, 194400000 each, zero differences/nonfinite. B 777601993 bytes SHA 2ccfaa6a1426088bb5948fd7074fa8a87f343e593b6807cfa4170c6dba7ec8d8; C 777602009 bytes SHA 9524294318f536f280691a5b46620d9e2ed57a7eba27ad600646c159d8543489. Both magic II*. Local derivatives not archived; regenerate from immutable Mac originals. Runner script changed to uncompressed classic with partial output guard (commit 3eca982c225f3b4e9cd3996a2235bedbc99815df). Real-data conversion logic exercised, not entire runner or SNAP. Original RD/RTC template hashes rechecked. Installed SNAP GPT absent in this environment. No claim of external DEM interpretation, operator compatibility or six-run execution.

Public acquisition run 51020147758 artifact 17529932924, 1754256 bytes SHA 6a6367765fcda1147d6291e9adc875fc4ff4a490af01383d31711fed1805dd1f; independent CRC and manifest 14/14 PASS, archived Drive file 1o7X9TXDXBirrEAcobAfoS4QiUu9AghZC matching SHA metadata. Actual EMODnet DTM NetCDF classic: 673x961, 646753 cells, 590402 finite elevation, 589894 negative, finite range -1491.9563 to +0.4113772 m relative to LAT; provider interpolation flag counts 0=456512, 1=133813, fill127=56428. No LAT-to-MSL conversion, harbor navigation use or fine-scale bathymetric certification. XEMA original seven days 6939 rows, 4090 status V, 2829 missing QC status, 20 T; no silent acceptance of absent status, station/variable semantics and interval alignment pending. Initial three Open-Meteo soil series 0/2592 nonnull, not usable.

Targeted soil recovery run 51021484626 artifact 17529424365, 10568 bytes SHA abdd87d4c66395616e1f7872ffbac81338370991c1a224451ff3494199b314b7; CRC and 9/9 manifest PASS, archived Drive file 19QHKKkkMX1s6EqojkcFaNgdyZsaP7-m4 with matching SHA metadata. Source scripts commits 3ae947452f70c1ad475fe1e06d1cf9f6580c9009 and 74749e9184e1ae90213d3d4903d78bf1f422ec0d. Nearest-grid exact returned centers and UTC/layer units validated. ERA5-Land through Open-Meteo: 39.0N 1.4E, 39.0N 1.5E, 38.9N 1.4E each 864/864 values (216 hourly x four layers, Oct10–18); 38.9N 1.3E and Portinatx candidate 39.1N 1.5E each 0/864. Separate ERA5 at 39.0N 1.5E 864/864 but elevation zero, not accepted as land truth. Historical island and mainland control each 864/864. Independent GSHHS geographic rectangle land fractions were candidate selection only, not the model land mask. Intermediated island-scale context, not native CDS, in-situ moisture or SMAP. CDS audit/owner artifacts separately inspected and contain only UNKNOWN receipts, no native data. Preserve nulls and original bytes; exclude observations after the SAR event when reconstructing antecedent conditions.

No release/main/Render write, no credentials or private originals in public repository. All derived science remains experimental: operational=false, ledger_eligible=false, datum_verified=false, snap_replay_verified=false, physical_validation=false, recurring_restore_verified=false.

## Completed VV-only A/B/C SNAP replay and independent readback — 2026-12-22

Owner mounted Drive via desktop sync and ran original preflight: both classic TIFF derivatives matched prior expected hashes exactly, full coast gate passed, A_RD executed successfully but initial validator incorrectly required five bands from VV-only archive. Drive measurement inventory contains exactly the VV measurement; no VH synthesized. Resume script commit d28892b2f84082d0ac78bcd95e910b8389cb62bf reused hash-verified A_RD and executed remaining five graphs. Owner terminal exit 0. Original failed run preserved separately. Recovered all 23 files in completed results folder, independently recalculated 22/22 manifest entries; manifest SHA-256 fba067510522ed91a5d35c84f5eb1eb856272ad36aea22dae2dcc2680ce5c2d0, resume receipt SHA d12d9d3c477165cd1bac6296a8146df6a8448f3a9f1e37ee7af0d8225c308e79. All six TIFFs decoded by rasterio and DIMAP TIFF tag 65000. Same 565 rows x 529 columns, affine (10,0,369405,0,-10,4333405), EPSG:32631, named VV/elevation/localIncidenceAngle/layoverShadowMask. A_RD and A_RTC all four arrays exactly equal prior archived VV products. For each B/C graph, undo ID and external DEM parameters and compare XML tree with A: all four equal. Each scenario's RD/RTC elevation, incidence and mask arrays exactly equal.

Individual valid counts A_RD/A_RTC/B_RD/B_RTC/C_RD/C_RTC 298128/298052/298706/298691/298708/298693. Common all-six mask finite all bands, positive VV, incidence in (0,90), layoverShadowMask zero: 298011/298885 (99.70758%). A mask raw counts 0/1/2/3: 298209/518/132/26. B and C each counts 298724/31/130/0; 703 A-B changed pixels, 699 A-C, 4 B-C. Counts do not demonstrate improved mask accuracy.

Common-support paired elevation B-A P05/median/P95 -0.03671265/-0.02516937/-0.01490021 m (RMSE 0.575332, extreme -30.3961/+25.2938 m). C-A 0.41444778/0.44058990/0.47005463 m (RMSE 0.734032). C-B min/P05/median/P95/max 0.43017197/0.43685150/0.46775436/0.49156952/0.50413513 m. C-B incidence RMS 0.000155957 degrees, max abs 0.000598907 degrees. A-B incidence RMS 1.319289 degrees, extreme -44.84/+49.91 degrees.

Reprojected independently archived Mac B/C mosaics (original SHA confirmed) via GDAL bilinear to exact common radar grid. SNAP saved elevation minus reprojected external B/C RMSE 0.04926158/0.04926219 m, median -0.00000505/-0.00000922 m. Paired difference (SNAP C-B) minus (GDAL C-B) RMSE 0.00000514323 m, max absolute 0.00003359296 m. Strong evidence effective external DEM use and correct differential geoid behavior on this VV-only scene; not independent geodetic truth or full dual-pol certification. Do not equate micron differential numerical agreement with absolute DEM accuracy.

VV paired dB on same six-way support (10 log10 of positive linear power ratio):
mode | comparison | P05 | median | P95 | RMS
--- | --- | ---: | ---: | ---: | ---:
RD | B-A | -0.007314 | 0 | 0.011347 | 0.176499
RD | C-A | -0.153077 | 0.000232 | 0.154675 | 0.199244
RD | C-B | -0.157157 | -0.000127 | 0.154242 | 0.100746
RTC | B-A | -0.076230 | 0.000039 | 0.077904 | 0.237512
RTC | C-A | -0.177202 | 0.000313 | 0.177619 | 0.256637
RTC | C-B | -0.176684 | -0.000143 | 0.173633 | 0.111286

Exact crop of earlier coastal candidate mask (window col50 row3 width529 height565) gives class1 land 83980, class2 sea 86354, class3 unknown 32068, class0 no coastal support 95609 on common mask. B-A RD RMS by class 0.018686/0.014817/0.529540/0.050421 dB; RTC 0.040668/0.044620/0.699609/0.091749 dB. B-A RD/RTC absolute >=3 dB counts class3 237/384, class0 6/11, zero in land/sea candidates. C-B RD RMS 0.107256/0.092752/0.118821/0.095007; RTC 0.114925/0.105481/0.128497/0.106836. C-B absolute >=1 dB counts RD 7/4/12/1, RTC 7/4/9/2; one RTC >=3 dB in unknown class only. Coast candidate classification is not land/sea truth. No flood inference; external sampling/terrain operator effects confounded in A-B. Use C as physically consistent experimental datum candidate, retain A and B controls; independent elevation/shoreline, orbit use, broader dual-pol temporal validation and thresholds pending. Classic TIFF compatibility demonstrated for this installed SNAP execution. No new scene downloads.

CDS owner handoff terminal reports COMPLETE_INVENTORY_VERIFIED 9 blocks, 71760 fields, zero requests, no missing blocks, semantic_qc=PENDING and native_archive_imported=false. Not operational. PR #755 at resume head draft, mergeable=false, no PR-triggered workflow runs returned. No release/main/Render change. VV replay completed and readback verified; retain operational=false, ledger_eligible=false, datum_verified=false, dual_pol_verified=false, recurring_restore_verified=false pending further gates.

## Parallel sprint: branch reconciliation, coastal sensitivity and causal forcing — 2026-12-22

PR #755 previously reported stale base f102d8c and 47 ahead/15 behind; reverse PR #840 revealed actual release head 4c86579027b0c93ddb3a1ff616da391df3819246 with 376 commits and 229 paths from common ancestor 60edfc4bb7f427f608ab4218459dcf783146e5a9. Only overlap among 28 SAR paths: tests/test_pirineo_v2_browser.py. Exact prefix/suffix equality outside weekday fixture block; release regex semantically equivalent, includes additional fixtures. Aligned research file to release exact blob 85879045387e4d9642baa8285951e9c101c0fbe4 (commit e09dda66f25ae88e000bd722f5fcb982c03ee291). Merged reverse PR #840 into research branch only, merge commit abff025c1df7878b6cce842eaa4261fd933a37ac; compare against actual release head ahead49/behind0, 27 changed paths, #755 mergeable and draft. No merge into release/main. New CI 51046420105 failed static analysis on both Linux versions for exactly one unused hashlib import in scripts/sar_dem_snap_run.py; macOS passed, stacked gate 51046420096 passed, integration skipped. Removed only unused import e11e51345da5e35c35f4f1fbd2602953345bf1c0. Fresh full CI required.

CDS owner reconciliation retry run 50915866848 job 157607433100 failed UNKNOWN/FileNotFoundError, zero CDS requests, native_archive_imported=false. Artifact 17541493137 SHA fe214d33749bb51861aa0c78a399d9be8fde796e919f71504ed8887de1da103f, actual ZIP decoded and archived in Drive file 1eiJTD6-RN9yerGhSQMYkKr4o2Kizu-Aq. Owner terminal inventory verified but Drive OAuth application uses drive.file and cannot assume visibility of files uploaded by desktop or another connector. Existing trusted handoff --execute with same authorized OAuth app is intended solution; no scope expansion, environment impersonation, or canonical archive write by a different app. Original nine blocks cover 1977/2025, not Oct2026 event. Native import and semantic QC still pending.

Rehashed all six A/B/C raster bytes against owner receipt and verified grid, DIMAP band names, all-six mask 298011. Independently rehashed GSHHS full archive and internal manifest. Level-one land polygons clipped with 0.2-degree halo and transformed to EPSG:32631; projected distance of each radar center to polygon boundary. Old class1 land 83980/83980 lies in represented land, old class2 sea 85883/86354 lies outside and 471 inside represented land; old class3 unknown 25538 land/6530 sea. Not shoreline accuracy validation. Sensitivity of excluding a symmetric boundary strip on common valid pixels:
buffer m | uncertain pixels | RD abs(B-A)>=3dB inside /243 | RTC abs(B-A)>=3dB inside /395
--- | ---: | ---: | ---:
25 | 6140 | 44 | 61
50 | 12196 | 71 | 98
100 | 24073 | 138 | 195
200 | 45537 | 234 | 375
500 | 100127 | 243 | 395
200 m retains 252474/298011 pixels and captures 96.30% RD and 94.94% RTC extreme differences in this single scene; post-hoc diagnostic only, not a validated operational buffer. Old sea classification discrepancies motivate a full-resolution comparison on new temporal scenes.

EMODnet original public-input ZIP and all 14 manifest entries independently rehashed. Native nearest-cell assignment from geographic centers, no extrapolation, no interpolation of categorical provider flags. Of old sea candidate support 86354, 86113 radar centers have finite negative LAT elevation (99.72%); 1417 distinct native bathymetry cells. Depth P05/median/P95 19.31/68.60/84.27 m LAT. Provider flag noninterpolated 57709, interpolated 28404, unknown 0 among matched radar centers. Depth bands [0,10),[10,20),[20,50),[50,100),>=100m counts 473/4115/24217/57308/0. These are associated radar centers, not independent soundings. No LAT-to-MSL conversion or navigation use. No hydrodynamic validation.

CMOD7 event-only: original KNMI archive hash verified, native trilinear linear power interpolation, exact 86354 old sea candidate common-valid centers, four native wind cells. Wind cutoff 05:00 UTC strictly preceding SAR subset first line 05:53:08; no after-event data, not same temporal choice as earlier nearest-hour study. Heading 190.022515 deg from A_RD DIMAP, look candidate heading+90=280.022515 deg, both relative direction conventions tested; wind stress-equivalent proxy, local incidence used as diagnostic, no independently verified azimuth convention. All scatterometer observation-count values missing on support. Median modeled-minus-observed sign here reported as observed minus modeled:
direction candidate | A residual median dB | B | C | RMS residual change C-A
--- | ---: | ---: | ---: | ---:
flow relative to look | 3.642120 | 3.642165 | 3.639100 | 0.089168
180 minus folded | 4.383429 | 4.383296 | 4.379281 | 0.089168
A/B/C observed median -14.92803/-14.92783/-14.92665 dB. DEM correction does not eliminate residual. Event-only, corrected controls not processed, no precipitation attribution.

HYDRO: verified source soil-recovery ZIP and all manifest entries. Causal support from Oct10 00 to Oct18 05 UTC 198 hours x four layers per island candidate, last hour prior to SAR. At 39.0N 1.4E /39.0N 1.5E /38.9N 1.4E, shallow 0-7cm volumetric moisture latest 0.186/0.162/0.233; change vs Oct17 05 +0.070/+0.059/+0.065 m3/m3. 7–28cm changes -0.001/0/-0.001; deeper zero at supplied precision. Thickness-weighted total storage delta over 0–255cm +4.69/+4.13/+4.34mm (not infiltration, rainfall or local observations). Portinatx candidate no valid data. Intermediated ERA5-Land context, no native 2026 event soil archive. 

ALP: XEMA seven dates strict V and SH, station codes DP/Z3/Z9. Window 13:00–17:30 UTC based on completed half-hour bins assuming timestamp start, excludes SAR-containing bin and partial VIIRS swath overlap. Verify timestamp semantics and registry independently before ledger. On Oct30 all nine temperature/precip/snow bins per station present: temperature range DP 10.3–17.1, Z3 4.7–10.2, Z9 4.6–7.6 C; zero precipitation and zero snow code38 at all three, supports snow-free candidate but not full region truth. Dec5 nine bins each: DP T7.1–13.9/0mm/0cm, Z3 T-0.1–1.6/5.4mm/0–1cm, Z9 T0.9–2.4/0mm/1cm. Dec5 is winter mixed-regime candidate, not confirmed wet snow; choose first next winter SAR test based on station evidence, not anomaly. Oct18, Nov23, Dec17 no V/SH rows in window for selected fields. Other dates available. No winter scene bytes acquired and no H10/H11 validation in this iteration. Station source documentation https://www.meteo.cat/wpweb/divulgacio/equipaments-meteorologics/estacions-meteorologiques-automatiques/xarxa-destacions-meteorologiques-automatiques-xema/informacio-sobre-les-dades-meteorologiques-de-les-ema-que-es-mostren-al-web/ and https://www.meteo.cat/observacions/llistat-xema. Local derived diagnostic JSON SHA 30f4e206a15cf3de335e949a04f6df46873a3cfc8469901bd2d6b3c98b3e4edd; local script SHA d60806cec9774d671a3a532cbc7cca15f17112a28310c3938da7f36a6dcd7a17; not yet archived, source originals remain in Drive. No operational promotion, no recurrent restore certification.

## Winter candidate, hydraulic timing audit and permanent derived archive — 2026-12-22

Rehashed both original ALP catalogue pages (Andorra 399ac219a75177771f635531089e5e366e8ed2e16ae2776c946b2284c7c8b341; Cerdanya 16831c2454e498744a2e6a30eeba1eacba24dcfeae882bdcc97ec0d1a70c8d2f). Identical December 5 record, covers full pilot AOI. Frozen S1D IW GRDH dual VV/VH product eb11b3db-c335-4044-9dea-2bbc07f2e27f, S1D_IW_GRDH_1SDV_20261205T174625_20261205T174650_005773_00B1B1_D457.SAFE, 1759767636 bytes, MD5 6c2342d0e2a75935bceff57efaf8dc29, relative orbit 132 ascending, IPF 004.03. scripts/alp_sar_winter_acquire.py commit e795f9cf7e0396dbf76cf06855cadc74d1e26c8f adapts earlier real reference acquisition; pins catalog bytes and SAFE identity and requires CRC and both polarizations. No full winter SAFE found in inspected Drive listing; no authenticated acquisition executed here. Owner local CDSE login required; no credential storage. No snow state certification.

New WFJ timing diagnostic independently executed from original preferential artifact c81a6c95f36ff0b12339f51e687db1e4fd4eb680e57615c3186b284aa20ee3bd, CRC passes. Source implementation geo_obs_wfj_march_energy_coupled.py at release 4c86579 adds cumulative area-normalized runoff terms before mass balance; do not apply area weights again. All six H11 experimental variants have 48 common half-hour labels and 47 adjacent increments (first excluded), no negative increments, 13 raw positive LYSI labels (12 overlap at zero shift). MATRIX/ISOLATED/LATERAL/FOCUS_1800/FOCUS_300/FOCUS_300_BARRIER cumulative runoff mm 0/0.226814/1.116598/3.010622/3.050799/3.050799; positive increment counts 0/9/14/12/11/11. Positive-label matches on 12 overlapping labels at zero shift 0/2/3/2/2/2. For shifts -60,-30,0,+30,+60 minutes, LATERAL 3/12,3/12,3/12,2/13,2/13; FOCUS_300 2/12,2/12,2/12,1/13,1/13. Threshold 1e-8 mm model diagnostic only. Thermal RMSE recomputed from all 48 original point values, matches prior scores. More cumulative drainage does not improve positive-label coincidence in these variants. LYSI time support, units/footprint, complete observed negative labels and H10 comparator remain unverified; no observed runoff total, event skill, or H10/H11 certification. Separate March14 phase artifact four alternatives have zero drainage, identical thermal RMSE 1.740494 C and cannot discriminate hydraulic performance.

Archive SAR-DERIVED-DIAGNOSTICS-20261222.zip uploaded to Drive root file 1B0iHRfoCERuBzhheLeDOfFB1f8UnaLyj, 9781 bytes SHA 995af96c0c80d84527a1f9dac40eae1c3623f1b0497ada63a254abffea8e46be. Provider metadata agrees, fresh full byte readback CRC and 4/4 internal SHA256 verified. Contains earlier sar_parallel_analysis.json, sar_sprint_analysis.py and new wfj_hydraulic_support.json/.py. One-time restoration verified, recurring restore not certified.

ALICE separate existing combined report retrieved and original bundle hash independently matches 2c62e777446409274e5c439d4a737479e4e3ce203a0a9897ef8225bc513041cf; parity JSON hash independently matches combined report f873c4c53b95616071d798b74ee735f3264b40de6eab5857f782c6fd08dba268. Report records 71760 fields, 23 parameter units, max value difference zero, 23920 preserved raw header conflicts, 24944 derived hourly fields, 16 missing, 128 complete UTC days. These are existing research report results, not a new ecCodes run here or provider confirmation. Owner retry receipt actual ZIP decoded UNKNOWN/FileNotFoundError; no native import, no CDS requests. Need authorized same-app owner handoff --execute, then trusted runner reconciliation; no OAuth scope changes. Historical 1977/2025 ALICE not 2026 DANA. No release/main/Render write; operational=false; ledger_eligible=false; native_archive_imported=false; physical_validation=false.
