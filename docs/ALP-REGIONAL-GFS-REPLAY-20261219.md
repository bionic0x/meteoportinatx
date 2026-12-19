# ALP · common-cutoff AROME/ICON/GFS replay

19 December 2026. Independent local replay of private immutable inputs:
regional ZIP 17232229862 (42586 bytes, SHA-256
151cd8b214ea43cb047f315517594a8c527162187bd5a87b358f37663338d79f),
ALP run manifest 4cf014810dd45d1068c072a03a2af63c055803d03f69ab3c003b9bf6a2faad4a
(11008 bytes), GFS seamless profile object
e9f6fbe4d5102ce545d9e332ca98af6285efb6e0e40432db24bf24adc897e7b0
(120156 bytes). All three hashes verified locally, ZIP CRC valid,
regional response hashes checked, GFS object identity matches manifest.
GFS is seamless, not a pure GFS025 single-run. Its frozen 06Z
initialization is metadata-verified, downloaded 18 Dec 12:21:07Z;
ICON/AROME requested 09Z, downloaded 13:55–13:56Z, unattested cycles.
Comparison is at the later acquisition cutoff, NOT equal lead time
or same cycle. Different grid heights. No archive retrospective
replacement, no new meteorological acquisition.

Three shared requested locations only (Masella, La Molina, Font-Romeu);
Arcalís excluded because absent from the GFS archive. 67 common future
labels, 18 Dec 14Z–21 Dec 08Z, 20 altitude bands 1600–2550m. Same
interpolation/psychrometric rules and MAX_GAP 1500m.

| Site | ICON | AROME | GFS | Expected |
|---|---:|---:|---:|---:|
| Masella | 468 | 893 | 1340 | 1340 |
| La Molina | 390 | 705 | 1340 | 1340 |
| Font-Romeu | 442 | 846 | 1072 | 1340 |
| Total | 1300 | 2444 | 3752 | 4020 |

Coverage pattern in order ICON/AROME/GFS (1=known,0=unknown):
001=1402,011=1076,111=1274,000=174,010=68,110=26.
Union 3846/4020, incremental regional availability over GFS 94/4020,
all three 1274/4020. On triple-valid samples, mean absolute Tw
difference ICON minus GFS 1.050742 C, AROME minus GFS 1.052123 C;
signed means +0.756909 and +0.636552 C. Not observational errors.

Four consecutive hourly samples at or below threshold, all four
required to classify either cold or noncold. Overlapping starts,
not independent episodes or measured subhourly continuity.

| Metric | -2 C | -4 C |
|---|---:|---:|
| Expected starts | 3840 | 3840 |
| All three evaluable | 1127 | 1127 |
| All three cold | 315 | 102 |
| GFS cold (including regional unknown) | 2479 | 1550 |
| At least one model evaluable | 3672 | 3672 |
| Regional evaluable when GFS unknown | 88 | 88 |

No weights or probabilities inferred from these counts. No observations
matched, no forecast skill or automatic snowmaking decisions. Manual
main-only replay restores existing private sources; PR tests offline.
Local calculation uses the same interpolation/psychrometric equations;
remote numerical reproduction pending. No new schedule, paid
services, secret changes or operational promotion.
