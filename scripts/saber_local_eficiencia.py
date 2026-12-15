#!/usr/bin/env python3
"""Eficiencia nival por rumbo a 700 hPa en las estaciones nivológicas de la XEMA y contraste con el relieve.

Rellena el bloque `empirico` de `src/pirineo_saber_local.json`. Es la parte medida del saber local; los
testimonios de los observadores se editan a mano en el mismo archivo.

Método (EXPERIMENTAL, sin calibrar):
  * Nieve: aumento diario del espesor medio (variable 38 de la XEMA). Hasta el 14-11-2021 el conjunto abierto
    `nzvn-apee` da la variable en mm aunque el catálogo diga cm (ver scripts/sepi/fetch_data.py): se divide entre 10.
    Cuenta como nevada un aumento de 3 a 120 cm entre dos días seguidos. No es nieve nueva: el viento y el
    asentamiento la infravaloran.
  * Flujo: viento a 700 hPa del radiosondeo de Barcelona (IGRA2, SPM00008190). Media vectorial de las 12 UTC del día
    anterior y de las 00 y 12 UTC del día; hacen falta al menos dos sondeos.
  * Meses de noviembre a abril. Eficiencia = cm por día de cada rumbo / cm por día de la estación (1,0 = su media).
  * Contraste: correlación de rangos (Spearman) entre esa eficiencia y el forzamiento de Smith y Barstad del punto
    del modelo más cercano (`p_oro_mmh`), en los mismos diez rumbos.

Uso: python scripts/saber_local_eficiencia.py [--desde 2009-11-01] [--cache DIR]
Necesita red (analisi.transparenciacatalunya.cat y www.ncei.noaa.gov). Solo biblioteca estándar.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import math
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SABER = ROOT / "src" / "pirineo_saber_local.json"
ORO = ROOT / "src" / "pirineo_orografia.json"
XEMA = "https://analisi.transparenciacatalunya.cat/resource/nzvn-apee.json"
IGRA = "https://www.ncei.noaa.gov/data/integrated-global-radiosonde-archive/access/data-por/SPM00008190-data.txt.zip"
CORTE_MM = "2021-11-14"                      # último día con la variable 38 en mm
INC_MIN, INC_MAX = 3.0, 120.0
MESES = (11, 12, 1, 2, 3, 4)
SECTORES = ("W", "WNW", "NW", "NNW", "N", "NE", "E", "SE", "S", "SW")
_N16 = ("N", "N", "NE", "NE", "E", "SE", "SE", "SE", "S", "SW", "SW", "SW", "W", "WNW", "NW", "NNW")
GRUPO = {s: [i for i, g in enumerate(_N16) if g == s] for s in ("W", "WNW", "NW", "NNW", "N", "NE", "E", "SE", "S", "SW")}
# Estaciones XEMA dentro del dominio del modelo de relieve y su punto más cercano (distancia medida, km).
ESTACIONES = {
    "Z3": {"nombre": "Malniu", "alt_m": 2229, "punto": "puigpedros", "dist_km": 2.8},
    "Z9": {"nombre": "Cadí Nord – Prat d'Aguiló", "alt_m": 2145, "punto": "comabona", "dist_km": 1.4},
    "DG": {"nombre": "Núria", "alt_m": 1971, "punto": "nuria", "dist_km": 0.2},
    "ZC": {"nombre": "Ulldeter", "alt_m": 2413, "punto": "gra_fajol", "dist_km": 0.6, "incluye": ["Z4"]},
}


def sector(wdir: float) -> str:
    """Diez rumbos: los 16 de 22,5° agrupados (NNE→N, NE y ENE→NE, ESE/SE/SSE→SE, SSW/SW/WSW→SW)."""
    return _N16[int(((wdir % 360.0) + 11.25) // 22.5) % 16]


def corrige_unidad(fecha: str, valor: float) -> float:
    """Variable 38: mm hasta el 14-11-2021, cm desde el 15-11-2021."""
    return valor / 10.0 if fecha <= CORTE_MM else valor


def flujo_diario(sondeos: dict[str, tuple[float, float]]) -> dict[str, tuple[float, float]]:
    """{'AAAA-MM-DDTHH': (dir, m/s)} → {día: (dir, m/s)} por media vectorial (12Z previo, 00Z y 12Z)."""
    out = {}
    for d in sorted({k[:10] for k in sondeos}):
        prev = (dt.date.fromisoformat(d) - dt.timedelta(days=1)).isoformat()
        obs = [sondeos[k] for k in (prev + "T12", d + "T00", d + "T12") if k in sondeos]
        if len(obs) < 2:
            continue
        u = sum(-s * math.sin(math.radians(w)) for w, s in obs) / len(obs)
        v = sum(-s * math.cos(math.radians(w)) for w, s in obs) / len(obs)
        out[d] = (math.degrees(math.atan2(-u, -v)) % 360.0, math.hypot(u, v))
    return out


def eficiencia(espesor: dict[str, float], flujo: dict[str, tuple[float, float]]) -> dict:
    """Eficiencia relativa por sector, días por sector y días con aumento ≥15 cm. Sin días: UNKNOWN."""
    dias = {s: 0 for s in SECTORES}
    cm = {s: 0.0 for s in SECTORES}
    grandes = {s: 0 for s in SECTORES}
    for d, (w, _) in flujo.items():
        if int(d[5:7]) not in MESES:
            continue
        prev = (dt.date.fromisoformat(d) - dt.timedelta(days=1)).isoformat()
        a, b = espesor.get(prev), espesor.get(d)
        if a is None or b is None:
            continue                        # sin espesor ese día: no cuenta (no es un día sin nieve)
        s = sector(w)
        dias[s] += 1
        inc = b - a
        if INC_MIN <= inc <= INC_MAX:
            cm[s] += inc
            grandes[s] += inc >= 15
    n = sum(dias.values())
    total = sum(cm.values())
    if n == 0 or total <= 0:
        return {"estado": "UNKNOWN", "motivo": "sin días con espesor y sondeo"}
    media = total / n
    rel = {s: (round(cm[s] / dias[s] / media, 2) if dias[s] else None) for s in SECTORES}
    return {"estado": "OK", "relativa": rel, "dias": dias, "dias_15cm": grandes, "cm_total": round(total)}


def _rangos(v: list[float]) -> list[float]:
    orden = sorted(range(len(v)), key=lambda i: v[i])
    r = [0.0] * len(v)
    i = 0
    while i < len(orden):
        j = i
        while j + 1 < len(orden) and v[orden[j + 1]] == v[orden[i]]:
            j += 1
        for k in range(i, j + 1):
            r[orden[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(a: list[float], b: list[float]) -> float | None:
    if len(a) != len(b) or len(a) < 3:
        return None
    ra, rb = _rangos(a), _rangos(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    den = math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))
    return round(num / den, 2) if den else None


def contraste(rel: dict, p_oro: list[float]) -> dict:
    """Spearman entre eficiencia medida y forzamiento del modelo, y rumbos donde discrepan claramente."""
    sec = [s for s in SECTORES if rel.get(s) is not None]
    mod = [round(sum(p_oro[i] for i in GRUPO[s]) / len(GRUPO[s]), 2) for s in sec]   # mismo grupo que la medida
    emp = [rel[s] for s in sec]
    disc = []
    for s, m, e in zip(sec, mod, emp):
        if m < 0.1 and e >= 1.0:
            disc.append({"rumbo": s, "tipo": "modelo_sombra_estacion_recibe", "p_oro_mmh": m, "eficiencia": e})
        elif m >= 2.0 and e < 0.6:
            disc.append({"rumbo": s, "tipo": "modelo_realce_estacion_poco", "p_oro_mmh": m, "eficiencia": e})
    return {"spearman": spearman(mod, emp), "n_rumbos": len(sec), "discrepancias": disc}


def _get(url: str, timeout: int = 600) -> bytes:
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read()


def descarga_espesor(codigos: list[str], desde: str) -> dict[str, dict[str, float]]:
    q = {"$select": "codi_estacio,date_trunc_ymd(data_lectura) as d,avg(valor_lectura) as v,count(*) as n",
         "$where": "codi_variable='38' AND valor_lectura>=0 AND valor_lectura<=8000 AND data_lectura>='%sT00:00:00' "
                   "AND codi_estacio in(%s)" % (desde, ",".join("'%s'" % c for c in codigos)),
         "$group": "codi_estacio,d", "$order": "codi_estacio,d", "$limit": "500000"}
    filas = json.loads(_get(XEMA + "?" + urllib.parse.urlencode(q)))
    out: dict[str, dict[str, float]] = {}
    for f in filas:
        if int(f["n"]) < 24:                 # menos de medio día de lecturas semihorarias: no se usa
            continue
        d = f["d"][:10]
        out.setdefault(f["codi_estacio"], {})[d] = corrige_unidad(d, float(f["v"]))
    return out


def descarga_sondeos(desde: str) -> dict[str, tuple[float, float]]:
    z = zipfile.ZipFile(io.BytesIO(_get(IGRA)))
    out, cur = {}, None
    for line in z.read(z.namelist()[0]).decode("ascii", "replace").splitlines():
        if line.startswith("#"):
            y, m, d, h = line[13:17], line[18:20], line[21:23], line[24:26]
            k = f"{y}-{m}-{d}T{h}"
            cur = k if k[:10] >= desde else None
            continue
        if cur is None or len(line) < 51 or int(line[9:15]) != 70000:
            continue
        wd, ws = int(line[40:45]), int(line[46:51])
        if wd >= 0 and ws >= 0:
            out[cur] = (float(wd), ws / 10.0)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--desde", default="2009-10-31")
    ap.add_argument("--solo-contraste", action="store_true", help="recalcula el contraste con el bloque empírico ya guardado")
    args = ap.parse_args()
    if args.solo_contraste:
        doc = json.loads(SABER.read_text(encoding="utf-8"))
        oro = json.loads(ORO.read_text(encoding="utf-8"))["puntos"]
        for e in doc["empirico"]["estaciones"].values():
            if e.get("estado") == "OK":
                e["contraste_modelo"] = contraste(e["relativa"], oro[e["punto"]]["p_oro_mmh"])
                print(e["nombre"], e["contraste_modelo"]["spearman"], [(x["rumbo"], x["tipo"]) for x in e["contraste_modelo"]["discrepancias"]])
        if "promediado en cada sector" not in doc["empirico"]["metodo"]:      # idempotente
            doc["empirico"]["metodo"] = doc["empirico"]["metodo"].replace("contraste Spearman con p_oro_mmh",
                                                                          "contraste Spearman con p_oro_mmh promediado en cada sector")
        SABER.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return
    codigos = sorted({c for k, e in ESTACIONES.items() for c in [k] + e.get("incluye", [])})
    esp = descarga_espesor(codigos, args.desde)
    for k, e in ESTACIONES.items():          # Ulldeter: serie empalmada Z4 (2009-11) + ZC
        for extra in e.get("incluye", []):
            for d, v in esp.get(extra, {}).items():
                esp.setdefault(k, {}).setdefault(d, v)
    flujo = flujo_diario(descarga_sondeos(args.desde))
    oro = json.loads(ORO.read_text(encoding="utf-8"))["puntos"]
    estaciones = {}
    for k, e in ESTACIONES.items():
        ef = eficiencia(esp.get(k, {}), flujo)
        fila = {**e, **ef}
        if ef["estado"] == "OK":
            fila["contraste_modelo"] = contraste(ef["relativa"], oro[e["punto"]]["p_oro_mmh"])
        estaciones[k] = fila
    huella = hashlib.sha256(json.dumps([esp, flujo], sort_keys=True).encode()).hexdigest()[:16]
    doc = json.loads(SABER.read_text(encoding="utf-8"))
    doc["empirico"] = {
        "estado": "EXPERIMENTAL",
        "generado": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "periodo": [args.desde, max(flujo)], "meses": list(MESES), "sha256_datos": huella,
        "metodo": "aumento diario del espesor XEMA (variable 38, mm hasta el 14-11-2021) frente al rumbo a 700 hPa del "
                  "radiosondeo de Barcelona; eficiencia 1,0 = media de la estación; contraste Spearman con p_oro_mmh promediado en cada sector",
        "limites": ["Barcelona está a 150–250 km: el rumbo puede desviarse 20–30° en flujos del N",
                    "el aumento de espesor no es nieve nueva; el viento la redistribuye (crestas)",
                    "el punto del modelo es una cima cercana, no la estación"],
        "sectores": list(SECTORES), "estaciones": estaciones}
    SABER.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for k, e in estaciones.items():
        print(k, e["nombre"], e.get("estado"), e.get("contraste_modelo", {}).get("spearman"))


if __name__ == "__main__":
    main()
