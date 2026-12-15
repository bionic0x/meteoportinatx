#!/usr/bin/env python3
"""Temporadas de nieve análogas (1979–hoy) frente a El Niño (ONI) y la NAO. EXPERIMENTAL; no es un pronóstico.

Subórdenes (cada una escribe un JSON en --out, por defecto docs/datos/temporadas):
  reanalisis  ERA5 (precipitación, 0,25°) y ERA5-Land (espesor de nieve y temperatura, 0,1°) vía Open-Meteo,
              en las celdas de Arcalís, Grandvalira, Masella y Font-Romeu, más NAO y ONI de NOAA CPC.
  xema        Espesor de nieve medido por Meteocat (XEMA, variable 38, datos abiertos nzvn-apee) frente a
              ERA5-Land en la celda de cada estación: ¿ordena el reanálisis las temporadas igual que la medida?
  mf          Espesor de nieve diario a las 06 (NEIGETOT06) de Météo-France (QUOT 66 y 09, Licence Ouverte),
              estaciones con serie larga del Capcir, la Cerdagne, el Canigó y el Ariège.
  aemet       Valores mensuales de la estación de AEMET de La Molina (días de nieve, precipitación,
              temperatura). Necesita AEMET_API_KEY en el entorno; se ejecuta en GitHub Actions.

Temporada = noviembre–abril; el espesor medio se calcula de diciembre a abril. «1996-97» = nov-1996 a abr-1997.
Puesto #1 = la temporada con más (precipitación o nieve) de la serie de esa estación o celda.

Datos de la variable 38 de la XEMA: el catálogo dice cm, pero los valores están en mm hasta el 14-11-2021 y en
cm desde el 15-11-2021 (mismo corte que scripts/sepi/fetch_data.py). Aquí se corrige con gneu_cm().
"""
import argparse
import csv
import gzip
import io
import json
import math
import os
import statistics as st
import sys
import time
import urllib.parse
import urllib.request
from datetime import date

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "docs", "datos", "temporadas")
UA = {"User-Agent": "meteoportinatx-temporadas/1.0"}

CELDAS = {"arcalis": (42.628, 1.488), "grandvalira": (42.545, 1.677), "masella": (42.344, 1.901),
          "font-romeu": (42.53, 2.03)}
XEMA = ["Z3", "Z9", "DG", "ZC", "Z4", "Z1", "Z6", "VS", "Z2", "Z5", "Z7", "ZB", "Z8"]
XEMA_ALIAS = {"Z4": "ZC"}  # Ulldeter: Z4 (2.364 m) hasta sep-2011, ZC (2.413 m) después
GNEU_CORTE_CM = "2021-11-15"
MF_POSTES = {"66004401": "Les Angles", "66082001": "Formiguères (1982-2004)", "66082004": "Formiguères (2005-)",
             "66124004": "Font-Romeu (1983-1996)", "66124402": "Font-Romeu Galinera", "66204400": "Canigou (nivose)",
             "66067402": "Puigmal (nivose)", "09139001": "L'Hospitalet", "09070400": "Beille",
             "09285400": "Port d'Aula (nivose)"}
MF_S3 = "https://meteofrance.s3.sbg.io.cloud.ovh.net/data/synchro_ftp/BASE/QUOT/"
SELECCION = (1995, 1996, 1997, 2015, 2023, 2025)


# ---------- piezas puras (con pruebas en tests/test_temporadas_nieve.py) ----------

def temporada(fecha):
    """Año de inicio de la temporada nov–abr, o None fuera de ella. '1997-01-10' → 1996."""
    y, m = int(fecha[:4]), int(fecha[5:7])
    if m >= 11:
        return y
    if m <= 4:
        return y - 1
    return None


def en_dic_abr(fecha):
    return int(fecha[5:7]) in (12, 1, 2, 3, 4)


def etiqueta(s):
    return f"{s}-{str(s + 1)[2:]}"


def gneu_cm(fecha, valor):
    """Espesor de nieve de la XEMA en cm: los valores anteriores al corte vienen en mm."""
    return valor / 10.0 if fecha < GNEU_CORTE_CM else valor


def puesto(valores, clave, mayor_primero=True):
    """Puesto (1 = el mayor, o el menor si mayor_primero=False) de valores[clave]; empates comparten puesto."""
    v = valores[clave]
    return 1 + sum(1 for x in valores.values() if (x > v if mayor_primero else x < v))


def rangos(xs):
    orden = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(orden):
        j = i
        while j + 1 < len(orden) and xs[orden[j + 1]] == xs[orden[i]]:
            j += 1
        for k in range(i, j + 1):
            r[orden[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def pearson(a, b):
    ma, mb = st.mean(a), st.mean(b)
    den = math.sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b))
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / den if den else None


def _r2(x):
    """Correlación redondeada; sin definir (varianza nula) queda UNKNOWN, nunca rompe ni se toma por 0."""
    return "UNKNOWN" if x is None else round(x, 2)


def spearman(a, b):
    return pearson(rangos(a), rangos(b))


def media_temporada(diario, minimo):
    """diario: {fecha: valor}. Media dic–abr por temporada, solo si hay al menos `minimo` días."""
    acc = {}
    for f, v in diario.items():
        s = temporada(f)
        if s is None or v is None or not en_dic_abr(f):
            continue
        acc.setdefault(s, []).append(v)
    return {s: st.mean(v) for s, v in acc.items() if len(v) >= minimo}


# ---------- red ----------

def get(url, timeout=600, headers=None):
    for intento in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={**UA, **(headers or {})}),
                                        timeout=timeout) as r:
                return r.read()
        except Exception:
            if intento == 2:
                raise
            time.sleep(5 * (intento + 1))


def indices_cpc():
    nao = {}
    for linea in get("https://www.cpc.ncep.noaa.gov/products/precip/CWlink/pna/norm.nao.monthly.b5001.current.ascii"
                     ).decode().splitlines():
        p = linea.split()
        if len(p) == 3:
            nao[(int(p[0]), int(p[1]))] = float(p[2])
    oni = {}
    for linea in get("https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt").decode().splitlines()[1:]:
        p = linea.split()
        if len(p) == 4:
            oni[(p[0], int(p[1]))] = float(p[3])
    return nao, oni


def open_meteo(modelo, diarias, puntos, fin):
    q = {"latitude": ",".join(str(p[0]) for p in puntos), "longitude": ",".join(str(p[1]) for p in puntos),
         "elevation": ",".join("nan" for _ in puntos), "start_date": "1979-09-01", "end_date": fin,
         "daily": diarias, "models": modelo, "timezone": "GMT"}
    r = json.loads(get("https://archive-api.open-meteo.com/v1/archive?" + urllib.parse.urlencode(q)))
    return r if isinstance(r, list) else [r]


def socrata(params):
    return json.loads(get("https://analisi.transparenciacatalunya.cat/resource/nzvn-apee.json?"
                          + urllib.parse.urlencode(params), timeout=900))


# ---------- subórdenes ----------

def cmd_reanalisis(out, fin):
    nao, oni = indices_cpc()
    pts = list(CELDAS.values())
    pr = open_meteo("era5", "precipitation_sum", pts, fin)
    ld = open_meteo("era5_land", "temperature_2m_mean,snow_depth_mean", pts, fin)
    res = {"fuente": "ERA5 (precipitación) y ERA5-Land (nieve, temperatura) vía Open-Meteo; NAO y ONI de NOAA CPC",
           "celdas": {}, "temporadas": {}}
    for nombre, p, l_ in zip(CELDAS, pr, ld):
        res["celdas"][nombre] = {"era5": [p["latitude"], p["longitude"], p["elevation"]],
                                 "era5_land": [l_["latitude"], l_["longitude"], l_["elevation"]]}
        acc = {}
        for f, v in zip(p["daily"]["time"], p["daily"]["precipitation_sum"]):
            s = temporada(f)
            if s is None or v is None:
                continue
            a = acc.setdefault(s, {"p": 0.0, "p_nov_ene": 0.0, "p_feb_abr": 0.0, "dias": 0})
            a["p"] += v
            a["dias"] += 1
            a["p_nov_ene" if int(f[5:7]) in (11, 12, 1) else "p_feb_abr"] += v
        tm = media_temporada(dict(zip(ld[0]["daily"]["time"], l_["daily"]["temperature_2m_mean"])), 140)
        sd = media_temporada(dict(zip(ld[0]["daily"]["time"], l_["daily"]["snow_depth_mean"])), 140)
        for s, a in acc.items():
            if a["dias"] < 175 or s not in tm or s not in sd:
                continue
            t = res["temporadas"].setdefault(etiqueta(s), {})
            t[nombre] = {"precip_mm": round(a["p"]), "precip_nov_ene_mm": round(a["p_nov_ene"]),
                         "precip_feb_abr_mm": round(a["p_feb_abr"]), "nieve_media_cm": round(sd[s] * 100, 1),
                         "t_media_c": round(tm[s], 2)}
    for et, t in res["temporadas"].items():
        s = int(et[:4])
        try:
            t["nao_dic_feb"] = round(st.mean([nao[(s, 12)], nao[(s + 1, 1)], nao[(s + 1, 2)]]), 2)
            t["oni_dic_feb"] = oni[("DJF", s + 1)]
        except KeyError:
            pass
    temporadas = sorted(k for k, v in res["temporadas"].items() if all(c in v for c in CELDAS) and "oni_dic_feb" in v)
    res["temporadas"] = {k: res["temporadas"][k] for k in temporadas}
    resumen = {}
    for c in CELDAS:
        def serie(campo):
            return {k: res["temporadas"][k][c][campo] for k in temporadas}
        resumen[c] = {"puestos": {k: {campo: puesto(serie(campo), k) for campo in
                                      ("precip_mm", "precip_nov_ene_mm", "precip_feb_abr_mm", "nieve_media_cm",
                                       "t_media_c")}
                                  for k in temporadas if int(k[:4]) in SELECCION},
                      "correlaciones": {
                          "nao_precip": pearson([res["temporadas"][k]["nao_dic_feb"] for k in temporadas],
                                                list(serie("precip_mm").values())),
                          "nao_nieve": pearson([res["temporadas"][k]["nao_dic_feb"] for k in temporadas],
                                               list(serie("nieve_media_cm").values())),
                          "oni_precip": pearson([res["temporadas"][k]["oni_dic_feb"] for k in temporadas],
                                                list(serie("precip_mm").values())),
                          "oni_nieve": pearson([res["temporadas"][k]["oni_dic_feb"] for k in temporadas],
                                               list(serie("nieve_media_cm").values()))}}
    res["resumen"] = resumen
    res["n_temporadas"] = len(temporadas)
    escribir(out, "reanalisis.json", res)


def cmd_xema(out, fin):
    quote = ",".join(f"'{e}'" for e in XEMA)
    filas = socrata({"$select": "codi_estacio,date_trunc_ymd(data_lectura) as d,avg(valor_lectura) as v,count(*) as n",
                     "$where": f"codi_variable='38' AND valor_lectura>=0 AND valor_lectura<=8000 "
                               f"AND codi_estacio in({quote})",
                     "$group": "codi_estacio,d", "$order": "codi_estacio,d", "$limit": "300000"})
    meta = {m["codi_estacio"]: m for m in json.loads(get(
        "https://analisi.transparenciacatalunya.cat/resource/yqwd-vj5e.json?$limit=2000"))}
    obs = {}
    for x in filas:
        if int(x["n"]) < 24:
            continue
        f = x["d"][:10]
        e = XEMA_ALIAS.get(x["codi_estacio"], x["codi_estacio"])
        obs.setdefault(e, {})[f] = gneu_cm(f, float(x["v"]))
    est = sorted(obs)
    ld = open_meteo("era5_land", "snow_depth_mean", [(float(meta[e]["latitud"]), float(meta[e]["longitud"]))
                                                     for e in est], fin)
    res = {"fuente": "Meteocat XEMA (variable 38, datos abiertos nzvn-apee) frente a ERA5-Land (Open-Meteo)",
           "correccion_unidades": f"valores anteriores al {GNEU_CORTE_CM} divididos entre 10 (mm → cm)",
           "estaciones": {}}
    for e, l_ in zip(est, ld):
        o = media_temporada(obs[e], 121)
        r = media_temporada(dict(zip(l_["daily"]["time"], [None if v is None else v * 100
                                                          for v in l_["daily"]["snow_depth_mean"]])), 121)
        comunes = sorted(s for s in o if s in r and s >= 2009)
        if len(comunes) < 8:
            continue
        ov = {etiqueta(s): o[s] for s in comunes}
        res["estaciones"][e] = {
            "nombre": meta[e]["nom_estacio"], "altitud_m": float(meta[e]["altitud"]),
            "celda_era5_land_m": l_["elevation"], "n_temporadas": len(comunes),
            "spearman_obs_era5_land": _r2(spearman([o[s] for s in comunes], [r[s] for s in comunes])),
            "temporadas": {etiqueta(s): {"obs_cm": round(o[s], 1), "era5_land_cm": round(r[s], 1),
                                         "puesto_obs": puesto(ov, etiqueta(s))} for s in comunes}}
    escribir(out, "xema.json", res)


def cmd_mf(out, fin):
    filas = {}
    for dep in ("66", "09"):
        lista = get(f"https://meteofrance.s3.sbg.io.cloud.ovh.net/?list-type=2&prefix=data/synchro_ftp/BASE/QUOT/Q_{dep}_"
                    ).decode()
        claves = [k for k in __import__("re").findall(r"<Key>([^<]+)</Key>", lista)
                  if k.endswith("_autres-parametres.csv.gz") and ("previous" in k or "latest" in k)]
        for k in claves:
            texto = gzip.decompress(get("https://meteofrance.s3.sbg.io.cloud.ovh.net/" + k)).decode("utf-8")
            for row in csv.DictReader(io.StringIO(texto), delimiter=";"):
                p = row["NUM_POSTE"].strip()
                if p not in MF_POSTES or not row.get("NEIGETOT06", "").strip():
                    continue
                d = row["AAAAMMJJ"].strip()
                filas.setdefault(p, {"alt": row["ALTI"].strip(), "nom": row["NOM_USUEL"].strip(), "d": {}})[
                    "d"][f"{d[:4]}-{d[4:6]}-{d[6:]}"] = float(row["NEIGETOT06"])
    res = {"fuente": "Météo-France, observación diaria QUOT 66 y 09 (NEIGETOT06, cm), Licence Ouverte 2.0",
           "estaciones": {}}
    for p, x in sorted(filas.items()):
        m = media_temporada(x["d"], 90)
        if len(m) < 8:
            continue
        ser = {etiqueta(s): v for s, v in m.items()}
        res["estaciones"][p] = {
            "nombre": MF_POSTES[p], "nom_usuel": x["nom"], "altitud_m": float(x["alt"]), "n_temporadas": len(m),
            "desde": etiqueta(min(m)), "hasta": etiqueta(max(m)), "media_cm": round(st.mean(m.values()), 1),
            "seleccion": {etiqueta(s): {"cm": round(m[s], 1), "puesto": puesto(ser, etiqueta(s))}
                          for s in SELECCION if s in m},
            "top3": [[k, round(v, 1)] for k, v in sorted(ser.items(), key=lambda kv: -kv[1])[:3]],
            "temporadas_cm": {k: round(v, 1) for k, v in sorted(ser.items())}}
    escribir(out, "mf.json", res)


def aemet(ruta, key):
    meta = json.loads(get("https://opendata.aemet.es/opendata" + ruta,
                          headers={"api_key": key, "Accept": "application/json"}).decode("utf-8-sig"))
    if int(meta.get("estado", 0)) != 200 or not meta.get("datos"):
        raise RuntimeError(f"AEMET estado={meta.get('estado')} {meta.get('descripcion')}")
    # La URL de datos la elige el servidor: la clave solo viaja si sigue siendo opendata.aemet.es por HTTPS.
    u = urllib.parse.urlparse(meta["datos"])
    mismo = u.scheme == "https" and u.hostname == "opendata.aemet.es"
    raw = get(meta["datos"], headers={"api_key": key} if mismo else {})
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return json.loads(raw.decode(enc))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
    raise RuntimeError("JSON de AEMET ilegible")


def mes_aemet(fecha):
    """AEMET da «AAAA-M» sin cero a la izquierda; el mes 13 es el resumen anual (se descarta)."""
    try:
        y, m = (int(x) for x in str(fecha).split("-")[:2])
    except ValueError:
        return None
    return f"{y}-{m:02d}" if 1 <= m <= 12 else None


def numero(v):
    if str(v).strip().lower() == "ip":  # precipitación inapreciable
        return 0.0
    try:
        return float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return None


def cmd_aemet(out, fin):
    key = os.environ.get("AEMET_API_KEY", "")
    if not key:
        raise SystemExit("sin AEMET_API_KEY: esta suborden se ejecuta en GitHub Actions (temporadas-aemet.yml)")
    inv = aemet("/api/valores/climatologicos/inventarioestaciones/todasestaciones", key)
    cand = [e for e in inv if "MOLINA" in e.get("nombre", "").upper() and e.get("provincia", "").upper() == "GIRONA"]
    if not cand:
        raise SystemExit("La Molina no aparece en el inventario de AEMET")
    est = cand[0]
    print(f"estación: {est['indicativo']} {est['nombre']} {est.get('altitud')} m")
    filas = []
    a = 1956
    ultimo = int(fin[:4])
    while a <= ultimo:
        b = min(a + 2, ultimo)
        try:
            filas += aemet(f"/api/valores/climatologicos/mensualesanuales/datos/anioini/{a}/aniofin/{b}"
                           f"/estacion/{est['indicativo']}", key)
        except RuntimeError as exc:  # años sin datos: AEMET devuelve 404 en el envoltorio
            print(f"  {a}-{b}: {exc}")
        a = b + 1
        time.sleep(2)
    meses = {}
    for r in filas:
        mes = mes_aemet(r.get("fecha"))
        if mes is None:
            continue
        meses[mes] = {"dias_nieve": numero(r.get("n_nie")), "precip_mm": numero(r.get("p_mes")),
                        "t_media_c": numero(r.get("tm_mes")), "dias_granizo": numero(r.get("n_gra"))}
    temporadas = {}
    for mes, v in meses.items():
        s = temporada(mes + "-01")
        if s is None:
            continue
        t = temporadas.setdefault(s, {"meses": 0, "dias_nieve": 0.0, "precip_mm": 0.0, "t": []})
        if v["dias_nieve"] is None or v["precip_mm"] is None or v["t_media_c"] is None:
            continue
        t["meses"] += 1
        t["dias_nieve"] += v["dias_nieve"]
        t["precip_mm"] += v["precip_mm"]
        t["t"].append(v["t_media_c"])
    completas = {etiqueta(s): {"dias_nieve": t["dias_nieve"], "precip_mm": round(t["precip_mm"], 1),
                               "t_media_c": round(st.mean(t["t"]), 2)}
                 for s, t in sorted(temporadas.items()) if t["meses"] == 6}
    res = {"fuente": f"AEMET OpenData, valores climatológicos mensuales, estación {est['indicativo']} "
                     f"({est['nombre']}, {est.get('altitud')} m). © AEMET",
           "nota": "AEMET no publica el espesor de nieve en los valores climatológicos; se usan los días de nieve.",
           "estacion": {k: est.get(k) for k in ("indicativo", "nombre", "altitud", "latitud", "longitud")},
           "n_temporadas": len(completas), "temporadas": completas}
    if completas:
        dn = {k: v["dias_nieve"] for k, v in completas.items()}
        tm = {k: v["t_media_c"] for k, v in completas.items()}
        res["puestos"] = {etiqueta(s): {"dias_nieve": puesto(dn, etiqueta(s)), "t_media_calida": puesto(tm, etiqueta(s))}
                          for s in SELECCION if etiqueta(s) in completas}
        ks = sorted(completas)
        r_ = pearson([tm[k] for k in ks], [dn[k] for k in ks]) if len(ks) >= 3 else None
        res["correlacion_t_dias_nieve"] = "UNKNOWN" if r_ is None else round(r_, 2)
    escribir(out, "aemet_la_molina.json", res)


def escribir(out, nombre, obj):
    os.makedirs(out, exist_ok=True)
    obj = {"generado": date.today().isoformat(), "experimental": True, **obj}
    with open(os.path.join(out, nombre), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print("escrito", os.path.join(out, nombre))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("orden", choices=["reanalisis", "xema", "mf", "aemet"])
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--fin", default=date.today().isoformat(), help="último día (AAAA-MM-DD)")
    a = ap.parse_args(argv)
    {"reanalisis": cmd_reanalisis, "xema": cmd_xema, "mf": cmd_mf, "aemet": cmd_aemet}[a.orden](a.out, a.fin)


if __name__ == "__main__":
    sys.exit(main())
