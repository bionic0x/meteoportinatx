# DUST — mineral dust / polvo mineral

Status: experimental, offline contract only. DUST-01 source catalog and normalization, DUST-02 same-support phase diagnostic, DUST-03 passive tracer. No live acquisition or optical calibration.

## Sources / Fuentes

- MONARCH, WMO Barcelona Dust Regional Center (BSC/AEMET): https://dust.aemet.es/products/user-guide — wet and dry deposition accumulated over preceding 3 h, mg/m². Verify native machine-readable data access, cycle, cell, product and licence before enabling acquisition. Rendered maps are not numeric source files.
- CAMS global atmospheric composition forecasts: https://ads.atmosphere.copernicus.eu/datasets/cams-global-atmospheric-composition-forecasts?tab=overview (DOI 10.24381/04a0b097). Dry deposition and convective/large-scale wet deposition fluxes by particle size. Units kg/m²/s. Actual decoder must verify parameter IDs, non-overlapping bins and mechanisms, stepType/time bounds, sign convention and interval-mean semantics. Never treat an instantaneous flux as an interval mean; never assume missing bins zero. ADS registration/terms and authorized access required.
- Separate model alternatives; do not sum MONARCH and CAMS. AOD and PM10 are not deposited mass. No inference from aerosol concentration alone.

## Contract / Contrato

Canonical mineral mass mg/m² per interval, positive deposition. Exact UTC support, source cycle, original source cell, explicit co-registration support ID, source SHA-256. Missing is null. Normalization does not certify raw bytes, cycle attestation or source readback. A later acquisition adapter must save exact bytes using existing content-addressed archive and independently verify readback.

DUST-02: same-support rain and snow SWE are independent inputs. Conditional wet dust + rain/snow/mixed co-occurrence, not observed mud or phase-specific mineral partition. If wet dust is positive without matched precipitation, flag unresolved; no inferred precipitation. If mixed, do not partition mineral mass by water ratio without an independent hypothesis. Require explicit spatial and temporal mapping, no implicit interpolation.

DUST-03: passive tracer in mg/m², independent of water SWE and energy. Caller supplies layer IDs, allocation fractions for dry/wet deposition and explicit transfer amounts between layers or to ground/runoff/wind. All transfers simultaneous after deposition; no overspend, no negative dust, no implicit washout or resuspension. Buried dust remains with its layer. Mineral mass ledger closes independently. Dust concentration in mg/kg SWE increases on prescribed water loss if dust remains; not an optical retrieval. No albedo coefficient is assigned.

## Development gates / Fases

DUST-01 real: bounded single-cycle MONARCH/CAMS acquisition, exact raw archive and field decode; no automated fetch until actual access and QC. DUST-04: controlled paired clean/dust albedo experiments on H10, then an opt-in optical law based on independently supported surface impurity mass, grain size and layer thickness; do not double count aerosol atmospheric attenuation if SW already includes it. DUST-05: H11 layer tracer, burial/exposure/remapping, impurity retention and washout as separate hypotheses, use conservative water and enthalpy state. DUST-06: satellite spectral observations and field samples, no AOD-as-deposition proxy; investigate February 2021 event and provenance. DUST-07: historical reconstructions for SEPI, Portinatx rain-dust co-occurrence and deposition, no snow assumptions on bare land.

ES: el módulo actual no descarga datos ni estima albedo, color o barro observado. Es un contrato común para Portinatx y Pirineos, sin modificar H10, H11, nowcast ni los productos operativos. Las pruebas son sintéticas y no acreditan destreza predictiva.
