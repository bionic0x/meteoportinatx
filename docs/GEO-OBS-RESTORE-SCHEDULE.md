# Private periodic restore scheduling / Restauración periódica privada

Trusted-host only. No public GitHub Actions, no new credentials, no change to the original archive. First install the two genuine historical receipts as unmodified bytes in the private history directory, using filenames `restore-*.json` in chronological order. Verify their canonical chain with the existing scientific preflight. Do not copy the files into the public repo. Private history directory mode 0700, credential environment configured by the existing authorized operator. Do not reuse the old unlocked cron.

The new adapter shares the preflight lock, validates the entire history and exact pinned inventory before any readback, suppresses new attempts less than 24h apart, and schedules the next healthy readback after 7 days. A failed attempt can be retried after 24h. It uses the original five-object read-only drill. A local fixture is not scheduled execution evidence.

Example daily cron (install only after the combined research source is certified and replace paths/sha with real trusted-host values):

```cron
37 4 * * * /private/venv/bin/python /trusted/checkout/scripts/geo_obs_restore_scheduled.py --sha FULL_CERTIFIED_SHA --history /private/geo-obs-restore-history >> /private/restore-scheduler.log 2>&1
```

The daily trigger evaluates whether the weekly readback is due; it does not fetch five ZIPs every day. Retain the exact source SHA and environment on the trusted host. Monitor nonzero exits, missing/late runs and the actual new receipt chain; do not infer successful scheduling from installing a cron entry. Back up private receipt history using the existing authorized archive process. No scheduler installed by this change. The manual two-restore PASS does not promote GEO-OBS physical or operational readiness.
