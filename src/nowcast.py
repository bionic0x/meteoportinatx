#!/usr/bin/env python3
"""MeteoPortinatx Unified — two domains, one CLI and one localhost server.

The weather engines remain separate: no Mediterranean flood threshold can
become a mountain snow alert. Only the meteorological utilities are reused.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import portinatx_degen as coastal
import pirineo as mountain
import ledger_shadow
import nowcast_shared

from meteo_version import PRODUCT_VERSION as VERSION  # noqa: E402  (fuente única: src/meteo_version.py)
DOMAINS = ("portinatx", "pirineo")
PARTS = {
    "portinatx": frozenset(("core", "radar", "series", "atmos", "sat", "mar", "modx", "forense")),
    "pirineo": frozenset(("core", "dem", "grid", "series", "extended")),
}
# Partes opcionales: no cuentan para «ready» y su ausencia es 404 (UNKNOWN en la consola), no 503.
# esqui = parte de esquí redactado por el agente e instalado con src/pirineo_esqui.py.
OPTIONAL_PARTS = {"portinatx": frozenset(), "pirineo": frozenset(("esqui","espacio"))}
PAGES = {"/": "nowcast_hub.html", "/index.html": "nowcast_hub.html",
         "/portinatx/": "portinatx_app.html", "/portinatx/index.html": "portinatx_app.html",
         "/pirineo/": "pirineo_app.html", "/pirineo/index.html": "pirineo_app.html",
         "/dispositivo/": "device_app.html", "/dispositivo/index.html": "device_app.html",
         "/decidir/": "decision_app.html", "/decidir/index.html": "decision_app.html",
         "/pirineo/v2/": "pirineo_v2_app.html", "/pirineo/v2/index.html": "pirineo_v2_app.html",
         "/pirineo/clasica/": "pirineo_clasica.html", "/pirineo/clasica/index.html": "pirineo_clasica.html",
         "/pirineo/ruta/": "pirineo_ruta.html", "/pirineo/ruta/index.html": "pirineo_ruta.html"}


# Only the explicitly restored experimental preview is available on localhost.
# Never serve the archive store, private captures, arbitrary files or credentials.
ALP_FILES = {"index.html": "text/html; charset=utf-8",
             "alp_3d.js": "text/javascript; charset=utf-8",
             "alp-data.json": "application/json; charset=utf-8",
             "alp-mesh.json": "application/json; charset=utf-8",
             "alp-dynamic.json": "application/json; charset=utf-8"}
ALP_LIMIT = 64 * 1024 * 1024
ALP_EMPTY = b"""<!doctype html><html lang="es"><meta charset="utf-8">
<title>ALP Intelligence - UNKNOWN</title><h1>ALP Intelligence</h1>
<p>UNKNOWN: paquete experimental no instalado / experimental preview not installed.</p>
<p>Consulta docs/ALP-LOCAL.md en el repositorio. No hay previsiones ALP disponibles.</p>
<p><a href="../">Pirineo Nowcast</a></p></html>"""


def read_alp_preview(name: str) -> bytes:
    """Read an exact restored preview, rejecting missing or modified files."""
    if name not in ALP_FILES:
        raise KeyError("Unknown ALP file")
    root = mountain.HOME / "alp-preview"
    if root.is_symlink():
        raise ValueError("Invalid ALP directory")
    if not root.exists():
        raise FileNotFoundError("ALP preview not installed")
    receipt_path = root / "RECEIPT.json"
    if receipt_path.is_symlink() or receipt_path.stat().st_size > 65536:
        raise ValueError("Invalid ALP receipt")
    receipt = json.loads(receipt_path.read_bytes())
    if (not isinstance(receipt, dict) or receipt.get("schema") != "alp-preview-restore/1"
            or receipt.get("operational_release_ready") is not False
            or receipt.get("hours") != 240
            or not isinstance(receipt.get("site_sha256"), dict)
            or set(receipt["site_sha256"]) != set(ALP_FILES)):
        raise ValueError("Invalid ALP receipt")
    path = root / name
    if path.is_symlink() or not path.is_file() or path.stat().st_size > ALP_LIMIT:
        raise ValueError("Invalid ALP preview file")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != receipt["site_sha256"][name]:
        raise ValueError("ALP preview hash mismatch")
    return raw


def home(domain: str) -> Path:
    return coastal.HOME if domain == "portinatx" else mountain.HOME


def load_mountain_config() -> None:
    """Same opt-in config semantics as pirineo.main; existing keys not overridden."""
    for f in (mountain.HOME / "config.env", coastal.HOME / "config.env"):
        if f.is_file():
            for line in f.read_text(encoding="utf-8").splitlines():
                k, eq, v = line.strip().partition("=")
                if eq and k and not k.startswith("#") and v.strip() and k not in os.environ:
                    os.environ[k] = v.strip()


def _collector_limit():
    """Only the isolated Linux export subprocess receives this flag."""
    if sys.platform != "linux" or os.environ.get("NOWCAST_FREE_CHILD") != "1":
        return None
    import resource
    soft, hard = resource.getrlimit(resource.RLIMIT_AS)
    limit = min(x for x in (352 * 1024**2, soft, hard) if x != resource.RLIM_INFINITY)
    resource.setrlimit(resource.RLIMIT_AS, (limit, hard))
    return resource


def export(domain: str) -> dict:
    """Runs the existing engine once. No manufactured fair-weather values on failure."""
    shadow = {"estado": "DESACTIVADO"}
    if domain == "portinatx":
        coastal.load_config_env()
        state = coastal.load_state()
        snapshot = coastal.cycle(state)
        # #7: registro en sombra opcional (METEO_LEDGER). No toca alertas; un fallo se ignora.
        shadow = ledger_shadow.record(snapshot.get("_srcs") or {}, coastal.parse_time(snapshot["issued_utc"]),
                                      coastal.SITE, {n: coastal.CFG["portus_coords"][n]
                                                     for n in coastal.CFG["portus_buoys"].values()
                                                     if n in coastal.CFG["portus_coords"]})
        coastal.persist(snapshot, state)  # append-only evidence, unchanged safety gates
        output = coastal.write_app(coastal.build_app(snapshot, state))
        issued = snapshot.get("issued_utc")
    elif domain == "pirineo":
        load_mountain_config()
        with mountain.acq.process():
            parts = mountain.build()
            output = mountain.write(parts)
        issued = parts.get("core", {}).get("issued")
    else:
        raise ValueError(f"Unknown domain: {domain}")
    result = {"domain": domain, "issued": issued, "dir": str(output)}
    if domain == "portinatx" and shadow.get("estado") != "DESACTIVADO":
        result["ledger_sombra"] = shadow
    return result


def read_data(domain: str, part: str) -> bytes:
    """Closed allowlist: no traversal, no credential or state-file access."""
    if domain not in PARTS or (part not in PARTS[domain] and part not in OPTIONAL_PARTS[domain]):
        raise KeyError("Unknown domain or part")
    return (home(domain) / "app" / f"{part}.json").read_bytes()


def status(domain: str) -> dict:
    d = home(domain) / "app"
    parts = {p: (d / f"{p}.json").is_file() for p in sorted(PARTS[domain])}
    issued = None
    try:
        v = json.loads((d / "core.json").read_text(encoding="utf-8"))
        issued = v.get("issued")
    except (OSError, ValueError, TypeError):
        pass
    return {"domain": domain, "issued": issued, "parts": parts,
            "ready": all(parts.values()), "data_state": "AVAILABLE" if all(parts.values()) else "INCOMPLETE"}


def page_for(path: str) -> bytes:
    try:
        return coastal.resource_bytes(PAGES[path])
    except KeyError:
        raise KeyError("Unknown page") from None


class Collector:
    def __init__(self, domain: str, interval_s: int, shared=False):
        self.shared = shared and domain == "pirineo"
        self.packet = None
        self.domain = domain
        self.interval_s = interval_s
        self.wake = threading.Event()
        self.lock = threading.Lock()
        self.state = {"running": False, "last_end": None, "last_error": None,
                      "last_cycle": None, "next_at": None, "interval_s": interval_s}

    def snapshot(self) -> dict:
        with self.lock:
            return {"mode": "shared" if self.shared else "local", **self.state,
                    "data_source": self.packet.source if self.packet else ("UNKNOWN" if self.shared else "local"),
                    "snapshot": self.packet.generation if self.packet else None}

    def run_once(self):
        with self.lock:
            self.state["running"] = True
        try:
            if self.shared:
                packet, failures = nowcast_shared.acquire()
                if packet is None:
                    result = export(self.domain)
                    packet = nowcast_shared.make_packet(
                        {p: read_data(self.domain, p) for p in PARTS[self.domain]}, "local-fallback")
                with self.lock:
                    self.packet = packet
                    self.state["shared_failures"] = failures
                    self.state["last_error"] = None
                    self.state["last_cycle"] = packet.issued
            else:
                result = export(self.domain)
                with self.lock:
                    self.state["last_error"] = None
                    self.state["last_cycle"] = result["issued"]
        except Exception as exc:
            with self.lock:
                self.state["last_error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
        finally:
            # Optional private request audit: flush each cycle even in long-running serve mode.
            audit = getattr(sys.modules.get("sitecustomize"), "flush_request_audit", None)
            if os.environ.get("METEO_REQUEST_LOG") and callable(audit):
                try:
                    audit()
                except Exception:
                    # An optional diagnostic must not break forecast availability.
                    pass
            end = datetime.now(timezone.utc)
            with self.lock:
                self.state.update(running=False, last_end=end.isoformat(),
                                  next_at=datetime.fromtimestamp(end.timestamp() + self.interval_s, timezone.utc).isoformat())

    def run(self):
        while True:
            self.run_once()
            self.wake.wait(self.interval_s)
            self.wake.clear()


def server_handler(workers: dict[str, Collector]):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            print(f"[{self.log_date_time_string()}] {fmt % args}", file=sys.stderr)

        def send_bytes(self, code, data: bytes, mime: str, packet=None):
            self.send_response(code)
            self.send_header("Content-Type", mime)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(data)))
            if packet:
                self.send_header("X-Meteo-Local-Snapshot", packet.generation)
                self.send_header("X-Meteo-Local-Source", packet.source)
            self.end_headers()
            self.wfile.write(data)

        def json_reply(self, code, obj):
            return self.send_bytes(code, json.dumps(obj).encode("utf-8"), "application/json; charset=utf-8")

        def do_GET(self):
            path = urlsplit(self.path).path
            if path.startswith("/pirineo/alp/"):
                name = path.removeprefix("/pirineo/alp/") or "index.html"
                if name not in ALP_FILES:
                    return self.send_error(404)
                try:
                    raw = read_alp_preview(name)
                except FileNotFoundError:
                    if name == "index.html" and not (mountain.HOME / "alp-preview").exists():
                        return self.send_bytes(200, ALP_EMPTY, ALP_FILES[name])
                    return self.send_error(503, "ALP preview unavailable")
                except (OSError, ValueError, TypeError):
                    return self.send_error(503, "ALP preview failed integrity check")
                return self.send_bytes(200, raw, ALP_FILES[name])
            if path in PAGES:
                try:
                    return self.send_bytes(200, page_for(path), "text/html; charset=utf-8")
                except (OSError, KeyError):
                    return self.send_error(404)
            if path == "/device_sensors.js":
                return self.send_bytes(200, coastal.resource_bytes("device_sensors.js"),
                                       "text/javascript; charset=utf-8")
            if path == "/decision_cards.js":
                return self.send_bytes(200, coastal.resource_bytes("decision_cards.js"),
                                       "text/javascript; charset=utf-8")
            if path == "/public_fetch.js":
                return self.send_bytes(200, coastal.resource_bytes("public_fetch.js"),
                                       "text/javascript; charset=utf-8")
            if path == "/pirineo/pirineo_asi.js":
                source = Path(__file__).resolve().parents[1] / "lab" / "v07" / "asi.js"
                if getattr(sys, "frozen", False):
                    source = Path(sys._MEIPASS) / "lab/v07/asi.js"
                js = source.read_bytes() if source.is_file() else coastal.resource_bytes("pirineo_asi.js")
                return self.send_bytes(200, js, "text/javascript; charset=utf-8")
            if path == "/pirineo/pirineo_atmos.js":
                return self.send_bytes(200, coastal.resource_bytes("pirineo_atmos.js"), "text/javascript; charset=utf-8")
            if path == "/pirineo/pirineo_observatory.js":
                return self.send_bytes(200, coastal.resource_bytes("pirineo_observatory.js"), "text/javascript; charset=utf-8")
            if path == "/pirineo/ruta/route_engine.js":
                return self.send_bytes(200, coastal.resource_bytes("route_engine.js"), "text/javascript; charset=utf-8")
            if path == "/public_config.js":
                # Loopback is a local server, not a remote production backend.
                return self.send_bytes(200, b"window.METEO_BACKEND_URL=\"\";\n",
                                       "text/javascript; charset=utf-8")
            segments = path.strip("/").split("/")
            if len(segments) == 3 and segments[0] in DOMAINS and segments[1] == "api":
                domain = segments[0]
                if segments[2] == "status":
                    return self.json_reply(200, workers[domain].snapshot())
                if segments[2].endswith(".json"):
                    part = segments[2][:-5]
                    worker = workers[domain]
                    if worker.shared and part in PARTS[domain]:
                        with worker.lock:
                            packet = worker.packet
                        if packet is None or not nowcast_shared.fresh(packet.issued):
                            return self.send_error(503, "No fresh coherent shared or local packet")
                        return self.send_bytes(200, packet.parts[part], "application/json; charset=utf-8", packet)
                    if worker.shared and part == "espacio":
                        # This optional local enrichment is not part of the shared generation.
                        return self.send_error(404)
                    try:
                        return self.send_bytes(200, read_data(domain, segments[2][:-5]), "application/json; charset=utf-8")
                    except (OSError, KeyError):
                        return self.send_error(503 if segments[2][:-5] in PARTS[domain] else 404)
            return self.send_error(404)

        def do_POST(self):
            path = urlsplit(self.path).path
            segments = path.strip("/").split("/")
            if len(segments) != 3 or segments[0] not in DOMAINS or segments[1:] != ["api", "refresh"]:
                return self.send_error(404)
            # Browser-driven loopback only, no cross-origin refresh trigger.
            origin = self.headers.get("Origin")
            host = self.headers.get("Host", "")
            host_port = host.split(":")[-1] if ":" in host else ""
            if not host_port.isdigit() or host.split(":")[0] not in ("localhost", "127.0.0.1"):
                return self.send_error(403)
            if origin not in (None, f"http://localhost:{host_port}", f"http://127.0.0.1:{host_port}"):
                return self.send_error(403)
            worker = workers[segments[0]]
            worker.wake.set()
            return self.json_reply(202, {"accepted": True, **worker.snapshot()})

    return Handler


def serve(port: int, interval_portinatx: int, interval_pirineo: int, open_browser=False, pirineo_source="local"):
    import webbrowser
    workers = {"portinatx": Collector("portinatx", interval_portinatx),
               "pirineo": Collector("pirineo", interval_pirineo, shared=pirineo_source == "shared")}
    srv = ThreadingHTTPServer(("127.0.0.1", port), server_handler(workers))
    for worker in workers.values():
        threading.Thread(target=worker.run, daemon=True, name=f"collector-{worker.domain}").start()
    url = f"http://localhost:{srv.server_port}/"
    print(f"MeteoPortinatx Unified {VERSION}: {url}", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


def regression(root: Path) -> int:
    # A self-contained .pyz has no extracted tests/ tree. Built-in domain selftests
    # still run; CI executes the complete filesystem suite before packaging.
    if not (root / "src" / "portinatx_degen.py").is_file():
        import pirineo_meta
        failures = [coastal.selftest(), mountain.selftest(), pirineo_meta.selftest()]
        return int(any(failures))
    commands = [
        [sys.executable, str(root / "src" / "portinatx_degen.py"), "selftest"],
        [sys.executable, str(root / "src" / "pirineo.py"), "selftest"],
        [sys.executable, str(root / "src" / "pirineo_meta.py"), "selftest"],
        [sys.executable, str(root / "src" / "pirineo_esqui.py"), "selftest"],
        [sys.executable, "-m", "unittest", "discover", "-s", str(root / "tests"), "-v"],
    ]
    for command in commands:
        print("TEST", " ".join(command), flush=True)
        if subprocess.call(command, cwd=root) != 0:
            return 1
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "zone":
        import zone_engine
        return zone_engine.main(argv[1:])
    if argv and argv[0] == "ledger":
        import forecast_ledger
        return forecast_ledger.main(argv[1:])
    if argv and argv[0] == "evidence":
        import zone_evidence
        return zone_evidence.main(argv[1:])
    cli = argparse.ArgumentParser(description="MeteoPortinatx Unified · Portinatx + Pirineo")
    sub = cli.add_subparsers(dest="command", required=False)
    x = sub.add_parser("export", help="actualiza uno o ambos dominios")
    x.add_argument("--domain", choices=(*DOMAINS, "all"), default="all")
    sub.add_parser("zone", help="perfiles, packs y diagnósticos compartidos de zona")
    sub.add_parser("evidence", help="metadatos de radar, avisos, estaciones y forense; no alertas")
    sub.add_parser("ledger", help="registro prospectivo de pronósticos y medidas; ledger --help")
    sub.add_parser("selftest")
    sub.add_parser("status")
    s = sub.add_parser("serve", help="servidor local con dos colectores independientes")
    s.add_argument("--port", type=int, default=8787)
    s.add_argument("--portinatx-interval", type=int, default=300)
    s.add_argument("--pirineo-interval", type=int, default=10800)
    s.add_argument("--open", action="store_true")
    s.add_argument("--pirineo-source", choices=("local", "shared"), default="local",
                   help="shared: Pages verificado, Render verificado, respaldo local")
    args = cli.parse_args(argv)
    if args.command in (None, "serve"):
        if args.command == "serve":
            interval_p, interval_m, port, op = args.portinatx_interval, args.pirineo_interval, args.port, args.open
        else:
            interval_p, interval_m, port, op = 300, 10800, 8787, True
        if not (60 <= interval_p <= 86400 and 60 <= interval_m <= 86400):
            cli.error("intervalos permitidos: 60–86400 segundos")
        serve(port, interval_p, interval_m, op, getattr(args, "pirineo_source", "local"))
    elif args.command == "export":
        usage = _collector_limit()
        targets = DOMAINS if args.domain == "all" else (args.domain,)
        failures = []
        for domain in targets:
            try:
                print(json.dumps(export(domain), ensure_ascii=False))
            except Exception as exc:
                failures.append(domain)
                print(f"ERROR {domain}: {type(exc).__name__}: {exc}", file=sys.stderr)
        if usage:
            print(f"collector_peak_kib={usage.getrusage(usage.RUSAGE_SELF).ru_maxrss}", file=sys.stderr)
        if failures:
            raise SystemExit(1)
    elif args.command == "status":
        print(json.dumps({d: status(d) for d in DOMAINS}, ensure_ascii=False, indent=2))
    else:
        return regression(Path(__file__).resolve().parent.parent)
    return 0


if __name__ == "__main__":
    sys.exit(main())
