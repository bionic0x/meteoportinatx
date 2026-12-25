"""Copia el prototipo vNext a una carpeta autocontenida para enseñarlo. No despliega ni publica nada.

Sin opciones: el mapa con datos inventados. Con `--mapa <URL o carpeta>`: el mapa con una copia recortada de lo publicado por el
motor del Pirineo. Con `--hoy <URL o carpeta>`: la pantalla «Hoy» con una copia recortada de
`core.json` y `series.json` publicados por el motor del Pirineo; la página enseña su antigüedad.
"""
import argparse
import json
import math
import shutil
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "lab/vnext"
PUBLISHED = "https://bionic0x.github.io/meteoportinatx/pirineo/api/"
CORE = ("issued", "pois", "modelos", "modelos_esperados", "modelo_nombre", "obs", "avisos", "avisos_cobertura", "atribuciones", "fuentes_edad_min", "enlaces")
HOUR = ("t", "cota_copo_m", "cota_cuajado_m", "cota_acum_m", "cota_estado", "cota_condicion", "capa_calida", "riesgo_engelante_estado")
TODAY = ("estilo.css", "textos.js", "estado.js", "reales.js", "hoy.js", "hoy-comun.js", "hoy-real.js")
# La página publicada solo puede hablar con su propia web: ni terceros ni código incrustado
POLICY = "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'"
STATION = ("id", "red", "nombre", "lat", "lon", "alt", "t", "T", "viento")


def page(source, target, about, *changes):
    text = source.read_text(encoding="utf-8")
    changes += (("../../src/public_fetch.js", "public_fetch.js"),)
    if about:
        changes += (("</title>", f'</title>\n<meta name="claude:search" content="{about}">'),)
    for old, new in changes:
        if text.count(old) != 1:
            raise SystemExit(f"no encontrado una sola vez en {source.name}: {old}")
        text = text.replace(old, new)
    target.write_text(text, encoding="utf-8")


EXAMPLE = ("Prototipo de consola meteorológica del Pirineo oriental con el mapa como eje: capas, línea de tiempo, inspector y "
           "corte del terreno. En el móvil abre con una respuesta breve. Relieve real y datos meteorológicos inventados.")


def build(out, about=EXAMPLE, *changes):
    shutil.copytree(LAB, out, ignore=shutil.ignore_patterns("README*.md", "hoy.html", "hoy-real.js"))
    page(LAB / "index.html", out / "index.html", about, ("../terrain/data/dem/", "dem/"), *changes)
    box = json.loads((LAB / "datos/api/core.json").read_text(encoding="utf-8"))["box"]
    for zoom in (8, 9, 10):                                 # solo las teselas del 3D que tocan el recuadro
        side = 2 ** zoom
        cols = [int((lon + 180) / 360 * side) for lon in (box["lon_w"], box["lon_e"])]
        rows = [int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * side) for lat in (box["lat_n"], box["lat_s"])]
        for x in range(cols[0], cols[1] + 1):
            (out / f"dem/{zoom}/{x}").mkdir(parents=True)
            for y in range(rows[0], rows[1] + 1):
                shutil.copy(ROOT / f"lab/terrain/data/dem/{zoom}/{x}/{y}.png", out / f"dem/{zoom}/{x}")


def read(base, name):
    if base.startswith("https://"):
        with urllib.request.urlopen(base.rstrip("/") + f"/{name}.json", timeout=60) as response:
            return json.load(response)
    return json.loads((Path(base) / f"{name}.json").read_text(encoding="utf-8"))


def published(base, fields=("precipitation", "temperature_2m")):
    """core y series de una sola generación, sin lo que estas pantallas no usan."""
    core, series = read(base, "core"), read(base, "series")
    starts = {rows[0]["t"] for rows in core["perfil"].values() if rows} | {s["time"][0] for s in series.values() if s["time"]}
    if len(starts) != 1:
        raise SystemExit(f"core y series son de generaciones distintas: {sorted(starts)}")
    small = {key: core[key] for key in CORE if key in core}
    small["perfil"] = {name: [{key: row[key] for key in HOUR if key in row} for row in rows] for name, rows in core["perfil"].items()}
    # Solo las estaciones que la pantalla puede enseñar (mismo criterio que lab/vnext/reales.js, con holgura)
    near = [o for o in core["obs"] if any(math.hypot((o["lat"] - p["lat"]) * 111.2, (o["lon"] - p["lon"]) * 82) <= 3.5 for p in core["pois"])]
    small["obs"] = [{key: o.get(key) for key in STATION} for o in near if o.get("red") != "Meteociel"]
    small["puntos"] = [{"id": p["id"], "vertiente": p.get("vertiente"), "cotas": {"perfil": p["cotas"].get("perfil")}, "modelos": {
        model: {"racha24": row.get("racha24"), "coverage": {"wind_gusts_10m:0-24h": row.get("coverage", {}).get("wind_gusts_10m:0-24h")}}
        for model, row in p["modelos"].items()}} for p in core.get("puntos", [])]
    rain = {pid: {"time": s["time"], "m": {model: {key: row[key] for key in fields if key in row} for model, row in s["m"].items()
                                           if "precipitation" in row}} for pid, s in series.items()}
    return small, rain


def save(folder, **parts):
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in parts.items():
        (folder / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def build_map(out, base):
    small, series = published(base, ("precipitation", "temperature_2m", "wind_gusts_10m", "wind_direction_10m"))
    grid = read(base, "grid")
    build(out, "Mapa del Pirineo oriental con una copia de datos reales de un cálculo experimental, que no se actualiza sola. "
          "Precipitación, rachas, cota de nieve, estaciones y avisos oficiales, y lo que el motor no publica.",
          ('name="vnext-modo" content="ejemplo"', 'name="vnext-modo" content="reales"'), (PUBLISHED, "datos/reales/"))
    grid["fields"] = {key: grid["fields"][key] for key in ("precipitation", "temperature_2m", "wind_gusts_10m")}
    for name in ("api/core.json", "api/grid.json", "extras.json"):           # la copia real no lleva los datos inventados
        (out / "datos" / name).unlink()
    save(out / "datos/reales", core=small, series=series, grid=grid)


def copy_today(out):
    for name in TODAY:
        shutil.copy(LAB / name, out)
    shutil.copytree(LAB / "tipos", out / "tipos")


def stage_today(out):
    """«Hoy» para la web pública, en /pirineo/hoy/: lee los datos publicados junto a la consola y no enlaza al mapa."""
    out.mkdir()
    copy_today(out)
    shutil.copy(ROOT / "src/public_fetch.js", out)
    page(LAB / "hoy.html", out / "index.html", None, (PUBLISHED, "../api/"), ('content="index.html?reales"', 'content=""'),
         ('<meta name="robots"', f'<meta http-equiv="Content-Security-Policy" content="{POLICY}">\n<meta name="robots"'))


def build_today(out, base):
    small, rain = published(base)
    save(out / "datos", core=small, series=rain)
    copy_today(out)
    page(LAB / "hoy.html", out / "index.html",
         "Respuesta breve para un punto del Pirineo oriental: si el modelo da nieve, avisos oficiales, cota de nieve y lo medido. "
         "Prototipo con una copia de datos reales que no se actualiza sola.", (PUBLISHED, "datos/"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--hoy", nargs="?", const=PUBLISHED, metavar="URL|CARPETA")
    parser.add_argument("--mapa", nargs="?", const=PUBLISHED, metavar="URL|CARPETA")
    args = parser.parse_args()
    if args.hoy and args.mapa:
        parser.error("--hoy y --mapa son copias distintas")
    folder = args.out.resolve()
    if folder.exists():
        raise SystemExit(f"ya existe: {folder}")
    if args.hoy:
        build_today(folder, args.hoy)
    elif args.mapa:
        build_map(folder, args.mapa)
    else:
        build(folder)
    shutil.copy(ROOT / "src/public_fetch.js", folder)
