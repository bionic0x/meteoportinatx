"""Opt-in mountain acquisition spans and cooperative elapsed-time limits.

Records reviewed labels only, not URLs, query values, payloads or exceptions.
A socket timeout is not a hard elapsed-time deadline; the workflow watchdog
is the independent final bound. Never accept a result after its span deadline.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
import json
import os
import time
import urllib.request
import uuid

LIMITS = {
    "dem": 120, "puntos": 95, "malla": 120, "perfil": 90,
    "metno_fallback": 90, "atmosfera_detalle": 45, "meteoclimatic": 30,
    "metar": 25, "avisos": 45, "aemet_obs": 35, "xema": 35,
    "meteo_france_obs": 45, "cnp": 25, "meteociel": 25,
    "aemet_cap": 35, "aemet_texto": 25, "meteo_france_base": 40,
    "relieve_fino": 60, "carreteras": 35, "meta_15d": 190,
}
MODEL_LIMIT = 32
PROCESS_LIMIT = 780
_MODELS = frozenset({
    "ecmwf_ifs025_ensemble", "ncep_gefs_seamless", "dwd_icon_eu_eps",
    "ecmwf_ifs", "ncep_gfs_seamless", "icon_eu", "meteofrance_arome_france_hd",
    "ecmwf_aifs025_single", "ecmwf_aifs025_ensemble", "ncep_aigefs025",
    "gem_global_ensemble", "ukmo_global_ensemble_20km",
})
_deadline = ContextVar("acquisition_deadline", default=None)
_global = None
_original = urllib.request.urlopen


class BudgetExceeded(TimeoutError):
    """No new result is accepted; caller retains ordinary UNKNOWN/cache policy."""


def enabled():
    return os.environ.get("METEO_ACQUISITION_BUDGET") == "1"


def emit(event, label, ident, **fields):
    # One short append per event survives SIGTERM/abrupt process exit.
    row = dict(schema="mountain-acquisition/1", event=event, label=label,
               id=ident, utc=datetime.now(timezone.utc).isoformat(), **fields)
    raw = (json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n").encode()
    log = os.environ.get("METEO_ACQUISITION_LOG")
    if log:
        fd = os.open(log, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600)
        try:
            if os.write(fd, raw) != len(raw):
                raise OSError("short acquisition log write")
        finally:
            os.close(fd)
    print("ACQUISITION " + raw.decode().strip(), flush=True)


def remaining():
    bounds = [x for x in (_deadline.get(), _global) if x is not None]
    if not bounds:
        return None
    left = min(bounds) - time.monotonic()
    if left <= 0:
        raise BudgetExceeded("acquisition deadline")
    return left


def bounded_urlopen(url, data=None, timeout=None, *, context=None):
    if not enabled():
        # Wrapper is installed only for the opt-in mountain export process.
        return _original(url, data, timeout, context=context)
    left = remaining()
    requested = float(timeout) if isinstance(timeout, (int, float)) else 25.0
    return _original(url, data, min(requested, left) if left is not None else requested,
                     context=context)


@contextmanager
def process():
    global _global
    if not enabled():
        yield
        return
    if _global is not None:
        raise RuntimeError("nested acquisition process")
    _global = time.monotonic() + PROCESS_LIMIT
    previous = urllib.request.urlopen
    urllib.request.urlopen = bounded_urlopen
    ident = uuid.uuid4().hex
    start = time.monotonic()
    try:
        emit("START", "mountain_export", ident, budget_seconds=PROCESS_LIMIT)
        yield
        remaining()
    except BaseException as exc:
        emit("END", "mountain_export", ident, state="BUDGET" if isinstance(exc, BudgetExceeded)
             else "ERROR", elapsed_seconds=round(time.monotonic()-start, 3))
        raise
    else:
        emit("END", "mountain_export", ident, state="RETURNED",
             elapsed_seconds=round(time.monotonic()-start, 3))
    finally:
        urllib.request.urlopen = previous
        _global = None


@contextmanager
def span(label, seconds):
    if not enabled():
        yield
        return
    start = time.monotonic()
    ident = uuid.uuid4().hex
    parent = _deadline.get()
    token = _deadline.set(min(start+seconds, parent) if parent is not None else start+seconds)
    try:
        emit("START", label, ident, budget_seconds=seconds)
        remaining()
        yield
        remaining()
    except BaseException as exc:
        emit("END", label, ident, state="BUDGET" if isinstance(exc, BudgetExceeded)
             else "ERROR", elapsed_seconds=round(time.monotonic()-start, 3))
        raise
    else:
        emit("END", label, ident, state="RETURNED",
             elapsed_seconds=round(time.monotonic()-start, 3))
    finally:
        _deadline.reset(token)


def call(label, fn, *args, **kwargs):
    if not enabled():
        return fn(*args, **kwargs)
    with span(label, LIMITS[label]):
        return fn(*args, **kwargs)


def model(kind, name, fn):
    if not enabled():
        return fn(name)
    if kind not in ("ensemble", "deterministic", "shadow") or name not in _MODELS:
        raise ValueError("unreviewed model label")
    with span(kind + ":" + name, MODEL_LIMIT):
        return fn(name)
