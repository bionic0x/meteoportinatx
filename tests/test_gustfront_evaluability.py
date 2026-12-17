"""Frente de racha: ninguna serie inevaluable puede publicarse como ausencia de señal."""
import math
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import portinatx_degen as d  # noqa: E402

NOW = datetime(2026, 12, 17, 12, tzinfo=timezone.utc)


def history(end=NOW, *, changed=False):
    p = lambda t, **v: d.Point(t=t, T=v.get("T", 24.0), Td=v.get("Td", 20.0),
                               P=v.get("P", 1012.0), U=v.get("U", 15.0), G=v.get("G", 20.0))
    rows = [p(end-timedelta(minutes=20)), p(end-timedelta(minutes=10))]
    rows.append(p(end, T=19.0, Td=17.0, P=1014.0, U=50.0, G=75.0) if changed else p(end))
    return rows


def source(rows):
    return {"aemet_obs": d.SourceResult(name="aemet_obs", status="ok", payload={"series": rows})}


class GustFrontEvaluability(unittest.TestCase):
    def test_short_and_out_of_window_are_unknown(self):
        self.assertEqual(d.gust_front(history()[:2])["level"], "unknown")
        old = [d.Point(t=NOW-timedelta(hours=h), T=24, Td=20, P=1012, U=15, G=20)
               for h in (4, 3, 0)]
        self.assertEqual(d.gust_front(old, window_min=60)["level"], "unknown")
        with patch.object(d, "now_utc", return_value=NOW):
            c = d.ch_gustfront(source({"B908X": history()[:2]}))
        self.assertFalse(c.available)
        self.assertFalse(c.local)
        self.assertIn("UNKNOWN", " ".join(c.evidence))

    def test_missing_and_nonfinite_components_are_unknown(self):
        for field in ("T", "P", "U", "G"):
            points = history()
            if field == "U":
                points[-1].U = None
                points[-1].G = None
            elif field == "G":
                points[-1].G = None
                points[-1].Td = None
            else:
                setattr(points[-1], field, None)
            with self.subTest(field=field):
                self.assertEqual(d.gust_front(points)["level"], "unknown")
        points = history()
        points[-1].P = math.inf
        self.assertEqual(d.gust_front(points)["level"], "unknown")
        points = history()
        points[0].t = points[-1].t - timedelta(hours=5)
        points[1].t = points[0].t
        self.assertEqual(d.gust_front(points)["level"], "unknown")

    def test_valid_quiet_and_positive_are_preserved(self):
        self.assertEqual(d.gust_front(history())["level"], "none")
        self.assertEqual(d.gust_front(history(changed=True))["level"], "confirmed")
        with patch.object(d, "now_utc", return_value=NOW):
            c = d.ch_gustfront(source({"B908X": history(changed=True)}))
        self.assertTrue(c.available)
        self.assertTrue(c.local)
        self.assertEqual(c.level, 3)

    def test_stale_station_cannot_borrow_freshness_or_mask_unknown(self):
        stale = history(NOW-timedelta(hours=4), changed=True)
        with patch.object(d, "now_utc", return_value=NOW):
            mixed = d.ch_gustfront(source({"B908X": stale, "B954": history()}))
            only_unevaluable = d.ch_gustfront(source({"B908X": stale, "B954": history()[:2]}))
        self.assertTrue(mixed.available)
        self.assertEqual(mixed.level, 0)
        self.assertFalse(mixed.local)
        self.assertIn("cobertura parcial", " ".join(mixed.evidence))
        self.assertFalse(only_unevaluable.available)
        self.assertFalse(only_unevaluable.local)
        self.assertIn("UNKNOWN", " ".join(only_unevaluable.evidence))

    def test_future_and_out_of_order_are_not_evaluated(self):
        future = history(NOW+timedelta(minutes=11))
        unordered = history()
        unordered[0].t = NOW + timedelta(minutes=1)
        self.assertEqual(d.gust_front(unordered)["level"], "unknown")
        with patch.object(d, "now_utc", return_value=NOW):
            c = d.ch_gustfront(source({"B908X": future, "B954": unordered}))
        self.assertFalse(c.available)


if __name__ == "__main__":
    unittest.main()
