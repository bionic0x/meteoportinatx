import json
import struct
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import nivo_albedo_qc as n  # noqa: E402

RESULT = json.loads((ROOT/"docs/datos/geo-obs/nivo-albedo-qc-20261225.json").read_bytes())
WAVE = [400., 450., 500., 860., 870., 900., 1030.]
T0 = datetime(2014, 2, 1, 10)


def netcdf(spectra, seconds, units="1"):
    """NetCDF clásico mínimo con la misma estructura que el original."""
    def text(s):
        return struct.pack(">i", len(s))+s.encode().ljust(-(-len(s)//4)*4, b"\0")

    def attrs(**kw):
        return struct.pack(">ii", 12, len(kw))+b"".join(text(k)+struct.pack(">i", 2)+text(v) for k, v in kw.items())
    body = [("albedo", (0, 1), attrs(units=units), 5, struct.pack(f">{len(spectra)*len(WAVE)}f", *(x for s in spectra for x in s))),
            ("wavelength", (1,), attrs(units="nm"), 5, struct.pack(f">{len(WAVE)}f", *WAVE)),
            ("time", (0,), attrs(units="seconds since 2014-02-01 10:00:00"), 4, struct.pack(f">{len(seconds)}i", *seconds))]

    def header(begin):
        out = b"CDF\x01"+struct.pack(">i", 0)+struct.pack(">ii", 10, 2)+text("time")+struct.pack(">i", len(seconds))
        out += text("wavelength")+struct.pack(">i", len(WAVE))+struct.pack(">ii", 0, 0)+struct.pack(">ii", 11, len(body))
        for (name, dims, a, kind, data), b in zip(body, begin):
            out += text(name)+struct.pack(f">i{len(dims)}i", len(dims), *dims)+a+struct.pack(">iii", kind, len(data), b)
        return out
    pos, begin = len(header([0]*3)), []
    for *_, data in body:
        begin.append(pos)
        pos += len(data)
    return header(begin)+b"".join(b[-1] for b in body)


SNOW = [.95, .95, .94, .78, .77, .75, .48]


def row(minutes, vis=.9, red=.75, ir=.45, low=.6, high=.95):
    return {"utc": T0+timedelta(minutes=minutes), "min": low, "max": high, "vis": vis, "red": red, "ir": ir}


class AlbedoTests(unittest.TestCase):
    def states(self, *rows):
        return [(r["state"], r["reasons"]) for r in n.classify(list(rows))]

    def test_reader_and_features(self):
        out = n.features(netcdf([SNOW, [6.]*7], [0, 3600]))
        self.assertEqual([r["utc"] for r in out], [T0, T0+timedelta(hours=1)])
        self.assertAlmostEqual(out[0]["vis"], .95, places=5)
        self.assertAlmostEqual(out[0]["ir"], .48, places=5)
        self.assertAlmostEqual(out[0]["min"], .75, places=5)  # 1030 nm queda fuera del rango central
        with self.assertRaises(ValueError):
            n.features(netcdf([SNOW], [0], units="percent"))
        with self.assertRaises(ValueError):
            n.features(b"\x89HDF")
        with self.assertRaises(ValueError):
            n.features(netcdf([SNOW], [0])[:-20])

    def test_impossible_values_are_never_clipped(self):
        out = n.classify([row(0, vis=6., low=5., high=7.)])
        self.assertEqual((out[0]["state"], out[0]["vis"]), ("IMPOSSIBLE", 6.))
        self.assertEqual(self.states(row(0, low=-.01))[0][0], "IMPOSSIBLE")
        self.assertEqual(self.states(row(0, low=float("nan")))[0][0], "IMPOSSIBLE")
        self.assertEqual(self.states(row(0, high=1.)), [("USABLE", [])])

    def test_neighbours_of_a_covered_sensor_are_suspect(self):
        out = self.states(row(0, vis=3., high=3.), row(60), row(120))
        self.assertEqual(out[1:], [("SUSPECT", ["NEAR_COVERED_SENSOR"]), ("USABLE", [])])

    def test_jumps_need_two_valid_neighbours_the_same_day(self):
        self.assertEqual(self.states(row(0), row(60, vis=.7, red=.6, ir=.36), row(120))[1], ("SUSPECT", ["UNSTABLE"]))
        self.assertEqual(self.states(row(0), row(60, vis=.7, red=.6, ir=.36))[1], ("USABLE", []))

    def test_shape_that_is_not_snow(self):
        self.assertEqual(self.states(row(0, ir=.74))[0], ("SUSPECT", ["NOT_SNOW_SHAPED"]))
        self.assertEqual(self.states(row(0, vis=.6, red=.7, ir=.42))[0], ("SUSPECT", ["NOT_SNOW_SHAPED"]))

    def test_comparison_with_the_authors(self):
        rows = n.classify([row(10*i) for i in range(120)])
        times = [r["utc"]+timedelta(minutes=2) for r in rows]
        self.assertEqual(n.compare(rows, times)["verdict"], "CONSISTENT")
        self.assertEqual(n.compare(rows, times[:50])["verdict"], "UNKNOWN")
        self.assertEqual(n.compare(rows, [t+timedelta(days=99) for t in times])["matched"], 0)
        for r in rows[:20]:
            r["state"] = "SUSPECT"
        self.assertEqual(n.compare(rows, times)["verdict"], "INCONSISTENT")

    def test_a_table_dated_one_day_early_is_revealed_by_the_shift(self):
        rows = n.classify([row(10*i+1440*d, **({} if d % 2 else {"vis": 4., "high": 6.})) for d in range(6) for i in range(40)])
        times = [r["utc"]-timedelta(days=1) for r in rows if r["state"] == "USABLE"]
        out = n.day_shifts(rows, times, (0, 1))
        self.assertEqual((len(times), out["+1"]["same_second"]), (120, 120))
        self.assertEqual((out["+0"]["verdict"], out["+1"]["usable"]), ("INCONSISTENT", 1.))

    def test_pangaea_table_is_not_confused_with_a_web_page(self):
        self.assertEqual(n.accepted_times("/* x */\nDate/Time\tSSA\n2014-02-01T10:00:00\t5\n"), [T0])
        with self.assertRaises(ValueError):
            n.accepted_times("<!DOCTYPE html><html></html>")

    def test_published_result(self):
        self.assertEqual((RESULT["source_sha256"], RESULT["rule"], RESULT["expected"]), (n.SOURCE_SHA256, n.RULE, n.EXPECTED))
        # La comparación fijada de antemano no se superó; el desfase exploratorio no la reescribe.
        self.assertEqual((RESULT["authors"]["verdict"], RESULT["authors"]["matched"]), ("INCONSISTENT", 321))
        self.assertEqual(RESULT["authors"]["exploratory_table_shift_days"]["+0"]["verdict"], "INCONSISTENT")
        self.assertEqual(max(shifts := RESULT["authors"]["exploratory_table_shift_days"], key=lambda d: shifts[d]["same_second"]), "+1")
        self.assertEqual(len(RESULT["spectra"]), 846)
        self.assertEqual(sum(RESULT["summary"]["states"].values()), 846)
        for _, state, reasons, *_ in RESULT["spectra"]:
            self.assertEqual(state == "USABLE", not reasons)


if __name__ == "__main__":
    unittest.main()
