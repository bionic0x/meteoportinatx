import copy
import io
import json
import os
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import nasa_lst_trial as n  # noqa: E402

COMMITTED = json.loads(n.MANIFEST.read_bytes())
WORKFLOW = n.pilot.ROOT/".github/workflows/provider-nasa-lst-trial.yml"
ENV = {"GITHUB_REPOSITORY": "bionic0x/meteoportinatx", "GITHUB_EVENT_NAME": "push",
       "GITHUB_REF": "refs/heads/release/0.8.0-dev", "GDRIVE_FOLDER_ID": n.native.ROOT}
CLEAR, DULL = {"kt": .85, "spread": .01}, {"kt": .85, "spread": .2}


class Store:
    def __init__(self):
        self.data = {}

    def quota(self):
        return {"libre_bytes": 4_000_000_000}

    def stat(self, path):
        raw = self.data.get(path)
        return None if raw is None else {"size": len(raw), "sha256": n.public.sha(raw)}

    def get(self, path):
        return self.data[path]

    def put(self, path, raw):
        self.data[path] = raw


def approved():
    doc = copy.deepcopy(COMMITTED) | {"authorized": True, "authorization_reference": "prueba"}
    for row in doc["selection"]["dates"]:
        row["granules"]["VNP21"]["catalogue_size"] = 0.0001
    return doc


def catalogue(url):
    entry = next(r["granules"]["VNP21"] for r in COMMITTED["selection"]["dates"] if r["granules"]["VNP21"]["granule_id"] in url)
    return n.public.encode({"hits": 1, "items": [{"meta": {
        "concept-id": entry["granule_id"], "collection-concept-id": n.pilot.COLLECTIONS["VNP21"], "revision-id": 1}, "umm": {
            "TemporalExtent": {"RangeDateTime": dict(entry["temporal_extent"])},
            "RelatedUrls": [{"Type": "GET DATA", "URL": f"https://{n.pilot.HOST}/lp-prod-protected/x/{entry['name']}"}]}}]})


def transfer(key, url, token, target):
    transfer.names.append(target.name)
    target.write_bytes(b"\x89HDF\r\n\x1a\n"+target.name.encode().ljust(92, b"x"))


def date(day, ground=CLEAR, sky=CLEAR):
    stations = [{"id": f"C{i}", "alt": 1400, "air_c": 0., **sky} for i in range(12)]
    stations += [{"id": i, "alt": 1650, "air_c": 0., **sky} for i in n.HIGH]
    return {"nominal_date": day, "wfj": None if ground is None else {**ground, "snow_c": -5.}, "stations": stations}


def sampled(shift=0., error=0., near=4, high=0.):
    at = {f"C{i}": ["NEAR", 5.+shift] if i % 2 else ["CLEAN", 5.] for i in range(12)} | {i: ["NEAR", 5.+high] for i in n.HIGH}
    domains = {name: [["NEAR", 0.]]*6 for name in n.pilot.STATIONS}
    domains["weissfluhjoch"] = [["CLEAN", -5.5]]*4+[["NEAR", -5.+error]]*near
    return {"stations": at, "domains": domains}


class Decision(unittest.TestCase):
    def run_case(self, shifts=(0.,)*12, ground=CLEAR, sky=CLEAR, **kw):
        return n.analyse([date(f"d{i}", ground, sky) for i in range(len(shifts))], [sampled(x, **kw) for x in shifts])

    def test_confirmed_only_when_every_check_holds(self):
        out = self.run_case()
        self.assertEqual((out["verdict"], out["stations"]["interval90_c"]), ("CONFIRMED", [0., 0.]))
        self.assertEqual(out["coverage"], {"strict": 0, "with_rule": 12, "of": 12})
        self.assertEqual(self.run_case(error=4.)["checks"]["wfj_mae"], False)
        self.assertEqual(self.run_case(shifts=(-3.,)*12)["verdict"], "NOT_CONFIRMED")
        # La media cabe en el límite, pero el intervalo no: no basta con acertar de media.
        wide = self.run_case(shifts=(5., -4.)*6)
        self.assertEqual((wide["checks"]["stations_interval"], wide["verdict"]), (False, "NOT_CONFIRMED"))

    def test_mountain_needs_its_own_interval(self):
        """Un buen resultado general no se extiende a la montaña si allí varía demasiado o falta muestra."""
        def verdict(highs):
            out = n.analyse([date(f"d{i}") for i in range(12)], [sampled(high=h) for h in highs])
            return out["verdict"], out["checks"]["high_interval"]
        self.assertEqual(verdict([1.]*12), ("CONFIRMED", True))
        self.assertEqual(verdict([4., -3.]*6), ("PARTIAL", False))
        self.assertEqual(verdict([6.]*12), ("NOT_CONFIRMED", False))
        few = [date(f"d{i}") for i in range(12)]
        for g in few[5:]:
            g["stations"] = [p for p in g["stations"] if p["id"] != "Z3"]
        self.assertEqual(n.analyse(few, [sampled()]*12)["verdict"], "PARTIAL")

    def test_little_support_is_unknown_even_if_values_look_good_or_bad(self):
        self.assertEqual(self.run_case(shifts=(0.,)*5)["verdict"], "UNKNOWN")
        self.assertEqual(self.run_case(near=0)["verdict"], "UNKNOWN")
        self.assertEqual(self.run_case(shifts=(9.,)*5)["verdict"], "UNKNOWN")

    def test_ground_must_confirm_clear_sky(self):
        for ground in (None, DULL, {"kt": .5, "spread": .01}):
            out = self.run_case(ground=ground)
            self.assertEqual((out["wfj"]["NEAR"]["n"], out["verdict"], out["coverage"]["with_rule"]), (0, "UNKNOWN", 0))
        out = self.run_case(sky=DULL)
        self.assertEqual((out["stations"]["dates"], out["high"]["dates"], out["coverage"]["with_rule"]), (0, 0, 0))

    def test_interval_is_student_t(self):
        self.assertEqual(n.interval([1., 2., 3., 4., 5., 6.]), [1.96, 5.04])
        self.assertIsNone(n.interval([1.]*5))


class Selection(unittest.TestCase):
    def test_committed_trial_is_frozen(self):
        doc = n.load()
        if doc["authorized"]:
            self.assertTrue(doc["authorization_reference"])
        self.assertEqual(n.pilot.digest(doc["selection"]), doc["selection_sha256"])
        for path in (("dates", 0, "nominal_date"), ("protocol", "limits", "wfj_abs_median_c"), ("dates", 3, "wfj", "snow_c")):
            changed = copy.deepcopy(COMMITTED)
            node = changed["selection"]
            for key in path[:-1]:
                node = node[key]
            node[path[-1]] = "2015-04-10" if path[-1] == "nominal_date" else 9.
            with tempfile.TemporaryDirectory() as tmp, self.assertRaises(ValueError):
                p = Path(tmp)/"x.json"
                p.write_text(json.dumps(changed))
                n.load(p)
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, "reference"):
            p = Path(tmp)/"x.json"
            p.write_text(json.dumps(COMMITTED | {"authorized": True, "authorization_reference": " "}))
            n.load(p)

    def test_dates_are_new_clear_and_come_from_the_ground_ranking(self):
        rows = COMMITTED["selection"]["dates"]
        days = [datetime.fromisoformat(r["nominal_date"]) for r in rows]
        self.assertEqual(len(days), 12)
        for i, d in enumerate(days):
            for other in [datetime.fromisoformat(u) for u in n.USED]+days[:i]:
                self.assertGreaterEqual(abs((d-other).days), 8)
        self.assertTrue(all(n.is_clear(r["wfj"]) for r in rows))
        old = [json.loads((n.MANIFEST.parent/f"nasa-surface-pilot-{m}.json").read_bytes())["selection"]["dates"] for m in ("20261224", "20261225")]
        used = {r["nominal_date"] for r in old[0]} | {r["nominal_date"] for r in old[1]["LST"]}
        self.assertEqual(set(n.USED), used)
        self.assertNotIn("air_c", n.MANIFEST.read_text(encoding="utf-8"))

    def test_candidates_ignore_cloudy_used_and_close_days(self):
        d = datetime(2015, 3, 20)
        days = {d: (.95, .90), d+timedelta(days=7): (.94, .89), d+timedelta(days=8): (.93, .88), datetime(2015, 3, 8): (.99, .99),
                datetime(2015, 4, 20): (.99, .84), datetime(2015, 1, 25): (.99, .99)}
        self.assertEqual(n.candidates(days), ["2015-03-20", "2015-03-28"])

    def test_wfj_series_labels_the_end_of_the_half_hour_in_utc_plus_one(self):
        t = datetime(2015, 3, 20, 12)
        rows = [(t+timedelta(hours=1, minutes=15+30*k), {"ISWR": 800., "TSS": 263.15+k}) for k in (-1, 0, 1, 2)]
        self.assertEqual(n.wfj_ground(rows, t)["snow_c"], -10.)
        self.assertEqual(n.wfj_ground(rows, t+timedelta(minutes=15))["snow_c"], -9.5)
        self.assertIsNone(n.wfj_ground([(x, {**v, "ISWR": None}) for x, v in rows], t))


class Execution(unittest.TestCase):
    def setUp(self):
        transfer.names = []
        patches = [mock.patch.object(n.review, "with_stations", lambda rows, get: [{**r, "stations": []} for r in rows]),
                   mock.patch.object(n.review, "sample", lambda layers, points, shapes: sampled())]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def go(self, mode, store, doc=None, **kw):
        return n.run(mode, doc or approved(), store, "x", reader=lambda path: None, **kw)

    def test_all_dates_are_acquired_and_restored_from_the_archive_alone(self):
        store = Store()
        first = self.go("acquire", store, fetch=catalogue, transfer=transfer)
        self.assertEqual(len(transfer.names), 12)
        self.assertTrue(all(n.SELECTION_SHA256 in p for p in store.data))
        self.assertNotEqual(n.pilot.SELECTION_SHA256, n.SELECTION_SHA256)

        def fail(*args):
            raise AssertionError("network used")
        self.assertEqual(self.go("restore", store, fetch=fail, transfer=fail), first)
        store.data[n.result_path()] += b" "
        with self.assertRaises(ValueError):
            self.go("restore", store)

    def test_without_authorization_nothing_is_opened(self):
        with self.assertRaises(PermissionError):
            self.go("acquire", None, COMMITTED | {"authorized": False}, transfer=transfer)
        self.assertEqual(transfer.names, [])

    def test_transport_failure_stops_and_keeps_what_was_archived(self):
        def broken(key, url, token, target):
            if len(transfer.names) == 2:
                raise n.native.TransportFailure("HTTP")
            transfer(key, url, token, target)
        store = Store()
        with self.assertRaises(n.native.TransportFailure):
            self.go("acquire", store, fetch=catalogue, transfer=broken)
        self.assertEqual((len(store.data), n.result_path() in store.data), (6, False))
        self.assertEqual(n.pilot.SELECTION_SHA256, json.loads(n.pilot.MANIFEST.read_bytes())["selection_sha256"])

    def test_ground_is_checked_before_the_first_download(self):
        with mock.patch.object(n.review, "with_stations", side_effect=ValueError("ground readings differ")), self.assertRaises(ValueError):
            self.go("acquire", Store(), fetch=catalogue, transfer=transfer)
        self.assertEqual(transfer.names, [])

    def test_main_reports_only_type_and_stage(self):
        for env, mode in ((ENV | {"EARTHDATA_TOKEN": "x"}, "restore"), (ENV, "acquire"), ({}, "acquire")):
            with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, env, clear=True), redirect_stdout(io.StringIO()), \
                    mock.patch.object(n, "load", approved):
                out = Path(tmp)/"r.json"
                self.assertEqual(n.main([mode, "--out", str(out)]), 1)
                report = json.loads(out.read_bytes())
            self.assertEqual((report["error_type"], report["result"]["verdict"]), ("PermissionError", "UNKNOWN"))


class Workflow(unittest.TestCase):
    def test_gates_and_secret_scope(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        offline, rest = text.split("  acquire:\n")
        acquire, restore = rest.split("  restore:\n")
        self.assertNotIn("secrets.", offline)
        self.assertIn("EARTHDATA_TOKEN", acquire)
        self.assertNotIn("EARTHDATA_TOKEN", restore)
        for job in (acquire, restore):
            condition = re.search(r"    if: (.*)", job).group(1)
            for need in ("github.run_attempt == 1", "github.event_name == 'push'", "refs/heads/release/0.8.0-dev",
                         "authorized == 'true'", "vars.NASA_NATIVE_ACQUIRE == 'activo'", "vars.GDRIVE_ARCHIVE == 'activo'"):
                self.assertIn(need, condition)
        for use in re.findall(r"uses: (\S+)", text):
            self.assertRegex(use, r"@[0-9a-f]{40}$")
        for line in text.splitlines():
            self.assertFalse(re.match(r"\s*- run: [^|].*: ", line), line)


if __name__ == "__main__":
    unittest.main()
