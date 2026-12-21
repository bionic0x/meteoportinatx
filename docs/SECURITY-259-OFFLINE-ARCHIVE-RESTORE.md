# #259 offline archive staging contract

The pinned index contains the 23 run references and 11 direct artifact references from the audited 21 December inventory (395,666,211 original bytes). The archive was restored independently from owner-private Drive; no Drive IDs, raw observations, credentials, or signed URLs are included here.

For an owner-provided local archive outside the checkout:

```sh
python scripts/security259_archive_restore.py --artifact 17452084350 --archive-root "$PRIVATE_ARCHIVE_DIR" --out "$RUNNER_TEMP/catalogue.zip"
python scripts/security259_archive_restore.py --run 50473643489 --multipart --archive-root "$PRIVATE_ARCHIVE_DIR" --out "$RUNNER_TEMP/ensemble.zip"
```

The large ensemble ZIP is reconstructed from seven immutable binary chunks using its pinned manifest. Output is staged only after exact size, SHA256 and ZIP CRC verification; existing files are not overwritten. The helper does not fetch GitHub artifacts, access Drive, acquire provider data, extract archives, or authorize secret-bearing jobs.

This is an offline migration adapter for reviewed owner-side replays. The currently deployed workflow download references are not switched by this PR. Automatic cold restore, effective repository permissions, environment rules, CI certification and individual workflow migration remain separate gates under #259.
