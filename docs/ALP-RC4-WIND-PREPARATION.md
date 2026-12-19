# ALP RC4-M2 · Forecast wind preparation

M2 requires station-specific terrain and forecast local wind. Use the same
raw forecast response for temperature, humidity, pressure profiles and
10 m wind speed/direction. Explicit m/s or km/h conversion, direction of
origin in degrees. Use GEO-05 factor_viento with the Sx sector derived in
the exact sensor coordinates using geo05_relieve.sx (300 m, 30 m step,
7 rays, ±15°). A missing or invalid sector returns UNKNOWN rather than
the GEO-05 display fallback multiplier 1. The conditional speed is a
model estimate, not observed wind or validated local downscaling.

The offline adapter checks exact source SHA, station/model identity,
coordinate and hourly-axis checks from RC4, capture chronology, and
a separate station terrain review contract. It does not certify external
terrain derivation or actual forecast publication. The approved terrain
receipt must be independently reviewed after #367/#370 and a station Sx
extraction. No forecast acquisition is invoked, no schedule is changed,
no M2 scores are generated. Future capture adds both WIND_FIELDS to
one new explicit-cycle RC4 request, not a second unrelated wind request.
Do not mutate the existing December 18 pilot or insert retrospective wind.
