"""Native DTM2024 cell quality and directional support, experimental only.

No network, interpolation, independent wet-mask inference or hazard prediction.
Coordinates are straight lines in the local geographic grid, not geodesic rays.
"""
import math
from dataclasses import dataclass

DOI = "10.12770/cf51df64-56f9-4a99-b1aa-36b8d7b743a1"
STEP = 1 / 960
LAT0, LON0 = 15.0, -36.0
ROW_MIN, ROW_MAX = 23098, 23250
COL_MIN, COL_MAX = 35923, 36133
R = 6371008.8


def number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def integer(x):
    return number(x) and x >= 0 and x == int(x)


def sha256_string(x):
    return isinstance(x, str) and len(x) == 64 and all(c in "0123456789abcdef" for c in x)


@dataclass(frozen=True)
class Cell:
    elevation: float | None
    flag: int | None
    count: int | None
    cdi_index: int | None
    stdev: float | None
    minimum: float | None
    maximum: float | None


def classify(cell):
    """B0-B3 are data-support classes, NOT calibrated accuracy or survey status."""
    e = cell.elevation
    result = {"quality": "B0", "reason": "INVALID_OR_NONNEGATIVE_ELEVATION",
              "below_lat_proxy": False, "independent_wet_mask": None,
              "source_verified": False}
    if not number(e) or not -11000 <= e < 0:
        return result
    result["below_lat_proxy"] = True
    if not integer(cell.flag) or cell.flag not in (0, 1):
        result["reason"] = "UNKNOWN_INTERPOLATION_FLAG"
        return result
    if cell.flag == 1:
        result.update(quality="B1", reason="PROVIDER_EXTRAPOLATION_FLAG")
        return result
    if not integer(cell.count) or cell.count == 0:
        result["reason"] = "NO_POSITIVE_VALUE_COUNT"
        return result
    result.update(quality="B2", reason="NONINTERPOLATED_POSITIVE_COUNT")
    if (integer(cell.cdi_index) and number(cell.stdev) and cell.stdev >= 0
            and number(cell.minimum) and number(cell.maximum)
            and -11000 <= cell.minimum <= e <= cell.maximum <= 9000):
        result.update(quality="B3", reason="STATISTICS_AND_SOURCE_INDEX_CANDIDATE")
    return result


def source_candidate(cell, row, col, record, *, subset_sha256):
    """Check normalized cell-level mapping identity; does not verify provider bytes.

    Original source lookup must be independently archived/replayed before B4.
    A bare CDI integer, a different cell or a different subset cannot be joined.
    """
    required = {"doi", "subset_sha256", "row", "col", "cdi_index",
                "source_type", "source_id", "lookup_sha256"}
    if (not isinstance(record, dict) or set(record) != required
            or record["doi"] != DOI or not sha256_string(subset_sha256)
            or record["subset_sha256"] != subset_sha256
            or (record["row"], record["col"]) != (row, col)
            or not integer(cell.cdi_index) or record["cdi_index"] != cell.cdi_index
            or record["source_type"] not in ("CDI", "SEXTANT", "GEBCO")
            or not isinstance(record["source_id"], str) or not record["source_id"].strip()
            or not sha256_string(record["lookup_sha256"])):
        return {"status": "UNKNOWN", "source_verified": False}
    return {"status": "IDENTITY_MATCH_CANDIDATE", "source_type": record["source_type"],
            "source_id": record["source_id"], "lookup_sha256": record["lookup_sha256"],
            "source_verified": False}


def centre(row, col):
    return LAT0 + (row + .5)*STEP, LON0 + (col + .5)*STEP


def _xy(point):
    if (not isinstance(point, (tuple, list)) or len(point) != 2
            or not all(number(v) for v in point)):
        raise ValueError("latitude/longitude pair required")
    lat, lon = point
    return (lon-LON0)/STEP, (lat-LAT0)/STEP


def trace(start, end):
    """Every positive-length native cell crossed by a straight lon/lat segment.

    A corner-only touch has zero length. Reject paths along grid boundaries
    rather than arbitrarily selecting one of two adjacent cells. No sampling
    interval, no nearest-neighbour replacement. Start offshore, end shoreward
    is a caller-declared convention, not a verified coastline.
    """
    x0, y0 = _xy(start)
    x1, y1 = _xy(end)
    for x, y in ((x0, y0), (x1, y1)):
        if not (COL_MIN < x < COL_MAX+1 and ROW_MIN < y < ROW_MAX+1):
            raise ValueError("endpoint outside interior of native subset")
    dx, dy = x1-x0, y1-y0
    eps = 1e-8
    if abs(dx) < eps and abs(dy) < eps:
        raise ValueError("zero-length transect")
    if ((abs(dx) < eps and abs(x0-round(x0)) < eps)
            or (abs(dy) < eps and abs(y0-round(y0)) < eps)):
        raise ValueError("ambiguous path along cell edge")
    cuts = [0.0, 1.0]
    for a, b in ((x0, x1), (y0, y1)):
        if abs(b-a) >= eps:
            for edge in range(math.floor(min(a,b))+1, math.ceil(max(a,b))):
                t = (edge-a)/(b-a)
                if 0 < t < 1:
                    cuts.append(t)
    unique = []
    for t in sorted(cuts):
        if not unique or t-unique[-1] > 1e-10:
            unique.append(t)
    # Local equirectangular distances and bearing; explicitly not geodesic.
    east = math.radians(end[1]-start[1])*R*math.cos(math.radians((start[0]+end[0])/2))
    north = math.radians(end[0]-start[0])*R
    length = math.hypot(east, north)
    bearing = math.degrees(math.atan2(east, north)) % 360
    rows = []
    for a, b in zip(unique, unique[1:]):
        mid = (a+b)/2
        row, col = math.floor(y0+dy*mid), math.floor(x0+dx*mid)
        lat, lon = centre(row, col)
        rows.append({"row": row, "col": col, "centre_lat": lat, "centre_lon": lon,
                     "entry_distance_m_approx": a*length,
                     "exit_distance_m_approx": b*length,
                     "crossed_length_m_approx": (b-a)*length})
    return {"cells": rows, "bearing_deg_approx": bearing, "length_m_approx": length,
            "geometry": "STRAIGHT_LOCAL_LON_LAT_NOT_WAVE_RAY",
            "operational": False}


def scenarios(transect, cells, wet_mask, sea_levels_lat_m, *, datum="LAT"):
    """Coherent deterministic depth scenarios; never interpret stdev as error bars.

    Wet mask must be supplied independently, as explicit True at each cell.
    Cell extrema are within-cell spread, not confidence bounds. Each scenario
    shares one sea level along the entire path. Stop at first unsupported cell;
    no restart beyond land/gap and no interpolation.
    """
    if datum != "LAT" or not sea_levels_lat_m or not all(number(z) for z in sea_levels_lat_m):
        raise ValueError("explicit same-datum sea level scenarios required")
    if len(sea_levels_lat_m) > 20 or len(set(sea_levels_lat_m)) != len(sea_levels_lat_m):
        raise ValueError("unique bounded scenarios required")
    results = []
    for z in sea_levels_lat_m:
        for kind in ("minimum", "elevation", "maximum"):
            out = {"sea_level_lat_m": z, "elevation_variant": kind, "depths_m": [],
                   "status": "DIAGNOSTIC", "stop_reason": None}
            for p in transect["cells"]:
                key = (p["row"], p["col"])
                c = cells.get(key)
                if out["stop_reason"] is None:
                    if wet_mask.get(key) is not True:
                        out["stop_reason"] = "INDEPENDENT_WET_SUPPORT_REQUIRED"
                    elif c is None or classify(c)["quality"] != "B3":
                        out["stop_reason"] = "B3_CANDIDATE_REQUIRED"
                    else:
                        depth = z-getattr(c, kind)
                        if not number(depth) or depth <= 0:
                            out["stop_reason"] = "NONPOSITIVE_OR_INVALID_WATER_DEPTH"
                if out["stop_reason"]:
                    out["depths_m"].append(None)
                else:
                    out["depths_m"].append(depth)
            if out["stop_reason"]:
                out["status"] = "PARTIAL" if any(d is not None for d in out["depths_m"]) else "UNKNOWN"
            results.append(out)
    return {"scenarios": results, "interpretation": "SENSITIVITY_NOT_PROBABILITY_OR_CONFIDENCE",
            "wet_mask_independence_verified_by_module": False,
            "water_level_verified_by_module": False, "operational": False, "ledger_eligible": False}
