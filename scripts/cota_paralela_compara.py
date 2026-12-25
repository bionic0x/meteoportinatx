"""Compara la cota de nieve publicada con la calculada en paralelo, a partir de `core.json` archivados. Sin red.

    python scripts/cota_paralela_compara.py CARPETA_O_FICHERO... [--out informe.json]

Admite `core.json` y `core.json.gz` del Pirineo, por ejemplo los de las instantáneas de `archive-gdrive.yml`. Dice en qué
cambian las dos cotas y cuánto se puede afirmar con cada una; **no dice cuál acierta**: para eso hacen falta observaciones.
"""
import argparse
import gzip
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "src")]
import cota_malla_estudio as study  # noqa: E402
import pirineo  # noqa: E402

LEADS = ((0, 24), (24, 48), (48, 72))


def load(paths):
    """Un ciclo por fecha de emisión. Los anteriores al cambio, sin `cota_paralela`, se cuentan aparte."""
    files = [f for p in paths for f in (sorted(p.rglob("core.json*")) if p.is_dir() else [p])]
    cycles, skipped = {}, {"sin_cota_paralela": 0, "otro_dominio": 0}
    for f in files:
        raw = f.read_bytes()
        core = json.loads(gzip.decompress(raw) if f.suffix == ".gz" else raw)
        if "perfil" not in core or "pois" not in core:
            skipped["otro_dominio"] += 1
        elif (core.get("cota_paralela") or {}).get("estado") != "EXPERIMENTAL":
            skipped["sin_cota_paralela"] += 1
        else:
            cycles[core["issued"]] = core
    return [cycles[k] for k in sorted(cycles)], skipped


def instant(text):
    value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def hours_of(column):
    """{instante: fila} de una columna paralela; vacío si no está disponible."""
    if (column or {}).get("estado") != "OK":
        return {}
    start = instant(column["desde"])
    names = [k for k, v in column.items() if isinstance(v, list)]
    return {start + timedelta(hours=i): {k: column[k][i] for k in names} for i in range(column["horas"])}


def phase(hour, altitude):
    """lluvia, nieve o None (no se puede afirmar), con la regla de la pantalla «Hoy»."""
    if hour is None or not study.affirmable(hour, altitude):
        return None
    return "nieve" if study.known(hour, altitude) else "lluvia"


def compare(cycles):
    def empty():
        return {"horas": 0, "hoy": 0, "nueva": 0}
    totals, by_lead, by_point = empty(), {f"{a}-{b} h": empty() for a, b in LEADS}, {}
    changes, ice = {}, {"sur_como_se_publica": 0, "sur_con_superficie_real": 0, "solo_con_superficie_real": 0}
    for core in cycles:
        issued = instant(core["issued"])
        today = {k: {instant(h["t"]): h for h in rows} for k, rows in core["perfil"].items()}
        new = {k: hours_of(core["cota_paralela"]["columnas"].get(k)) for k in ("norte", "aran", "pallars")}
        real_south = hours_of(core["cota_paralela"]["columnas"].get("sur"))
        proposal = {**new, "sur": today.get("sur", {})}                          # la propuesta no toca el sur
        for when, hour in real_south.items():
            shown = bool((today.get("sur", {}).get(when) or {}).get("capa_calida"))
            ice["sur_como_se_publica"] += shown
            ice["sur_con_superficie_real"] += hour["capa_calida"]
            ice["solo_con_superficie_real"] += hour["capa_calida"] and not shown
        altitudes = {p["id"]: p.get("alt_dem") or p.get("alt_ref") for p in core["pois"]}
        for poi in pirineo.POIS:
            altitude, sides = altitudes.get(poi[0]), study.profiles_of(poi)
            if altitude is None:
                continue
            for when in sorted(set().union(*(today.get(k, {}) for k in sides))):
                rows = [[t.get(k, {}).get(when) for k in sides] for t in (today, proposal)]
                if not any((h or {}).get("pr_mm") is not None and h["pr_mm"] >= study.WET_MM for group in rows for h in group):
                    continue
                before, after = (phase(study.lowest([h for h in group if h]) if any(group) else None, altitude) for group in rows)
                lead = (when - issued).total_seconds() / 3600
                bins = [totals, by_point.setdefault(poi[0], empty())] + [by_lead[f"{a}-{b} h"] for a, b in LEADS if a <= max(lead, 0) < b]
                for b in bins:
                    b["horas"] += 1
                    b["hoy"] += before is not None
                    b["nueva"] += after is not None
                key = f"{before or 'no se sabe'} → {after or 'no se sabe'}"
                changes[key] = changes.get(key, 0) + 1
    return {"ciclos": len(cycles), "desde": cycles[0]["issued"] if cycles else None, "hasta": cycles[-1]["issued"] if cycles else None,
            "nota": "horas-punto con precipitación en alguna de las dos columnas; ciclos seguidos repiten horas y no son independientes",
            "afirmables": totals, "por_plazo": by_lead, "cambios": dict(sorted(changes.items(), key=lambda x: -x[1])),
            "capa_calida_en_el_sur": ice, "por_punto": by_point}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("entradas", nargs="+", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    found, skipped = load(args.entradas)
    text = json.dumps({**compare(found), "descartados": skipped}, ensure_ascii=False, indent=1)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)
