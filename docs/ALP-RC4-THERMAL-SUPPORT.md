# RC4 thermal support — separate common-sample evaluations

Part of #399. Offline enumeration of immutable legacy station pilot
17313290708 (ZIP SHA-256
622fef0e79c65fb56b1129e7e2c320c8e3400b77a3825440ec9218283dad5032).
CRC verified. Candidate temperature records, not scored pairs:

| Model | Lead | raw/fixed | all three |
|---|---|---:|---:|
| IFS025 | 0–24h | 60 | 30 |
| IFS025 | 24–72h | 192 | 96 |
| IFS025 | 72+h | 32 | 16 |
| ICON | 0–24h | 72 | 36 |
| ICON | 24–72h | 24 | 12 |
| Total | | 380 | 190 |

190 complete cases represent 166 unique station/validity targets
(24 shared model targets). Complete-case filtering excludes Das.
First complete interval matures 21 Dec 16Z, last 24 Dec 14Z.
Original observation snapshot has zero V rows. No skill inference.

Pure module coverage() counts supplied candidate records and unique
targets by model/station/lead. It is not a requested-hour denominator:
missing records require a separate request inventory. metrics() accepts
only caller-supplied matched temperature records; computes raw/fixed
on their common support and raw/fixed/vertical on separate common
complete cases, reporting both sample sizes and unique observation
targets. Null metrics if no jointly known sample. Reject duplicate
forecast identities, inconsistent observations at the same target,
non-hourly intervals and non-temperature inputs. No observed Tw.
No external provenance verification or independent event statistics.
Do not compare MAE across unequal supports. Future integration must
validate publication, sensor metadata, maturity, QC and hashes before
passing matched records, and retain requested-hour denominators.
No modification of active matcher, capture, workflows or schedules.
CI pending; tests synthetic. No new provider requests.
