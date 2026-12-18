"""Contador de peticiones HTTP por host (#256, criterio 3). Inerte salvo que exista
METEO_REQUEST_LOG. Se carga en cada proceso Python del job al poner scripts/audit en
PYTHONPATH; usa el evento de auditoría `urllib.Request` (cada urlopen, reintentos
incluidos). Registra solo host y número, nunca la URL completa ni sus parámetros."""
import os

_LOG = os.environ.get("METEO_REQUEST_LOG")
if _LOG:
    import atexit
    import json
    import sys
    from collections import Counter, defaultdict
    from datetime import datetime, timezone
    from threading import Lock
    from urllib.parse import urlsplit

    _COUNTS = Counter()
    _HOURS = defaultdict(Counter)
    _LOCK = Lock()
    _ALLOWED = frozenset(h.strip().lower() for h in os.environ.get("METEO_REQUEST_HOSTS", "").split(",") if h.strip())

    def _hook(event, args):
        if event == "urllib.Request" and args:
            try:
                host = urlsplit(str(args[0])).hostname
            except ValueError:
                host = None
            host = host or "?"
            if _ALLOWED and host not in _ALLOWED:
                return
            hour = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H")
            with _LOCK:
                _COUNTS[host] += 1
                _HOURS[hour][host] += 1

    def _flush():
        if not _COUNTS:
            return
        try:
            with open(_LOG, "a", encoding="utf-8") as f:
                f.write(json.dumps({"process": os.path.basename(sys.argv[0] or "python"),
                                    "hosts": dict(_COUNTS), "hours_utc": {h: dict(c) for h, c in _HOURS.items()}}) + "\n")
        except OSError:
            pass

    sys.addaudithook(_hook)
    atexit.register(_flush)
