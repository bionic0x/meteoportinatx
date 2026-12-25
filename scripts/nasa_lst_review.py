"""Relectura de los ocho VNP21 archivados: ¿sirven los píxeles marcados «cerca de una nube»? Experimental.

No descarga nada de la NASA ni escribe en el archivo. El protocolo, los puntos de comparación y las huellas de los
originales están fijados en docs/datos/geo-obs/nasa-lst-review-20261225.json desde antes de leer ningún píxel.
Las fechas ya se habían usado: es desarrollo, no una prueba inédita, y no cambia el resultado del piloto.
"""
import argparse
import json
import math
import os
import sys
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from statistics import fmean, median
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import nasa_surface_decode as dec
import provider_nasa_surface as pilot
import provider_public_native as public

MANIFEST = pilot.ROOT / "docs/datos/geo-obs/nasa-lst-review-20261225.json"
PROTOCOL = {
    "classes": {"CLEAN": "calidad obligatoria 0, nube 0, L1B 0", "NEAR": "calidad obligatoria 1, nube 2, L1B 0, con LST"},
    "clear_kt": [.70, 1.10], "steady": .08, "cloudy_kt": .40, "high_m": 1500, "max_distance_m": 1200, "match_altitude_m": 300, "min_pairs_per_date": 5,
    "wfj": "píxeles a 1,5 km o menos frente a la temperatura de la nieve medida, interpolada a la hora de la pasada",
    "stations": ("píxel más cercano a cada estación XEMA con sol medido estable; LST menos temperatura del aire de cada dudosa, "
                 "menos la mediana de las limpias de la misma pasada a 300 m de altitud o menos"),
    "usable": {"wfj_min_pixels": 10, "wfj_min_dates": 3, "wfj_abs_median_c": 2.0, "wfj_extra_mae_c": 1.0,
               "stations_min_dates": 3, "stations_abs_shift_c": 2.0}}


def solar_cosine(t, lat, lon):
    """Coseno del ángulo cenital (Spencer 1971), suficiente para un índice de transparencia."""
    g = 2*math.pi*(t.timetuple().tm_yday-1+(t.hour-12)/24)/365
    eq = 229.18*(.000075+.001868*math.cos(g)-.032077*math.sin(g)-.014615*math.cos(2*g)-.040849*math.sin(2*g))
    dec_ = (.006918-.399912*math.cos(g)+.070257*math.sin(g)-.006758*math.cos(2*g)+.000907*math.sin(2*g)
            - .002697*math.cos(3*g)+.00148*math.sin(3*g))
    h = math.radians((t.hour*60+t.minute+eq+4*lon)/4-180)
    return math.sin(math.radians(lat))*math.sin(dec_)+math.cos(math.radians(lat))*math.cos(dec_)*math.cos(h)


def station_points(readings, stations, overpass):
    """Transparencia de tres medias horas alrededor de la pasada y temperatura del aire. Solo lecturas válidas."""
    base = overpass.replace(minute=30 if overpass.minute >= 30 else 0, second=0)
    slots = [base+timedelta(minutes=30*k) for k in (-1, 0, 1)]
    got = {(x["codi_estacio"], x["codi_variable"], x["data_lectura"][:19]): float(x["valor_lectura"])
           for x in readings if x.get("codi_estat") == "V" and x["codi_base"] == "SH"}
    out = []
    for s in stations:
        code, lat, lon = s["codi_estacio"], float(s["latitud"]), float(s["longitud"])
        sun = [got.get((code, "36", f"{t:%Y-%m-%dT%H:%M:%S}")) for t in slots]
        air = got.get((code, "32", f"{base:%Y-%m-%dT%H:%M:%S}"))
        if None in sun or air is None:
            continue
        # XEMA etiqueta el inicio de la media hora: la irradiancia corresponde a su centro.
        kt = [g/(1361*max(.05, solar_cosine(t+timedelta(minutes=15), lat, lon))) for g, t in zip(sun, slots)]
        out.append({"id": code, "lat": lat, "lon": lon, "alt": float(s["altitud"]), "air_c": air,
                    "kt": round(min(kt), 3), "spread": round(max(kt)-min(kt), 3)})
    return out


def points_sha(points):
    return public.sha(public.encode(sorted(points, key=lambda p: p["id"])))


def ask(resource, query):
    url = f"https://analisi.transparenciacatalunya.cat/resource/{resource}.json?"+urlencode(query)
    with urlopen(Request(url, headers={"User-Agent": "MeteoPortinatx research, bounded public access"}), timeout=60) as r:
        return json.loads(r.read(4_000_000))


def readings_at(overpass, get=ask):
    base = overpass.replace(minute=30 if overpass.minute >= 30 else 0, second=0)
    when = ",".join(f"'{base+timedelta(minutes=30*k):%Y-%m-%dT%H:%M:%S}.000'" for k in (-1, 0, 1))
    return get("nzvn-apee", {"$select": "codi_estacio,codi_variable,data_lectura,valor_lectura,codi_estat,codi_base", "$limit": 5000,
                             "$where": f"codi_variable in ('32','36') and data_lectura in ({when})"})


def with_stations(granules, get=ask):
    """Los datos XEMA no se guardan en el repositorio: se piden de nuevo y deben coincidir con la huella congelada."""
    stations, out = get("yqwd-vj5e", {"$limit": 500}), []
    for g in granules:
        points = station_points(readings_at(datetime.fromisoformat(g["overpass_utc"]), get), stations, datetime.fromisoformat(g["overpass_utc"]))
        if points_sha(points) != g["stations_sha256"]:
            raise ValueError("ground readings differ from the frozen ones")
        out.append({**g, "stations": points})
    return out


def klass(qc, lst):
    f = dec.lst_qc(qc)
    if f["data_quality"] == 0 and lst is not None:
        if f["mandatory"] == 0 and f["cloud"] == 0:
            return "CLEAN"
        if f["mandatory"] == 1 and f["cloud"] == 2:
            return "NEAR"
    return {3: "CLOUD"}.get(f["cloud"], "OTHER")


def sample(layers, points, shapes):
    """Clase y LST (°C) del píxel más cercano a cada punto y de todos los píxeles de cada dominio."""
    import numpy as np
    lat, lon = layers["latitude"], layers["longitude"]

    def pixel(r, c):
        value = dec.scaled(layers["LST"][r, c], dec.LST_LAYERS["LST"])
        return [klass(layers["QC"][r, c], value), None if value is None else round(value-273.15, 2)]
    at = {}
    for p in points:
        box = np.argwhere((abs(lat-p["lat"]) < .03) & (abs(lon-p["lon"]) < .04))
        near = min(((dec.distance_m(p["lat"], p["lon"], float(lat[r, c]), float(lon[r, c])), r, c) for r, c in box.tolist()), default=None)
        if near and near[0] <= PROTOCOL["max_distance_m"]:
            at[p["id"]] = pixel(*near[1:])
    inside = {}
    for name, shape in shapes.items():
        south, west, north, east = dec.bounds(shape)
        box = np.argwhere((lat >= south) & (lat <= north) & (lon >= west) & (lon <= east))
        inside[name] = [pixel(r, c) for r, c in box.tolist() if dec.contains(shape, float(lat[r, c]), float(lon[r, c]))]
    return {"stations": at, "domains": inside}


def read_layers(path):
    import h5py
    names, found = ("LST", "QC", "latitude", "longitude"), {}
    with h5py.File(path, "r") as f:
        def visit(full, obj):
            leaf = full.rsplit("/", 1)[-1]
            if isinstance(obj, h5py.Dataset) and leaf in names:
                if leaf in found:
                    raise ValueError("ambiguous layer: "+leaf)
                found[leaf] = obj[()]
        f.visititems(visit)
    if set(found) != set(names):
        raise ValueError("missing layers")
    return found


def spread(values):
    return {"n": len(values), "median": round(median(values), 2), "mae": round(fmean(map(abs, values)), 2)} if values else {"n": 0}


def matched(near, clean):
    """Cada estación dudosa frente a la mediana de las limpias de altitud parecida; sin pareja, no cuenta."""
    out = []
    for alt, value in near:
        peers = [v for a, v in clean if abs(a-alt) <= PROTOCOL["match_altitude_m"]]
        if peers:
            out.append(value-median(peers))
    return out


def coverage_of(domains):
    """Cobertura que exigía el piloto, solo con limpios y admitiendo también los dudosos."""
    cover = {}
    for label, kinds in (("strict", ("CLEAN",)), ("with_near", ("CLEAN", "NEAR"))):
        fractions = {n: {"support": "OK" if len(v) >= pilot.RULE["min_native_pixels"] else "TOO_FEW",
                         "accepted_fraction": sum(k in kinds for k, _ in v)/len(v) if v else None} for n, v in domains.items()}
        c = dec.coverage(fractions, pilot.RULE)
        cover[label] = {k: c[k] for k in ("passed", "stations_covered", "stations_mean_fraction", "reference_fraction")}
    return cover


def analyse(granules, samples):
    """Aplica el protocolo fijado; sin muestra suficiente el veredicto es UNKNOWN."""
    rule = PROTOCOL["usable"]
    wfj, dates = defaultdict(list), defaultdict(set)
    shift, per_date, masks = [], [], defaultdict(Counter)
    coverage, by_date = {}, defaultdict(lambda: defaultdict(list))
    for g, s in zip(granules, samples):
        day = g["overpass_utc"][:10]
        for kind, lst in s["domains"]["weissfluhjoch"]:
            if kind in ("CLEAN", "NEAR"):
                wfj[kind].append(lst-g["wfj_snow_c"])
                dates[kind].add(day)
                by_date[day][kind].append(lst-g["wfj_snow_c"])
        air = defaultdict(list)
        for p in g["stations"]:
            if p["id"] not in s["stations"]:
                continue
            kind, lst = s["stations"][p["id"]]
            low, high = PROTOCOL["clear_kt"]
            clear = low <= p["kt"] <= high and p["spread"] <= PROTOCOL["steady"]
            if clear or p["kt"] < PROTOCOL["cloudy_kt"]:
                masks[("clear" if clear else "cloudy")+("_high" if p["alt"] >= PROTOCOL["high_m"] else "_low")][kind] += 1
            if clear and kind in ("CLEAN", "NEAR"):
                air[kind].append((p["alt"], lst-p["air_c"]))
        pairs = matched(air["NEAR"], air["CLEAN"])
        row = {"date": day, "clean": len(air["CLEAN"]), "near": len(air["NEAR"]), "pairs": len(pairs)}
        if len(pairs) >= PROTOCOL["min_pairs_per_date"]:
            row["shift_c"] = round(median(pairs), 2)
            shift.append(row["shift_c"])
        per_date.append(row)
        coverage[day] = coverage_of(s["domains"])
    a, b = spread(wfj["CLEAN"]), spread(wfj["NEAR"])
    enough = (b["n"] >= rule["wfj_min_pixels"] and len(dates["NEAR"]) >= rule["wfj_min_dates"] and a["n"] > 0
              and len(shift) >= rule["stations_min_dates"])
    checks = None
    if enough:
        checks = {"wfj_median": abs(b["median"]) <= rule["wfj_abs_median_c"], "wfj_mae": b["mae"] <= a["mae"]+rule["wfj_extra_mae_c"],
                  "stations_shift": abs(median(shift)) <= rule["stations_abs_shift_c"]}
    return {"verdict": "UNKNOWN" if not enough else "USABLE_WITH_DECLARED_RULE" if all(checks.values()) else "NOT_USABLE",
            "checks": checks, "wfj": {"CLEAN": a, "NEAR": b, "near_dates": sorted(dates["NEAR"]),
                    "by_date": {d: {k: spread(v) for k, v in sorted(t.items())} for d, t in sorted(by_date.items())}},
            "stations": {"median_shift_c": median(shift) if shift else None, "dates": len(shift), "per_date": per_date},
            "cloud_mask": {k: dict(v) for k, v in sorted(masks.items())}, "coverage": coverage}


def original_path(g):
    return f"{pilot.PREFIX}{g['selection_sha256']}/{g['granule_id']}/{g['name']}"


def review(doc, read, get=ask):
    if doc["protocol"] != PROTOCOL:
        raise ValueError("protocol changed after freezing")
    shapes = pilot.shapes(pilot.load()["selection"])
    granules, samples = with_stations(doc["granules"], get), []
    for g in granules:
        raw = read(original_path(g))
        if public.sha(raw) != g["sha256"]:
            raise ValueError("archived original differs")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/g["name"]
            path.write_bytes(raw)
            samples.append(sample(read_layers(path), g["stations"], shapes))
    return analyse(granules, samples), granules, samples


def freeze(manifests, receipts, readings, stations, wfj):
    """Puntos y huellas de las ocho pasadas: solo metadatos ya publicados y medidas en tierra."""
    pins = {(r["selection_sha256"], e["nominal_date"]): e["originals_sha256"][0] for r in receipts for e in r["evaluated"]}
    snow = {t-timedelta(hours=1): v["TSS"] for t, v in wfj if v["TSS"] is not None}
    granules = []
    for doc in manifests:
        rows = doc["selection"]["dates"]
        for row in rows if isinstance(rows, list) else rows["LST"]:
            g = row["granules"]["VNP21"]
            t = datetime.fromisoformat(g["temporal_extent"]["BeginningDateTime"][:19])+timedelta(minutes=3)
            a = t.replace(minute=30 if t.minute >= 30 else 0)
            w = (t-a)/timedelta(minutes=30)
            granules.append({"overpass_utc": t.isoformat(), "granule_id": g["granule_id"], "name": g["name"],
                "selection_sha256": doc["selection_sha256"], "sha256": pins[doc["selection_sha256"], row["nominal_date"]],
                "wfj_snow_c": round((1-w)*snow[a]+w*snow[a+timedelta(minutes=30)]-273.15, 2),
                "stations_sha256": points_sha(station_points(readings, stations, t))})
    return {"schema": "nasa-lst-review/1", "protocol": PROTOCOL, "granules": granules,
            "attribution": "Meteocat, XEMA; WSL/SLF WFJ_MOD v7, DOI 10.16904/1.7 (ODbL/DbCL)"}


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    if not pilot.context_ok(os.environ) or os.environ.get("EARTHDATA_TOKEN"):
        raise PermissionError("trusted release push without NASA credential required")
    from archive_store import GDriveStore
    with tempfile.TemporaryDirectory() as state:
        result, granules, samples = review(json.loads(MANIFEST.read_bytes()), GDriveStore(state_dir=state).get)
    print("RESULT", json.dumps(result, ensure_ascii=False))
    for g, s in zip(granules, samples):
        print("WFJ", g["overpass_utc"], g["wfj_snow_c"], json.dumps(s["domains"]["weissfluhjoch"]))
        # Diferencia con el aire, no la lectura XEMA original.
        print("STATIONS", g["overpass_utc"], json.dumps([[p["id"], round(p["alt"]), p["kt"], k, None if t is None else round(t-p["air_c"], 1)]
                                                         for p in g["stations"] if p["id"] in s["stations"] for k, t in [s["stations"][p["id"]]]]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
