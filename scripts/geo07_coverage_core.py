"""GEO-07, fase 07-2a: cálculo de cobertura de estaciones y universo de días elegibles (Python puro, probado en CI).

Solo mide **disponibilidad** (cuántas horas tienen dato). No lee ni resume ningún valor meteorológico, ni firmas de
föhn, realce o canalización: lo exige el protocolo antes de congelar (docs/GEO-07-PROTOCOLO.md, §6 y §11).
"""
import calendar
from datetime import date, timedelta

MIN_DAY_FRACTION = 20 / 24          # día utilizable: ≥ 20 de 24 h con dato (propuesta, sin congelar)
MONTH_THRESHOLD = 0.8               # criterio del §5: completitud horaria mensual ≥ 80 % ...
MONTH_SHARE = 0.75                  # ... en al menos el 75 % de los meses del periodo


def days(start, end):
    """Días de `start` a `end`, ambos incluidos (date)."""
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


def months(start, end):
    """Meses (año, mes) entre dos fechas, ambos incluidos."""
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def day_fraction(count, per_day):
    """Fracción de slots del día con dato, acotada a [0, 1]. `per_day` = 24 (horario) o 48 (semihorario)."""
    return max(0.0, min(1.0, count / per_day))


def monthly_completeness(daily, start, end):
    """{(año, mes): completitud} a partir de {date: fracción diaria}. Los días sin entrada cuentan como 0."""
    out = {}
    for y, m in months(start, end):
        n = calendar.monthrange(y, m)[1]
        first, last = max(date(y, m, 1), start), min(date(y, m, n), end)
        span = [d for d in days(first, last)]
        out[(y, m)] = sum(daily.get(d, 0.0) for d in span) / len(span)
    return out


def criterion(monthly, threshold=MONTH_THRESHOLD, share=MONTH_SHARE):
    """(cumple, fracción de meses ≥ threshold). Sin meses: (False, 0.0)."""
    if not monthly:
        return False, 0.0
    frac = sum(1 for v in monthly.values() if v >= threshold) / len(monthly)
    return frac >= share, frac


def usable_days(daily_by_var, variables, min_fraction=MIN_DAY_FRACTION):
    """Días en que TODAS las variables pedidas alcanzan `min_fraction`. Una variable ausente → ningún día."""
    sets = []
    for v in variables:
        d = daily_by_var.get(v)
        if not d:
            return set()
        sets.append({k for k, f in d.items() if f >= min_fraction})
    return set.intersection(*sets) if sets else set()


def pair_universe(station_a, station_b, variables, start, end, min_fraction=MIN_DAY_FRACTION):
    """{año: (días elegibles, días del año en el periodo)} para un par: ambas estaciones utilizables a la vez."""
    both = usable_days(station_a, variables, min_fraction) & usable_days(station_b, variables, min_fraction)
    out = {}
    for d in days(start, end):
        e, n = out.get(d.year, (0, 0))
        out[d.year] = (e + (d in both), n + 1)
    return out
