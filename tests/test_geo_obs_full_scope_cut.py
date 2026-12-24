"""El corte del 24-12-2026 no puede dar por buena la 0.8.0 ni borrar lo que falta."""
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


def counts(doc):
    c = Counter(v for row in doc["streams"].values() for v in row["gates"].values())
    return [c[k] for k in ("PASS", "PARTIAL", "BLOCKED", "NOT_APPLICABLE")]


class FullScopeCut(unittest.TestCase):
    def test_gate_stays_closed_for_every_line(self):
        decision = evaluate(CUT)
        self.assertEqual(decision["status"], "NO_GO")
        self.assertEqual(set(decision["advertised_stream_blockers"]), set(STREAMS))
        self.assertIs(CUT["owner_approval"], False)
        self.assertEqual({r["gates"]["exact_head_ci"] for r in CUT["streams"].values()}, {"PARTIAL"})

    def test_only_the_justified_gates_changed(self):
        changed = {(name, gate): (PREVIOUS["streams"][name]["gates"][gate], value)
                   for name, row in CUT["streams"].items() for gate, value in row["gates"].items()
                   if PREVIOUS["streams"][name]["gates"][gate] != value}
        self.assertEqual(changed, CHANGES)

    def test_licences_match_the_review(self):
        review = json.loads((DATA / "licence-review-0.8.0.json").read_text(encoding="utf-8"))
        self.assertEqual({k: v["gates"]["licence_review"] for k, v in CUT["streams"].items()},
                         {line["id"]: line["verdict"] for line in review["lines"]})

    def test_document_states_the_real_counts(self):
        text = (ROOT / "docs/ACEPTACION-0.8.0-ALPHA.md").read_text(encoding="utf-8")
        for day, doc in (("20-12-2026", PREVIOUS), ("24-12-2026", CUT)):
            self.assertIn(f"| {day} | " + " | ".join(map(str, counts(doc))) + " |", text)


if __name__ == "__main__":
    unittest.main()
