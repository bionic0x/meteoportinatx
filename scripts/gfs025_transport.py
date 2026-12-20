"""Shared native NOAA GFS025 transport; never a seamless or GEFS alias.

Callers retain their own cycle, field roster, byte budget, physical decoding,
request pacing, immutable receipts and handling of HTTP 429.
"""
from datetime import timedelta
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

ENDPOINT = "https://nomads.ncep.noaa.gov/cgi-bin/filter_gfs_0p25.pl"


def filter_url(cycle, lead, fields):
    if (cycle.utcoffset() != timedelta(0) or cycle.hour not in (0, 6, 12, 18)
            or cycle.minute or cycle.second or cycle.microsecond):
        raise ValueError("explicit synoptic UTC cycle required")
    if type(lead) is not int or not 1 <= lead <= 72:
        raise ValueError("outside bounded pilot")
    if not isinstance(fields, dict) or set(fields) & {"dir", "file", "all_var", "all_lev"}:
        raise ValueError("caller must supply explicit subset")
    day, hour = cycle.strftime("%Y%m%d"), cycle.strftime("%H")
    query = {"dir": f"/gfs.{day}/{hour}/atmos", "file": f"gfs.t{hour}z.pgrb2.0p25.f{lead:03d}"}
    query.update(fields)
    return ENDPOINT + "?" + urlencode(query)


def read_bounded(url, limit, user_agent, *, require_nonempty=True, opener=urlopen):
    base = urlsplit(url)
    if (base.scheme, base.netloc, base.path) != ("https", "nomads.ncep.noaa.gov", "/cgi-bin/filter_gfs_0p25.pl"):
        raise ValueError("not native GFS025 endpoint")
    if type(limit) is not int or limit <= 0 or limit > 2_000_000:
        raise ValueError("invalid transport limit")
    with opener(Request(url, headers={"User-Agent": user_agent}), timeout=40) as response:
        raw = response.read(limit + 1)
    if len(raw) > limit or (require_nonempty and not raw):
        raise ValueError("empty or oversized response")
    return raw
