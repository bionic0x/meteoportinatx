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
