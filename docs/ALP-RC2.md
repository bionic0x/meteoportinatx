# RC2 — automation and production preparation

RC1 final head ced1c37bde352bf51cd58a96cf9fb868c762fa8e: 12/13 Actions
passed including browser and portable restore (50028318691); Overpass
capture failed independently (50028318660). Portable outer artifact
17103057150 SHA256 cdc66f0f878ac2d65f398b89601149095d451a6ea908c943554ebb1b995088b2,
inner preview SHA256 844c139670e69383bdf655915e4bcd23c0f4223d99d48f397919abcfb0b3aba8.
A private copy was saved outside Actions. No new public release.

A/B: alp_refresh.py accepts an exact previously verified preview ZIP
and terrain ZIP; checks original hashes and lineage, recovers one
frozen NWP capture (or accepts an already restored archive), runs
existing H4/H5, requires recent cycle/download/generation and first
block coverage at both resorts and four ensemble points. Retains
original indexed bytes, forecast, microclimate and preview in the
private content-addressed store. Immutable receipt, independent
restore command. Old snowmaking and operator declarations retain
historical timestamps. No automatic public pointer. Runner smoke uses
temporary storage and still pins seed artifacts; this is NOT proof
of provisioned persistent runner storage or daily scheduled operation.

Local setup: extract ALP-preview.zip from the verified RC1 outer ZIP;
retain original alp-terrain.zip (SHA256
6ab06507fb5270d2ab3b9ec92c0eadb85a3dfd1944fcdf0106b878fb0ad1e447).
Use a private persistent volume outside the repository. Example:

    python scripts/alp_refresh.py refresh --base ALP-preview.zip --base-sha 844c139670e69383bdf655915e4bcd23c0f4223d99d48f397919abcfb0b3aba8 --terrain alp-terrain.zip --terrain-sha 6ab06507fb5270d2ab3b9ec92c0eadb85a3dfd1944fcdf0106b878fb0ad1e447 --store "$HOME/alp-private" --receipt refresh-receipt.json

    python scripts/alp_refresh.py restore --store "$HOME/alp-private" --sha256 <preview_sha256> --out restored

The refresh can be invoked from a local scheduler after establishing
storage, retention, access control, monitoring and token configuration.
No scheduler or paid infrastructure provisioned. Web UI marks generation
older than six hours or expired horizon archived; freshness is not
measurement, observation, skill or live operating status.

C: source-level accessibility changes (skip link, localized labels,
minimum button size, explicit cost validation) and browser regressions.
Not a full NEXUS/assistive technology audit. Need current screenshots
and keyboard/screen-reader review in actual browser. No claim of WCAG
compliance or NEXUS agent execution.

D: bilingual homogeneous-visit scenario calculator in ALP dashboard.
Explicit excluded days, covered-day supplement, fuel, extras, available
km hypothesis; blanks for unknown entitlements/extras. No automatic
eligibility or dynamic quote. Python itinerary motor remains canonical
for heterogeneous visits; UI scenario is a subset, not a native Python
runtime. Browser test compares known arithmetic and rejected excluded
day count.

E: prospective protocol draft in ALP-RC2-SEPI-PROTOCOL.md.
No verified observation ingestion or scientific validation.
All packages remain on draft PR #205; no production deployment.
