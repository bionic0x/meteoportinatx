# H8 — Dynamic mountain display

H7 final CI: 13/13 success. H8 aligns the exact H5 forecast axis with
the H4 archived pressure-profile data and H7 mesh. SHA-256 lineage
gates check terrain, topology and forecast/microclimate identity.
Display T and Tw on piste segments using their own resort's vertical
column and interpolating between two adjacent 50 m altitude bands.
No interpolation across resorts or missing bands, no extrapolation.
Aerialways remain grey for meteorological layers. Terrain is not
colored as if a local horizontally resolved weather field existed.
240 UTC hourly slots; the final unsupported hours stay grey.
Playback advances one hour per step. Fixed scales -15 to +5 C.
Separate optional source, missing file does not create weather.
No precipitation, actual snowmaking, snowpack evolution, economics,
or forecast refresh in this stage. All outputs historical experimental.
