"""Decodificación acotada de LST (VNP21 v002) y albedo (MCD43A3/A2 v061). Experimental; no valida nada.

Toda ausencia, relleno o QA no admitida es None/UNKNOWN: nunca cero. El contrato de escalas, rellenos y bits, con
sus fuentes y lo que queda sin confirmar, está en docs/GEO-OBS-SUPERFICIE.md. Las reglas son Python puro; numpy,
h5py y pyhdf solo hacen falta para abrir los archivos reales.
"""
import math
import re
from collections import Counter
from datetime import date, timedelta
from statistics import median

EARTH_M = 6371007.181           # radio de la esfera sinusoidal MODIS; se contrasta con el propio archivo
TILE_M = 1111950.519667
GRID = 2400
# nombre: (escala, relleno, mínimo válido, máximo válido); fuente: UMM-Var de CMR
LST_LAYERS = {"LST": (0.02, 0, 7500, 65535), "LST_err": (0.04, 0, 1, 255), "View_angle": (0.5, 255, 0, 180)}
ALBEDO = (0.001, 32767, 0, 32766)
BANDS = tuple(f"Band{i}" for i in range(1, 8))
BROAD = ("vis", "nir", "shortwave")
UNCERTAINTY = "BRDF_Albedo_Uncertainty"


def scaled(raw, spec):
    """Valor físico o None (relleno o fuera del rango válido)."""
    scale, fill, low, high = spec
    raw = int(raw)
    return None if raw == fill or not low <= raw <= high else raw * scale


def lst_qc(raw):
    """Campos de QC de VNP21 (uint16; el bit 0 es el menos significativo)."""
    raw = int(raw)
    if not 0 <= raw <= 65535:
        raise ValueError("QC is not uint16")
    names = ("mandatory", "data_quality", "cloud", "iterations", "opacity", "mmd", "emissivity_accuracy",
             "lst_accuracy")
    return {name: raw >> 2 * i & 3 for i, name in enumerate(names)}


def lst_pixel(lst, err, qc, view, ocean):
    """Admite solo: producido con la mejor calidad, L1B buena, sin nube, tierra, y LST, error y ángulo presentes."""
    flags = lst_qc(qc)
    value, error, angle = (scaled(raw, LST_LAYERS[name]) for raw, name in
                           ((lst, "LST"), (err, "LST_err"), (view, "View_angle")))
    reasons = [name for name, bad in (
        ("LST_FILL_OR_RANGE", value is None), ("LST_ERR_MISSING", error is None),
        ("VIEW_ANGLE_MISSING", angle is None), ("MANDATORY_QA", flags["mandatory"] != 0),
        ("L1B_QUALITY", flags["data_quality"] != 0), ("CLOUD_OR_NEAR_CLOUD", flags["cloud"] != 0),
        ("NOT_LAND", int(ocean) != 0)) if bad]
    ok = not reasons
    return {"state": "ACCEPTED" if ok else "UNKNOWN", "reasons": reasons, "qc": flags,
            "lst_k": value if ok else None, "lst_err_k": error if ok else None, "view_angle_deg": angle}


def albedo_value(raw, mandatory, full_inversion=None):
    """Albedo solo con inversión completa. `full_inversion`: calidad A2 de la misma banda (None en banda ancha)."""
    value = scaled(raw, ALBEDO)
    if value is None:
        return None, "FILL_OR_RANGE"
    if value > 1:
        return None, "ABOVE_ONE"
    if int(mandatory) != 0:
        return None, "MANDATORY_QA"
    if full_inversion is not None and int(full_inversion) not in (0, 1):
        return None, "A2_NOT_FULL_INVERSION"
    return value, None


def valid_days(raw, first_day):
    """Días con observación usada: bit 0 = primer día de la ventana. Cero es relleno: UNKNOWN, no «cero días»."""
    raw = int(raw)
    if not 0 <= raw <= 65535:
        raise ValueError("ValidObs is not uint16")
    return None if raw == 0 else [(first_day + timedelta(i)).isoformat() for i in range(16) if raw >> i & 1]


def albedo_pixel(a3, a2, first_day):
    """a3/a2: valores crudos por nombre de capa. La banda ancha de onda corta decide la admisión del píxel."""
    out, why = {}, {}
    for name in BANDS + BROAD:
        flag = a3["BRDF_Albedo_Band_Mandatory_Quality_" + name]
        full = a2["BRDF_Albedo_Band_Quality_" + name] if name in BANDS else None
        for sky in ("BSA", "WSA"):
            out[f"{sky}_{name}"], reason = albedo_value(a3[f"Albedo_{sky}_{name}"], flag, full)
            if reason:
                why[f"{sky}_{name}"] = reason
    surface = int(a2["BRDF_Albedo_LandWaterType"])
    if surface != 1:
        out = dict.fromkeys(out)
        # 255 es relleno del propio campo: no dice que el píxel sea agua.
        why = dict.fromkeys(out, "LAND_TYPE_FILL" if surface == 255 else "NOT_LAND")
    snow = {0: "SNOW_FREE", 1: "SNOW"}.get(int(a2["Snow_BRDF_Albedo"]), "UNKNOWN")
    zenith = int(a2["BRDF_Albedo_LocalSolarNoon"])
    ok = out["BSA_shortwave"] is not None and out["WSA_shortwave"] is not None
    return {"state": "ACCEPTED" if ok else "UNKNOWN", "albedo": out, "reasons": why, "snow_retrieval": snow,
            "land_water_type": surface,
            "solar_noon_zenith_deg": zenith if zenith <= 90 else None,
            # Mide el muestreo angular de la inversión; no es la incertidumbre del albedo.
            "angular_sampling_index": scaled(a2[UNCERTAINTY], ALBEDO),
            "valid_days": {b: valid_days(a2["BRDF_Albedo_ValidObs_" + b], first_day) for b in BANDS}}


def check_window(begin, end, nominal):
    """La ventana real son 16 días y la fecha del nombre es el noveno."""
    begin, end, nominal = map(date.fromisoformat, (begin, end, nominal))
    if (end - begin).days != 15 or nominal != begin + timedelta(8):
        raise ValueError("not the 16-day window with the nominal date on its ninth day")
    return begin


def odl(text, name):
    """Valor único de un campo de CoreMetadata.0 (bloque OBJECT … VALUE)."""
    found = set(re.findall(rf"OBJECT\s*=\s*{name}\b.*?VALUE\s*=\s*\"?([^\"\n]+?)\"?\s*\n.*?END_OBJECT\s*=\s*{name}\b",
                           text, re.S))
    if len(found) != 1:
        raise ValueError("metadata field missing or ambiguous: " + name)
    return found.pop()


def check_grid(struct, h, v):
    """El archivo debe declarar la malla sinusoidal de 2400×2400 de la tesela pedida."""
    size = [int(x) for x in re.findall(r"\b[XY]Dim=(\d+)", struct)]
    corners = {k: tuple(float(x) for x in re.search(k + r"=\(([-\d.]+),([-\d.]+)\)", struct).groups())
               for k in ("UpperLeftPointMtrs", "LowerRightMtrs")}
    radius = float(re.search(r"ProjParams=\(([\d.]+)", struct).group(1))
    left, top = (h - 18) * TILE_M, (9 - v) * TILE_M
    want = (left, top, left + TILE_M, top - TILE_M)
    if (set(size) != {GRID} or "GCTP_SNSOID" not in struct or abs(radius - EARTH_M) > 0.01
            or max(abs(a - b) for a, b in zip(corners["UpperLeftPointMtrs"] + corners["LowerRightMtrs"], want)) > 1):
        raise ValueError("unexpected sinusoidal grid")


def distance_m(lat1, lon1, lat2, lon2):
    a, b, c, d = map(math.radians, (lat1, lon1, lat2, lon2))
    s = math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2
    return 2 * EARTH_M * math.asin(math.sqrt(s))


def inside(lat, lon, ring):
    """Punto en polígono sobre lat/lon planas; `ring` es una lista cerrada de (lat, lon)."""
    hit = False
    for (y1, x1), (y2, x2) in zip(ring, ring[1:]):
        if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def contains(shape, lat, lon):
    """`shape` es {"ring": [...]} o {"center": [lat, lon], "radius_m": r}."""
    if "ring" in shape:
        return inside(lat, lon, shape["ring"])
    return distance_m(*shape["center"], lat, lon) <= shape["radius_m"]


def bounds(shape):
    """Caja (sur, oeste, norte, este) que contiene el dominio."""
    if "ring" in shape:
        lats, lons = zip(*shape["ring"])
        return min(lats), min(lons), max(lats), max(lons)
    (lat, lon), dy = shape["center"], math.degrees(shape["radius_m"] / EARTH_M) * 1.01
    dx = dy / math.cos(math.radians(lat)) * 1.01
    return lat - dy, lon - dx, lat + dy, lon + dx


def tile_cells(shape, h=18, v=4):
    """Celdas MODIS de 500 m cuyo centro cae en el dominio. Si el dominio se sale de la tesela, falla."""
    cell = TILE_M / GRID
    left, top = (h - 18) * TILE_M, (9 - v) * TILE_M
    south, west, north, east = bounds(shape)
    cells = []
    for r in range(math.floor((top - math.radians(north) * EARTH_M) / cell),
                   math.ceil((top - math.radians(south) * EARTH_M) / cell) + 1):
        y = (top - (r + .5) * cell) / EARTH_M
        scale = EARTH_M * math.cos(y)
        first, last = (math.floor((math.radians(x) * scale - left) / cell) for x in (west, east))
        if not (0 <= r < GRID and 0 <= first <= last < GRID):
            raise ValueError("domain outside the tile")
        cells += [(r, c) for c in range(first, last + 1)
                  if contains(shape, math.degrees(y), math.degrees((left + (c + .5) * cell) / scale))]
    return cells


def spread(values):
    values = [x for x in values if x is not None]
    return {"n": len(values), "min": min(values), "median": median(values), "max": max(values)} if values else None


def summarize(stream, pixels, rule):
    """Resumen de un dominio. El denominador son todos los píxeles nativos, también los de relleno."""
    good = [p for p in pixels if p["state"] == "ACCEPTED"]
    fraction = len(good) / len(pixels) if pixels else None
    enough = len(pixels) >= rule["min_native_pixels"]
    decoded = enough and fraction >= rule["min_fraction"]
    out = {"native_pixels": len(pixels), "accepted_pixels": len(good), "accepted_fraction": fraction,
           "support": "OK" if enough else "TOO_FEW_NATIVE_PIXELS",
           "state": "DECODED" if decoded else "UNKNOWN", "values": None}
    if stream == "LST":
        out["qc_counts"] = {k: {str(a): b for a, b in sorted(Counter(p["qc"][k] for p in pixels).items())}
                            for k in ("mandatory", "data_quality", "cloud", "lst_accuracy")}
        out["rejections"] = dict(sorted(Counter(r for p in pixels for r in p["reasons"]).items()))
        out["view_angle_deg"] = spread([p["view_angle_deg"] for p in pixels])
        if decoded:
            out["values"] = {k: spread([p[k] for p in good]) for k in ("lst_k", "lst_err_k")}
    else:
        out["rejections"] = dict(sorted(Counter(p["reasons"][k] for p in pixels for k in ("WSA_shortwave",)
                                                if k in p["reasons"]).items()))
        # Pasa de una fecha a otra en las mismas celdas: se registra para poder revisar el filtro sin descargar de nuevo.
        out["land_water_type"] = {str(k): n for k, n in sorted(Counter(p["land_water_type"] for p in pixels).items())}
        out["snow_retrieval"] = dict(sorted(Counter(p["snow_retrieval"] for p in pixels).items()))
        out["accepted_by_layer"] = {k: sum(p["albedo"][k] is not None for p in pixels)
                                    for k in (pixels[0]["albedo"] if pixels else ())}
        out["solar_noon_zenith_deg"] = spread([p["solar_noon_zenith_deg"] for p in pixels])
        out["angular_sampling_index"] = spread([p["angular_sampling_index"] for p in pixels])
        out["valid_days_by_band"] = {b: spread([None if p["valid_days"][b] is None else len(p["valid_days"][b])
                                                for p in pixels]) for b in BANDS}
        if decoded:
            out["values"] = {k: spread([p["albedo"][k] for p in good]) for k in ("BSA_shortwave", "WSA_shortwave")}
    return out


def coverage(domains, rule):
    """Regla prefijada; deben cumplirse las tres: referencia, media de estaciones y número de estaciones cubiertas.

    Un dominio con menos píxeles nativos que el mínimo no se ha visto: no entra en la media ni cuenta como cubierto.
    """
    seen = {k: d["accepted_fraction"] for k, d in domains.items() if d["support"] == "OK"}
    ref = seen.pop(rule["reference_domain"], None)
    mean = sum(seen.values()) / len(seen) if seen else None
    covered = sum(x >= rule["min_fraction"] for x in seen.values())
    return {"reference_fraction": ref, "stations_mean_fraction": mean, "stations_covered": covered,
            "stations_seen": len(seen), "stations_not_seen": sorted(set(domains) - set(seen)
                                                                    - {rule["reference_domain"]}),
            "passed": (ref is not None and ref >= rule["min_fraction"] and mean is not None
                       and mean >= rule["min_fraction"] and covered >= rule["min_stations_covered"])}


def check_attrs(name, attrs, spec):
    """Un atributo presente debe coincidir con el contrato; si falta, se dice. Nunca se sustituye en silencio."""
    notes = []
    for key, want in (("scale_factor", spec[0]), ("_FillValue", spec[1]), ("add_offset", 0)):
        got = attrs.get(key)
        if got is None:
            if key != "add_offset":
                notes.append(f"{name}.{key}:ABSENT")
            continue
        got = float(got[0] if hasattr(got, "__len__") else got)
        if not math.isclose(got, want, rel_tol=1e-6, abs_tol=1e-9):
            raise ValueError(f"unexpected {key} in {name}")
    return notes


def decode_lst(path, domains, rule):
    import h5py
    import numpy as np
    names = ("LST", "LST_err", "QC", "View_angle", "oceanpix", "latitude", "longitude")
    with h5py.File(path, "r") as f:
        found = {}

        def visit(full, obj):
            leaf = full.rsplit("/", 1)[-1]
            if isinstance(obj, h5py.Dataset) and leaf in names:
                if leaf in found:
                    raise ValueError("ambiguous layer: " + leaf)
                found[leaf] = obj
        f.visititems(visit)
        if set(found) != set(names):
            raise ValueError("missing layers: " + ",".join(sorted(set(names) - set(found))))
        swath = found["LST"].shape
        if len(swath) != 2 or any(d.shape != swath for d in found.values()):
            raise ValueError("layers do not share the native swath")
        notes = [n for k in LST_LAYERS for n in check_attrs(k, found[k].attrs, LST_LAYERS[k])]
        lat, lon = found["latitude"][()], found["longitude"][()]
        out = {}
        for name, shape in domains.items():
            south, west, north, east = bounds(shape)
            near = np.argwhere((lat >= south) & (lat <= north) & (lon >= west) & (lon <= east))
            pixels = []
            for r, c in near.tolist():
                if contains(shape, float(lat[r, c]), float(lon[r, c])):
                    pixels.append(lst_pixel(*(int(found[k][r, c]) for k in names[:5])))
            out[name] = summarize("LST", pixels, rule)
    return {"domains": out, "coverage": coverage(out, rule), "attribute_notes": notes,
            "time_support": "GRANULE_INTERVAL_ONLY"}


def decode_albedo(path_a3, path_a2, nominal, domains, rule):
    from pyhdf.SD import SD, SDC
    cells = {k: tile_cells(shape) for k, shape in domains.items()}
    a3_layers = [p + n for p in ("Albedo_BSA_", "Albedo_WSA_", "BRDF_Albedo_Band_Mandatory_Quality_")
                 for n in BANDS + BROAD]
    a2_layers = [p + n for p in ("BRDF_Albedo_Band_Quality_", "BRDF_Albedo_ValidObs_") for n in BANDS]
    a2_layers += ["Snow_BRDF_Albedo", "BRDF_Albedo_LandWaterType", "BRDF_Albedo_LocalSolarNoon", UNCERTAINTY]
    raw, notes, windows = {}, [], []
    for path, layers in ((path_a3, a3_layers), (path_a2, a2_layers)):
        f = SD(str(path), SDC.READ)
        try:
            meta = f.attributes()
            check_grid(meta["StructMetadata.0"], 18, 4)
            core = meta["CoreMetadata.0"]
            windows.append(tuple(odl(core, k) for k in ("RANGEBEGINNINGDATE", "RANGEENDINGDATE")))
            for layer in layers:
                sds = f.select(layer)
                if list(sds.info()[2]) != [GRID, GRID]:
                    raise ValueError("unexpected grid shape: " + layer)
                if layer.startswith("Albedo_") or layer == UNCERTAINTY:
                    notes += check_attrs(layer, sds.attributes(), ALBEDO)
                data = sds.get()
                raw[layer] = {k: [int(data[r, c]) for r, c in rc] for k, rc in cells.items()}
                sds.endaccess()
        finally:
            f.end()
    if windows[0] != windows[1]:
        raise ValueError("A3 and A2 windows differ")
    first = check_window(*windows[0], nominal)
    out = {}
    for name, rc in cells.items():
        pixels = []
        for i in range(len(rc)):
            px = {layer: raw[layer][name][i] for layer in raw}
            pixels.append(albedo_pixel(px, px, first))
        out[name] = summarize("ALBEDO", pixels, rule)
    return {"domains": out, "coverage": coverage(out, rule), "attribute_notes": notes,
            "time_support": {"begin": windows[0][0], "end": windows[0][1], "nominal": nominal, "days": 16}}
