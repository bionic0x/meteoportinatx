import contextlib
import copy
import io
import json
import math
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import provider_nasa_surface as s

WORKFLOW = s.ROOT / ".github/workflows/provider-nasa-surface.yml"
COMMITTED = json.loads(s.MANIFEST.read_bytes())
# Las pruebas valen antes y después de la autorización: el permiso del titular no debe romper la puerta sin red.
DOC = COMMITTED | {"authorized": False}
ENV = {"GITHUB_REPOSITORY": "bionic0x/meteoportinatx", "GITHUB_EVENT_NAME": "push",
       "GITHUB_REF": "refs/heads/release/0.8.0-dev", "GDRIVE_FOLDER_ID": s.native.ROOT, "EARTHDATA_TOKEN": "x"}


class Store:
    def __init__(self):
        self.data = {}

    def quota(self):
        return {"libre_bytes": 4_000_000_000}

    def stat(self, path):
        raw = self.data.get(path)
        return None if raw is None else {"size": len(raw), "sha256": s.public.sha(raw)}

    def get(self, path):
        return self.data[path]

    def put(self, path, raw):
        self.data[path] = raw


def rows(doc):
    return [r for stream in doc["selection"]["dates"].values() for r in stream]


def approved():
    # Tamaños diminutos para no mover 90 MB por prueba; la huella congelada se comprueba aparte.
    doc = copy.deepcopy(DOC) | {"authorized": True}
    for row in rows(doc):
        for entry in row["granules"].values():
            entry["catalogue_size"] = 0.0001
    return doc


def catalogue(change=None):
    entries = {e["granule_id"]: (p, e) for r in rows(DOC) for p, e in r["granules"].items()}

    def fetch(url):
        product, e = entries[re.search(r"concept_id=(G\d+-LPCLOUD)", url).group(1)]
        folder = f"https://{s.HOST}/lp-prod-protected/x/"
        umm = {"TemporalExtent": {"RangeDateTime": dict(e["temporal_extent"])},
               "RelatedUrls": [{"Type": "GET DATA", "URL": folder + e["name"]}]}
        if change:
            change(umm)
        return s.public.encode({"hits": 1, "items": [{"meta": {
            "concept-id": e["granule_id"], "collection-concept-id": s.COLLECTIONS[product], "revision-id": 1},
            "umm": umm}]})
    return fetch


class Transfer:
    def __init__(self, size=100):
        self.names, self.size = [], size

    def __call__(self, key, url, token, target):
        s.native.approved_link(key, url)
        self.names.append(target.name)
        magic = b"\x0e\x03\x13\x01" if target.name.endswith(".hdf") else b"\x89HDF\r\n\x1a\n"
        target.write_bytes(magic.ljust(self.size, b"x"))


def decoder(passing):
    return lambda stream, row, raws, selection: {"coverage": {"passed": row["nominal_date"] == passing}}


class Frozen(unittest.TestCase):
    def load(self, doc):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "m.json"
            path.write_text(json.dumps(doc))
            return s.load(path)

    def test_authorization_is_explicit_and_referenced(self):
        self.assertIs(self.load(DOC)["authorized"], False)
        for bad in ({"authorized": True, "authorization_reference": None},
                    {"authorized": True, "authorization_reference": " "}, {"authorized": "true"}, {"authorized": 1}):
            with self.assertRaises(ValueError):
                self.load(DOC | bad)
        self.assertIs(self.load(DOC | {"authorized": True, "authorization_reference": "ref"})["authorized"], True)

    def test_committed_manifest_is_frozen(self):
        doc = s.load()
        self.assertEqual(doc["selection_sha256"], s.SELECTION_SHA256)
        sel = doc["selection"]
        self.assertEqual({k: tuple(r["nominal_date"] for r in v) for k, v in sel["dates"].items()}, s.DATES)
        self.assertTrue(all(set(r["granules"]) == set(s.STREAMS[k]) for k, v in sel["dates"].items() for r in v))
        self.assertEqual(len(sel["domains"]), 10)
        self.assertEqual((sel["rule"], sel["collections"]), (s.RULE, s.COLLECTIONS))
        for row in rows(doc):
            for product, e in row["granules"].items():
                self.assertTrue(s.product_name(product, row["nominal_date"]).fullmatch(e["name"]))
                self.assertLess(e["catalogue_size"] * 2**20, s.native.MAX_BYTES)

    def test_dates_follow_the_ground_radiation_ranking(self):
        """Mejor día de cada año, por puntuación; se saltan las dos fechas sin un granule único en el catálogo."""
        ranked = json.loads((s.ROOT / "docs/datos/geo-obs/nasa-surface-dates-20261225.json").read_bytes())["candidates"]
        skipped = {"2014-03-07", "2012-03-24"}
        for stream, keys in (("LST", ("score",)), ("ALBEDO", ("clear_days_min", "clear_days_sum"))):
            best = [next(c for c in v if c["date"] not in skipped) for v in ranked[stream].values()]
            best.sort(key=lambda c: (*(-c[k] for k in keys), c["date"]))
            self.assertEqual(tuple(c["date"] for c in best[:4]), s.DATES[stream])

    def test_any_change_to_the_selection_is_rejected(self):
        for change in (lambda x: x["selection"]["rule"].update(min_fraction=.1),
                       lambda x: x["selection"]["dates"]["LST"].reverse()):
            doc = copy.deepcopy(DOC)
            change(doc)
            with self.assertRaises(ValueError):
                self.load(doc)


def winding(lat, lon, ring):
    """Comprobación independiente del trazado par-impar del decodificador."""
    turns = 0
    for (y1, x1), (y2, x2) in zip(ring, ring[1:]):
        side = (x2 - x1) * (lat - y1) - (lon - x1) * (y2 - y1)
        turns += (y1 <= lat < y2 and side > 0) - (y2 <= lat < y1 and side < 0)
    return turns != 0


class Domains(unittest.TestCase):
    OSM_IDS = {"masella": "way/738140305", "la-molina": "way/738132226", "grandvalira": "way/1575511238",
               "ordino-arcalis": "way/987242424", "pal-arinsal": "way/987243867", "font-romeu": "way/1254297385",
               "les-angles": "way/863006804", "formigueres": "way/1254204569", "porte-puymorens": "way/1254211862"}

    def test_every_station_domain_lies_inside_its_osm_boundary(self):
        domains = DOC["selection"]["domains"]
        self.assertEqual({k: v["osm_id"] for k, v in domains.items() if v["type"] == "osm_polygon"}, self.OSM_IDS)
        shapes = s.shapes(DOC["selection"])
        cell = s.dec.TILE_M / s.dec.GRID
        for name in self.OSM_IDS:
            doc = json.loads((s.ROOT / f"docs/datos/innivacion/osm/{name}.geojson").read_bytes())
            ring = [(y, x) for f in doc["features"] if f["properties"]["capa"] == "limite"
                    for x, y in f["geometry"]["coordinates"][0]]
            cells = s.dec.tile_cells(shapes[name])
            self.assertGreaterEqual(len(cells), s.RULE["min_native_pixels"], name)
            for r, c in cells:
                lat = math.degrees((5 * s.dec.TILE_M - (r + .5) * cell) / s.dec.EARTH_M)
                lon = math.degrees((c + .5) * cell / (s.dec.EARTH_M * math.cos(math.radians(lat))))
                self.assertTrue(winding(lat, lon, ring), name)
        # Los puntos de la primera versión estaban fuera; la comprobación debe seguir detectándolos.
        self.assertFalse(winding(42.35, 1.90, s.boundary("masella")[0]))
        self.assertFalse(winding(42.34, 1.94, s.boundary("la-molina")[0]))

    def test_changed_boundary_is_rejected(self):
        for field, value in (("file_sha256", "0" * 64), ("osm_id", "way/1"), ("licence", "")):
            doc = copy.deepcopy(DOC)
            doc["selection"]["domains"]["masella"][field] = value
            with self.assertRaises(ValueError):
                s.shapes(doc["selection"])


class Authorization(unittest.TestCase):
    def run_main(self, doc, *args, env=ENV):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(s, "load", return_value=doc), contextlib.redirect_stdout(io.StringIO()) as log, \
                mock.patch("archive_store.GDriveStore", side_effect=RuntimeError("private/path")) as store:
            out = Path(tmp) / "r.json"
            code = s.main([*args, "--out", str(out)])
            return code, json.loads(out.read_bytes()) if out.exists() else None, store.called, log.getvalue()

    def test_without_authorization_nothing_is_opened(self):
        for mode in ("acquire", "restore"):
            code, report, opened, _ = self.run_main(DOC, mode, "--stream", "LST")
            self.assertEqual((code, report["error_type"], opened), (1, "PermissionError", False))
        transfer = Transfer()
        with self.assertRaises(PermissionError):
            s.acquire("LST", DOC, Store(), "x", catalogue(), transfer, decoder(None))
        self.assertEqual(transfer.names, [])
        self.assertIn("authorized=false", self.run_main(DOC, "gate")[3])

    def test_context_and_credential_separation(self):
        doc = DOC | {"authorized": True}
        self.assertTrue(self.run_main(doc, "acquire", "--stream", "LST")[2])
        for change in ({"GITHUB_EVENT_NAME": "pull_request"}, {"GITHUB_REF": "refs/heads/main"},
                       {"GITHUB_REPOSITORY": "x/y"}, {"GDRIVE_FOLDER_ID": "z"}, {"EARTHDATA_TOKEN": ""}):
            self.assertFalse(self.run_main(doc, "acquire", "--stream", "LST", env=ENV | change)[2], change)
        self.assertFalse(self.run_main(doc, "restore", "--stream", "LST")[2])
        code, report, opened, log = self.run_main(doc, "restore", "--stream", "LST", env=ENV | {"EARTHDATA_TOKEN": ""})
        self.assertTrue(opened)
        self.assertNotIn("private/path", log + json.dumps(report))


class Acquisition(unittest.TestCase):
    def acquire(self, stream, store, passing, transfer=None, fetch=None):
        return s.acquire(stream, approved(), store, "x", fetch or catalogue(), transfer or Transfer(), decoder(passing))

    def test_first_date_that_passes_and_restore_from_archive_only(self):
        store, transfer = Store(), Transfer()
        report = self.acquire("ALBEDO", store, s.DATES["ALBEDO"][1], transfer)
        self.assertEqual((report["state"], report["chosen_date"]), ("PILOT_DECODED", s.DATES["ALBEDO"][1]))
        self.assertEqual(len(transfer.names), 4)
        self.assertFalse(report["physically_validated"])
        self.assertIn("© OpenStreetMap contributors, ODbL", report["attribution"])
        self.assertEqual(report["boundaries"]["masella"]["licence"], "ODbL")
        self.assertFalse([k for k in s.native.TARGETS if k.startswith("surface:")])
        self.assertEqual(s.restore("ALBEDO", approved(), store, decoder(s.DATES["ALBEDO"][1])), report)

        def fail(*args):
            self.fail("network used although archived")
        self.assertEqual(self.acquire("ALBEDO", store, s.DATES["ALBEDO"][1], fail, fail), report)
        with self.assertRaises(ValueError):
            s.restore("ALBEDO", approved(), store, decoder(s.DATES["ALBEDO"][0]))
        path = next(k for k in store.data if k.endswith(".hdf"))
        store.data[path] = store.data[path][:-1] + b"y"
        with self.assertRaises(ValueError):
            s.restore("ALBEDO", approved(), store, decoder(s.DATES["ALBEDO"][1]))

    def test_no_date_passes_is_unknown(self):
        report = self.acquire("LST", Store(), None)
        self.assertEqual((report["state"], report["chosen_date"], len(report["evaluated"])), ("UNKNOWN", None, 4))

    def test_transport_failure_stops_without_retry_or_other_date(self):
        calls = []

        def broken(key, url, token, target):
            calls.append(url)
            raise s.native.TransportFailure("HTTP_DOWNLOAD_REJECTED", 503)
        store = Store()
        with self.assertRaises(s.native.TransportFailure):
            self.acquire("LST", store, s.DATES["LST"][0], broken)
        self.assertEqual((len(calls), store.data), (1, {}))

    def test_changed_catalogue_partial_archive_and_size(self):
        def moved(umm):
            umm["TemporalExtent"]["RangeDateTime"]["EndingDateTime"] = "2012-02-07T23:59:59.999Z"

        def host(umm):
            umm["RelatedUrls"][0]["URL"] = umm["RelatedUrls"][0]["URL"].replace(s.HOST, "evil.example")

        def other(umm):
            umm["RelatedUrls"][0]["URL"] = umm["RelatedUrls"][0]["URL"].replace(".hdf", "0.hdf")
        for change in (moved, host, other):
            transfer = Transfer()
            with self.assertRaises(ValueError):
                self.acquire("ALBEDO", Store(), None, transfer, catalogue(change))
            self.assertEqual(transfer.names, [])
        with self.assertRaises(ValueError):   # en LST no hay ventana de 16 días que lo detecte
            self.acquire("LST", Store(), None, Transfer(), catalogue(moved))
        with self.assertRaises(ValueError):
            self.acquire("LST", Store(), None, Transfer(50))
        store = Store()
        store.data[s.paths(DOC["selection"]["dates"]["LST"][0]["granules"]["VNP21"])[0]] = b"x"
        with self.assertRaises(ValueError):
            self.acquire("LST", store, None)

    def test_size_cap(self):
        entry = {"catalogue_size": 200, "catalogue_size_unit": "MB"}
        s.check_size(entry | {"catalogue_size": 100}, 100 * 2**20)
        with self.assertRaises(ValueError):
            s.check_size(entry, 200 * 10**6)


class Workflow(unittest.TestCase):
    text = WORKFLOW.read_text(encoding="utf-8")

    def job(self, name):
        return re.search(rf"^  {name}:\n(.*?)(?=^  \S|\Z)", self.text, re.S | re.M).group(1)

    def condition(self, name):
        return re.search(r"^    if: (.*)$", self.job(name), re.M).group(1)

    def test_gates_and_secret_scope(self):
        head = self.text.split("\njobs:")[0]
        push = head.split("  push:")[1].split("permissions:")[0]
        self.assertEqual(re.findall(r"- '(.*)'", push), ["docs/datos/geo-obs/nasa-surface-pilot-20261225.json"])
        self.assertIn("branches: [release/0.8.0-dev]", push)
        for banned in ("workflow_dispatch", "schedule", "pull_request_target"):
            self.assertNotIn(banned, self.text)
        self.assertNotIn("secrets.", self.job("offline"))
        for name in ("acquire", "restore"):
            body = self.job(name)
            for need in ("github.event_name == 'push'", "github.ref == 'refs/heads/release/0.8.0-dev'",
                         "needs.offline.outputs.authorized == 'true'", "vars.GDRIVE_ARCHIVE == 'activo'",
                         "vars.NASA_NATIVE_ACQUIRE == 'activo'", "persist-credentials: false", "timeout-minutes:"):
                self.assertIn(need, body)
            # Reejecutar una ejecución antigua usaría la autorización de aquel commit.
            self.assertIn("github.run_attempt == 1 &&", self.condition(name))
            self.assertNotIn("||", self.condition(name))
        restore = self.condition("restore")
        for need in ("!cancelled() &&", "needs.offline.result == 'success' &&", "needs.acquire.result != 'skipped' &&"):
            self.assertIn(need, restore)
        self.assertNotIn("always()", restore)
        self.assertIn("secrets.EARTHDATA_TOKEN", self.job("acquire"))
        self.assertNotIn("EARTHDATA", self.job("restore"))
        self.assertIn("needs: [offline, acquire]", self.job("restore"))
        for use in re.findall(r"uses: (\S+)", self.text):
            self.assertRegex(use, r"@[0-9a-f]{40}$")


if __name__ == "__main__":
    unittest.main()
