# Scientific acceptance and restoration handoff

The existing private restore drill is reused, not replaced. This wrapper validates chained receipt digests, exact native inventory, per-file identities and status consistency, UTC spacing (24 h minimum), recency (8 d), and failures. It combines the result with a tracked alpha evidence snapshot from an exact clean research checkout. No tag, deployment, operational or ledger authorization. The current public alpha remains NO_GO. Local fixtures do not establish private Drive restoration. A hash chain is not independent proof of receipt origin.

Run on the already authorized trusted host, not a PR runner. No new credentials, permissions or schedule installed. Example (substitute actual research SHA and private paths):

```sh
python scripts/geo_obs_scientific_preflight.py \
  --sha FULL_RESEARCH_SHA \
  --evidence docs/datos/geo-obs/alpha-evidence-eight-band-20261220.json \
  --history /private/geo-obs-restore-history \
  --out /private/acceptance-$(date -u +%Y%m%dT%H%M%SZ).json \
  --restore
```

Omit --restore for history-only inspection. Use the same host and a single serialized scheduler; the private history lock prevents simultaneous wrapper invocations. Do not mix with unlocked legacy invocations. A failed current readback blocks review. Exit 2 denotes NO_GO. Do not expose private receipts in public Actions. Even after two genuine matching restores and passing evidence gates the output only permits manual review; exact live CI and independent physical validation remain separate. Existing historical receipt at 2026-12-19 22:13:22 UTC does not establish a second restore before 2026-12-20 22:13:22 UTC, and must be imported/verified in the same canonical history before it can count.
