# Recorded evidence receipts

[Español](RECEIPTS.md) · **English** · [Index](INDEX.en.md)

> Reviewed cutoff 2026-12-21. Recorded evidence is not a live check, calibration or automatic promotion.

## pages_072

[Run 50694502731](https://github.com/bionic0x/meteoportinatx/actions/runs/50694502731) · push · attempt 1 · success

Commit: ad1fc1009f1561ef16279a3200d123de96227e20 · workflow: 413245405

Original ZIP read and matched against GitHub and Drive checksum. Does not establish recurrent restoration or live parity.

Artifact: 17394367299 · 1997826 B · SHA-256: a03733fa8c8f2aa6ae30393ebff00a605b0809c521cbb700d9131e51e2f5e2f3

Source manifest: 1800 entries; SHA-256: 012bda2671a648939853560c76975b8def8bf25eb908193fa753b7db5dfaa27b

CRC and provider checksum match; independent restore: PASS.

Drive-only restore 2026-12-21: 61 TAR entries; source manifest rehashed.

## snow_20260115

[Run 50692027360](https://github.com/bionic0x/meteoportinatx/actions/runs/50692027360) · push · attempt 1 · success

Commit: 45a5391e7f68abe39e2404119d868705cb72f2d2 · workflow: 461511320

Results and hashes reported by the original job log; native products were not independently rehashed. One scene and unequal supports; no calibration, regional coverage or operational cadence.

Scene date: 2026-01-15

| Product | ROI pixels | Valid | Snow pixels | Snow / valid | Albedo n | Median |
|---|---|---|---|---|---|---|
| VNP10A1 | 29880 | 26518 | 17097 | 64.47% | — | UNKNOWN |
| MOD10A1 | 19128 | 0 | 0 | UNKNOWN | 0 | UNKNOWN |
| MYD10A1 | 19128 | 1366 | 1208 | 88.43% | 1162 | 0.20 |

Native identities and hashes from job log:

- VNP10A1.A2026015.h18v04.002.2026016093954.h5 · SHA-256: ec291c458f37aee32a04bdfa312199e9883d73371c5b27062909be29ee9fa44f
- MOD10A1.A2026015.h18v04.061.2026017032245.hdf · SHA-256: 27b7dbdb9973d838f9dc946c3d5f14b1fe8f7625e808a6df3df8b4bfa7a4b125
- MYD10A1.A2026015.h18v04.061.2026017031435.hdf · SHA-256: 543c993c021f690233255f5192d49efe335ea701682e66001768ee1968052c33

Zero valid pixels means UNKNOWN, not snow absence.

## alp_nexus_20261221

[Run 50700031616](https://github.com/bionic0x/meteoportinatx/actions/runs/50700031616) · pull_request · attempt 1 · success

Commit: b7da67905b6e7f111ad28755273c73f534eaad70 · workflow: 457684881

Replay of frozen NWP captures, ZIP and four members rehashed, copy checked against Drive. Experimental vertical interpolation; no instrumental validation, actual production, opening probability or current conditions.

Artifact: 17395803524 · 295349 B · SHA-256: 584c42c9b20420f459e122af779437ed45b117e084daa2731f478052358dbfc4

Support: 240 hours; 3 profile models; 2 ensemble groups; 4 profile-audit records.

UTC: 2026-12-21T01:00:00+00:00 → 2026-12-31T00:00:00+00:00

Vertical step: 50 m; maximum gap: 1500 m; recovered files: 17.

Calibrated: false; actual production and opening probability: UNKNOWN.

Verified member hashes:

- forecast.json · 919435 B · SHA-256: d899167e12179307130b19e952da71670f05186f490373197bf127975090b9d9
- microclimate.json · 2131861 B · SHA-256: 37d57ceb0ad928a6c320c5c1d5c4f76b0e489b0e99e4f2b0dbb29b7f7318ff7c
- profile-audit.json · 32464 B · SHA-256: 66b4832f2247b849db6f9c534cb797bf213f85ec7dac4244a66937b85d34231a
- recovery.json · 204 B · SHA-256: e032d1b675478741c936f0801b14be725f8bf7db89fb85291c9ea2dda103863a

## portal_pages_20261221

[Run 50701453693](https://github.com/bionic0x/meteoportinatx/actions/runs/50701453693) · push · attempt 1 · success

Commit: 6667e3ce4670b3626c5918526b70524650fd1bd5 · workflow: 413245405

Pages PASS; original ZIP rehashed and matched against Drive, 65 TAR entries with ES/EN portal present. No independent HTTP probe or recurrent restoration.

Artifact: 17397306051 · 1978806 B · SHA-256: 6b6272140d1ba31a75ecb046d700df098cd6e5cb5ab502fd4c0ffe061f667fbc

Source manifest: 1822 entries; SHA-256: 478f15afacd8d492cc3e6d2bcddb6b6bea5dd0ae7f1264924ffd17347d189ab4

CRC and provider checksum match; independent restore: NOT_ESTABLISHED.

## a1_restore_20261221_0046

[Run 50702875692](https://github.com/bionic0x/meteoportinatx/actions/runs/50702875692) · schedule · attempt 1 · success

Commit: 6667e3ce4670b3626c5918526b70524650fd1bd5 · workflow: 458506705

Scheduled A1 Drive restore, as reported by original job log. Evolving inventory; not a 24-hour same-inventory restore or calibration proof.

Job: 156456045700 · UTC: 2026-12-21T00:46:25.644947+00:00

Drive-only: 226 files / 5 packages; pending: 0.

Manifest SHA-256: 306a6a00705f8536f5a057de9eb280003c76c733e23f88e007495945258f223b

Campaign receipt: false; system-wide durability: NOT_ESTABLISHED.

## a1_restore_20261221_0625

[Run 50742555555](https://github.com/bionic0x/meteoportinatx/actions/runs/50742555555) · schedule · attempt 1 · success

Commit: 6667e3ce4670b3626c5918526b70524650fd1bd5 · workflow: 458506705

Second A1 cycle, different inventory. Remote readback reported by log; no campaign receipt or verified system-wide restoration.

Job: 156581597707 · UTC: 2026-12-21T06:25:53.638934+00:00

Drive-only: 253 files / 5 packages; pending: 0.

Manifest SHA-256: 5cbef1d943426fb12d7ee794637b81a4c6ee9a9fca68e735f78fb3b8d9030633

Campaign receipt: false; system-wide durability: NOT_ESTABLISHED.

## sat_cycle_20261221_0227

[Run 50714212683](https://github.com/bionic0x/meteoportinatx/actions/runs/50714212683) · schedule · attempt 1 · success

Commit: 6667e3ce4670b3626c5918526b70524650fd1bd5 · workflow: 461838505

LI/FCI FRESH cycle with cache reuse and private archive verification reported by log. Requested cadence, not sustained interval or physical validation. Hashes not independently recomputed.

Job: 156491462231 · UTC: 2026-12-21T02:27:19.440960+00:00

FRESH; cache hit; FCI requested: 30 min; paired; alignment (log): -35.

Prior SHA-256: afeaa886d82e9f4b40cf91507df650647a2594c1f3281114c1d90953be4b8910

Checkpoint SHA-256: 0d6b6c2b20b326856ec13b454c9086aeebceb4a0f4b1a8a3e276cc1e5c0a3289

Private archive verified in log; continuous coverage: NOT_ESTABLISHED.
