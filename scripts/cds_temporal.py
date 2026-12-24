"""Research-only ERA5-Land cycle reconstruction. Raw values are never modified."""
from datetime import timedelta
from math import fsum, isfinite, isclose

ACC = {169, 175, 228251, 205, 9, 8, 182, 228}
# Evaporation is signed; only precipitation is eligible for this QC policy.
TP = 228
# Proposed policy, not provider-certified: 0.0001 mm in native metres, per cell/cycle.
MAX_REDISTRIBUTION = 1e-7


def cycle_step(valid):
    if valid.minute or valid.second or valid.microsecond or valid.utcoffset() != timedelta(0):
        raise ValueError('UTC hourly validity required')
    cycle = valid.replace(hour=0)
    return (cycle, valid.hour) if valid.hour else (cycle-timedelta(days=1), 24)


def increments(fields):
    """fields: step -> (cumulative value, ecCodes packingError). No cross-cycle subtraction."""
    if any(not isinstance(k, int) or not 1 <= k <= 24 or not isfinite(v)
           or not isfinite(e) or e < 0 for k, (v, e) in fields.items()):
        raise ValueError('invalid step/value/error')
    out = {}
    for k, (value, error) in sorted(fields.items()):
        prior = (0., 0.) if k == 1 else fields.get(k-1)
        out[k] = None if prior is None else (value-prior[0], error+prior[1])
    return out


def precipitation_qc(fields):
    """Nonnegative shadow only for complete cycles within packing and absolute bounds."""
    raw = increments(fields)
    result = {'state': 'INCOMPLETE', 'raw': raw, 'adjusted': None,
              'negative_count': 0, 'outside_bound': 0, 'redistributed_m': 0.}
    if set(fields) != set(range(1, 25)):
        return result
    values = [raw[k][0] for k in range(1, 25)]
    negative = [(v, raw[k][1]) for k, v in enumerate(values, 1) if v < 0]
    debt = -fsum(v for v, _ in negative)
    target = fields[24][0]
    result.update(negative_count=len(negative), outside_bound=sum(-v > e for v,e in negative))
    if target < 0 or result['outside_bound'] or debt > MAX_REDISTRIBUTION:
        result['state'] = 'HOLD_NEGATIVE'
        return result
    if not negative:
        result.update(state='RAW_NONNEGATIVE', adjusted=values)
        return result
    positive = fsum(max(v, 0.) for v in values)
    if positive <= 0 or target > positive:
        result['state'] = 'HOLD_NEGATIVE'
        return result
    adjusted = [max(v, 0.) * target / positive for v in values]
    # Preserve total; no new wet hours, no cross-day debt, no raw replacement.
    if not isclose(fsum(adjusted), target, rel_tol=1e-12, abs_tol=1e-15):
        raise ValueError('conservation failure')
    result.update(state='QC_SHADOW', adjusted=adjusted, redistributed_m=debt)
    return result


def collect(records):
    """Input records from validated CDS decoder, with original reference/support and packingError."""
    cycles, instant, seen = {}, {}, set()
    common = None
    for r in records:
        valid, param = r['valid'], r['param']
        key = (valid, param)
        if key in seen:
            raise ValueError('duplicate validity/parameter')
        seen.add(key)
        land = r['land']
        if common is None:
            common = set(land)
        if not common or common != set(land) or any(not isfinite(v) for v in land.values()):
            raise ValueError('land support mismatch')
        if param not in ACC:
            if param in (39,40,41,42,198):
                instant[key] = dict(land)
            continue
        cycle, step = cycle_step(valid)
        if (r['ref'] != cycle or r['end'] != step or r['start'] not in (0,step-1)
                or r['kind'] != 'accum' or not isfinite(r['packing_error']) or r['packing_error'] < 0):
            raise ValueError('unexpected accumulation header')
        for cell, value in land.items():
            cycles.setdefault((cycle,param,cell), {})[step] = (value,r['packing_error'])
    return cycles, instant, sorted(common or ())
