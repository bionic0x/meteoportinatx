# Backend 0.5.1: Render Free and real persistence

**Language / Idioma:** [Español](BACKEND-PERSISTENTE.md) · English

## Deployed status

The public `meteoportinatx-backend-free` service uses Python's standard library on **Render Free** (Frankfurt), without a paid disk or database. Its HTTP API listens on the port assigned by Render and exposes `/healthz`, `/v1/status`, `/v1/{domain}/api/{part}.json` and `/v1/forensics/summary` as read routes. `POST` returns 405.

**It is neither persistent nor continuous.** Render Free can sleep, restart or discard local storage. Consequently, `state.json`, original cycles, SQLite and the SHA-256 chain are **temporary**. The configured Portinatx (300 seconds) and Pyrenees (10,800 seconds) intervals are *best-effort intentions* only while the process is active, not an SLA or warning system.

## Safe integration

The server declares `X-Meteo-Freshness` and `X-Meteo-Snapshot` and exposes both headers by CORS exclusively to the GitHub Pages origin (and two local development origins). The website downloads **all** parts of each domain from the same snapshot; if any part is missing, stale, has a different identifier or connection fails, it loads **all** parts from GitHub Pages. Generations and sources are not mixed.

The public `portinatx/core` projection uses an explicit allowlist, including subfields for institutional warnings, sources, channels and governance. Owner-written evidence is not exported; new schema changes are denied by default. Observations and forecasts are labelled as the project's own estimates and never as official warnings.

## Forensics and verification

Full weather data remain in the engine's private paths. SQLite stores metadata and links `core` hashes by domain; the `verify` command checks chain consistency and the latest public `core` if present. **This is neither an external signature nor a tamper-proof log**: anyone who can alter the database can also recalculate the chain. On Render Free it does not survive suspensions either. Accumulated forensic learning needs external storage and backups, which are not configured.

## Operation

```bash
python src/nowcast_backend.py serve --port 10000
python src/nowcast_backend.py status
python src/nowcast_backend.py verify
```

Check `/healthz`, `/v1/status` and exposure of CORS headers. In GitHub Actions, configure `METEO_BACKEND_URL` only with the public HTTPS Render origin and run Pages publication; the interface retains the static fallback.

### Deployment parity (#18)

`/healthz` reports `version` and `commit`. The commit comes from `RENDER_GIT_COMMIT`, which Render's documentation says is set on every deploy (an assumption until seen after the first redeploy); if it is missing or is not a git hash it is `null` (never invented). No other environment variable is exposed.

`scripts/check_backend_parity.py` (daily workflow `backend-parity.yml`, with full history `fetch-depth: 0`) fails if:

1. `version` does not match `components.public_api` in `RELEASE_STATUS.json`, or
2. the deployed commit is neither equal to nor later than (`git merge-base --is-ancestor`) the last `main` commit that touched the code the backend runs: `src/*.py`, `src/*.json`, `permisos/*.json` (read by the backend at run time) and `render.yaml`. All Python and data in `src/` are included, rather than the exact import closure, so that a new module is not missed; HTML/JS is published by Pages.

If `/healthz` reports no commit, the result is **"commit desconocido: redespliega Render"** (unknown commit: redeploy Render) and it counts as a failure: without a commit it cannot be ruled out that Render is behind (UNKNOWN is not "up to date"). The same applies if the commit is not in the local history.

**Manual step for the owner:** with `autoDeployTrigger: off`, after every change to those paths Render must be redeployed by hand from `main` (Render dashboard → *Manual Deploy* → *Deploy latest commit*) and the `Backend deployment parity` workflow re-run. The first redeploy after this change is what makes `commit` appear in `/healthz`.

## Limitations

- No persistence, strong freshness guarantees or uninterrupted cron.
- Historical DANA data are not automatically recovered on Render Free.
- Synthetic tests do not replace validation with live weather sources.
- AI models and their products require checks of freshness, availability and provenance.
- Always consult AEMET / Civil Protection and official mountain services for safety decisions.
