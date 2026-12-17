# ALP release audit RC1 — 17 December 2026

Scope: PR #205, head f4baac538a2c226380b175163c3deb198edb46f7,
141 commits / 79 changed files, comparison API 5846 additions, 0
deletions. Scope and risk-based contract review, not a line-by-line
review of every historical commit or independent security certification.

Dashboard workflow 50026955107 passed: desktop/mobile, language,
filters, synchronized asset, dynamic layers and mismatched forecast
hash. Original ZIP artifact 17102133292, SHA-256:
5c40cc6f541f7fd3a751a1bb88ab11b731e7922165d891e85fcdab101c22fc54.
Actual local restore verified ZIP CRC, five exact site files, 192 paths,
15707 mesh vertices, 240 hours and all five lineage relations.
Local browser navigation was blocked by the environment policy; no
second local browser pass claimed. GitHub browser pass is separate.
The restored forecast was generated 2026-12-17T09:59:12.233291+00:00.
It is a historical preview, never current telemetry.

## Risk register

- R01 P0: build workflows pin expiring Actions artifacts. Private
  backups exist; permanent automated source storage/restore not done.
- R02 P0: old alp_restore.py restores only the legacy historical 2D
  bundle. New alp_release.py restores the exact complete tested 3D
  preview, independent of upstream network, without claiming raw
  DEM/NWP recomputation. CI packages and verifies a portable preview.
- R03 P0: dashboard forecast uses a fixed artifact. No auto-refresh or
  freshness assertion at runtime. Keep historical label; do not deploy
  as current forecast.
- R04 P0 operational: zero validated prospective pairs; no calibration.
- R05 P1: IFS vertical coverage absent, GFS usable. Keep unknown.
- R06 P0 operational: routing/return graph not verified.
- R07 P1: economics CLI not integrated; date eligibility unverified.
- R08 P1: browser regression is not manual UX/accessibility audit.
- R09 P1 scientific: no observed per-piste snowpack or actual production.

## Preview restore

    python scripts/alp_release.py preview.zip --sha256 <verified-digest> --out restored
    python -m http.server 8765 --bind 127.0.0.1 --directory restored

The portable preview includes only the five static site files plus a
separate receipt and digest. An expected hash must come from a trusted
receipt; hash checks are not a signature or proof of authenticity.
Do not place raw operator HTML, private NWP records or credentials in
a public package. No automatic release, merge, or changes to main.
Legacy archive remains useful for earlier replay; not full restoration.

Lab candidate: verified previous build, ready for private evaluation
subject to new CI. Production: BLOCKED. Require durable full inputs
and independent restore, current verified feeds, reviewed topology,
prospective validation and a separate explicit release decision.
