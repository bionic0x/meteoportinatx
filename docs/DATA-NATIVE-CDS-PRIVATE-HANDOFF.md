# One-time private owner handoff

The actual ecCodes run 50911731682 returned DRIVE_LOOKUP / BUNDLE_NOT_VISIBLE. The authenticated CDS import also failed FileNotFoundError. The owner archive exists through another application. Do not broaden OAuth scopes or make it public.

With the SAME existing MeteoPortinatx OAuth client and root configured locally, execute from this checked-out revision:

    python3 scripts/cds_owner_handoff.py --bundle "$HOME/Downloads/ALICE_OWNER_ORIGINALS_COMPLETE.zip" --out "$HOME/Downloads/cds-handoff-receipt.json"

This validates the nine requests, 27 members, original hashes, counts and CRC without network. Only after validation, repeat with --execute using existing local GDRIVE_* environment (never put secrets in command history, chat or repository). If the ZIP is not locally present, retrieve the existing verified owner ZIP from the approved Drive folder, not CDS. If the original is not visible to this OAuth application, create one separately named handoff copy under the same approved root and verify its bytes through that same client. If a visible existing file differs, fail rather than overwrite or select a different file. Do not use a different OAuth application. The original owner archive remains untouched. A local handoff receipt does not prove CI access; the subsequent private ecCodes and reconcile jobs must independently verify it. No operational promotion.

The two readers now select the original by name first and the handoff only if the original is not visible. No fallback on corrupt or conflicting original. No new CDS request, no secrets or protections change.
