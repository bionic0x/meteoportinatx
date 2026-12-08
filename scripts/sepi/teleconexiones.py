"""SEPI · teleconexiones sobre el ranking de 58 inviernos (plan en docs/SEPI-TELECONEXIONES.md §1).

Uso:
    SEPI_DATA=<carpeta fuera del repo con tele_index.nh, oni.ascii.txt y
    norm.daily.nao.cdas.z500.19500101_current.csv> python scripts/sepi/teleconexiones.py

Descarga (NOAA CPC, dominio público):
    https://ftp.cpc.ncep.noaa.gov/wd52dg/data/indices/tele_index.nh
    https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt
    https://ftp.cpc.ncep.noaa.gov/cwlinks/norm.daily.nao.cdas.z500.19500101_current.csv

Escribe en docs/datos/sepi-telecon/. Diagnóstico: índices del mismo invierno, nunca predictores.
"""
from __future__ import annotations

import csv
import hashlib
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import telecon_core as tc  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RANKINGS = ROOT / "docs/datos/sepi-f03-v2/rankings_v2.csv"
OUT = ROOT / "docs/datos/sepi-telecon"
DOMAINS = ["Couserans (control)", "Haute-Ariège", "Orlu–St-Barthélemy",
           "Andorra", "Capcir–Puymorens", "Cerdagne–Canigou"]
EAST = ["Andorra", "Capcir–Puymorens", "Cerdagne–Canigou"]
NORTH = ["Couserans (control)", "Haute-Ariège", "Orlu–St-Barthélemy"]
H1 = ["NAO", "EA", "EAWR", "SCA", "NAO_dias_neg"]
H5 = ["ONI_DJF"]
ALTS = ("1800", "2100")
FOCUS = {1995: "1995–96", 1996: "1996–97", 1997: "1997–98", 2015: "2015–16", 2025: "2025–26"}


def load_targets():
    series: dict[tuple[str, str], dict[int, float]] = {}
    with open(RANKINGS, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["geo"] == "llano" and r["alt"] in ALTS and r["dominio"] in DOMAINS:
                series.setdefault((r["dominio"], r["alt"]), {})[int(r["season"])] = float(r["I"])
    return series


def correlate(index_by_winter, target, winters, name_idx, name_tgt, family):
    ws = [w for w in winters if index_by_winter.get(w, {}).get(name_idx) is not None and w in target]
    a = [index_by_winter[w][name_idx] for w in ws]
    b = [target[w] for w in ws]
    rho = tc.spearman(a, b)
    lo, hi = tc.block_bootstrap_ci(a, b)
    p = tc.permutation_p(a, b)
    return {"familia": family, "indice": name_idx, "objetivo": name_tgt, "n": len(ws),
            "inviernos": f"{ws[0]}–{ws[-1] + 1}" if ws else "", "rho": rho, "ic95_inf": lo, "ic95_sup": hi, "p_perm": p}


def run(data_dir: Path, first=None, label="principal"):
    tele = tc.parse_tele((data_dir / "tele_index.nh").read_text(encoding="utf-8", errors="replace"))
    oni = tc.parse_oni((data_dir / "oni.ascii.txt").read_text(encoding="utf-8", errors="replace"))
    nao = tc.parse_daily_nao((data_dir / "norm.daily.nao.cdas.z500.19500101_current.csv").read_text(encoding="utf-8"))
    idx = tc.winter_indices(tele, oni, nao)
    targets = load_targets()
    winters = sorted(set.intersection(*(set(s) for s in targets.values())))
    if first is not None:
        winters = [w for w in winters if w >= first]
    rows = []
    for fam, names in (("H1", H1), ("H5", H5)):
        for name in names:
            for dom in DOMAINS:
                for alt in ALTS:
                    rows.append(correlate(idx, targets[(dom, alt)], winters, name, f"{dom} · llano {alt} m", fam))
    # H1-V: contraste oriental menos septentrional, llano a 1.800 m
    deo = {w: sum(targets[(d, "1800")][w] for d in EAST) / 3 - sum(targets[(d, "1800")][w] for d in NORTH) / 3
           for w in winters}
    for name in H1 + H5:
        rows.append(correlate(idx, deo, winters, name, "ΔEO oriental − septentrional · llano 1800 m", "H1-V"))
    for fam in ("H1", "H5", "H1-V"):
        sub = [r for r in rows if r["familia"] == fam and r["p_perm"] is not None]
        for r, q in zip(sub, tc.bh_qvalues([r["p_perm"] for r in sub])):
            r["q_bh"] = q
            r["asociacion"] = q < 0.10
    for r in rows:
        r["analisis"] = label
    return idx, targets, winters, rows, deo


def composites(idx, targets, winters):
    groups = {"El Niño ONI≥1,0": lambda v: v >= 1.0, "El Niño fuerte ONI≥1,5": lambda v: v >= 1.5,
              "La Niña ONI≤−1,0": lambda v: v <= -1.0}
    out = []
    for gname, cond in groups.items():
        ws = [w for w in winters if idx.get(w, {}).get("ONI_DJF") is not None and cond(idx[w]["ONI_DJF"])]
        for dom in DOMAINS:
            ser = {w: targets[(dom, "1800")][w] for w in winters}
            pct = [tc.percentile_rank(ser, w) for w in ws]
            mean = sum(pct) / len(pct) if pct else None
            lo = hi = None
            if len(pct) >= 2:
                rng = random.Random(20261207)
                boots = sorted(sum(rng.choice(pct) for _ in pct) / len(pct) for _ in range(5000))
                lo, hi = boots[125], boots[4874]
            # Aleatorización: n inviernos al azar de los 58, bilateral respecto a la mediana (50).
            # El IC bootstrap iid con n = 6–9 es optimista; esta p es la que cuenta.
            p_rand = None
            if pct:
                allp = [tc.percentile_rank(ser, w) for w in winters]
                rng2 = random.Random(20261208)
                dev = abs(mean - 50)
                hits = sum(abs(sum(rng2.sample(allp, len(pct))) / len(pct) - 50) >= dev - 1e-9 for _ in range(20000))
                p_rand = (hits + 1) / 20001
            out.append({"grupo": gname, "dominio": dom, "n": len(ws),
                        "inviernos": " ".join(f"{w}–{str(w + 1)[2:]}" for w in ws),
                        "percentil_medio": mean, "ic95_inf_bootstrap_iid": lo, "ic95_sup_bootstrap_iid": hi,
                        "p_aleatorizacion": p_rand})
    return out


def write_csv(path, rows):
    if not rows:
        return
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.4f}" if isinstance(v, float) else v) for k, v in r.items()})


def main():
    data = os.environ.get("SEPI_DATA")
    if not data:
        sys.exit("Falta SEPI_DATA (carpeta fuera del repo con los ficheros de CPC).")
    data_dir = Path(data).resolve()
    if ROOT in data_dir.parents or data_dir == ROOT:
        sys.exit("SEPI_DATA debe estar fuera del repositorio.")
    OUT.mkdir(parents=True, exist_ok=True)
    idx, targets, winters, rows, deo = run(data_dir)
    _, _, w85, rows85, _ = run(data_dir, first=1985, label="sensibilidad 1985–2026")
    write_csv(OUT / "correlaciones.csv", rows + rows85)
    write_csv(OUT / "indices_invierno.csv", [{"invierno": f"{w}–{str(w + 1)[2:]}", **idx[w],
                                              "dEO_1800": deo[w]} for w in winters])
    write_csv(OUT / "composites_enso.csv", composites(idx, targets, winters))
    focus = []
    for w, lab in FOCUS.items():
        rec = {"invierno": lab, **{k: idx[w].get(k) for k in H1 + H5}}
        for dom in DOMAINS:
            ser = {x: targets[(dom, "1800")][x] for x in winters}
            rec[f"pct {dom} 1800"] = tc.percentile_rank(ser, w)
        focus.append(rec)
    write_csv(OUT / "inviernos_referencia.csv", focus)
    sig = [r for r in rows if r.get("asociacion")]
    sig85 = [r for r in rows85 if r.get("asociacion")]
    inputs = ["tele_index.nh", "oni.ascii.txt", "norm.daily.nao.cdas.z500.19500101_current.csv"]
    hashes = [f"  {n}: sha256 {hashlib.sha256((data_dir / n).read_bytes()).hexdigest()}" for n in inputs]
    lines = ["Ficheros de entrada (NOAA CPC revisa sus índices; la huella identifica la descarga usada):", *hashes,
             f"Inviernos: {len(winters)} ({winters[0]}–{winters[0] + 1} a {winters[-1]}–{winters[-1] + 1}); pruebas: "
             f"H1 {sum(r['familia'] == 'H1' for r in rows)}, H5 {sum(r['familia'] == 'H5' for r in rows)}, "
             f"H1-V {sum(r['familia'] == 'H1-V' for r in rows)}",
             f"Asociaciones con q<0,10 (principal): {len(sig)}; sensibilidad 1985–2026: {len(sig85)}"]
    for r in sorted(sig, key=lambda r: r["q_bh"]):
        lines.append(f"  {r['familia']} {r['indice']} ~ {r['objetivo']}: rho={r['rho']:.2f} "
                     f"[{r['ic95_inf']:.2f}; {r['ic95_sup']:.2f}] p={r['p_perm']:.4f} q={r['q_bh']:.3f}")
    (OUT / "resumen.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
