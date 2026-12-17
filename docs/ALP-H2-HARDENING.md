# ALP-H2 — Archived operator report and offline restore

H1 final commit 3b6b90200ec8c61732930ddd6418e70bb9a37814: all nine
Actions workflows passed, including unified CI 50010962363.
The fixed operator archive from run 50010310580 is independently
reparsed and its exact HTML hashes checked before the dashboard renders
a separate dated declaration panel. No official live status is set.
The forecast remains the archived Dec 1 cycle; operator date Dec 17
is not a verification label for it. FGC remains unknown unless an
explicit dated declaration is extracted and reviewed.

The public FGC HTML includes currentStation keySpotlio=lamolina and
public script references 13227.js, 10362.js, 6371.js, 5350.js and 20574.js.
Direct retrieval of JS through the research tool failed. Added a public
browser probe of visible report text and response host/status only.
No credentials, token extraction, request headers, private API or
circumvention. Probe results are diagnostics, not operational data.

Offline restore:
    python scripts/alp_restore.py /path/ALP-evidence-20261217.zip --out /path/new-private-restore
    python -m http.server 8765 --bind 127.0.0.1 --directory /path/new-private-restore/site

Restore requires the original frozen package SHA-256, verifies every
inner ZIP and its members, and rebuilds the lab with lineage gates.
Private raw operator HTML is kept outside site/. No Actions downloads
or network needed for this route. Does not recreate original DEM or
NWP provider bytes. The Actions preview still uses expiring artifacts;
durable automatic runner storage not provisioned. Old crosswalk
remains historically pinned; aliases not relabeled in past wind outputs.
No merge or public deployment. Full algorithm audit remains pending.
