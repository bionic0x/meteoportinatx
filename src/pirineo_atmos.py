"""Perfil modelizado por vertiente; niveles bajo terreno y datos ausentes se descartan."""
import os
import math
import urllib.parse
import portinatx_degen as physics

from atmospheric_core import LEVELS as LEVELS, FIELDS as FIELDS, PROFILE_VARIABLES, derive as derive_atmosphere

POINTS = {'norte': (42.62, 1.80), 'sur': (42.40, 1.90)}

def fetch_profiles():
    if os.environ.get('METEO_ATMOS_BATCH') == '1':
        return fetch_profiles_batch()
    variables = PROFILE_VARIABLES
    result = {}
    for side, (lat, lon) in POINTS.items():
        q = {'latitude': lat, 'longitude': lon, 'models': 'best_match', 'wind_speed_unit': 'ms', 'timezone': 'UTC', 'forecast_hours': 48, 'past_hours': 12, 'hourly': ','.join(variables)}
        try:
            raw = physics.get_json('https://api.open-meteo.com/v1/forecast?' + urllib.parse.urlencode(q), timeout=30)
            if not isinstance(raw, dict) or not isinstance(raw.get('hourly'), dict) or not raw['hourly'].get('time'):
                continue
            result[side] = {'hourly': raw['hourly'], 'elevation': raw.get('elevation'), 'ubicacion': {'lat': lat, 'lon': lon}, 'units': raw.get('hourly_units', {})}
        except Exception:
            continue
    if not result:
        raise ValueError('perfiles Open-Meteo no disponibles')
    return result

 
def fetch_profiles_batch():
    """One bounded request; never substitute an unmatched location."""
    points = list(POINTS.items())
    q = {'latitude': ','.join(str(p[0]) for _, p in points),
         'longitude': ','.join(str(p[1]) for _, p in points),
         'models': 'best_match', 'wind_speed_unit': 'ms', 'timezone': 'UTC',
         'forecast_hours': 48, 'past_hours': 12, 'hourly': ','.join(PROFILE_VARIABLES)}
    raw = physics.get_json('https://api.open-meteo.com/v1/forecast?' + urllib.parse.urlencode(q), timeout=30)
    rows = raw if isinstance(raw, list) else [raw]
    result = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        try:
            lat, lon = float(row['latitude']), float(row['longitude'])
        except (KeyError, TypeError, ValueError):
            continue
        if not math.isfinite(lat) or not math.isfinite(lon):
            continue
        matches = [i for i, (_, (la, lo)) in enumerate(points)
                   if abs(lat-la) <= .12 and abs(lon-lo) <= .12]
        if len(matches) != 1:
            continue
        i = matches[0]
        if 'location_id' in row and (type(row['location_id']) is not int or row['location_id'] != i):
            continue
        side, (la, lo) = points[i]
        if side in result:
            raise ValueError('duplicate atmospheric profile')
        hourly = row.get('hourly')
        if not isinstance(hourly, dict) or not isinstance(hourly.get('time'), list) or not hourly['time']:
            continue
        result[side] = {'hourly': hourly, 'elevation': row.get('elevation'),
                        'ubicacion': {'lat': la, 'lon': lo}, 'units': row.get('hourly_units', {})}
    if not result:
        raise ValueError('perfiles Open-Meteo no disponibles')
    return result


def derive(source):
    """The same atmospheric algorithm as the coastal and downloadable zone engines."""
    return derive_atmosphere(source)
