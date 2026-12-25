"""Prueba con fechas nuevas de la regla de temperatura VNP21: píxeles «cerca de nube» con cielo claro medido en tierra.

Experimental. Fechas, granules, regla y criterios quedan congelados antes de descargar. Sin `"authorized": true` no se
descarga nada. Se evalúan las doce fechas: ni se para en la primera buena ni se sustituye ninguna. Un fallo de
transporte deja la prueba en UNKNOWN; lo ya archivado se conserva.
"""
import argparse
import contextlib
import json
import os
import tempfile
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import fmean, median, stdev

import geo_obs_satellite_catalogue as sat
import nasa_lst_review as review
import provider_nasa_native as native
import provider_nasa_surface as pilot
import provider_public_native as public

MANIFEST = pilot.ROOT / "docs/datos/geo-obs/nasa-lst-trial-20261225.json"
# Cambiar cualquier fecha, granule, medida en tierra o criterio exige cambiar esta huella en una revisión visible.
SELECTION_SHA256 = "760a024395b6fa3713bd260e1ce8bfe913150e0345966cea59d8f4e7c8d863d4"
USED = ("2014-02-01", "2015-02-01", "2016-02-01", "2017-02-01", "2014-03-08", "2013-03-22", "2015-03-06", "2016-03-10")
HIGH = ("Z3", "Z9", "ZC")
PROTOCOL = {
    "rule": "se admite un píxel dudoso (calidad 1, nube 2, L1B 0, con LST) solo si el suelo mide cielo claro y estable en la pasada",
    "ground_clear": {"kt": [.70, 1.10], "spread": .08},
    "dates": {"n": 12, "min_transparency": .85, "min_gap_days": 8,
              "order": "transparencia mínima de mediodía en los cuatro puntos de nasa_surface_dates.py; febrero a abril de 2012-2017",
              "exclude": "a menos de 8 días de una fecha ya usada o ya elegida, o sin granule que cumpla la regla de catálogo"},
    "max_distance_m": review.PROTOCOL["max_distance_m"], "match_altitude_m": review.PROTOCOL["match_altitude_m"],
    "support": {"wfj_near_pixels": 10, "wfj_near_dates": 3, "wfj_clean_pixels": 10, "pairs_per_date": 5, "station_dates": 6,
                "high_pairs_per_date": 3},
    "limits": {"wfj_abs_median_c": 2.0, "wfj_extra_mae_c": 1.0, "stations_interval_c": 2.0, "high_interval_c": 2.0},
    "high_m": 1500,
    "interval": "t de Student al 90 % de la media de los desplazamientos medianos por fecha; debe caber entero en el límite",
    "verdicts": {"UNKNOWN": "falta muestra en Weissfluhjoch o en las estaciones", "NOT_CONFIRMED": "un límite general falla o el intervalo de montaña queda entero fuera",
                 "PARTIAL": "lo general se cumple, pero desde 1500 m el intervalo no cabe o falta muestra: no vale para montaña", "CONFIRMED": "todo se cumple"},
    "resume": "solo tras un fallo de transporte, con esta misma huella y otra autorización del titular"}
T95 = {6: 2.015, 7: 1.943, 8: 1.895, 9: 1.860, 10: 1.833, 11: 1.812, 12: 1.796}


def load(path=MANIFEST, expected=None):
    doc = json.loads(Path(path).read_bytes(), object_pairs_hook=sat.unique_object)
    if (doc.get("schema") != "nasa-lst-trial/1" or type(doc.get("authorized")) is not bool
            or pilot.digest(doc["selection"]) != (expected or SELECTION_SHA256) or doc["selection"]["protocol"] != PROTOCOL):
        raise ValueError("frozen trial changed or invalid")
    if doc["authorized"] and not str(doc.get("authorization_reference") or "").strip():
        raise ValueError("authorization needs the owner's reference")
    return doc


@contextlib.contextmanager
def archive_namespace():
    """El transporte y los recibos del piloto cuelgan de su huella; aquí deben colgar de la de esta prueba."""
    before = pilot.SELECTION_SHA256
    pilot.SELECTION_SHA256 = SELECTION_SHA256
    try:
        yield
    finally:
        pilot.SELECTION_SHA256 = before


def candidates(days):
    """Días despejados en tierra, de mejor a peor, separados de los usados y entre sí. No consulta el satélite."""
    rule = PROTOCOL["dates"]
    ranked = sorted((-round(min(v), 4), d) for d, v in days.items() if 2 <= d.month <= 4 and min(v) >= rule["min_transparency"])
    taken, out = [datetime.fromisoformat(d) for d in USED], []
    for _, d in ranked:
        if all(abs((d-t).days) >= rule["min_gap_days"] for t in taken):
            taken.append(d)
            out.append(f"{d:%Y-%m-%d}")
    return out


def wfj_ground(rows, overpass):
    """Transparencia y nieve en Weissfluhjoch. La serie (UTC+1) etiqueta el final de la media hora: su centro es 15 min antes."""
    lat, lon = pilot.WFJ
    middle = {t-timedelta(hours=1, minutes=15): v for t, v in rows}
    near = sorted(t for t in middle if abs(t-overpass) <= timedelta(minutes=45))[:3]
    if len(near) != 3 or any(middle[t]["ISWR"] is None or middle[t]["TSS"] is None for t in near):
        return None
    kt = [middle[t]["ISWR"]/(1361*max(.05, review.solar_cosine(t, lat, lon))) for t in near]
    a = max(t for t in near if t <= overpass)
    w = (overpass-a)/timedelta(minutes=30)
    snow = (1-w)*middle[a]["TSS"]+w*middle[a+timedelta(minutes=30)]["TSS"]-273.15 if w else middle[a]["TSS"]-273.15
    return {"kt": round(min(kt), 3), "spread": round(max(kt)-min(kt), 3), "snow_c": round(snow, 2)}


def is_clear(point):
    low, high = PROTOCOL["ground_clear"]["kt"]
    return low <= point["kt"] <= high and point["spread"] <= PROTOCOL["ground_clear"]["spread"]


def freeze(days, wfj_rows, get=review.ask, fetch=sat.get):
    """Solo catálogo y medidas en tierra: ni valores, ni calidad, ni nubes del satélite."""
    stations, dates, skipped = get("yqwd-vj5e", {"$limit": 500}), [], []
    for day in candidates(days):
        if len(dates) == PROTOCOL["dates"]["n"]:
            break
        try:
            row = pilot.freeze_date("LST", day, fetch)
        except LookupError as exc:
            skipped.append({"date": day, "reason": str(exc)})
            continue
        t = datetime.fromisoformat(row["granules"]["VNP21"]["temporal_extent"]["BeginningDateTime"][:19])+timedelta(minutes=3)
        points = review.station_points(review.readings_at(t, get), stations, t)
        dates.append({**row, "overpass_utc": t.isoformat(), "wfj": wfj_ground(wfj_rows, t),
                      "stations_n": len(points), "stations_clear": sum(map(is_clear, points)),
                      "stations_sha256": review.points_sha(points)})
    if len(dates) != PROTOCOL["dates"]["n"]:
        raise ValueError("not enough new clear dates")
    return {"protocol": PROTOCOL, "collection": pilot.COLLECTIONS["VNP21"], "domains": pilot.domains(), "used_dates": list(USED),
            "skipped": skipped, "dates": dates}


def interval(values):
    """Intervalo t al 90 % de la media por fecha: equivale a dos contrastes unilaterales al 5 %."""
    if not PROTOCOL["support"]["station_dates"] <= len(values) <= max(T95):
        return None
    half = T95[len(values)]*stdev(values)/len(values)**.5
    return [round(fmean(values)-half, 2), round(fmean(values)+half, 2)]


def analyse(dates, samples):
    need, limit = PROTOCOL["support"], PROTOCOL["limits"]
    wfj, near_dates, shifts, high, per_date = defaultdict(list), set(), [], [], []
    for g, s in zip(dates, samples, strict=True):
        day, ground = g["nominal_date"], g["wfj"]
        row = {"date": day, "wfj_clear": bool(ground and is_clear(ground))}
        if row["wfj_clear"]:
            for kind, lst in s["domains"]["weissfluhjoch"]:
                if kind in ("CLEAN", "NEAR"):
                    wfj[kind].append(lst-ground["snow_c"])
                    if kind == "NEAR":
                        near_dates.add(day)
        air, kinds = defaultdict(list), defaultdict(int)
        for p in g["stations"]:
            if p["id"] in s["stations"] and is_clear(p):
                kind, lst = s["stations"][p["id"]]
                if p["alt"] >= PROTOCOL["high_m"]:
                    kinds[kind] += 1
                if kind in ("CLEAN", "NEAR"):
                    air[kind].append((p["alt"], lst-p["air_c"]))
        pairs = review.matched(air["NEAR"], air["CLEAN"])
        top = review.matched([x for x in air["NEAR"] if x[0] >= PROTOCOL["high_m"]], air["CLEAN"])
        row |= {"pairs": len(pairs), "high_pairs": len(top), "high_clear_stations": dict(sorted(kinds.items()))}
        if len(pairs) >= need["pairs_per_date"]:
            row["shift_c"] = round(median(pairs), 2)
            shifts.append(row["shift_c"])
        if len(top) >= need["high_pairs_per_date"]:
            row["high_shift_c"] = round(median(top), 2)
            high.append(row["high_shift_c"])
        clear = {p["id"] for p in g["stations"] if is_clear(p)}
        row["pyrenees_clear"] = clear >= set(HIGH)
        # La cobertura con la regla solo cuenta si el suelo confirma cielo claro en los dos lugares.
        row["coverage"] = review.coverage_of(s["domains"])
        row["covered_with_rule"] = row["coverage"]["with_near"]["passed"] is True and row["pyrenees_clear"] and row["wfj_clear"]
        per_date.append(row)
    clean, near = review.spread(wfj["CLEAN"]), review.spread(wfj["NEAR"])
    band, top_band = interval(shifts), interval(high)

    def fits(values, bound):
        return -bound <= values[0] and values[1] <= bound if values else None
    enough = {"wfj_near_pixels": near["n"] >= need["wfj_near_pixels"], "wfj_near_dates": len(near_dates) >= need["wfj_near_dates"],
              "wfj_clean_pixels": clean["n"] >= need["wfj_clean_pixels"], "station_dates": band is not None}
    checks = {
        "wfj_median": abs(near["median"]) <= limit["wfj_abs_median_c"] if near["n"] else None,
        "wfj_mae": near["mae"] <= clean["mae"]+limit["wfj_extra_mae_c"] if near["n"] and clean["n"] else None,
        "stations_interval": fits(band, limit["stations_interval_c"])}
    mountain = fits(top_band, limit["high_interval_c"])
    outside = top_band is not None and (top_band[0] > limit["high_interval_c"] or top_band[1] < -limit["high_interval_c"])
    verdict = ("UNKNOWN" if not all(enough.values()) else "NOT_CONFIRMED" if not all(checks.values()) or outside
               else "CONFIRMED" if mountain else "PARTIAL")
    return {"verdict": verdict, "support": enough, "checks": {**checks, "high_interval": mountain},
            "wfj": {"CLEAN": clean, "NEAR": near, "near_dates": sorted(near_dates)},
            "stations": {"dates": len(shifts), "mean_shift_c": round(fmean(shifts), 2) if shifts else None, "interval90_c": band},
            "high": {"dates": len(high), "mean_shift_c": round(fmean(high), 2) if high else None, "interval90_c": top_band},
            "coverage": {"strict": sum(r["coverage"]["strict"]["passed"] is True for r in per_date),
                         "with_rule": sum(r["covered_with_rule"] for r in per_date), "of": len(per_date)},
            "per_date": per_date}


def evaluate(selection, get_raw, get=review.ask, reader=review.read_layers, progress=None):
    progress = progress if progress is not None else {}
    # El suelo se comprueba antes de la primera descarga: si Meteocat ha cambiado algo, no se gasta el intento.
    progress["stage"] = "GROUND_READINGS"
    dates, shapes = review.with_stations(selection["dates"], get), pilot.shapes(selection)
    samples, originals = [], []
    for g in dates:
        progress["nominal_date"] = g["nominal_date"]
        entry = g["granules"]["VNP21"]
        raw = get_raw(entry, "VNP21", g["nominal_date"])
        progress["stage"] = "DECODE"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / entry["name"]
            path.write_bytes(raw)
            samples.append(review.sample(reader(path), g["stations"], shapes))
        originals.append(public.sha(raw))
    return {"schema": "nasa-lst-trial-result/1", "selection_sha256": SELECTION_SHA256, "originals_sha256": originals,
            "result": analyse(dates, samples),
            # Diferencia con el aire, no la lectura original de Meteocat.
            "station_differences": [[[p["id"], round(p["alt"]), is_clear(p), k, None if t is None else round(t-p["air_c"], 1)]
                                     for p in g["stations"] if p["id"] in s["stations"] for k, t in [s["stations"][p["id"]]]]
                                    for g, s in zip(dates, samples)],
            "wfj_pixels": [s["domains"]["weissfluhjoch"] for s in samples],
            "attribution": "NASA LP DAAC VNP21 v002; Meteocat, XEMA; WSL/SLF WFJ_MOD v7; límites © OpenStreetMap contributors, ODbL",
            "operational": False, "ledger_eligible": False}


def result_path():
    return pilot.PREFIX + SELECTION_SHA256 + "/lst-trial.json"


def run(mode, doc, store, token="", progress=None, **kw):
    """`acquire` descarga y archiva; `restore` repite todo desde el archivo y exige el mismo recibo byte a byte."""
    if doc["authorized"] is not True:
        raise PermissionError("owner authorization required")
    progress = progress if progress is not None else {}
    fetch, transfer = kw.pop("fetch", sat.get), kw.pop("transfer", native.download)
    with archive_namespace():
        def get_raw(entry, product, day):
            if mode == "restore":
                return pilot.restore_granule(store, entry, product, day)
            return pilot.acquire_granule(store, entry, product, day, token, fetch, transfer, progress)
        report = evaluate(doc["selection"], get_raw, progress=progress, **kw)
        data = public.encode(report)
        progress["stage"] = "RESULT_READBACK"
        if mode == "acquire" and store.stat(result_path()) is None:
            store.put(result_path(), data)
        native.readback(store, result_path(), data)
    return report


def build(args):
    import nasa_surface_dates as chooser
    from geo_obs_wfj_positive import observations, source
    rows = observations(source(args.wfj))[2]
    readings = json.loads(args.readings.read_bytes()) if args.readings else chooser.download()
    days = chooser.daily({k: chooser.transparency(v) for k, v in chooser.series(readings, rows).items()})
    selection = freeze(days, rows)
    args.out.write_bytes(public.encode({"schema": "nasa-lst-trial/1", "authorized": False, "authorization_reference": None,
                                        "frozen_utc": public.iso(datetime.now(timezone.utc)),
                                        "selection_sha256": pilot.digest(selection), "selection": selection}))
    print(pilot.digest(selection))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "gate", "acquire", "restore"))
    parser.add_argument("--out", type=Path)
    parser.add_argument("--wfj", help="freeze: ZIP original fijado de WFJ")
    parser.add_argument("--readings", type=Path, help="freeze: lecturas XEMA ya descargadas")
    args = parser.parse_args(argv)
    if args.mode == "gate":
        print("authorized=" + ("true" if load()["authorized"] is True else "false"))
        return 0
    if not args.out or args.mode == "freeze" and (args.out.exists() or not args.wfj):
        parser.error("--out required; freeze needs a new --out and --wfj")
    if args.mode == "freeze":
        build(args)
        return 0
    progress = {"stage": "AUTHORIZED_CONTEXT_CHECK"}
    try:
        doc, token = load(), os.environ.get("EARTHDATA_TOKEN", "").strip()
        if doc["authorized"] is not True or not pilot.context_ok(os.environ):
            raise PermissionError("owner authorization, release push and archive required")
        if (args.mode == "acquire") != bool(token):
            raise PermissionError("only the acquisition holds the provider credential")
        from archive_store import GDriveStore
        with tempfile.TemporaryDirectory() as state:
            report = {**run(args.mode, doc, GDriveStore(state_dir=state), token, progress), "execution": "COMPLETE"}
    except Exception as exc:
        # Solo tipo y etapa: el mensaje podría llevar rutas del archivo o direcciones firmadas.
        for key in ("reason", "status"):
            if isinstance(exc, native.TransportFailure) and getattr(exc, key) is not None:
                progress[key] = getattr(exc, key)
        report = {"result": {"verdict": "UNKNOWN"}, "execution": "FAILED", "error_type": type(exc).__name__, "diagnostic": progress}
    report["mode"] = args.mode
    args.out.write_bytes(public.encode(report))
    print(json.dumps({"mode": args.mode, "execution": report["execution"], **report["result"]}, ensure_ascii=False))
    return int(report["execution"] != "COMPLETE")


if __name__ == "__main__":
    raise SystemExit(main())
