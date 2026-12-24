#!/usr/bin/env python3
"""NWP-05: captura prospectiva congelada de pronósticos por modelo, ciclo, miembro, hora válida y punto.

    python scripts/nwp_capture.py capture --out DIR [--dias 10] [--pista operacional|experimental|todas]
    python scripts/nwp_capture.py verify  --root DIR
    python scripts/nwp_capture.py upload  --root DIR --backend gdrive|local|simulacion [--dest …]

Qué guarda, por modelo y emisión, en `DIR/<pista>/<modelo>/…/<clave>.json.gz`:
- la **respuesta original** de Open-Meteo, sin tocar (bytes y SHA-256), con unidades, coordenadas y altitud
  devueltas por el proveedor: basta para reproducir cualquier cálculo posterior;
- la **cabecera**: modelo, familia, pista, puntos pedidos (lat, lon, cota), variables presentes y ausentes, número de
  miembros, primera y última hora válida, y los **tiempos separados** (NWP-06): inicialización declarada por el
  proveedor y su estado, hora de captura (reloj del sistema) y descarga;
- **derivados** con su método: Tw psicrométrica por miembro y hora, con la presión en superficie del propio
  miembro si existe y, si no, la estándar de la cota (se declara cuál). Sin Td ni HR, Tw queda ausente, no 0.

Reglas (MODELOS-PIRINEO-PROTOCOLO §6.10 y Fase B):
- **Solo prospectiva:** el endpoint es el de la emisión vigente; la hora de captura sale del reloj, no hay ningún
  argumento para fijarla y no se usa la API de emisiones pasadas. No hay reconstrucción retrospectiva.
- **Sin duplicados ni sobrescritura:** la clave es el ciclo verificado; si el ciclo no está verificado, la primera
  hora válida más el SHA-256 del contenido. Una clave que ya existe con el mismo contenido se omite; con otro
  contenido es un conflicto y se detiene.
- **Pistas separadas:** `operacional` (ensembles de la mezcla publicada y deterministas institucionales) y
  `experimental` (sombra e IA). Nunca se mezclan en un mismo fichero ni en una misma carpeta.
- Nada de esto entra en el motor, en la web ni en los pesos. Un dato ausente es UNKNOWN, nunca 0.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import pirineo_meta as pm  # noqa: E402
from weather_core import pressure_hpa_at, wet_bulb_psychro  # noqa: E402
from openmeteo_transport import model_url, read_bounded, ENSEMBLE_URL, FORECAST_URL  # noqa: E402

UTC = timezone.utc
VERSION = "nwp-captura/0.1"
VARIABLES = ("temperature_2m", "dew_point_2m", "relative_humidity_2m", "surface_pressure", "precipitation",
             "snowfall", "wind_speed_10m", "wind_gusts_10m", "wind_direction_10m")
# Pistas. Los deterministas IA (AIFS single) van a experimental aunque sean de ECMWF.
TRACKS = {
    "operacional": {**{m: ("ensemble", f) for m, f in pm.ENSEMBLES.items()},
                    **{m: ("determinista", f) for m, f in pm.DETERMINISTIC.items() if "aifs" not in m}},
    "experimental": {**{m: ("ensemble", f) for m, f in pm.SHADOW_ENSEMBLES.items()},
                     **{m: ("determinista", f) for m, f in pm.DETERMINISTIC.items() if "aifs" in m}},
}
# F1 · Perfiles verticales: deterministas que sirven niveles de presión en Open-Meteo (comprobado 2-dic-2026:
# `ecmwf_ifs` HRES no los sirve; `ecmwf_ifs025` sí, 240 h). `elevation=nan`: sin reducción a cota con gradiente
# fijo; el proveedor devuelve la superficie real del modelo en `elevation`.
PERFIL_NIVELES = (1000, 925, 850, 800, 750, 700, 650, 600, 500)
PERFIL_SUPERFICIE = ("temperature_2m", "dew_point_2m", "relative_humidity_2m", "surface_pressure", "pressure_msl",
                     "wind_speed_10m", "wind_direction_10m", "precipitation")
PERFIL_VARS = PERFIL_SUPERFICIE + tuple(f"{v}_{p}hPa" for p in PERFIL_NIVELES for v in
                                        ("temperature", "relative_humidity", "wind_speed", "wind_direction",
                                         "geopotential_height"))
TRACKS["perfiles"] = {"ecmwf_ifs025": ("perfil", "ecmwf"), "ncep_gfs_seamless": ("perfil", "ncep"),
                      "icon_seamless": ("perfil", "dwd"), "meteofrance_seamless": ("perfil", "meteofrance")}
# Ciclo de los deterministas y perfiles (15-12-2026): `meta.json` de cada componente en api.open-meteo.com
# (OBSERVADO para los 12 componentes de abajo; los de DWD redirigen a `<nombre>_native` en el mismo host).
# Un modelo «seamless» mezcla varios: solo tiene ciclo si TODOS sus componentes declaran la misma inicialización
# (composición SUPUESTA según la documentación de Open-Meteo); si no, MIXTO, con cada componente declarado.
META_DET_URL = "https://api.open-meteo.com/data/{}/static/meta.json"
COMPONENTES_DET = {
    "ecmwf_ifs": ("ecmwf_ifs",),
    "ecmwf_ifs025": ("ecmwf_ifs025",),
    "ecmwf_aifs025_single": ("ecmwf_aifs025_single",),
    "icon_eu": ("dwd_icon_eu",),
    "meteofrance_arome_france_hd": ("meteofrance_arome_france_hd",),
    "ncep_gfs_seamless": ("ncep_gfs013", "ncep_gfs025"),
    "icon_seamless": ("dwd_icon_d2", "dwd_icon_eu", "dwd_icon"),
    "meteofrance_seamless": ("meteofrance_arome_france_hd", "meteofrance_arome_france0025",
                             "meteofrance_arpege_europe", "meteofrance_arpege_world025"),
}
META_TIMEOUT_S = 10          # espera máxima por meta.json (pesa poco: si tarda, es un corte)
PRESUPUESTO_META_S = 300     # tope global de lecturas de meta.json por captura; agotado → UNVERIFIED
MAX_LATE_H = 36          # ciclo verificado más antiguo que esto respecto a la captura: no se guarda (TARDIO)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def points():
    return pm._point_coords()


def perfil_points(pts):
    """Un punto por estación (coordenadas únicas): el perfil no depende de la cota pedida."""
    seen, out = set(), []
    for p in pts:
        k = (p["lat"], p["lon"])
        if k not in seen:
            seen.add(k)
            out.append({**p, "id": p.get("station", p["id"]), "elevation": "nan"})
    return out


def build_url(model, kind, pts, days):
    if kind == "perfil":
        return model_url(FORECAST_URL, model, pts, PERFIL_VARS, days, profile=True)
    return model_url(ENSEMBLE_URL if kind == "ensemble" else FORECAST_URL,
                     model, pts, VARIABLES, days)

def _series(h, var, model):
    """{miembro: serie}. Determinista: miembro 0. Las series todo-null cuentan como ausentes."""
    found = {}
    if var in h or f"{var}_{model}" in h:
        found[0] = h.get(f"{var}_{model}", h.get(var))
    found.update(pm._members(h, var, model))
    return {k: v for k, v in found.items() if isinstance(v, list) and any(x is not None for x in v)}


def derive_tw(h, model, elevation_m):
    """Tw por miembro y hora. Presión: surface_pressure del miembro si existe; si no, estándar de la cota."""
    t, td, rh, ps = (_series(h, v, model) for v in ("temperature_2m", "dew_point_2m", "relative_humidity_2m",
                                                    "surface_pressure"))
    std_p = pressure_hpa_at(elevation_m or 0)
    out, sources = {}, set()
    for mid, ts in t.items():
        dews = td.get(mid)
        if dews is None and mid in rh:
            from ledger_pirineo import _dew_from_rh
            dews = [_dew_from_rh(a, b) for a, b in zip(ts, rh[mid])]
            sources.add("Td desde HR")
        if dews is None:
            continue
        pser = ps.get(mid)
        sources.add("presión en superficie del miembro" if pser else "presión estándar de la cota")
        vals = []
        for k, (a, b) in enumerate(zip(ts, dews)):
            p = pser[k] if pser and pser[k] is not None else std_p
            w = wet_bulb_psychro(a, b, p) if a is not None and b is not None else None
            vals.append(None if w is None else round(w, 2))
        out[str(mid)] = vals
    return out, sorted(sources)


def _epoch(v):
    return datetime.fromtimestamp(v, UTC) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _meta_json(url):
    """meta.json con espera corta propia (el de pirineo_meta espera 22 s)."""
    req = urllib.request.Request(url, headers={"User-Agent": "MeteoPortinatx-NWP05/0.1 (+research; noncommercial)"})
    with urllib.request.urlopen(req, timeout=META_TIMEOUT_S) as r:
        raw = r.read(5_000_001)
    if len(raw) > 5_000_000:
        raise ValueError("meta.json demasiado grande")
    return json.loads(raw)


class _SinPresupuesto(TimeoutError):
    pass


def con_presupuesto(meta_fetch, segundos, reloj=time.monotonic):
    """Envuelve meta_fetch con un tope de tiempo GASTADO en lecturas de meta.json (no el reloj de la captura,
    que incluye las descargas de datos): agotado, cada lectura falla en el acto (→ UNVERIFIED)."""
    gastado = [0.0]

    def f(url):
        if gastado[0] > segundos:
            raise _SinPresupuesto("presupuesto de meta.json agotado")
        t0 = reloj()
        try:
            return meta_fetch(url)
        finally:
            gastado[0] += reloj() - t0
    return f


def _leer(meta_fetch, url, intentos, espera_s):
    """dict de meta.json o None tras los intentos. Sin presupuesto, no se reintenta."""
    for k in range(intentos):
        try:
            m = meta_fetch(url)
            return m if isinstance(m, dict) else {}
        except _SinPresupuesto:
            return None
        except Exception:  # noqa: BLE001 — meta.json ilegible: el ciclo queda sin verificar, no se inventa
            if k + 1 < intentos:
                time.sleep(espera_s * (k + 1))
    return None


def leer_inits(componentes, meta_fetch, intentos=3, espera_s=2.0):
    """{componente: (inicialización, disponibilidad, modificación)} desde meta.json; None si no se pudo leer."""
    out = {}
    for c in componentes:
        m = _leer(meta_fetch, META_DET_URL.format(c), intentos, espera_s) or {}
        out[c] = (_epoch(m.get("last_run_initialisation_time")), _epoch(m.get("last_run_availability_time")),
                  _epoch(m.get("last_run_modification_time")))
    return out


def ciclo_determinista(model, antes, despues, raw, downloaded):
    """Ciclo de un determinista o perfil. meta.json se lee ANTES y DESPUÉS de bajar los datos: si un componente
    cambia de pasada en medio, no se sabe a cuál pertenece la respuesta (UNVERIFIED). Sin meta.json: UNVERIFIED.
    Componentes con ciclos distintos: MIXTO. Ciclo de más de 2 días antes del primer dato o posterior a la
    descarga: INCOHERENTE. Solo «OK» sirve como clave de ciclo."""
    meta = {"ciclo_utc": None, "ciclo_estado": "UNVERIFIED", "descargado_utc": downloaded,
            "ciclo_componentes": {c: (v[0].isoformat() if v[0] else None) for c, v in despues.items()}}
    if any(v[0] is None for v in list(antes.values()) + list(despues.values())):
        return {**meta, "ciclo_motivo": "meta.json ilegible o sin inicialización"}
    if {c: v[0] for c, v in antes.items()} != {c: v[0] for c, v in despues.items()}:
        return {**meta, "ciclo_motivo": "una pasada nueva entró durante la descarga"}
    # Misma pasada, pero el proveedor escribió en medio (modificación distinta): la respuesta puede ser parcial.
    if {c: v[2:3] for c, v in antes.items()} != {c: v[2:3] for c, v in despues.items()}:
        return {**meta, "ciclo_motivo": "el proveedor modificó la pasada durante la descarga"}
    inits = {v[0] for v in despues.values()}
    if len(inits) > 1:
        return {**meta, "ciclo_estado": "MIXTO", "ciclo_motivo": "componentes con inicializaciones distintas"}
    c = inits.pop()
    rows = json.loads(raw)
    rows = rows if isinstance(rows, list) else [rows]
    first_t = datetime.fromisoformat(rows[0]["hourly"]["time"][0]).replace(tzinfo=UTC)
    dl = datetime.fromisoformat(downloaded)
    ok = first_t - timedelta(days=2) <= c <= dl
    avail = [v[1] for v in despues.values() if v[1] is not None]
    return {**meta, "ciclo_utc": c.isoformat(), "ciclo_estado": "OK" if ok else "INCOHERENTE",
            "publicacion_utc": max(avail).isoformat() if ok and avail else None,
            **({} if ok else {"ciclo_motivo": "ciclo incoherente con el eje de datos o la descarga"})}


def build_record(raw: bytes, model, track, kind, family, pts, captured, cycle_meta):
    payload = json.loads(raw)
    rows = payload if isinstance(payload, list) else [payload]
    if len(rows) != len(pts):
        raise ValueError(f"{model}: {len(rows)} puntos devueltos para {len(pts)} pedidos")
    variables = PERFIL_VARS if kind == "perfil" else VARIABLES
    present, members, first, last = set(), 0, None, None
    derived, methods, ret_points = {}, set(), []
    for p, row in zip(pts, rows):
        h = row.get("hourly") or {}
        times = h.get("time") or []
        if not times:
            raise ValueError(f"{model}: sin eje temporal en {p['id']}")
        first, last = first or times[0], times[-1]
        for v in variables:
            s = _series(h, v, model)
            if s:
                present.add(v)
                members = max(members, len(s))
        tw, src = derive_tw(h, model, row.get("elevation") if kind == "perfil" else p["elevation"])
        derived[p["id"]] = tw
        methods.update(src)
        ret_points.append({"id": p["id"], "lat_pedida": p["lat"], "lon_pedida": p["lon"], "cota_pedida_m": p["elevation"],
                           "lat_proveedor": row.get("latitude"), "lon_proveedor": row.get("longitude"),
                           "cota_proveedor_m": row.get("elevation")})
    units = (rows[0].get("hourly_units") or {})
    return {
        "version": VERSION, "pista": track, "modelo": model, "tipo": kind, "familia": family,
        "tiempos": {"captura_utc": captured.isoformat(timespec="seconds"),
                    "inicializacion_utc": cycle_meta.get("ciclo_utc"), "inicializacion_estado": cycle_meta.get("ciclo_estado"),
                    "publicacion_utc": cycle_meta.get("publicacion_utc"),
                    "inicializacion_inferida_utc": cycle_meta.get("ciclo_inferido_utc"),
                    "descarga_utc": cycle_meta.get("descargado_utc"), "primera_valida_utc": first, "ultima_valida_utc": last,
                    **({"inicializacion_componentes": cycle_meta["ciclo_componentes"]}
                       if cycle_meta.get("ciclo_componentes") else {}),
                    **({"inicializacion_motivo": cycle_meta["ciclo_motivo"]} if cycle_meta.get("ciclo_motivo") else {})},
        "puntos": ret_points, "miembros": members,
        "variables_presentes": sorted(present), "variables_ausentes": sorted(set(variables) - present),
        **({"perfil": {"niveles_hpa": list(PERFIL_NIVELES), "reduccion_a_cota": "ninguna (elevation=nan)",
                       "superficie_modelo_m": {pp["id"]: pp["cota_proveedor_m"] for pp in ret_points},
                       "nota": "Un nivel por debajo de la superficie del modelo es extrapolado por el proveedor: "
                               "usar solo niveles con altura geopotencial > superficie_modelo_m."}}
           if kind == "perfil" else {}),
        "unidades": units,
        "original": {"sha256": sha256(raw), "bytes": len(raw), "json": payload},
        "derivados": {"tw_c": derived, "tw_metodo": "psicrométrica (weather_core.wet_bulb_psychro)",
                      "tw_fuentes": sorted(methods) or ["sin Td ni HR: Tw ausente"]},
        "nota": "Captura prospectiva congelada; no operacional, sin calibrar, sin habilidad verificada.",
    }


def record_key(rec):
    """Ruta relativa e idempotente. Ciclo OK → por ciclo; si no, primera hora válida + SHA-256 del original."""
    t = rec["tiempos"]
    base = f"{rec['pista']}/{rec['modelo']}"
    if t["inicializacion_estado"] == "OK" and t["inicializacion_utc"]:
        c = datetime.fromisoformat(t["inicializacion_utc"]).astimezone(UTC)
        return f"{base}/{c:%Y/%m/%d}/{c:%H%M}Z.json.gz"
    fv = t["primera_valida_utc"].replace(":", "").replace("-", "")
    return f"{base}/sin-ciclo/{fv}_{rec['original']['sha256'][:12]}.json.gz"


def lateness_h(rec):
    t = rec["tiempos"]
    if t["inicializacion_estado"] != "OK" or not t["inicializacion_utc"]:
        return None
    return (datetime.fromisoformat(t["captura_utc"]) - datetime.fromisoformat(t["inicializacion_utc"])).total_seconds() / 3600


def contenido_sha(payload):
    """SHA-256 del contenido sin `generationtime_ms` (cambia en cada petición aunque los datos sean los mismos)."""
    rows = payload if isinstance(payload, list) else [payload]
    limpio = [{k: v for k, v in r.items() if k != "generationtime_ms"} if isinstance(r, dict) else r for r in rows]
    return sha256(json.dumps(limpio, sort_keys=True, separators=(",", ":")).encode())


def write_record(root, rec):
    """Escritura exclusiva. Devuelve 'escrito', 'omitido' (mismo original) o lanza en conflicto o TARDIO."""
    late = lateness_h(rec)
    if late is not None and late > MAX_LATE_H:
        return "tardio"
    if late is not None and late < -1:
        raise ValueError(f"{rec['modelo']}: inicialización posterior a la captura ({late:.1f} h)")
    rel = record_key(rec)
    f = Path(root) / rel
    if f.exists():
        old = json.loads(gzip.decompress(f.read_bytes()))
        if (old["original"]["sha256"] == rec["original"]["sha256"]
                or contenido_sha(old["original"]["json"]) == contenido_sha(rec["original"]["json"])):
            return "omitido"                     # el mismo ciclo bajado otra vez: se queda la primera captura
        raise FileExistsError(f"{rel}: misma clave con otro contenido; no se sobrescribe")
    f.parent.mkdir(parents=True, exist_ok=True)
    data = gzip.compress(json.dumps(rec, ensure_ascii=False, separators=(",", ":")).encode(), mtime=0)
    with open(f, "xb") as fh:
        fh.write(data)
    return "escrito"


def write_index(root, captured, results):
    """Índice de la ejecución (append-only): qué se escribió, con su SHA-256, y qué falló."""
    root = Path(root)
    files = {}
    for r in results:
        if r.get("ruta") and r["estado"] in ("escrito", "omitido"):
            files[r["ruta"]] = sha256((root / r["ruta"]).read_bytes())
    idx = {"version": VERSION, "captura_utc": captured.isoformat(timespec="seconds"), "ficheros": files,
           "resultados": results}
    f = root / "indice" / f"{captured:%Y%m%dT%H%M%SZ}.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(f, "x", encoding="utf-8") as fh:
        json.dump(idx, fh, ensure_ascii=False, indent=1)
    return f


def _ens_init(model, meta_fetch, intentos=3, espera_s=2.0):
    """Inicialización del ensemble leída antes de la descarga (mismo meta.json que usa pirineo_meta)."""
    url = pm._meta_url(model)
    c = _epoch((_leer(meta_fetch, url, intentos, espera_s) or {}).get("last_run_initialisation_time")) if url else None
    return c.isoformat() if c else None


def capture(root, tracks=("operacional", "experimental"), days=10, fetch=None, clock=None, meta_fetch=None):
    fetch = fetch or _get_bytes
    meta_fetch = con_presupuesto(meta_fetch or _meta_json, PRESUPUESTO_META_S)
    captured = (clock or (lambda: datetime.now(UTC)))().astimezone(UTC).replace(microsecond=0)
    pts_all = points()
    results = []
    for track in tracks:
        for model, (kind, family) in TRACKS[track].items():
            pts = perfil_points(pts_all) if kind == "perfil" else pts_all
            res = {"pista": track, "modelo": model}
            try:
                comps = COMPONENTES_DET.get(model) if kind != "ensemble" else None
                antes = leer_inits(comps, meta_fetch) if comps else None
                ens_antes = _ens_init(model, meta_fetch) if kind == "ensemble" else None
                raw = fetch(build_url(model, kind, pts, days))
                downloaded = datetime.now(UTC).isoformat(timespec="seconds")
                meta = {"ciclo_utc": None, "ciclo_estado": "UNVERIFIED", "descargado_utc": downloaded}
                if kind == "ensemble":
                    try:
                        parsed = pm.parse_ensemble(json.loads(raw), model, pts)
                        meta = pm.model_metadata(model, parsed, lambda u: _leer(meta_fetch, u, 3, 2.0) or {}, downloaded)
                        if meta.get("ciclo_estado") == "OK" and ens_antes != meta.get("ciclo_utc"):
                            meta = {**meta, "ciclo_estado": "UNVERIFIED", "publicacion_utc": None,
                                    "ciclo_motivo": "una pasada nueva entró durante la descarga"}
                    except Exception as exc:  # noqa: BLE001 — el original se guarda igual; el ciclo queda sin verificar
                        res["aviso"] = f"metadatos: {type(exc).__name__}"
                elif comps:
                    try:
                        meta = ciclo_determinista(model, antes, leer_inits(comps, meta_fetch), raw, downloaded)
                    except Exception as exc:  # noqa: BLE001 — el original se guarda igual; el ciclo queda sin verificar
                        res["aviso"] = f"metadatos: {type(exc).__name__}"
                rec = build_record(raw, model, track, kind, family, pts, captured, meta)
                res["estado"] = write_record(root, rec)
                res["ruta"] = record_key(rec) if res["estado"] != "tardio" else None
                res["ciclo_estado"] = rec["tiempos"]["inicializacion_estado"]
                res["variables_ausentes"] = rec["variables_ausentes"]
            except FileExistsError as exc:
                res.update(estado="CONFLICTO", error=str(exc))
            except Exception as exc:  # noqa: BLE001 — un modelo caído es UNKNOWN, no un 0
                res.update(estado="UNKNOWN", error=f"{type(exc).__name__}: {str(exc)[:160]}")
            results.append(res)
    write_index(root, captured, results)
    return results


def verify(root):
    """Cada fichero de cada índice existe con su SHA-256, es JSON válido y está en la pista que declara."""
    root, errors, n = Path(root), [], 0
    for idx in sorted((root / "indice").glob("*.json")):
        for rel, digest in json.loads(idx.read_text(encoding="utf-8"))["ficheros"].items():
            n += 1
            f = root / rel
            if not f.is_file():
                errors.append(f"{rel}: falta")
                continue
            data = f.read_bytes()
            if sha256(data) != digest:
                errors.append(f"{rel}: SHA-256 distinto del índice")
                continue
            rec = json.loads(gzip.decompress(data))
            if not rel.startswith(rec["pista"] + "/") or rec["modelo"] not in TRACKS[rec["pista"]]:
                errors.append(f"{rel}: pista o modelo incoherente")
            if rec["original"].get("bytes", 0) <= 0 or not rec["original"].get("json"):
                errors.append(f"{rel}: original vacío")
    return {"ficheros": n, "errores": errors, "integro": not errors}


def _archive_duplicate(store, rel, data):
    """La ruta ya existe en el archivo con otros bytes. Devuelve (estado, ruta archivada, SHA-256 archivado).

    Repetir un ciclo cambia la hora de captura y, con ella, los bytes. Si el original es el mismo vale el ya
    archivado; si cambió de verdad, la revisión se guarda aparte. Nunca se sobrescribe."""
    have, digest = store.get(f"capturas/{rel}"), store.stat(f"capturas/{rel}")["sha256"]
    if sha256(have) != digest:
        raise ValueError("descarga incompleta del archivo")
    old, new = (json.loads(gzip.decompress(b)) for b in (have, data))
    if contenido_sha(old["original"]["json"]) == contenido_sha(new["original"]["json"]):
        return "equivalente", rel, digest
    # La clave es el contenido, no los bytes: volver a bajar la misma revisión no crea otra.
    revision = f"{rel.removesuffix('.json.gz')}.rev-{contenido_sha(new['original']['json'])[:16]}.json.gz"
    known = store.stat(f"capturas/{revision}")
    if known:
        return "revision", revision, known["sha256"]
    store.put(f"capturas/{revision}", data)
    return "revision", revision, sha256(data)


def upload(root, store):
    """Sube cada fichero con su ruta bajo `capturas/`. Índices al final. Nunca sobrescribe (contrato del store).

    El índice archivado declara lo que hay en el archivo, no lo que había en el runner: si no, `verify` fallaría."""
    root = Path(root)
    files = sorted(p for p in root.rglob("*") if p.is_file() and p.parts[len(root.parts)] != "indice")
    from archive_store import Conflict
    out, archived = {}, {}
    for p in files:
        rel, data = str(p.relative_to(root)), p.read_bytes()
        try:
            out[rel] = store.put(f"capturas/{rel}", data)
        except Conflict:
            try:
                out[rel], *archived[rel] = _archive_duplicate(store, rel, data)
            except Exception as exc:  # noqa: BLE001 — se queda lo ya archivado; el resto sigue subiendo
                print(f"{rel}: conflicto sin resolver ({type(exc).__name__})", file=sys.stderr)
                out[rel], archived[rel] = "CONFLICTO", None
    for p in sorted((root / "indice").glob("*.json")):
        rel, data = str(p.relative_to(root)), p.read_bytes()
        idx = json.loads(data)
        changed = {r: archived[r] for r in idx["ficheros"] if r in archived}
        if changed:
            idx["ficheros"] = {**{r: d for r, d in idx["ficheros"].items() if r not in changed},
                               **{a[0]: a[1] for a in changed.values() if a}}
            idx["archivo"] = {r: {"estado": out[r], "ruta": a[0] if a else None} for r, a in changed.items()}
            data = json.dumps(idx, ensure_ascii=False, indent=1).encode()
        try:
            out[rel] = store.put(f"capturas/{rel}", data)
        except Conflict:
            out[rel] = "CONFLICTO"
    return out


PAUSE_S = 4.0              # cortesía con el servicio gratuito: una petición pesada cada pocos segundos


def _get_bytes(url, sleep=time.sleep, opener=urllib.request.urlopen):
    """GET con pausa previa y reintento ante 429/5xx o corte (esperas 15, 45 y 90 s). Después: excepción."""
    req = urllib.request.Request(url, headers={"User-Agent": "MeteoPortinatx-NWP05/0.1 (+research; noncommercial)"})
    for wait in (0, 15, 45, 90):
        sleep(PAUSE_S + wait)
        try:
            return read_bounded(req, 60_000_000, 90, opener, "respuesta demasiado grande")
        except urllib.error.HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or wait == 90:
                raise
        except (urllib.error.URLError, TimeoutError):  # un timeout de lectura también se reintenta (F1)
            if wait == 90:
                raise


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("capture")
    c.add_argument("--out", required=True, type=Path)
    c.add_argument("--dias", type=int, default=10)
    c.add_argument("--pista", default="todas", choices=("operacional", "experimental", "perfiles", "todas"))
    v = sub.add_parser("verify")
    v.add_argument("--root", required=True, type=Path)
    u = sub.add_parser("upload")
    u.add_argument("--root", required=True, type=Path)
    u.add_argument("--backend", required=True, choices=("local", "gdrive", "simulacion"))
    u.add_argument("--dest")
    a = ap.parse_args(argv)
    if a.cmd == "capture":
        tracks = ("operacional", "experimental", "perfiles") if a.pista == "todas" else (a.pista,)
        res = capture(a.out, tracks, a.dias)
        for r in res:
            print(f"{r['pista']:<12} {r['modelo']:<32} {r['estado']:<9} ciclo={r.get('ciclo_estado', '-')} "
                  f"ausentes={','.join(r.get('variables_ausentes', [])) or '-'} {r.get('error', '')}")
        return 0 if any(r["estado"] in ("escrito", "omitido") for r in res) else 1
    if a.cmd == "verify":
        rep = verify(a.root)
        print(json.dumps(rep, ensure_ascii=False))
        return 0 if rep["integro"] else 1
    from archive_store import make_store
    rep = upload(a.root, make_store(a.backend, a.dest))
    estados = {e: list(rep.values()).count(e) for e in sorted(set(rep.values()))}
    print(json.dumps({"ficheros": len(rep), "estados": estados}, ensure_ascii=False))
    return 1 if "CONFLICTO" in estados else 0         # sin resolver: no se da por archivado


if __name__ == "__main__":
    sys.exit(main())
