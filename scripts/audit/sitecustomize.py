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
    from collections import Counter
    from urllib.parse import urlsplit

    _COUNTS = Counter()

    def _hook(event, args):
        if event == "urllib.Request" and args:
            try:
                host = urlsplit(str(args[0])).hostname
            except ValueError:
                host = None
            _COUNTS[host or "?"] += 1

    def _flush():
        if not _COUNTS:
            return
        try:
            with open(_LOG, "a", encoding="utf-8") as f:
                f.write(json.dumps({"process": os.path.basename(sys.argv[0] or "python"),
                                    "hosts": dict(_COUNTS)}) + "\n")
        except OSError:
            pass

    sys.addaudithook(_hook)
    atexit.register(_flush)
