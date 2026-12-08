"""SEPI · núcleo del análisis de teleconexiones (diagnóstico, docs/SEPI-TELECONEXIONES.md).

Solo biblioteca estándar: lectura de los ficheros de NOAA CPC, agregación por invierno,
Spearman con empates, bootstrap de bloques móviles, permutación y FDR de Benjamini–Hochberg.
El invierno `Y` es el que empieza en diciembre de Y (convención de rankings_v2.csv).
"""
from __future__ import annotations

import math
import random
from collections import defaultdict

MISSING = -99.0
TELE_COLS = {"NAO": 2, "EA": 3, "EAWR": 7, "SCA": 8}   # columnas de tele_index.nh (0 = año)
WINTER_MONTHS = (12, 1, 2, 3)


def parse_tele(text: str) -> dict[tuple[int, int], dict[str, float]]:
    """Filas «año mes NAO EA WP EP/NP PNA EA/WR SCA TNH POL PT var» → {(año, mes): índices}.

    Los campos pueden ir pegados («-1.88-99.90»); se separan por el ancho fijo de 6 caracteres.
    """
    out: dict[tuple[int, int], dict[str, float]] = {}
    for line in text.splitlines():
        head = line[:8].split()
        if len(head) != 2 or not (head[0].isdigit() and head[1].isdigit()):
            continue
        year, month = int(head[0]), int(head[1])
        if not 1 <= month <= 12:
            continue
        body = line[8:]
        vals = [body[i:i + 6] for i in range(0, 60, 6)]
        row = {}
        for name, col in TELE_COLS.items():
            try:
                v = float(vals[col - 2])
            except (ValueError, IndexError):
                v = None
            row[name] = None if v is None or v <= MISSING else v
        out[(year, month)] = row
    return out


def parse_oni(text: str) -> dict[tuple[str, int], float]:
    out = {}
    for line in text.splitlines():
        p = line.split()
        if len(p) == 4 and p[1].isdigit():
            try:
                out[(p[0], int(p[1]))] = float(p[3])
            except ValueError:
                continue
    return out


def parse_daily_nao(text: str) -> dict[tuple[int, int, int], float]:
    out = {}
    for line in text.splitlines()[1:]:
        p = line.split(",")
        if len(p) != 4:
            continue
        try:
            v = float(p[3])
        except ValueError:
            continue
        if math.isfinite(v):
            out[(int(p[0]), int(p[1]), int(p[2]))] = v
    return out


def winter_of(year: int, month: int) -> int | None:
    """Mes → invierno que empieza en diciembre; None fuera de diciembre–marzo."""
    if month == 12:
        return year
    if month in (1, 2, 3):
        return year - 1
    return None


def winter_indices(tele, oni, daily_nao) -> dict[int, dict[str, float | None]]:
    """Índices por invierno. Un invierno con algún mes ausente queda en None (nunca se rellena)."""
    acc: dict[int, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    for (y, m), row in tele.items():
        w = winter_of(y, m)
        if w is not None:
            for k, v in row.items():
                acc[w][k].append(v)
    days: dict[int, list[float]] = defaultdict(list)
    for (y, m, _d), v in daily_nao.items():
        w = winter_of(y, m)
        if w is not None:
            days[w].append(v)
    out = {}
    for w in sorted(set(acc) | set(days)):
        rec: dict[str, float | None] = {}
        for k in TELE_COLS:
            vals = acc[w][k]
            # redondeo: medias iguales de meses distintos deben empatar en el rango (coma flotante)
            rec[k] = round(sum(vals) / 4, 6) if len(vals) == 4 and None not in vals else None
        d = days.get(w, [])
        expected = 31 + 31 + (29 if _leap(w + 1) else 28) + 31
        rec["NAO_dias_neg"] = float(sum(1 for v in d if v <= -1)) if len(d) == expected else None
        rec["ONI_DJF"] = oni.get(("DJF", w + 1))
        out[w] = rec
    return out


def _leap(y: int) -> bool:
    return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)


def ranks(xs: list[float]) -> list[float]:
    """Rangos medios (empates → media), base 1."""
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            r[order[k]] = avg
        i = j + 1
    return r


def pearson(a: list[float], b: list[float]) -> float | None:
    n = len(a)
    if n < 3:
        return None
    ma, mb = sum(a) / n, sum(b) / n
    sab = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    saa = sum((x - ma) ** 2 for x in a)
    sbb = sum((y - mb) ** 2 for y in b)
    if saa == 0 or sbb == 0:
        return None
    return sab / math.sqrt(saa * sbb)


def spearman(a: list[float], b: list[float]) -> float | None:
    return pearson(ranks(a), ranks(b))


def block_bootstrap_ci(a, b, *, block=3, reps=5000, seed=20261207, alpha=0.05):
    """IC de Spearman por bootstrap de bloques móviles (conserva la autocorrelación entre inviernos)."""
    n = len(a)
    rng = random.Random(seed)
    starts = n - block + 1
    vals = []
    for _ in range(reps):
        idx: list[int] = []
        while len(idx) < n:
            s = rng.randrange(starts)
            idx.extend(range(s, s + block))
        idx = idx[:n]
        r = spearman([a[i] for i in idx], [b[i] for i in idx])
        if r is not None:
            vals.append(r)
    if not vals:
        return None, None
    vals.sort()
    lo = vals[int(alpha / 2 * len(vals))]
    hi = vals[min(len(vals) - 1, int((1 - alpha / 2) * len(vals)))]
    return lo, hi


def permutation_p(a, b, *, reps=10000, seed=20261207):
    """p bilateral de Spearman por permutación de inviernos, con la corrección (k+1)/(n+1)."""
    ra, rb = ranks(a), ranks(b)
    obs = pearson(ra, rb)
    if obs is None:
        return None
    rng = random.Random(seed)
    perm = list(rb)
    hits = 0
    for _ in range(reps):
        rng.shuffle(perm)
        r = pearson(ra, perm)
        if r is not None and abs(r) >= abs(obs) - 1e-12:
            hits += 1
    return (hits + 1) / (reps + 1)


def bh_qvalues(ps: list[float]) -> list[float]:
    """q de Benjamini–Hochberg, monótonas y acotadas en 1, en el orden de entrada."""
    m = len(ps)
    order = sorted(range(m), key=lambda i: ps[i])
    q = [0.0] * m
    prev = 1.0
    for rank in range(m, 0, -1):
        i = order[rank - 1]
        prev = min(prev, ps[i] * m / rank)
        q[i] = min(prev, 1.0)
    return q


def percentile_rank(values: dict[int, float], winter: int) -> float | None:
    """Percentil (0–100) de un invierno dentro de su serie; mayor = más nieve."""
    if winter not in values:
        return None
    v = values[winter]
    below = sum(1 for x in values.values() if x < v)
    equal = sum(1 for x in values.values() if x == v)
    return 100.0 * (below + 0.5 * equal) / len(values)
