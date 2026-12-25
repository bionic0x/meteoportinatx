"""Piloto acotado de LST (VNP21) y albedo (MCD43A3/A2) con selección congelada. Experimental, no operativo.

Sin `"authorized": true` en el manifiesto no se descarga nada. Un fallo de transporte detiene la línea en UNKNOWN:
nunca se reintenta ni se pasa a otra fecha; solo la cobertura QA insuficiente permite evaluar la siguiente.
"""
import argparse
import contextlib
import json
import os
import re
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path

import geo_obs_satellite_catalogue as sat
import nasa_surface_decode as dec
import provider_nasa_native as native
import provider_public_native as public

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "docs/datos/geo-obs/nasa-surface-pilot-20261225.json"
# Cambiar cualquier fecha, granule, dominio o umbral exige cambiar también esta huella en una revisión visible.
SELECTION_SHA256 = "d3ef124c80bcc19953a75e9b3955f19680387b28cc1742d746d6b4d3aaef440f"
HOST = "data.lpdaac.earthdatacloud.nasa.gov"
COLLECTIONS = {"VNP21": "C2545314550-LPCLOUD", "MCD43A3": "C2278860820-LPCLOUD", "MCD43A2": "C2343116525-LPCLOUD"}
STREAMS = {"LST": ("VNP21",), "ALBEDO": ("MCD43A3", "MCD43A2")}
# Días despejados a la vez en WFJ y el Pirineo según radiación en tierra (nasa_surface_dates.py), sin consultar el satélite.
DATES = {"LST": ("2014-03-08", "2013-03-22", "2015-03-06", "2016-03-10"),
         "ALBEDO": ("2012-03-08", "2014-03-14", "2015-04-08", "2017-02-20")}
OSM = "docs/datos/innivacion/osm/"
STATIONS = ("masella", "la-molina", "grandvalira", "ordino-arcalis", "pal-arinsal", "font-romeu", "les-angles",
            "formigueres", "porte-puymorens")
WFJ = (46.82962, 9.80934)
RULE = {"min_native_pixels": 4, "min_fraction": 0.5, "min_stations_covered": 6,
        "reference_domain": "weissfluhjoch"}
PREFIX = "providers/nasa/surface/v1/"


def digest(selection):
    return public.sha(public.encode(selection))


def load(path=MANIFEST, expected=None):
    doc = json.loads(Path(path).read_bytes(), object_pairs_hook=sat.unique_object)
    if (doc.get("schema") != "nasa-surface-pilot/2" or type(doc.get("authorized")) is not bool
            or digest(doc["selection"]) != (expected or SELECTION_SHA256)):
        raise ValueError("frozen manifest changed or invalid")
    if doc["authorized"] and not str(doc.get("authorization_reference") or "").strip():
        raise ValueError("authorization needs the owner's reference")
    return doc


def product_name(product, day):
    julian = date.fromisoformat(day).strftime("%Y%j")
    middle, suffix = ((r"\d{4}\.002", r"nc") if product == "VNP21" else (r"h18v04\.061", r"hdf"))
    return re.compile(rf"{product}\.A{julian}\.{middle}\.\d{{13}}\.{suffix}")


def boundary(name):
    """Límite OSM versionado de una estación: un único polígono sin huecos, con su procedencia."""
    raw = (ROOT / OSM / (name + ".geojson")).read_bytes()
    doc = json.loads(raw)
    limits = [f for f in doc["features"] if f["properties"].get("capa") == "limite"]
    if len(limits) != 1 or limits[0]["geometry"]["type"] != "Polygon" or len(limits[0]["geometry"]["coordinates"]) != 1:
        raise ValueError("station boundary missing or ambiguous: " + name)
    ring = [(lat, lon) for lon, lat in limits[0]["geometry"]["coordinates"][0]]
    if ring[0] != ring[-1]:
        raise ValueError("station boundary is not closed: " + name)
    meta = doc["metadata"]
    return ring, {"type": "osm_polygon", "file": OSM + name + ".geojson", "file_sha256": public.sha(raw),
                  "osm_id": limits[0]["properties"]["osm_id"], "osm_name": limits[0]["properties"]["nombre"],
                  "retrieved_utc": meta["consultado_utc"], "attribution": meta["atribucion"],
                  "licence": meta["licencia"]}


def shapes(selection):
    """Geometría de cada dominio; el límite en disco debe ser exactamente el congelado."""
    out = {}
    for name, frozen in selection["domains"].items():
        if frozen["type"] == "disc":
            out[name] = {"center": frozen["center"], "radius_m": frozen["radius_m"]}
            continue
        ring, source = boundary(name)
        if source != frozen:
            raise ValueError("station boundary differs from the frozen one: " + name)
        out[name] = {"ring": ring}
    return out


def domains():
    out = {name: boundary(name)[1] for name in STATIONS}
    out["weissfluhjoch"] = {"type": "disc", "center": list(WFJ), "radius_m": 1500,
                            "source": "scripts/geo_obs_wfj_sno_nocturnal_shadow.py"}
    return out


def freeze_date(stream, day, fetch=sat.get):
    """El único granule diurno del catálogo que cubre todos los dominios ese día; LookupError si no hay exactamente uno."""
    corners = []
    for shape in shapes({"domains": domains()}).values():
        south, west, north, east = dec.bounds(shape)
        corners += [(south, west), (south, east), (north, west), (north, east)]
    lats, lons = zip(*corners)
    row = {"nominal_date": day, "granules": {}}
    for product in STREAMS[stream]:
        box = (min(lons), min(lats), max(lons), max(lats))
        hits, items = public.page(fetch(public.cmr_url("granules", {
            "collection_concept_id": COLLECTIONS[product], "temporal": f"{day}T00:00:00Z,{day}T23:59:59Z",
            "bounding_box": ",".join(map(str, box)), "page_size": public.LIMIT})))
        if hits != len(items):
            raise ValueError("catalogue page incomplete")
        chosen = []
        for item in items:
            umm = item["umm"]
            file = umm["GranuleUR"] + (".nc" if product == "VNP21" else ".hdf")
            rings = [[(p["Latitude"], p["Longitude"]) for p in g["Boundary"]["Points"]] for g in
                     umm["SpatialExtent"]["HorizontalSpatialDomain"]["Geometry"]["GPolygons"]]
            if (product_name(product, day).fullmatch(file) and umm["DataGranule"]["DayNightFlag"] == "Day"
                    and all(any(dec.inside(y, x, r) for r in rings) for y, x in corners)):
                chosen.append((item, file))
        if len(chosen) != 1:
            raise LookupError(f"{product} {day}: {len(chosen)} granules satisfy the frozen rule")
        item, file = chosen[0]
        size = item["umm"]["DataGranule"]["ArchiveAndDistributionInformation"][0]
        row["granules"][product] = {
            "granule_id": item["meta"]["concept-id"], "name": file,
            "temporal_extent": item["umm"]["TemporalExtent"]["RangeDateTime"],
            "catalogue_size": size["Size"], "catalogue_size_unit": size["SizeUnit"]}
    return row


def freeze(fetch=sat.get):
    """Construye la selección solo con metadatos de catálogo: ni se leen valores ni porcentajes de QA o de nube."""
    return {"collections": COLLECTIONS, "domains": domains(), "rule": RULE,
            "dates": {stream: [freeze_date(stream, day, fetch) for day in DATES[stream]] for stream in STREAMS}}


@contextlib.contextmanager
def registered(entry, product):
    """Registra un granule exacto en el transporte existente y lo retira al salir."""
    key = "surface:" + entry["name"]
    begin = entry["temporal_extent"]["BeginningDateTime"][:10]
    native.TARGETS[key], native.HOSTS[key] = (entry["granule_id"], COLLECTIONS[product], begin), {HOST}
    try:
        yield key
    finally:
        del native.TARGETS[key], native.HOSTS[key]


def check_entry(entry, product, day, item, url):
    if (not product_name(product, day).fullmatch(entry["name"]) or item["name"] != entry["name"]
            or native.urlsplit(url).netloc != HOST or not url.endswith("/" + entry["name"])
            or item["temporal_extent"] != entry["temporal_extent"]):
        raise ValueError("catalogue no longer matches the frozen granule")
    if product != "VNP21":
        window = [item["temporal_extent"][k][:10] for k in ("BeginningDateTime", "EndingDateTime")]
        dec.check_window(*window, day)


def check_size(entry, size):
    # CMR no aclara si «MB» es 10^6 o 2^20 ni publica suma de control: intervalo que admite ambas, no identidad.
    low, high = entry["catalogue_size"] * 0.95e6, entry["catalogue_size"] * 1.05 * 2**20
    if entry["catalogue_size_unit"] != "MB" or not low <= size <= min(high, native.MAX_BYTES):
        raise ValueError("size disagrees with the frozen catalogue or exceeds the cap")


def paths(entry):
    base = PREFIX + SELECTION_SHA256 + "/" + entry["granule_id"]
    return [base + "/" + x for x in (entry["name"], "catalogue.json", "receipt.json")]


def restore_granule(store, entry, product, day):
    """Solo archivo: bytes, catálogo y recibo deben volver idénticos."""
    original, catalogue, receipt = paths(entry)
    raw = store.get(original)
    report = json.loads(store.get(receipt))
    metadata = store.get(catalogue)
    want = granule_receipt(entry, product, day, raw, metadata, report["identity"])
    native.readback(store, original, raw)
    native.readback(store, receipt, public.encode(want))
    return raw


def granule_receipt(entry, product, day, raw, metadata, item):
    check_size(entry, len(raw))
    if item["name"] != entry["name"] or item["granule_id"] != entry["granule_id"]:
        raise ValueError("receipt identity mismatch")
    return {"schema": "nasa-surface-granule/1", "product": product, "nominal_date": day, "identity": item,
            "native": native.verify(raw, item), "catalogue_sha256": public.sha(metadata),
            "selection_sha256": SELECTION_SHA256, "operational": False, "ledger_eligible": False}


def acquire_granule(store, entry, product, day, token, fetch, transfer, progress):
    from archive_store import check_quota
    progress["stage"] = "ARCHIVE_LOOKUP"
    present = [store.stat(p) is not None for p in paths(entry)]
    if all(present):
        return restore_granule(store, entry, product, day)
    if any(present):
        raise ValueError("partial archive; preserve for reconciliation")
    with registered(entry, product) as key, tempfile.TemporaryDirectory() as work:
        progress["stage"] = "CATALOGUE"
        metadata, item, url = native.discover(key, fetch)
        check_entry(entry, product, day, item, url)
        progress["stage"] = "ARCHIVE_QUOTA"
        if check_quota(store.quota(), native.MAX_BYTES + len(metadata) + native.RESERVE) is not True:
            raise ValueError("quota unavailable or insufficient")
        progress["stage"] = "NATIVE_TRANSFER"
        target = Path(work) / entry["name"]
        transfer(key, url, token, target)
        raw = target.read_bytes()
    progress["stage"] = "NATIVE_SIGNATURE_SIZE"
    report = granule_receipt(entry, product, day, raw, metadata, item)
    progress["stage"] = "ARCHIVE_WRITE_READBACK"
    for path, data in zip(paths(entry), (raw, metadata, public.encode(report))):
        store.put(path, data)
        native.readback(store, path, data)
    return raw


def decode(stream, row, raws, selection):
    domains = shapes(selection)
    with tempfile.TemporaryDirectory() as work:
        files = []
        for product, raw in zip(STREAMS[stream], raws):
            files.append(Path(work) / row["granules"][product]["name"])
            files[-1].write_bytes(raw)
        if stream == "LST":
            return dec.decode_lst(files[0], domains, selection["rule"])
        return dec.decode_albedo(*files, row["nominal_date"], domains, selection["rule"])


def evaluate(stream, selection, get_raw, decoder=decode, progress=None):
    """Primera fecha, en el orden congelado, que supera la cobertura QA. Si ninguna, UNKNOWN."""
    progress = progress if progress is not None else {}
    tried, chosen = [], None
    for row in selection["dates"][stream]:
        progress["nominal_date"] = row["nominal_date"]
        raws = [get_raw(row["granules"][p], p, row["nominal_date"]) for p in STREAMS[stream]]
        progress["stage"] = "DECODE"
        result = decoder(stream, row, raws, selection)
        tried.append({"nominal_date": row["nominal_date"], "result": result,
                      "originals_sha256": [public.sha(x) for x in raws]})
        if result["coverage"]["passed"] is True:
            chosen = row["nominal_date"]
            break
    return {"schema": "nasa-surface-selection/1", "stream": stream, "selection_sha256": SELECTION_SHA256,
            "state": "PILOT_DECODED" if chosen else "UNKNOWN", "chosen_date": chosen, "evaluated": tried,
            "boundaries": selection["domains"],
            "attribution": "Límites de estaciones: © OpenStreetMap contributors, ODbL",
            "physically_validated": False, "operational": False, "ledger_eligible": False}


def result_path(stream):
    return PREFIX + SELECTION_SHA256 + "/selection-" + stream + ".json"


def acquire(stream, doc, store, token, fetch=sat.get, transfer=native.download, decoder=decode, progress=None):
    if doc["authorized"] is not True:
        raise PermissionError("owner authorization required")
    progress = progress if progress is not None else {}
    report = evaluate(stream, doc["selection"], lambda e, p, d: acquire_granule(
        store, e, p, d, token, fetch, transfer, progress), decoder, progress)
    progress["stage"] = "RESULT_WRITE_READBACK"
    data = public.encode(report)
    if store.stat(result_path(stream)) is None:
        store.put(result_path(stream), data)
    native.readback(store, result_path(stream), data)
    return report


def restore(stream, doc, store, decoder=decode, progress=None):
    """Repite la decodificación solo con el archivo y exige el mismo recibo, byte a byte."""
    progress = progress if progress is not None else {}
    progress["stage"] = "ARCHIVE_RESTORE"
    report = evaluate(stream, doc["selection"], lambda e, p, d: restore_granule(store, e, p, d), decoder, progress)
    native.readback(store, result_path(stream), public.encode(report))
    return report


def context_ok(env):
    return (env.get("GITHUB_REPOSITORY") == "bionic0x/meteoportinatx" and env.get("GITHUB_EVENT_NAME") == "push"
            and env.get("GITHUB_REF") == "refs/heads/release/0.8.0-dev" and env.get("GDRIVE_FOLDER_ID") == native.ROOT)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "gate", "acquire", "restore"))
    parser.add_argument("--stream", choices=STREAMS)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    if args.mode == "freeze":
        if not args.out or args.out.exists():
            parser.error("freeze needs a new --out")
        selection = freeze()
        args.out.write_bytes(public.encode({
            "schema": "nasa-surface-pilot/2", "authorized": False, "authorization_reference": None,
            "frozen_utc": public.iso(datetime.now(timezone.utc)), "selection_sha256": digest(selection),
            "selection": selection}))
        print(digest(selection))
        return 0
    doc = load()
    if args.mode == "gate":
        print("authorized=" + ("true" if doc["authorized"] is True else "false"))
        return 0
    if not args.stream or not args.out:
        parser.error("--stream and --out required")
    progress = {"stage": "AUTHORIZED_CONTEXT_CHECK"}
    try:
        if doc["authorized"] is not True or not context_ok(os.environ):
            raise PermissionError("owner authorization, release push and archive required")
        token = os.environ.get("EARTHDATA_TOKEN", "").strip()
        if args.mode == "acquire" and not token:
            raise native.TransportFailure("EARTHDATA_TOKEN_MISSING_OR_INVALID")
        if args.mode == "restore" and token:
            raise PermissionError("restore must not hold the provider credential")
        from archive_store import GDriveStore
        with tempfile.TemporaryDirectory() as state:
            store = GDriveStore(state_dir=state)
            report = (acquire(args.stream, doc, store, token, progress=progress) if args.mode == "acquire"
                      else restore(args.stream, doc, store, progress=progress))
        report = {**report, "mode": args.mode, "execution": "COMPLETE"}
    except Exception as exc:
        # Solo tipo y etapa: el mensaje podría llevar rutas del archivo o direcciones firmadas.
        for key in ("reason", "status"):
            if isinstance(exc, native.TransportFailure) and getattr(exc, key) is not None:
                progress[key] = getattr(exc, key)
        report = {"stream": args.stream, "mode": args.mode, "state": "UNKNOWN", "execution": "FAILED",
                  "error_type": type(exc).__name__, "diagnostic": progress, "operational": False}
    args.out.write_bytes(public.encode(report))
    print(json.dumps({k: report[k] for k in ("stream", "mode", "state", "execution")}))
    # Una cobertura insuficiente es un resultado válido (UNKNOWN); un fallo de ejecución, no.
    return int(report["execution"] != "COMPLETE")


if __name__ == "__main__":
    raise SystemExit(main())
