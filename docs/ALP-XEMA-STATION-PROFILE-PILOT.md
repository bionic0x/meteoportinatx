# ALP · station-aligned prospective profile pilot

19 Dec 2026. Existing regional pilot requested resort coordinates, not
instrument coordinates. The current Forecast Ledger 3 km radius excludes
all XEMA observation stations in scripts/alp_xema.py:

| XEMA | Nearest regional requested point | Distance km |
|---|---|---:|
| DP Das | Masella | 4.866 |
| Z3 Malniu | Masella | 16.310 |
| Z9 Cadí Nord | Masella | 16.494 |

Great-circle distances calculated offline from the pinned requested points
in the regional capture and current XEMA station configuration. In the
frozen GFS seamless six-point capture, nearest distances are 4.866,
10.132 (Porté), 16.494 km respectively. Returned grid cell proximity
does not make the requested sites interchangeable.

No mature pairs are claimed: earliest common label 18 Dec 14 UTC
would reach a conservative 48 h maturity gate on 20 Dec 14 UTC.
The existing sample also fails the spatial gate. The 48 h gate is
a research minimum, not a guarantee of V/QC or provider validation.

New separate opt-in manual main-only pilot targets the exact three
configured XEMA locations with ICON-EU and AROME standard, same
known public selectors and metadata identifiers as the regional pilot.
At most 10 HTTP attempts (two metadata and three point requests per
model), four seconds between attempts, no retries, global stop on 429.
Private archive quota checked before acquisition, raw objects and
manifest content-addressed, readback required; no public raw upload.
No schedule, new secrets, payment or operational change.

Use raw provider grid with elevation=nan, interpolate only within
existing column QC and 1500m gap at the configured station altitude.
No extrapolation, no invented missing temperatures. Future labels
strictly after each download; each retains a 48h maturity timestamp.
Metadata before/after confirms stability only, not provider cycle
attestation. Unavailable or changed runs cannot be promoted. This
is a prospective-input capture, NOT an activated ledger campaign.
Temperature and dewpoint are model values at the station altitude;
no scoring or wet-bulb observations. XEMA pressure reference and
instantaneous-versus-averaged temperature/time semantics must be
confirmed independently before matching. Verify station metadata
history and actual observation QC V; reject ambiguous pairs.
No expansion of radius or substitution of an observation by another
station. GFS seamless comparison stays separate; adding an explicit
single-component GFS reference requires its own selector verification.

Workflow PR runs offline tests only. A successful PR job does not
mean any forecast was captured. After merge, launch manually from
main with existing GDRIVE_ARCHIVE opt-in. Confirm private receipt
before using the new data. No skill or operational certification.
