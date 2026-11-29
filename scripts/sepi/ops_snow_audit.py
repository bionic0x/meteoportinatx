#!/usr/bin/env python3
"""SEPI-OPS: disponibilidad operacional de altura de nieve (HS) y equivalente en agua (SWE) en torno al 1 de marzo.

Solo audita **disponibilidad** (si hay dato y desde cuándo), no evalúa ningún modelo. Uso:

    python scripts/sepi/ops_snow_audit.py --mf-dir DIR --nivo-csv FICHERO [--out docs/datos/sepi-ops]

- DIR: ficheros horarios de Météo-France H_09_* y H_66_* (Licence Ouverte 2.0), los mismos que usa
  scripts/geo07_coverage.py.
- FICHERO: donnees_nivologiques_<año en curso>.csv.gz del «Modèle de Simulation Nivologique» (Licence Ouverte 2.0),
  https://meteofrance.s3.sbg.io.cloud.ovh.net/data/REF_CC/NIVO/
- XEMA (variable 38, espesor de nieve) por conteos agregados en la API de datos abiertos de la Generalitat.
"""
import argparse
import csv
import gzip
import hashlib
import json
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

YEARS = range(2010, 2027)
WINDOW = ((2, 27), (3, 1))           # 27-feb a 1-mar: dato utilizable para una emisión el 1 de marzo
MF_SNOW = ["NEIGETOT", "CHARGENEIGE"]  # altura total (cm) y carga de nieve (kg/m², equivalente a SWE)
XEMA = "https://analisi.transparenciacatalunya.cat/resource/"
MASSIFS = {"69", "70", "71", "72", "73", "74"}


def in_window(d):
    return date(d.year, *WINDOW[0]) <= d <= date(d.year, *WINDOW[1])


def mf_snow(paths):
    meta, days = {}, defaultdict(lambda: defaultdict(set))
    for p in paths:
        with gzip.open(p, "rt", encoding="utf-8", errors="replace") as f:
            r = csv.reader(f, delimiter=";")
            ix = {k: i for i, k in enumerate(next(r))}
            for row in r:
                got = [v for v in MF_SNOW if row[ix[v]].strip()]
                if not got:
                    continue
                k, ts = row[ix["NUM_POSTE"]], row[ix["AAAAMMJJHH"]]
                meta.setdefault(k, (row[ix["NOM_USUEL"]].strip(), float(row[ix["LAT"]]), float(row[ix["LON"]]),
                                    int(float(row[ix["ALTI"]] or 0))))
                d = date(int(ts[:4]), int(ts[4:6]), int(ts[6:8]))
                for v in got:
                    days[k][v].add(d)
    rows = []
    for k, (n, la, lo, alt) in meta.items():
        for v in MF_SNOW:
            ds = days[k][v]
            yrs = sorted({d.year for d in ds if in_window(d)})
            rows.append(["Météo-France", k, n, la, lo, alt, v, len(ds), len(yrs), " ".join(map(str, yrs)),
                         min(ds).isoformat() if ds else "", max(ds).isoformat() if ds else ""])
    return rows


def _get(path, params):
    with urllib.request.urlopen(XEMA + path + "?" + urllib.parse.urlencode(params), timeout=180) as resp:
        return json.load(resp)


def xema_snow():
    st = _get("nzvn-apee.json", {"$select": "codi_estacio,count(*) as n,min(data_lectura) as a,max(data_lectura) as b",
                                 "$where": "codi_variable='38'", "$group": "codi_estacio", "$limit": "500"})
    meta = {r["codi_estacio"]: r for r in _get("yqwd-vj5e.json", {"$limit": "1000"})}
    yrs = defaultdict(list)
    for y in YEARS:
        rows = _get("nzvn-apee.json", {"$select": "codi_estacio,count(*) as n", "$group": "codi_estacio", "$limit": "500",
                                       "$where": f"codi_variable='38' AND data_lectura >= '{y}-02-27T00:00:00'"
                                                 f" AND data_lectura < '{y}-03-02T00:00:00'"})
        for r in rows:
            yrs[r["codi_estacio"]].append(y)
    out = []
    for r in st:
        m = meta.get(r["codi_estacio"], {})
        la, lo = float(m.get("latitud") or 0), float(m.get("longitud") or 0)
        if la > 42.15 and lo < 2.6:                      # Pirineo catalán
            out.append(["Meteocat XEMA", r["codi_estacio"], m.get("nom_estacio", ""), la, lo, int(float(m.get("altitud") or 0)),
                        "38 (espesor de nieve)", int(r["n"]), len(yrs[r["codi_estacio"]]),
                        " ".join(map(str, yrs[r["codi_estacio"]])), r["a"][:10], r["b"][:10]])
    return out


def nivo_csv(path):
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
        r = csv.reader(f, delimiter=";")
        head = next(r)
        dates, mar1 = set(), {}
        for row in r:
            dates.add(row[1])
            if row[0] in MASSIFS and row[2] == "2100" and row[3] == "-1" and row[1].endswith("0301"):
                mar1[row[0]] = {"neigetot_cm": row[5], "equivalent_eau_kg_m2": row[6]}
    return {"columnas": head, "primera_fecha": min(dates), "ultima_fecha": max(dates), "dias": len(dates),
            "valor_1_marzo_2100_llano": mar1}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--mf-dir", required=True, type=Path)
    ap.add_argument("--nivo-csv", required=True, type=Path)
    ap.add_argument("--out", type=Path, default=Path("docs/datos/sepi-ops"))
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    paths = sorted(a.mf_dir.glob("H_*.csv.gz"))
    rows = mf_snow(paths) + xema_snow()
    rows.sort(key=lambda x: (x[0], -x[5], x[6]))
    with open(a.out / "estaciones_nieve.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["fuente", "id", "nombre", "lat", "lon", "alt_m", "variable", "dias_con_dato",
                    "anios_con_dato_27feb_1mar", "anios", "primer_dia", "ultimo_dia"])
        w.writerows(rows)
    meta = {"generado_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "ventana_emision": "27-feb a 1-mar de cada año, 2010–2026",
            "modelo_simulacion_nivologica": nivo_csv(a.nivo_csv) | {"fichero": a.nivo_csv.name,
                                                                    "sha256": hashlib.sha256(a.nivo_csv.read_bytes()).hexdigest()},
            "ficheros_mf": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
            "aviso": "Solo disponibilidad. No evalúa modelos ni contiene series de valores (salvo el SWE del 1-mar del CSV, "
                     "para documentar el formato)."}
    (a.out / "metadatos.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(rows)} filas")


if __name__ == "__main__":
    main()
