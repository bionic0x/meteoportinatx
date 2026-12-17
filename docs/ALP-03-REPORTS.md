# ALP-03 — Operator evidence capture / Captura de partes

ALP-02c real DEM run 49999326529 succeeded: 192 profiles, 192 with complete
elevation coverage, 155 piste and 37 aerialway geometries. Artifact 17089773516
digest sha256:6ab06507fb5270d2ab3b9ec92c0eadb85a3dfd1944fcdf0106b878fb0ad1e447.
This is elevation coverage, not topology review or official length validation.
Exposure was not enabled. Artifacts expire; durable archival still needed.

## Operator sources
- https://www.masella.com/es/infoneu : dated daily declaration with open-piste
  count, skiable km, lift count, depth range and notes. On 2026-12-17 the
  accessible page declared 8 pistes, 12 km, 3 running lifts and 20–30 cm.
  Masella Jet explicitly transport only. This is a declared plan for the day,
  not timestamped telemetry; no live graph edges are produced.
- https://pirineu365.cat/es/lamolina/en-directo/infonieve/ : HTML shell with
  placeholders and separate connection, gondola section and access fields.
  No verified data endpoint yet. Null is not zero or closed.

## Implementation
Capture original response bytes and SHA-256, retrieval time, source URL and
parse state. No fabricated operator observation timestamp. Masella parser
supports the currently reviewed Spanish text pattern and three known lift
names; others and piste-level joins remain unimplemented. Never assumes
unlisted assets closed. Transport-only does not imply ski access.
No authenticated browser/API scraping or bypass of access restrictions.

Workflow runs on relevant PR changes; daily schedule (07:15, 12:15, 16:15 UTC)
only takes effect on default branch after merge. Archives are retained 30 days
as Actions artifacts, not permanent storage. Raw HTML is not published to Pages.
Review operator terms and storage policy before durable redistribution.
The existing pirineo_esqui.py contract remains untouched; no automatic
installation or live graph ingestion. Next: verify FGC public data feed,
explicit per-piste status crosswalk, live timestamp semantics and durable ledger.

Run: python scripts/alp_reports.py --out /tmp/unique-capture-directory
