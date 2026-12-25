"""Control de calidad propio del albedo espectral de Col de Porte (Picard et al., 2017). Experimental.

El proveedor publica todas las medidas con el sol a menos de 75° del cenit, sin más filtro: sus controles solo se
aplicaron a otra tabla (superficie específica e impurezas). Aquí se clasifica cada espectro sin corregir ningún valor.
Las reglas se fijaron antes de ver qué fechas aceptaron los autores, para poder compararlas después.
"""
import argparse
import json
import struct
from array import array
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median
import sys

SOURCE_SHA256 = "630236e1c78e598e204fad0a331fa1d88c271918ce60091ef8c53e33be807c52"
RULE = {
    "core_nm": [400, 900], "visible_nm": [400, 500], "red_nm": [850, 880], "infrared_nm": [1020, 1040],
    "impossible": "algún valor fuera de 0-1 entre 400 y 900 nm",
    "covered_visible": 1.05, "covered_minutes": 90,
    "jump": 0.10, "jump_hours": 3, "jump_neighbours": 2,
    "infrared_ratio": [0.40, 0.90], "red_ratio_max": 1.05}
# Se comprueba con las fechas aceptadas por los autores cuando se disponga de su tabla; fijado sin haberla visto.
EXPECTED = {"match_minutes": 10, "not_impossible_min": 0.95, "usable_min": 0.90, "matched_min": 100}
TYPES = {1: ("b", 1), 2: ("c", 1), 3: ("h", 2), 4: ("i", 4), 5: ("f", 4), 6: ("d", 8)}


def netcdf3(raw):
    """Variables de un NetCDF clásico sin dimensión ilimitada: {nombre: (dimensiones, atributos, valores)}."""
    if raw[:4] not in (b"CDF\x01", b"CDF\x02"):
        raise ValueError("not a classic NetCDF")
    wide, pos = raw[3] == 2, 4

    def number():
        nonlocal pos
        pos += 4
        return struct.unpack(">i", raw[pos-4:pos])[0]

    def text():
        nonlocal pos
        n = number()
        out = raw[pos:pos+n].decode()
        pos += -(-n//4)*4
        return out

    def attributes():
        nonlocal pos
        tag, count, out = number(), number(), {}
        for _ in range(count if tag else 0):
            name, kind, n = text(), number(), number()
            code, size = TYPES[kind]
            data = raw[pos:pos+n*size]
            pos += -(-n*size//4)*4
            out[name] = data.decode() if code == "c" else list(struct.unpack(f">{n}{code}", data))
        return out
    if number():
        raise ValueError("record dimension not supported")
    tag, count = number(), number()
    dims = [(text(), number()) for _ in range(count if tag else 0)]
    attributes()
    tag, count = number(), number()
    out = {}
    for _ in range(count if tag else 0):
        name, shape = text(), [dims[number()] for _ in range(number())]
        attrs, kind, _size = attributes(), number(), number()
        begin = struct.unpack(">q" if wide else ">i", raw[pos:pos+(8 if wide else 4)])[0]
        pos += 8 if wide else 4
        n = 1
        for _, length in shape:
            n *= length
        code, size = TYPES[kind]
        values = array(code, raw[begin:begin+n*size])
        if len(values) != n:
            raise ValueError("truncated variable")
        if sys.byteorder == "little":
            values.byteswap()
        out[name] = [d for d, _ in shape], attrs, values
    return out


def features(raw):
    """Resumen de cada espectro; nada se corrige ni se recorta."""
    v = netcdf3(raw)
    dims, attrs, albedo = v["albedo"]
    wave, times = v["wavelength"][2], v["time"][2]
    if dims != ["time", "wavelength"] or attrs["units"].strip("\0") != "1" or v["wavelength"][1]["units"].strip("\0") != "nm":
        raise ValueError("unexpected layout or units")
    start = datetime.fromisoformat(v["time"][1]["units"].strip("\0").removeprefix("seconds since "))
    columns = {k: [i for i, w in enumerate(wave) if low <= w <= high] for k, (low, high) in
               (("core", RULE["core_nm"]), ("vis", RULE["visible_nm"]), ("red", RULE["red_nm"]), ("ir", RULE["infrared_nm"]))}
    out = []
    for n, t in enumerate(times):
        row = albedo[n*len(wave):(n+1)*len(wave)]
        core = [row[i] for i in columns["core"]]
        out.append({"utc": start+timedelta(seconds=t), "min": min(core), "max": max(core),
                    **{k: median(row[i] for i in columns[k]) for k in ("vis", "red", "ir")}})
    return out


def classify(rows):
    """IMPOSSIBLE, SUSPECT o USABLE, con sus motivos. Que sea USABLE no acredita que el valor sea correcto."""
    impossible = [not (r["min"] >= 0 and r["max"] <= 1) for r in rows]
    covered = [r["utc"] for r in rows if r["vis"] > RULE["covered_visible"]]
    out = []
    for r, bad in zip(rows, impossible):
        reasons = []
        if bad:
            reasons.append("OUT_OF_RANGE")
        else:
            if any(abs((r["utc"]-t).total_seconds()) <= 60*RULE["covered_minutes"] for t in covered):
                reasons.append("NEAR_COVERED_SENSOR")
            near = [q["vis"] for q, b in zip(rows, impossible) if not b and q is not r and q["utc"].date() == r["utc"].date()
                    and abs((q["utc"]-r["utc"]).total_seconds()) <= 3600*RULE["jump_hours"]]
            if len(near) >= RULE["jump_neighbours"] and abs(r["vis"]-median(near)) > RULE["jump"]:
                reasons.append("UNSTABLE")
            low, high = RULE["infrared_ratio"]
            if not low <= r["ir"]/r["red"] <= high or r["red"] > RULE["red_ratio_max"]*r["vis"]:
                reasons.append("NOT_SNOW_SHAPED")
        out.append({**r, "state": "IMPOSSIBLE" if bad else "SUSPECT" if reasons else "USABLE", "reasons": reasons})
    return out


def summary(rows):
    days = {r["utc"].date() for r in rows}
    usable = Counter(r["utc"].date() for r in rows if r["state"] == "USABLE")
    lost = sorted(str(d) for d in days-set(usable))
    return {"spectra": len(rows), "states": dict(Counter(r["state"] for r in rows)), "reasons": dict(Counter(x for r in rows for x in r["reasons"])),
            "days": len(days), "days_with_usable": len(usable), "days_with_3_or_more": sum(v >= 3 for v in usable.values()), "days_without_usable": lost}


def compare(rows, accepted):
    """Reglas propias frente a las horas aceptadas por los autores. No juzga las que ellos no evaluaron (cielo cubierto)."""
    found = []
    for t in accepted:
        r = min(rows, key=lambda r: abs(r["utc"]-t))
        if abs((r["utc"]-t).total_seconds()) <= 60*EXPECTED["match_minutes"]:
            found.append(r["state"])
    n = len(found)
    if n < EXPECTED["matched_min"]:
        return {"accepted": len(accepted), "matched": n, "verdict": "UNKNOWN"}
    good, usable = 1-found.count("IMPOSSIBLE")/n, found.count("USABLE")/n
    return {"accepted": len(accepted), "matched": n, "not_impossible": round(good, 3), "usable": round(usable, 3),
            "verdict": "CONSISTENT" if good >= EXPECTED["not_impossible_min"] and usable >= EXPECTED["usable_min"] else "INCONSISTENT"}


def day_shifts(rows, accepted, days=range(-3, 4)):
    """La misma comparación corriendo la tabla días enteros. Exploratorio: no sustituye al veredicto sin desfase."""
    stamps, out = {r["utc"] for r in rows}, {}
    for d in days:
        moved = [t+timedelta(days=d) for t in accepted]
        out[f"{d:+d}"] = {**{k: v for k, v in compare(rows, moved).items() if k != "accepted"}, "same_second": sum(t in stamps for t in moved)}
    return out


def accepted_times(text):
    """Horas de la tabla de PANGAEA en texto: cabecera entre /* */ y columnas separadas por tabuladores."""
    lines = text.split("*/", 1)[1].strip().splitlines() if text.startswith("/*") else []
    if not lines or not lines[0].startswith("Date/Time"):
        raise ValueError("not a PANGAEA text table")
    return sorted({datetime.fromisoformat(x.split("\t")[0]) for x in lines[1:] if x.strip()})


def main():
    from geo_obs_spatial_operator import sha
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True, help="Calibrated_snow_surface_albedo.nc archivado")
    p.add_argument("--accepted", type=Path, help="tabla de PANGAEA 874272 en texto")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    raw = a.source.read_bytes()
    if sha(raw) != SOURCE_SHA256:
        raise ValueError("source differs from the archived original")
    rows = classify(features(raw))
    doc = {"schema": "nivo-albedo-qc/1", "source_sha256": SOURCE_SHA256, "rule": RULE, "expected": EXPECTED, "summary": summary(rows),
           "authors": None, "attribution": "Picard, Arnaud y Dumont (2017), DOI 10.1594/PANGAEA.874272, CC BY 3.0",
           "spectra": [[f"{r['utc']:%Y-%m-%dT%H:%M:%S}", r["state"], r["reasons"], *(round(r[k], 3) for k in ("vis", "red", "ir"))] for r in rows]}
    if a.accepted:
        table = a.accepted.read_bytes()
        doc["authors"] = {"table_sha256": sha(table), **compare(rows, accepted_times(table.decode("utf-8"))),
                          "exploratory_table_shift_days": day_shifts(rows, accepted_times(table.decode("utf-8")))}
    spectra = ",\n  ".join(json.dumps(x, ensure_ascii=False) for x in doc.pop("spectra"))
    text = json.dumps(doc, ensure_ascii=False, indent=1).removesuffix("\n}")
    a.out.write_text(f'{text},\n "spectra": [\n  {spectra}\n ]\n}}\n', encoding="utf-8")
    print(json.dumps({"summary": doc["summary"], "authors": doc["authors"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
