import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import nivo_xema_monthly as m  # noqa: E402


def reading(station, variable, t, value, label="V"):
    x = {"id": f"{station}{variable}{t:%d%m%y%H%M}", "codi_estacio": station, "codi_variable": variable,
         "data_lectura": t.isoformat()+".000", "valor_lectura": str(value), "codi_base": "SH"}
    return {**x, "codi_estat": label} if label else x


def days(station, n=2, label=None, temp=-5., change=None):
    """Smooth series; change maps an index to another temperature."""
    t0, out = datetime(2023, 1, 10), []
    for i in range(48*n):
        t = t0+i*m.HALF
        out.append(reading(station, "32", t, (change or {}).get(i, temp+.1*(i % 3)), label))
        out.append(reading(station, "33", t, 80+(i % 3), label))
    return out


def rejected(change, neighbour=-5., **kw):
    rows, account = m.control(days("VS", change=change, **kw), days("Z1", temp=neighbour), "VS")
    return {(datetime.fromisoformat(x["data_lectura"][:19])-datetime(2023, 1, 10))//m.HALF for x in rows
            if x["codi_variable"] == "32" and x["codi_estat"] is None}, account


class ControlTests(unittest.TestCase):
    def test_clean_unvalidated_readings_are_accepted_and_counted(self):
        bad, account = rejected({})
        self.assertEqual((bad, account), (set(), {"accepted": 192, "accepted_without_neighbour": 0}))

    def test_real_glitch_of_lac_redon(self):
        # 9-6-2023: 8.4, -21.4, -23.0, 8.2, 8.0, -7.8, 7.8 with nothing but the sensor changing.
        bad, account = rejected({40: 8.4, 41: -21.4, 42: -23., 43: 8.2, 44: 8., 45: -7.8, 46: 7.8}, temp=8., neighbour=8.)
        self.assertLessEqual(set(range(40, 47)), bad)
        self.assertEqual(account["rejected_jump"], len(bad))

    def test_thunderstorm_drop_is_kept(self):
        rows = days("VS", change={i: (14.+.1*(i % 3) if i < 30 else 7.2+.1*(i % 3)) for i in range(96)})
        self.assertEqual(m.suspicious(m.values(rows)["32"], "32"), {})

    def test_spike_and_stuck_sensor(self):
        self.assertEqual(rejected({50: 1.})[0], {50})
        self.assertEqual(rejected({i: -5. for i in range(20, 44)})[0] >= set(range(20, 44)), True)
        self.assertEqual(rejected({i: -5. for i in range(21, 43)})[0], set())
        fog = {datetime(2023, 1, 1)+i*m.HALF: 100. for i in range(100)}
        self.assertEqual(m.suspicious(fog, "33"), {})
        self.assertEqual(len(m.suspicious(dict.fromkeys(fog, 60.), "33")), 100)

    def test_daily_offset_against_the_neighbour(self):
        self.assertEqual(len(rejected({}, temp=0.)[0]), 96)
        rows, account = m.control(days("VS"), [], "VS")
        self.assertEqual(account["accepted_without_neighbour"], 192)

    def test_validated_readings_are_never_touched(self):
        rows, account = m.control(days("VS", label="V", change={50: 30.}), days("Z1"), "VS")
        self.assertEqual((account, {x["codi_estat"] for x in rows}), ({"valid": 192}, {"V"}))
        self.assertEqual(m.false_alarms(days("VS", label="V", change={50: 1.}), days("Z1"), "VS"), {"valid_readings": 192, "would_reject": 1})


class CaptureTests(unittest.TestCase):
    def run_capture(self, broken=(), unlabelled=(), altered=None):
        calls = []

        def get(address):
            where = parse_qs(urlsplit(address).query)["$where"][0]
            ids = where[len("id in ('"):-2].split("','")
            key = (ids[0][:2], ids[0][8:10], ids[0][6:8])
            calls.append(key)
            if broken == "all" or key in broken:
                return None
            label = None if key in unlabelled else "V"
            rows = [reading(i[:2], i[2:4], datetime.strptime(i[4:], "%d%m%y%H%M"), -5 if i[2:4] == "32" else 80, label) for i in ids]
            return json.dumps(altered(rows) if altered else rows).encode()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(m.base, "YEARS", (2023,)):
            months, sources = m.capture(Path(d), get)
        return months, sources, calls

    def test_identifiers(self):
        ids = m.month_ids("YN", 2024, 2)
        self.assertEqual((len(ids), ids[0], ids[-1]), (29*96, "YN320102240000", "YN332902242330"))

    def test_full_year_keeps_the_yearly_denominator(self):
        months, sources, _ = self.run_capture()
        self.assertEqual({v["status"] for v in sources.values()}, {"CAPTURED"})
        row = m.summarize(months, "YN", 2023)
        self.assertEqual((row["only_validated"]["planned_hours"], row["only_validated"]["coverage"]), (8760, 1))

    def test_missing_answer_leaves_the_year_unknown(self):
        months, sources, _ = self.run_capture(broken={("YN", "23", "04")})
        self.assertEqual(m.summarize(months, "YN", 2023), {"status": "UNKNOWN", "missing_months": [4], "empty_months": []})
        self.assertEqual(m.summarize(months, "VS", 2023)["status"], "REDUCED")

    def test_unavailable_service_is_not_hammered(self):
        _, sources, calls = self.run_capture(broken="all")
        self.assertEqual(len(set(calls)), m.MAX_FAILURES)
        self.assertEqual(sum(v["status"] == "NOT_REQUESTED" for v in sources.values()), 33)

    def test_time_budget_leaves_a_report(self):
        ticks = iter(range(0, 10**6, 200))
        with tempfile.TemporaryDirectory() as d, mock.patch.object(m.base, "YEARS", (2023,)):
            months, sources = m.capture(Path(d), lambda address: b"[]", lambda: next(ticks))
        self.assertEqual({v["status"] for v in sources.values()}, {"CAPTURED", "NOT_REQUESTED"})
        self.assertEqual((len(sources), months[("YN", 2023, 1)]), (36, []))

    def test_both_results_are_reported(self):
        months, _, _ = self.run_capture(unlabelled={(s, "23", "07") for s in ("YN", "VS", "Z1")})
        with mock.patch.dict(m.QC, stuck={"32": 10**6, "33": 10**6}, daily_difference={"YN": {"32": (-99, 99), "33": (-99, 99)}}):
            row = m.summarize(months, "YN", 2023)
        self.assertAlmostEqual(row["only_validated"]["coverage"], 1-31/365)
        self.assertEqual((row["with_own_control"]["coverage"], row["readings"]["accepted"]), (1, 31*96))

    def test_foreign_or_altered_readings_are_refused(self):
        def foreign(rows):
            return [{**rows[0], "data_lectura": "2023-01-01T09:00:00.000"}, *rows[1:]]
        _, sources, _ = self.run_capture(altered=foreign)
        self.assertEqual(sources["xema-YN-2023-01.json"]["status"], "UNKNOWN")

    def test_units(self):
        good = [{"codi_variable": "32", "unitat": "°C"}, {"codi_variable": "33", "unitat": "%"}]
        self.assertTrue(m.units_verified(json.dumps(good)))
        self.assertFalse(m.units_verified(json.dumps([{**good[0], "unitat": "K"}, good[1]])))
        self.assertFalse(m.units_verified(b"[]"))


if __name__ == "__main__":
    unittest.main()
