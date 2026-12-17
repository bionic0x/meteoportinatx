# ALP Digital Twin consolidation — 17 Dec 2026

Verified previous run 50026292572: 139 x 113 = 15707 known DEM vertices,
192 paths; 240 hourly slots, 155 piste candidates. GFS has 7820 known
band-hours in that older snapshot; IFS vertical has zero. Browser PASS.
Extended exposure run 50026292393: 192/192 complete horizons and Sx.
The old dashboard pinned run 50017900481, older than the H5 cross-block
and profile receipt improvements. Pin verified run 50026292422 instead,
and retain each forecast cycle and retrieval time explicitly. No live
refresh or deployment. Snapshot dates are not observations.

The build records exact forecast and microclimate input hashes in the
dashboard manifest. Browser requires mesh terrain hash to agree with
the dashboard, and dynamic mesh/forecast/microclimate/topology hashes
to agree before enabling weather controls. Static terrain remains
available if the dynamic file is missing or mismatched. These are
consistency checks, not signatures against a malicious publisher.
Asset selector highlights that path in the 3D view. Test a mismatched
forecast hash and selected asset on desktop/mobile. All geometry is
surface overlay, not cable elevation or navigable routing.

Existing screenshot/artifact remains historical; the next workflow
must verify the new bundle. No change to physical or statistical
model, no assumption of observed snowpack, no merge or deployment.
