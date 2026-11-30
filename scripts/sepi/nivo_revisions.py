#!/usr/bin/env python3
"""SEPI-OPS: mide las revisiones del CSV nivológico de Météo-France a partir de las copias diarias del archivo.

Lee las copias que guarda DATA-PERSIST (`snapshots/AAAA/MM/DD/HHMMZ/nivo/simulacion_nivologica_69-74_llano.csv.gz`,
con su `manifest.json`) y, para cada clave (macizo, fecha simulada, altitud), compara el valor de cada copia con
el de la primera copia en que apareció.

    python scripts/sepi/nivo_revisions.py --root ARCHIVO/snapshots [--out DIR]

Salidas (en --out):
- `revisiones.csv`: una fila por cambio observado (clave, variable, valor anterior, valor nuevo, copias implicadas);
- `serie_en_emision.csv`: la serie «tal como estaba disponible», es decir, el valor de cada fecha en la **primera**
  copia que la contiene, con la hora de esa copia. Es la base de un M0c-O prospectivo;
- `resumen.json`: copias leídas, días sin copia (huecos declarados, nunca rellenados), claves con revisión y
  cambio absoluto máximo por variable.

Solo describe lo observado en el archivo. No evalúa ningún modelo, no modifica F05 y no infiere revisiones de
días sin copia. Las copias se verifican con el SHA-256 del manifiesto; una copia que no coincide se descarta y se
declara.
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
from datetime import datetime, timedelta
from pathlib import Path

NIVO_NAME = "nivo/simulacion_nivologica_69-74_llano.csv.gz"
VARS = ("neigetot", "equivalent_eau")
KEY = ("num_massif", "dat", "altitude")


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def load_copies(root):
    """[(capturado_utc, {clave: {var: valor}})] en orden cronológico, y lista de copias descartadas."""
    copies, rejected = [], []
    for m in sorted(Path(root).glob("*/*/*/*/manifest.json")):
        try:
            man = json.loads(m.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            rejected.append(f"{m}: manifiesto ilegible")
            continue
        info = man.get("ficheros", {}).get(NIVO_NAME)
        if not info or info.get("estado") == "AUSENTE":
            continue
        f = m.parent / NIVO_NAME
        try:
            raw = f.read_bytes()
        except OSError:
            rejected.append(f"{f}: falta en disco")
            continue
        if hashlib.sha256(raw).hexdigest() != info.get("sha256"):
            rejected.append(f"{f}: SHA-256 distinto del manifiesto")
            continue
        rows = csv.DictReader(io.StringIO(gzip.decompress(raw).decode("utf-8")), delimiter=";")
        table = {tuple(r[k] for k in KEY): {v: _num(r.get(v)) for v in VARS} for r in rows}
        copies.append((datetime.fromisoformat(man["capturado_utc"]), table))
    return copies, rejected


def analyse(copies):
    first, last_seen, revisions = {}, {}, []
    for when, table in copies:
        for key, vals in table.items():
            if key not in first:
                first[key] = (when, vals)
            else:
                prev_when, prev = last_seen[key]
                for v in VARS:
                    if prev[v] != vals[v]:
                        revisions.append({"num_massif": key[0], "dat": key[1], "altitude": key[2], "variable": v,
                                          "valor_anterior": prev[v], "valor_nuevo": vals[v],
                                          "copia_anterior_utc": prev_when.isoformat(), "copia_nueva_utc": when.isoformat()})
            last_seen[key] = (when, vals)
    return first, revisions


def missing_days(copies):
    if not copies:
        return []
    days = {w.date() for w, _ in copies}
    d, end, out = min(days), max(days), []
    while d <= end:
        if d not in days:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def summary(copies, rejected, first, revisions):
    by_var = {}
    for r in revisions:
        a, b = r["valor_anterior"], r["valor_nuevo"]
        delta = abs(b - a) if a is not None and b is not None else None
        s = by_var.setdefault(r["variable"], {"cambios": 0, "max_cambio_abs": None, "a_o_desde_vacio": 0})
        s["cambios"] += 1
        if delta is None:
            s["a_o_desde_vacio"] += 1
        else:
            s["max_cambio_abs"] = max(s["max_cambio_abs"] or 0, delta)
    return {"copias_leidas": len(copies), "copias_descartadas": rejected,
            "primera_copia_utc": copies[0][0].isoformat() if copies else None,
            "ultima_copia_utc": copies[-1][0].isoformat() if copies else None,
            "dias_sin_copia": missing_days(copies),
            "claves": len(first), "claves_revisadas": len({(r["num_massif"], r["dat"], r["altitude"]) for r in revisions}),
            "por_variable": by_var,
            "nota": "Descriptivo. Solo cambios entre copias existentes; un día sin copia no permite afirmar nada."}


def write(out, first, revisions, summ):
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "revisiones.csv", "w", newline="", encoding="utf-8") as fh:
        cols = ["num_massif", "dat", "altitude", "variable", "valor_anterior", "valor_nuevo",
                "copia_anterior_utc", "copia_nueva_utc"]
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        w.writerows(revisions)
    with open(out / "serie_en_emision.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow([*KEY, *VARS, "primera_copia_utc"])
        for key in sorted(first):
            when, vals = first[key]
            w.writerow([*key, *(vals[v] for v in VARS), when.isoformat()])
    (out / "resumen.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", required=True, type=Path)
    ap.add_argument("--out", type=Path, default=Path("sepi-ops-revisiones"))
    a = ap.parse_args(argv)
    copies, rejected = load_copies(a.root)
    first, revisions = analyse(copies)
    summ = summary(copies, rejected, first, revisions)
    write(a.out, first, revisions, summ)
    print(f"{summ['copias_leidas']} copias; {summ['claves_revisadas']} claves revisadas; "
          f"{len(summ['dias_sin_copia'])} días sin copia; {len(rejected)} copias descartadas")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

