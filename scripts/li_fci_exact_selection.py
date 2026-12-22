"""Bounded historical selection by explicit FDHSI product identity, no fallback."""
from datetime import datetime, timedelta, timezone
from itertools import islice
import re

PATTERN = re.compile(
    r'W_XX-EUMETSAT-Darmstadt,IMG\+SAT,MTI[1-9]\+FCI-1C-RRAD-FDHSI-FD--x-x---x_C_EUMT_'
    r'(?P<created>[0-9]{14})_IDPFI_OPE_(?P<start>[0-9]{14})_(?P<end>[0-9]{14})_N__O_[0-9]{4}_0000')
MAX_RESULTS = 12


def require(ok, message):
    if not ok:
        raise ValueError(message)


def parse_id(product_id):
    require(isinstance(product_id, str) and len(product_id) <= 256, 'invalid product identity')
    match = PATTERN.fullmatch(product_id)
    require(match is not None, 'expected exact native FDHSI product identifier')
    def stamp(key):
        return datetime.strptime(match[key], '%Y%m%d%H%M%S').replace(tzinfo=timezone.utc)
    start, end = stamp('start'), stamp('end')
    stamp('created')
    require(480 <= (end-start).total_seconds() <= 660, 'unexpected FDHSI sensing interval')
    return start, end


def validate(product_ids, now):
    require(now.tzinfo is not None and now.utcoffset() == timedelta(0), 'UTC clock required')
    require(isinstance(product_ids, (list, tuple)) and len(product_ids) == 2,
            'exactly two ordered product identifiers required')
    require(product_ids[0] != product_ids[1], 'distinct product identities required')
    windows = [parse_id(p) for p in product_ids]
    require(598 <= (windows[1][1]-windows[0][1]).total_seconds() <= 602,
            'historical scenes not consecutive')
    require(windows[1][1] <= now, 'future sensing end')
    return windows


def select(collection, product_ids, now):
    windows = validate(product_ids, now)
    lower = windows[0][0]-timedelta(seconds=30)
    upper = min(now, windows[1][1]+timedelta(seconds=30))
    products = list(islice(collection.search(dtstart=lower, dtend=upper), MAX_RESULTS+1))
    require(len(products) <= MAX_RESULTS, 'historical catalogue bound exceeded')
    selected = []
    for identity, (_, expected_end) in zip(product_ids, windows):
        matches = [p for p in products if str(p) == identity]
        require(len(matches) == 1, 'historical identity absent or duplicated')
        stamp = matches[0].sensing_end
        require(isinstance(stamp, datetime), 'invalid sensing metadata')
        stamp = stamp.replace(tzinfo=timezone.utc) if stamp.tzinfo is None else stamp.astimezone(timezone.utc)
        require(stamp == expected_end, 'historical sensing metadata mismatch')
        selected.append(matches[0])
    return selected
