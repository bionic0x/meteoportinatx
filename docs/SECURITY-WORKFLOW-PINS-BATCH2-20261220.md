# Second scoped pinning batch

Eight ALP test-only workflows inspected in full, each contents: read, no secret references, no pushes, only integrity and unittest commands. Pin 16 official action references at the same verified commits as batch 1; disable persistent checkout credentials in eight additional jobs. No trigger, test, source, permission or credential changes. Expected reduction 38→30 flagged checkout steps when batches 1+2 are integrated; actual inventory readback required. No blanket change of live capture/archive workflows. Administrative protection remains outside scope.

- `.github/workflows/alp-h10-replay.yml`
- `.github/workflows/alp-resort-history.yml`
- `.github/workflows/alp-resource-constraints.yml`
- `.github/workflows/alp-sector-optimization.yml`
- `.github/workflows/alp-ski-calendar.yml`
- `.github/workflows/alp-snowmaking-control.yml`
- `.github/workflows/alp-snowpack-validation.yml`
- `.github/workflows/alp-surface-energy.yml`
