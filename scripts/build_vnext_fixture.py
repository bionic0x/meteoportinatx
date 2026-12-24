"""Relieve real y datos meteorológicos INVENTADOS para el prototipo vNext G2 (#144).

El relieve sale de las teselas versionadas de lab/terrain (Copernicus GLO-30). Todo lo meteorológico es sintético y
determinista: un frente de ejemplo que cruza de noroeste a sureste. `core`, `grid` y `dem` usan la forma de los
contratos publicados; radar, presión, dirección del viento y cota horaria en rejilla van aparte porque el motor no los publica.
Solo lo ejecuta una persona al cambiar el ejemplo: necesita Pillow y numpy, que el producto no usa.
"""
import argparse
import base64
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
TILES = ROOT / "lab/terrain/data/dem/10"
OUT = ROOT / "lab/vnext/datos"
W, E, SOUTH, N = 0.98, 2.32, 42.24, 42.86
Z, SCALE = 10, 2
NOW = datetime(2026, 11, 29, 17, tzinfo=timezone.utc)
RUN = "2026-11-29T06:00:00Z"
STATIONS = {  # id del punto real -> lectura inventada: T, HR, viento, antigüedad en minutos
    "font_romeu": (2.1, 88, 14, 10), "les_angles": (2.6, 90, 9, 20), "puigcerda": (6.4, 71, 11, 10),
    "la_molina": (1.9, 84, 22, 10), "pas_casa": (-1.2, 95, 41, 20), "andorra_vella": (6.8, 66, 6, 10),
    "arcalis": (-2.1, 97, 28, 10), "ax": (8.2, 80, None, 10), "envalira": (-0.4, None, 38, 260)}


def mercator(lat):
    return (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def terrain():
    size = 256 * 2 ** Z
    x0, x1 = (W + 180) / 360 * size, (E + 180) / 360 * size
    y0, y1 = mercator(N) * size, mercator(SOUTH) * size
    tx, ty = range(int(x0 // 256), int(x1 // 256) + 1), range(int(y0 // 256), int(y1 // 256) + 1)
    rows = []
    for y in ty:
        rows.append(np.hstack([np.asarray(Image.open(TILES / str(x) / f"{y}.png").convert("RGB"), float) for x in tx]))
    rgb = np.vstack(rows)
    dem = rgb[..., 0] * 256 + rgb[..., 1] + rgb[..., 2] / 256 - 32768
    ox, oy = tx[0] * 256, ty[0] * 256
    width, height = round(x1 - x0) * SCALE, round(y1 - y0) * SCALE
    image = Image.fromarray(dem.astype("float32"), "F")
    box = (x0 - ox, y0 - oy, x1 - ox, y1 - oy)
    return np.asarray(image.resize((width, height), Image.BICUBIC, box=box), float)


def shade(dem):
    metres = 40075016 * math.cos(math.radians(42.55)) / (256 * 2 ** Z) / SCALE
    gy, gx = np.gradient(dem, metres)
    slope = np.sqrt(gx ** 2 + gy ** 2)
    light = np.zeros_like(dem)
    for azimuth, weight in ((315, .7), (270, .15), (360, .15)):  # luz del noroeste con dos rellenos suaves
        a, h = math.radians(azimuth), math.radians(38)
        norm = np.sqrt(1 + (1.7 * slope) ** 2)
        ray = (math.sin(h) - 1.7 * (gx * math.sin(a) - gy * math.cos(a)) * math.cos(h)) / norm
        light += weight * np.clip(ray, 0, 1)
    stops = np.array([500, 1000, 1500, 2000, 2500, 3100])  # termina en roca, nunca en blanco: el blanco es nieve
    ramp = np.array([[24, 50, 50], [38, 66, 58], [66, 84, 68], [104, 104, 84], [140, 130, 110], [172, 160, 140]], float)
    tint = np.stack([np.interp(dem, stops, ramp[:, i]) for i in range(3)], -1)
    rgb = tint * (0.26 + 1.02 * light[..., None] ** 1.15)
    for every, strength in ((500, .34), (100, .10)):
        distance = np.abs((dem + every / 2) % every - every / 2) / np.maximum(slope * metres, .4)
        line = np.clip(1.15 - distance, 0, 1)[..., None] * strength
        rgb = rgb * (1 - line) + np.array([201, 164, 112]) * line
    return np.clip(rgb, 0, 255).astype("uint8")


def weather(points):
    lats = [round(42.20 + .05 * i, 2) for i in range(15)]
    lons = [round(.95 + .05 * i, 2) for i in range(29)]
    times = [NOW + timedelta(hours=3 * i) for i in range(-2, 16)]
    names = ("temperature_2m", "dew_point_2m", "precipitation", "snowfall", "wind_speed_10m", "wind_gusts_10m",
             "freezing_level_height")
    fields = {n: [] for n in names}
    direction, snow_level, pressure = [], [], []
    elevation = points["elev"](lats, lons)
    for t in times:
        hours = (t - NOW).total_seconds() / 3600
        front = 0.35 + hours * 0.115  # posición del frente de ejemplo, en grados, de noroeste a sureste
        frame = {n: [] for n in names}
        turn, level, slp = [], [], []
        for i, lat in enumerate(lats):
            for j, lon in enumerate(lons):
                z = elevation[i * len(lons) + j]
                along = (lon - 1.0) * .75 - (lat - 42.85) * 1.0
                gap = front - along
                cold = 1 / (1 + math.exp(-gap * 5))
                freezing = 2250 - 1050 * cold + 120 * math.sin(lon * 5)
                north = max(0, (lat - 42.35) / .5)
                rain = 7.5 * math.exp(-((gap - .12) / .30) ** 2) + 2.6 * cold * north * math.exp(-max(0, gap - .5) / .9)
                rain *= .75 + .25 * math.sin(lon * 9 + lat * 13 + hours / 5) + .25 * max(0, (z - 1200) / 1600)
                rain = 0.0 if rain < .15 else round(rain, 1)
                gust = 16 + 52 * math.exp(-((gap - .05) / .4) ** 2) + 18 * cold + max(0, z - 1500) / 60
                temp = (freezing - z) * .0065
                snow_line = freezing - 250
                snowing = z > snow_line - 80
                for n, v in zip(names, (round(temp, 1), round(temp - 1.2 - 3 * (rain == 0), 1), rain,
                                        round(rain * .95, 1) if snowing else 0.0, round(gust * .55, 1), round(gust, 1),
                                        round(freezing))):
                    frame[n].append(v)
                turn.append(round(238 + 92 * cold))
                level.append(round(snow_line / 10) * 10)
                slp.append(round(1006 + 11 * abs(gap) ** .9 * (1 if gap > 0 else .7), 2))
        if hours == 24:  # hueco de ejemplo: a esa hora el modelo no da rachas ni cota
            frame["wind_gusts_10m"] = [None] * len(turn)
            level = [None] * len(turn)
        for n in names:
            fields[n].append(frame[n])
        direction.append(turn)
        snow_level.append(level)
        pressure.append(slp)
    stamp = [t.strftime("%Y-%m-%dT%H:%M") for t in times]
    grid = {"modelo": "meteofrance_arome_france_hd", "lats": lats, "lons": lons, "time": stamp, "paso_h": 3,
            "acumulado": {"campos": ["precipitation", "snowfall"], "semantica": "suma de las horas k..k+2"},
            "elev": elevation, "fields": fields}
    return grid, direction, snow_level, pressure, stamp


def radar():
    """Ecos observados inventados: rejilla de 0,02° en dBZ; la hora 16:30 falta a propósito."""
    rng = np.random.default_rng(144)
    lats, lons = np.arange(42.86, 42.24, -.02), np.arange(.98, 2.32, .02)
    texture = rng.random((len(lats) + 30, len(lons) + 30))
    for _ in range(3):
        texture = (texture + np.roll(texture, 1, 0) + np.roll(texture, 1, 1) + np.roll(texture, -1, 0)) / 4
    texture = (texture - texture.min()) / np.ptp(texture)
    frames = []
    for minute in (10, 20, 40, 50, 60):
        step = minute // 10
        cells = []
        for i, lat in enumerate(lats):
            for j, lon in enumerate(lons):
                gap = .33 + minute * .0019 - ((lon - 1.0) * .75 - (lat - 42.85))
                value = 46 * math.exp(-((gap - .1) / .24) ** 2) * (.35 + 1.15 * texture[i + 12 - step, j + 20 - 2 * step])
                cells.append(int(value // 5 * 5) if value >= 12 else 0)
        frames.append({"t": iso(NOW - timedelta(minutes=60 - minute)), "dbz": cells})
    return {"lat_n": 42.86, "lon_w": .98, "step": .02, "nlat": len(lats), "nlon": len(lons),
            "paso_min": 10, "huecos": ["2026-11-29T16:30:00Z"], "frames": frames,
            "sin_cobertura": [[1.86, 42.40], [2.32, 42.46], [2.32, 42.24], [1.70, 42.24], [1.74, 42.33]]}


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    (OUT / "api").mkdir(parents=True, exist_ok=True)
    dem = terrain()
    Image.fromarray(shade(dem)).save(OUT / "relieve.webp", quality=80, method=6)
    top, bottom = mercator(N), mercator(SOUTH)

    def height(lat, lon):
        y = min(dem.shape[0] - 1, max(0, int((mercator(lat) - top) / (bottom - top) * dem.shape[0])))
        x = min(dem.shape[1] - 1, max(0, int((lon - W) / (E - W) * dem.shape[1])))
        return float(dem[y, x])

    step = .005
    nlat, nlon = round((N - SOUTH) / step) + 1, round((E - W) / step) + 1
    raw = np.array([[max(0, round(height(N - i * step, W + j * step))) for j in range(nlon)] for i in range(nlat)], "<u2")
    dump(OUT / "api/dem.json", {"lat_n": N, "lon_w": W, "step": step, "nlat": nlat, "nlon": nlon,
                                "fuente": "Copernicus GLO-30 (lab/terrain, z10)", "enc": "uint16le_base64",
                                "data": base64.b64encode(raw.tobytes()).decode()})
    grid, direction, level, pressure, stamp = weather(
        {"elev": lambda lats, lons: [round(height(a, b)) for a in lats for b in lons]})
    dump(OUT / "api/grid.json", grid)
    places = json.loads((ROOT / "lab/terrain/data/points.geojson").read_text(encoding="utf-8"))["features"]
    pois, obs, seen = [], [], set()
    for f in places:
        p, (lon, lat) = f["properties"], f["geometry"]["coordinates"]
        if not (W < lon < E and SOUTH < lat < N) or p["nombre"] in seen or p["tipo"] == "estacion_esqui" or "(" in p["nombre"]:
            continue
        seen.add(p["nombre"])
        pois.append({"id": p["id"], "nombre": p["nombre"], "lat": lat, "lon": lon, "tipo": p["tipo"],
                     "alt_dem": round(p["altitud"])})
        if p["id"] in STATIONS:
            temp, humidity, wind, age = STATIONS[p["id"]]
            obs.append({"id": p["id"], "nombre": p["nombre"], "lat": lat, "lon": lon, "alt": round(p["altitud"]),
                        "t": iso(NOW - timedelta(minutes=age)), "edad_min": age, "T": temp, "HR": humidity,
                        "viento": wind, "red": "Estación de ejemplo"})
    missing = set(STATIONS) - {o["id"] for o in obs}
    if missing:
        raise SystemExit(f"estaciones sin punto: {sorted(missing)}")
    dump(OUT / "api/core.json", {
        "ejemplo": True, "issued": iso(NOW), "engine": "ejemplo", "box": {"lat_s": SOUTH, "lat_n": N, "lon_w": W, "lon_e": E},
        "modelo_nombre": {"meteofrance_arome_france_hd": "AROME"}, "modelos": ["meteofrance_arome_france_hd"], "pois": pois, "obs": obs,
        "avisos": [{"pais": "ejemplo", "organismo": "Organismo X (ficticio)", "area": "Zona Norte (ficticia)",
                    "nivel": "naranja", "evento": "Nevadas", "desde": "2026-11-29T18:00:00Z",
                    "hasta": "2026-11-30T12:00:00Z", "emitido": "2026-11-29T10:30:00Z",
                    "contorno": [[1.36, 42.84], [2.30, 42.84], [2.30, 42.63], [2.02, 42.565], [1.72, 42.55], [1.40, 42.63]]}]})
    dump(OUT / "extras.json", {"_nota": "Datos inventados fuera del contrato: el motor del Pirineo aún no publica radar, "
                               "presión, dirección del viento en rejilla, cota de nieve horaria en rejilla ni la hora de la ejecución.",
                               "ejecucion_utc": RUN, "cota": {"time": stamp[2:], "m": level[2:]}, "radar": radar(),
                               "presion": {"time": stamp, "hpa": pressure}, "viento_dir": {"time": stamp, "grados": direction}})
    for f in sorted(OUT.rglob("*.*")):
        print(f.relative_to(ROOT), f.stat().st_size)


if __name__ == "__main__":
    main()
