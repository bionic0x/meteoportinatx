"""Experimental single-pattern motion and cloud-top parallax. No alarms."""

import math
import numpy as np


def correct(lon, lat, height_km, satellite_lon=0.0):
    """Intersect the viewing ray with the specified spherical cloud shell."""
    if not (0 <= height_km <= 22 and abs(lat) <= 90 and abs(lon) <= 180):
        raise ValueError("Invalid cloud position")
    phi, lam = map(math.radians, (lat, lon - satellite_lon))
    ground = 6371 * np.array(
        [math.cos(phi) * math.cos(lam), math.cos(phi) * math.sin(lam), math.sin(phi)]
    )
    ray = np.array([42164.0, 0.0, 0.0]) - ground
    if ground @ ray <= 0:
        raise ValueError("Not visible")
    unit = ray / np.linalg.norm(ray)
    along = ground @ unit
    point = ground + unit * (
        math.sqrt(along**2 + height_km * (12742 + height_km)) - along
    )
    return (
        math.degrees(math.atan2(point[1], point[0])) + satellite_lon,
        math.degrees(math.atan2(point[2], math.hypot(*point[:2]))),
    )


def track(before, after, seconds, limit=10, centers=None):
    """Match the coldest current 15x15 patch to a prior patch on the same grid."""
    if before.shape != after.shape or before.ndim != 2 or not 300 <= seconds <= 1200:
        return None
    search = after if centers is None else np.where(centers, after, np.nan)
    if not np.isfinite(search).any():
        return None
    y, x = np.unravel_index(np.nanargmin(search), after.shape)
    if (
        min(y, x, after.shape[0] - 1 - y, after.shape[1] - 1 - x) < 7 + limit
        or after[y, x] > 245
    ):
        return None
    patch = after[y - 7 : y + 8, x - 7 : x + 8]
    matches = []
    for dy in range(-limit, limit + 1):
        for dx in range(-limit, limit + 1):
            old = before[y - 7 - dy : y + 8 - dy, x - 7 - dx : x + 8 - dx]
            good = np.isfinite(old) & np.isfinite(patch)
            if good.mean() < 0.9 or not good[7, 7]:
                continue
            a, b = old[good], patch[good]
            if min(a.std(), b.std()) < 1:
                continue
            matches.append(
                (float(np.corrcoef(a, b)[0, 1]), dx, dy, float(np.median(b - a)))
            )
    if not matches:
        return None
    score, dx, dy, delta = max(matches)
    if score < 0.8 or max(abs(dx), abs(dy)) >= limit:
        return None
    if any(
        s > score - 0.02 and max(abs(i - dx), abs(j - dy)) > 2 for s, i, j, _ in matches
    ):
        return None
    return dict(
        x=int(x),
        y=int(y),
        dx_px=dx,
        dy_px=dy,
        correlation=score,
        cooling_k_10min=delta * 600 / seconds,
    )


def analyze(first, second, box, seconds, heights=(8, 12, 16)):
    """Satpy scenes. Heights are sensitivity scenarios, not measured CTH."""
    from sat02_fci import bounds

    fields = []
    grids = []
    for scene in (first, second):
        channel = scene["ir_105"]
        area = channel.attrs["area"]
        x0, y0, x1, y1 = bounds(area, box)
        if x0 < 0 or y0 < 0 or x1 >= area.width or y1 >= area.height:
            return None
        # Permit a template outside the ROI, but only select a center inside it.
        region = np.s_[
            max(0, y0 - 17) : min(area.height, y1 + 18),
            max(0, x0 - 17) : min(area.width, x1 + 18),
        ]
        lon, lat = area.get_lonlats(data_slice=region)
        grids.append((lon, lat))
        w, s, e, n = box
        centers = (lon >= w) & (lon <= e) & (lat >= s) & (lat <= n)
        fields.append(channel[region].values)
    if not all(
        a.shape == b.shape and np.allclose(a, b, rtol=0, atol=0.0001)
        for a, b in zip(*grids)
    ):
        return None
    result = track(*fields, seconds, centers=centers)
    if result:
        xy = [float(g[result["y"], result["x"]]) for g in grids[1]]
        result.update(
            apparent_lonlat=xy, scenarios_km={str(h): correct(*xy, h) for h in heights}
        )
    return result


def run():
    from datetime import datetime, timezone, timedelta
    from tempfile import TemporaryDirectory
    from pathlib import Path
    import json
    import eumdac
    import sat02_fci as fci

    now = datetime.now(timezone.utc)
    catalog = eumdac.DataStore(fci.oauth_token()).get_collection("EO:EUM:DAT:0662")
    candidates = {
        p.sensing_end: p
        for p in catalog.search(dtstart=now - timedelta(hours=1), dtend=now)
    }
    times = sorted(candidates)[-2:]
    if len(times) != 2 or not 300 <= (times[1] - times[0]).total_seconds() <= 1200:
        raise SystemExit("Missing consecutive FCI pair")
    seconds = (times[1] - times[0]).total_seconds()
    with TemporaryDirectory() as tmp:
        scenes = []
        for i, t in enumerate(times):
            folder = Path(tmp) / str(i)
            folder.mkdir()
            info = fci.process(candidates[t], folder)
            scenes.append(
                fci.read([str(folder / Path(n).name) for n in info["selected"]])
            )
        result = dict(
            times=[t.isoformat() for t in times],
            seconds=seconds,
            products=[str(candidates[t]) for t in times],
            regions={k: analyze(*scenes, box, seconds) for k, box in fci.BOXES.items()},
        )
        print("SAT motion", result["times"], result["regions"])
        Path("sat-motion.json").write_text(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    run()
