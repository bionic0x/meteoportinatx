"""El resumen público de ensemble nunca convierte huecos en lluvia cero."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import portinatx_degen as d  # noqa: E402


def times():
    start = datetime(2026, 12, 17, tzinfo=timezone.utc)
    return [(start + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(72)]


def payload(members, points=None, ids=None, axes=None):
    points = points if points is not None else [members]
    return {"members": members, "per_point": points,
            "member_ids_by_point": ids if ids is not None else [[f"m{i}" for i in range(len(p))] for p in points],
            "time_by_point": axes if axes is not None else [times() for _ in points],
            "expected_points": len(points)}


class EnsemblePublicSummary(unittest.TestCase):
    def test_incomplete_nonfinite_negative_and_true_zero(self):
        full = [1.0] * 72
        gap = [0.0] * 23 + [None] + [1.0] * 48
        zero = [0.0] * 72
        short = [0.0] * 10
        invalid = [float("inf")] + [1.0] * 71
        negative = [-1.0] + [1.0] * 71
        boolean = [True] + [1.0] * 71
        r = d.ensemble_public_summary(payload([full, gap, zero, short, invalid, negative, boolean]))
        self.assertEqual(r["n"], 7)
        self.assertEqual(r["p24_point_n"], 2)
        self.assertEqual(r["p24_point"]["10"], .5)
        self.assertEqual(r["total72_n"], 2)
        self.assertEqual(r["hist24"], [0.0, 24.0])
        self.assertEqual(r["hourly_n"][0], 4)
        self.assertIsNone(r["cum"][1][8])  # the 24th hour is missing; no later zero fill

    def test_no_complete_members_is_unknown_not_zero(self):
        r = d.ensemble_public_summary(payload([[None] * 72, [0.0] * 23]))
        self.assertEqual(r["p24_point_n"], 0)
        self.assertIsNone(r["p24_point"]["10"])
        self.assertIsNone(r["total72"]["p50"])
        self.assertIsNone(r["exceed"]["1"][50])
        self.assertEqual(r["hourly_n"][50], 0)
        self.assertEqual(r["hist24"], [])

    def test_neighborhood_matches_id_not_position_and_excludes_missing(self):
        wet, dry = [1.0] * 72, [0.0] * 72
        a, b = [wet, dry], [dry, wet]  # second point is B, A; only A has rain
        r = d.ensemble_public_summary(payload(a, [a, b], [["A", "B"], ["B", "A"]]))
        self.assertEqual(r["p24_neigh_n"], 2)
        self.assertEqual(r["p24_neigh"]["10"], .5)
        r = d.ensemble_public_summary(payload(a, [a, [wet]], [["A", "B"], ["A"]]))
        self.assertEqual(r["p24_neigh_n"], 1)
        self.assertEqual(r["p24_neigh"]["10"], 1.0)

    def test_spatial_or_temporal_metadata_missing_is_unknown(self):
        wet = [1.0] * 72
        a = [wet]
        r = d.ensemble_public_summary(payload(a, [a, a], [["A"], ["A"]], [times(), times()[1:]]))
        self.assertEqual(r["p24_neigh_n"], 0)
        self.assertIsNone(r["p24_neigh"]["10"])
        data = payload(a, [a, a], [["A"], ["A"]])
        data["expected_points"] = 3  # a requested location was not returned
        self.assertIsNone(d.ensemble_public_summary(data)["p24_neigh"]["10"])
        data.pop("time_by_point")
        r = d.ensemble_public_summary(data)
        self.assertIsNone(r["start"])
        self.assertIsNone(r["p24_point"]["10"])

    def test_operational_channel_requires_contiguous_axis_and_valid_members(self):
        full = [[0.0] * 72 for _ in range(10)]
        wet = [[5.0] * 72 for _ in range(5)] + [[0.0] * 72 for _ in range(5)]
        def channel(data):
            return d.ch_ensemble(d.SourceResult("openmeteo_ens", "ok", "ensemble", payload=data))
        valid = payload(full, [full, wet])
        c = channel(valid)
        self.assertTrue(c.available)
        self.assertIn("P(24h≥50)=50%", c.evidence[0])
        self.assertIn("P(24h≥50)=0%", c.evidence[-1])
        for bad in (None, float("inf"), -1, True):
            rows = [r[:] for r in full]
            rows[-1][-1] = bad
            self.assertFalse(channel(payload(rows)).available)
        self.assertFalse(channel(payload(full, axes=[times()[:24]+times()[25:]])).available)
        no_ids = payload(full)
        no_ids.pop("member_ids_by_point")
        self.assertFalse(channel(no_ids).available)
        self.assertIsNone(d.ensemble_public_summary(no_ids)["p24_point"]["10"])
        self.assertIsNone(d.ensemble_public_summary(no_ids)["start"])
        duplicate = payload(full)
        duplicate["member_ids_by_point"][0][-1] = "m0"
        self.assertFalse(channel(duplicate).available)
        self.assertIsNone(d.ensemble_public_summary(duplicate)["p24_point"]["10"])

    def test_truncated_spatial_response_cannot_be_attributed_to_point(self):
        loc = {"hourly": {"time": times(), "precipitation_member01": [1.0] * 72}}
        with patch.dict(d.CFG, {"neighborhood": [(0, 0), (0, .1)]}), patch.object(d, "_om_multi", return_value=[loc]):
            result = d.src_openmeteo_ens()
        self.assertEqual(result.status, "error")
        self.assertFalse(d.ch_ensemble(result).available)

    def test_source_preserves_ids_and_utc_times(self):
        loc1 = {"hourly": {"time": times(), "precipitation_member01": [1.0] * 72,
                           "precipitation_member02": [0.0] * 72}}
        loc2 = {"hourly": {"time": times(), "precipitation_member02": [0.0] * 72}}
        with patch.dict(d.CFG, {"neighborhood": [(0, 0), (0, .1)]}), patch.object(d, "_om_multi", return_value=[loc1, loc2]):
            r = d.src_openmeteo_ens()
        self.assertEqual(r.payload["member_ids_by_point"], [["precipitation_member01", "precipitation_member02"], ["precipitation_member02"]])
        self.assertEqual(r.payload["time_by_point"][0], times())
        self.assertEqual(d.ensemble_public_summary(r.payload)["p24_neigh_n"], 1)


if __name__ == "__main__":
    unittest.main()
