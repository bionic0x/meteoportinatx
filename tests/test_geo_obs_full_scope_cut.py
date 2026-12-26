"""Los cortes del 24 y del 26-12-2026 no pueden dar por buena la 0.8.0 ni borrar lo que falta."""
import json
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from geo_obs_alpha_gate import STREAMS, evaluate  # noqa: E402

DATA = ROOT / "docs/datos/geo-obs"
CUT = json.loads((DATA / "alpha-evidence-full-scope-20261224.json").read_text(encoding="utf-8"))
PREVIOUS = json.loads((DATA / "alpha-evidence-sensitivity-20261220.json").read_text(encoding="utf-8"))
LATEST = json.loads((DATA / "alpha-evidence-full-scope-20261226.json").read_text(encoding="utf-8"))

# Única lista de cambios frente al corte del 20-12: subir otro criterio exige tocarla y justificarlo.
CHANGES = {
    ("STAC_METADATA", "licence_review"): ("BLOCKED", "PARTIAL"),
    ("FSC_TCD_CLD_QA", "uncertainty"): ("BLOCKED", "PARTIAL"),
    ("FSC_TCD_CLD_QA", "licence_review"): ("BLOCKED", "PARTIAL"),
    ("SCL_NATIVE", "uncertainty"): ("BLOCKED", "PARTIAL"),
    ("SAR_SWS_WDS", "licence_review"): ("BLOCKED", "PARTIAL"),
    ("CMEMS_SST", "original_archive_readback"): ("PARTIAL", "PASS"),
    ("CMEMS_SST", "timestamp_geometry"): ("PARTIAL", "PASS"),
    ("CMEMS_SST", "units"): ("PARTIAL", "PASS"),
    ("CMEMS_SST", "masks_coverage"): ("BLOCKED", "PARTIAL"),
    ("CMEMS_SST", "uncertainty"): ("BLOCKED", "PARTIAL"),
    ("CMEMS_SST", "real_acquisition"): ("BLOCKED", "PASS"),
    ("CMEMS_SST", "independent_raw_replay"): ("BLOCKED", "PASS"),
    ("ALBEDO", "original_archive_readback"): ("BLOCKED", "PARTIAL"),
    ("ALBEDO", "source_identity"): ("BLOCKED", "PASS"),
    ("ALBEDO", "real_acquisition"): ("BLOCKED", "PASS"),
}

# Lo mismo para el corte del 26-12 frente al del 24-12.
LATEST_CHANGES = {
    ("LST", "original_archive_readback"): ("BLOCKED", "PASS"),
    ("LST", "source_identity"): ("BLOCKED", "PASS"),
    ("LST", "real_acquisition"): ("BLOCKED", "PASS"),
    ("LST", "timestamp_geometry"): ("BLOCKED", "PARTIAL"),
    ("LST", "native_support"): ("BLOCKED", "PARTIAL"),
    ("LST", "masks_coverage"): ("BLOCKED", "PARTIAL"),
    ("LST", "uncertainty"): ("BLOCKED", "PARTIAL"),
    ("LST", "independent_raw_replay"): ("BLOCKED", "PARTIAL"),
    ("ALBEDO", "original_archive_readback"): ("PARTIAL", "PASS"),
    ("ALBEDO", "independent_raw_replay"): ("BLOCKED", "PARTIAL"),
}


def counts(doc):
    c = Counter(v for row in doc["streams"].values() for v in row["gates"].values())
    return [c[k] for k in ("PASS", "PARTIAL", "BLOCKED", "NOT_APPLICABLE")]


class FullScopeCut(unittest.TestCase):
    def test_gate_stays_closed_for_every_line(self):
        for cut in (CUT, LATEST):
            decision = evaluate(cut)
            self.assertEqual(decision["status"], "NO_GO")
            self.assertEqual(set(decision["advertised_stream_blockers"]), set(STREAMS))
            self.assertIs(cut["owner_approval"], False)
            self.assertEqual({r["gates"]["exact_head_ci"] for r in cut["streams"].values()}, {"PARTIAL"})

    def test_only_the_justified_gates_changed(self):
        for before, after, expected in ((PREVIOUS, CUT, CHANGES), (CUT, LATEST, LATEST_CHANGES)):
            changed = {(name, gate): (before["streams"][name]["gates"][gate], value)
                       for name, row in after["streams"].items() for gate, value in row["gates"].items()
                       if before["streams"][name]["gates"][gate] != value}
            self.assertEqual(changed, expected)

    def test_licences_match_the_review(self):
        review = json.loads((DATA / "licence-review-0.8.0.json").read_text(encoding="utf-8"))
        for cut in (CUT, LATEST):
            self.assertEqual({k: v["gates"]["licence_review"] for k, v in cut["streams"].items()},
                             {line["id"]: line["verdict"] for line in review["lines"]})

    def test_document_states_the_real_counts(self):
        text = (ROOT / "docs/ACEPTACION-0.8.0-ALPHA.md").read_text(encoding="utf-8")
        for day, doc in (("20-12-2026", PREVIOUS), ("24-12-2026", CUT), ("26-12-2026", LATEST)):
            self.assertIn(f"| {day} | " + " | ".join(map(str, counts(doc))) + " |", text)


if __name__ == "__main__":
    unittest.main()
