#!/usr/bin/env bash
# Optional shadow-only build, no credentials required, isolated from core weather data.
set -euo pipefail
out="$1"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
export SEPI_DATA="$work/sepi"
tile=Copernicus_DSM_COG_10_N42_00_E001_00_DEM
curl --fail --location --retry 1 --max-time 100 "https://copernicus-dem-30m.s3.amazonaws.com/$tile/$tile.tif" --output "$work/$tile.tif"
python scripts/geo05_ax_replay.py --out-dir "$work/replay"
geo="$work/replay/ax-3-domaines.geojson"
python scripts/geo05_ax_relieve.py --entrada "$work/replay/ax-3-domaines-canones.csv" --tile "$work/$tile.tif" --derived-dir "$work/derived" --out-dir "$work/relief"
python scripts/geo05_ax_grafo.py --geojson "$geo" --dem "$work/derived/V3_z.tif" --out "$work/graph.json"
python scripts/geo05_ax_perfiles.py --graph "$work/graph.json" --out "$work/profiles.json"
python scripts/geo05_ax_microclima.py --relief-dir "$work/relief" --out "$work/weather.json"
python scripts/geo05_ax_retencion.py --meteo "$work/weather.json" --out "$work/retention.json"
python scripts/geo05_ax_pistas.py --geojson "$geo" --graph "$work/graph.json" --weather "$work/weather.json" --retention "$work/retention.json" --out "$work/overlay.json"
# A failed or partial independent lift query must not invent lift geometry.
if ! timeout 100 python scripts/geo05_ax_remontes.py --out-dir "$work/lifts"; then rm -rf "$work/lifts"; fi
python scripts/geo05_ax_explorador.py --graph "$work/graph.json" --profiles "$work/profiles.json" --overlay "$work/overlay.json" --geojson "$geo" --lift-dir "$work/lifts" --out "$work/index.html"
python - "$work/index.html" <<'PY'
import json, sys
from datetime import datetime, timezone
from pathlib import Path
s=Path(sys.argv[1]).read_text()
d=json.loads(s.split('<script id="data" type="application/json">',1)[1].split('</script>',1)[0])
assert d["kind"]=="SHADOW" and d["schema"]=="ax-explorer/1"
issued=datetime.fromisoformat(d["issued_utc"])
assert 0 <= (datetime.now(timezone.utc)-issued).total_seconds() <= 14400
assert len(d["pistes"])==109 and len(d["cannons"])==141
PY
mkdir -p "$out"
cp "$work/index.html" "$out/index.html"
