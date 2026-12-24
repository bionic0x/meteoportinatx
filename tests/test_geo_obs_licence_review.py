"""Revisión de licencias GEO-OBS 0.8.0: ninguna línea llega a PASS sin lectura, atribución, verificador y titular."""
import copy
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from geo_obs_alpha_gate import STREAMS  # noqa: E402

try:
    from jsonschema import Draft202012Validator
except ImportError:
    Draft202012Validator = None

DOC = json.loads((ROOT / "docs/datos/geo-obs/licence-review-0.8.0.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "schemas/geo-obs-licence-review.schema.json").read_text(encoding="utf-8"))
SHA = re.compile(r"[0-9a-f]{64}")
HUMAN = {"verificador", "titular"}


def source_gaps(source):
    """Lo que impide dar por cerrada una fuente."""
    gaps = []
    governing = [d for d in source["documents"] if d["role"] == "GOVERNING_TEXT"]
    if source["read_level"] != "FIRST_HAND" or not governing or any(
            d["read_level"] != "FIRST_HAND" or not SHA.fullmatch(d["sha256"] or "") for d in governing):
        gaps.append("lectura")
    if "UNKNOWN" in source["rights"].values():
        gaps.append("unknown")
    if source["rights"]["publish_derivatives"] == "NO":
        gaps.append("derivados")
    if any(c["status"] != "RESOLVED" for c in source["conflicts"]):
        gaps.append("conflicto")
    return gaps


def plain(text):
    return " ".join((text or "").casefold().split())


def written(entry):
    return bool(plain(entry.get("evidence")))


def pass_blockers(doc, line):
    """Conjunto de motivos que impiden PASS; vacío solo si todo está cerrado."""
    sources = {s["id"]: s for s in doc["sources"]}
    out = {gap for ref in line["sources"] for gap in source_gaps(sources[ref["id"]])}
    if not line["sources"]:
        out.add("lectura")
    if not line["outputs"] or any(o["attribution"] != "COMPLETE" for o in line["outputs"]):
        out.add("atribución")
    verifier, owner = line["verifier"], line["owner_acceptance"]
    if not verifier or not written(verifier) or plain(verifier.get("name")) in ("", plain(doc["author"])):
        out.add("verificador")
    if not owner or owner.get("by") != "titular" or not written(owner):
        out.add("titular")
    return out


def partial_blockers(doc, line):
    """PARTIAL exige al menos salida y fuentes principales leídas, sin UNKNOWN ni conflicto."""
    sources = {s["id"]: s for s in doc["sources"]}
    primary = [r["id"] for r in line["sources"] if r["role"] == "PRIMARY"]
    out = {gap for i in primary for gap in source_gaps(sources[i])}
    return out | (set() if primary and line["outputs"] else {"sin salida o fuente principal"})


def check_verdicts(doc):
    for line in doc["lines"]:
        blockers = pass_blockers(doc, line)
        if line["verdict"] == "PASS" and blockers:
            raise ValueError(f"{line['id']}: PASS con {sorted(blockers)}")
        if line["verdict"] == "PARTIAL" and partial_blockers(doc, line):
            raise ValueError(f"{line['id']}: PARTIAL sin base")
        if line["verdict"] != "PASS" and not line["missing"]:
            raise ValueError(f"{line['id']}: falta decir qué falta")
        if line["ready_for_acceptance"] != (blockers <= HUMAN):
            raise ValueError(f"{line['id']}: preparación incorrecta")


def closed():
    """Documento sintético con la primera línea cerrada del todo."""
    doc = copy.deepcopy(DOC)
    line = doc["lines"][0]
    line.update(verdict="PASS", ready_for_acceptance=True, sources=[{"id": "clms", "role": "PRIMARY"}],
                verifier={"name": "otra persona", "date": "2026-12-24", "evidence": "sintética"},
                owner_acceptance={"by": "titular", "date": "2026-12-24", "evidence": "sintética"})
    for output in line["outputs"]:
        output["attribution"] = "COMPLETE"
    return doc, line, next(s for s in doc["sources"] if s["id"] == "clms")


class LicenceReview(unittest.TestCase):
    def test_nine_lines_and_no_pass_without_people(self):
        self.assertEqual([x["id"] for x in DOC["lines"]], list(STREAMS))
        check_verdicts(DOC)
        for name in STREAMS:  # sin personas detrás, ninguna línea puede ser PASS
            doc = copy.deepcopy(DOC)
            next(x for x in doc["lines"] if x["id"] == name).update(verdict="PASS", verifier=None, owner_acceptance=None)
            with self.subTest(name), self.assertRaisesRegex(ValueError, "PASS con"):
                check_verdicts(doc)
        self.assertIs(DOC["legal_advice"], False)

    def test_sources_are_coherent(self):
        ids = [s["id"] for s in DOC["sources"]]
        self.assertEqual(len(ids), len(set(ids)))
        for line in DOC["lines"]:
            self.assertLessEqual({r["id"] for r in line["sources"]}, set(ids))
        for source in DOC["sources"]:
            first = [d for d in source["documents"] if d["role"] == "GOVERNING_TEXT"][0]
            self.assertEqual(source["read_level"], first["read_level"], source["id"])
            for document in source["documents"]:
                read = document["read_level"] == "FIRST_HAND"
                self.assertEqual(read, bool(SHA.fullmatch(document["sha256"] or "")), document["url"])
                self.assertEqual(read, bool(document["bytes"]), document["url"])
                self.assertTrue(read or document["not_read_reason"], document["url"])
            for clause in source["clauses"]:
                self.assertLessEqual(len(clause["quote"]), 200)

    def test_output_evidence_matches_the_code(self):
        attribution = {s["id"]: s["attribution"] for s in DOC["sources"]}
        for line in DOC["lines"]:
            for output in line["outputs"]:
                text = (ROOT / output["path"]).read_text(encoding="utf-8")
                self.assertIn(output["contains"], text, output["path"])
                if output["attribution"] == "MISSING":
                    self.assertNotRegex(text, r"[\"'](source_)?attribution[\"']", output["path"])
                if output["attribution"] == "COMPLETE":
                    for ref in line["sources"]:
                        for notice in attribution[ref["id"]]:
                            fixed = max(re.split(r"<[^>]*>|\[[^\]]*\]", notice), key=len).strip()
                            self.assertIn(fixed, text, output["path"])

    def test_pass_needs_every_control(self):
        check_verdicts(closed()[0])

        def drop(key, value):
            return lambda doc, line, source: line.update({key: value})
        cases = {
            "lectura": lambda doc, line, s: s["documents"][0].update(read_level="SEARCH_SUMMARY"),
            "lectura sin huella": lambda doc, line, s: s["documents"][0].update(sha256=None),
            "nivel de la fuente": lambda doc, line, s: s.update(read_level="REPO_DECLARED"),
            "unknown": lambda doc, line, s: s["rights"].update(redistribute_originals="UNKNOWN"),
            "derivados": lambda doc, line, s: s["rights"].update(publish_derivatives="NO"),
            "conflicto": lambda doc, line, s: s["conflicts"][0].update(status="OPEN"),
            "atribución": lambda doc, line, s: line["outputs"][0].update(attribution="PARTIAL"),
            "sin salida": drop("outputs", []),
            "sin fuentes": drop("sources", []),
            "sin verificador": drop("verifier", None),
            "verificador = autor": lambda doc, line, s: line["verifier"].update(name=doc["author"]),
            "verificador = autor en mayúsculas": lambda doc, line, s: line["verifier"].update(name=" " + doc["author"].upper()),
            "verificación en blanco": lambda doc, line, s: line["verifier"].update(evidence="  "),
            "aceptación en blanco": lambda doc, line, s: line["owner_acceptance"].update(evidence=" "),
            "sin titular": drop("owner_acceptance", None),
            "acepta otro": lambda doc, line, s: line["owner_acceptance"].update(by="agente"),
        }
        for name, mutate in cases.items():
            with self.subTest(name):
                doc, line, source = closed()
                mutate(doc, line, source)
                with self.assertRaisesRegex(ValueError, "PASS con"):
                    check_verdicts(doc)

    def test_partial_needs_primary_text_and_output(self):
        for name in ("SCL_NATIVE", "NDSI", "CMEMS_SST", "H10_H11_SOO", "ALBEDO", "LST"):
            doc = copy.deepcopy(DOC)
            next(x for x in doc["lines"] if x["id"] == name)["verdict"] = "PARTIAL"
            with self.subTest(name), self.assertRaisesRegex(ValueError, "PARTIAL sin base"):
                check_verdicts(doc)

        doc = copy.deepcopy(DOC)
        next(x for x in doc["lines"] if x["verdict"] == "PARTIAL")["outputs"] = []
        with self.assertRaisesRegex(ValueError, "PARTIAL sin base"):
            check_verdicts(doc)

    def test_dem_notice_is_complete_in_published_files(self):
        notices = next(s for s in DOC["sources"] if s["id"] == "cop_dem_glo30")["attribution"]
        for path in ("scripts/alp_terrain.py", "src/alp_snowpack.html", "src/ax_explorer.html"):
            text = re.sub(r'"\n\s+"', "", (ROOT / path).read_text(encoding="utf-8"))
            for notice in notices:
                self.assertIn(notice, text, path)

    @unittest.skipIf(Draft202012Validator is None, "jsonschema no instalado")
    def test_schema(self):
        Draft202012Validator.check_schema(SCHEMA)
        validator = Draft202012Validator(SCHEMA)
        self.assertEqual([e.message for e in validator.iter_errors(DOC)], [])
        doc = copy.deepcopy(DOC)
        doc["sources"][0]["documents"][0]["sha256"] = None
        self.assertTrue(list(validator.iter_errors(doc)))


if __name__ == "__main__":
    unittest.main()
