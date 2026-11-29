"""Casos sintéticos del contrato de estado visual (CE-01 a CE-12): coherencia con el esquema y entre sí.

Validador mínimo de JSON Schema (subconjunto usado por estado-visual.schema.json) en Python puro: el CI no instala
`jsonschema`.
"""
import copy
import json
import re
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASOS_DIR = ROOT / "docs" / "ux-review" / "vNext" / "casos"
SCHEMA = json.loads((CASOS_DIR / "estado-visual.schema.json").read_text(encoding="utf-8"))
CASOS = json.loads((CASOS_DIR / "casos.json").read_text(encoding="utf-8"))
FIXTURES = json.loads((ROOT / "docs" / "ux-review" / "UI-00" / "fixtures" / "escenarios.json").read_text(encoding="utf-8"))
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


def _type_ok(v, t):
    if t == "number":
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    return isinstance(v, TYPES[t])


def validate(v, s, root=SCHEMA, path="$"):
    """Lista de errores (vacía si válido)."""
    if "$ref" in s:
        s = root["$defs"][s["$ref"].split("/")[-1]]
    errs = []
    if "oneOf" in s:
        ok = [sub for sub in s["oneOf"] if not validate(v, sub, root, path)]
        return [] if len(ok) == 1 else [f"{path}: oneOf con {len(ok)} coincidencias"]
    if "type" in s:
        ts = s["type"] if isinstance(s["type"], list) else [s["type"]]
        if not any(_type_ok(v, t) for t in ts):
            return [f"{path}: tipo {type(v).__name__} no está en {ts}"]
    if "const" in s and v != s["const"]:
        errs.append(f"{path}: debe ser {s['const']!r}")
    if "enum" in s and v not in s["enum"]:
        errs.append(f"{path}: {v!r} no está en {s['enum']}")
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if "minimum" in s and v < s["minimum"]:
            errs.append(f"{path}: {v} < {s['minimum']}")
        if "maximum" in s and v > s["maximum"]:
            errs.append(f"{path}: {v} > {s['maximum']}")
    if isinstance(v, str) and "pattern" in s and not re.search(s["pattern"], v):
        errs.append(f"{path}: {v!r} no cumple {s['pattern']}")
    if isinstance(v, dict):
        for k in s.get("required", []):
            if k not in v:
                errs.append(f"{path}: falta {k}")
        props = s.get("properties", {})
        for k, sub in v.items():
            if k in props:
                errs += validate(sub, props[k], root, f"{path}.{k}")
            elif s.get("additionalProperties") is False:
                errs.append(f"{path}: clave no permitida {k}")
    if isinstance(v, list) and "items" in s:
        for i, it in enumerate(v):
            errs += validate(it, s["items"], root, f"{path}[{i}]")
    return errs


def merged(base, override):
    out = copy.deepcopy(base)
    for k, v in override.items():
        out[k] = merge_value(out.get(k), v)
    return out


def merge_value(old, new):
    if isinstance(old, dict) and isinstance(new, dict):
        return merged(old, new)
    return copy.deepcopy(new)


def utc(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")


class Validator(unittest.TestCase):
    def test_validator_rejects_bad_states(self):
        bad = merged(CASOS["base"], {"tiempo": {"valido_utc": "2026-11-29 17:00", "naturaleza": "fantasia"}})
        errs = validate(bad, SCHEMA)
        self.assertTrue(any("valido_utc" in e for e in errs))
        self.assertTrue(any("naturaleza" in e for e in errs))
        self.assertTrue(validate(merged(CASOS["base"], {"gpx": "x"}), SCHEMA))
        self.assertTrue(validate(merged(CASOS["base"], {"camara3d": {"exageracion": 0.5}}), SCHEMA))


class Casos(unittest.TestCase):
    def setUp(self):
        self.casos = {c["id"]: c for c in CASOS["casos"]}

    def test_all_acceptance_criteria_present_once(self):
        self.assertEqual(sorted(self.casos), [f"CE-{i:02d}" for i in range(1, 13)])
        self.assertEqual(len(CASOS["casos"]), 12)

    def test_every_state_is_valid(self):
        self.assertEqual(validate(CASOS["base"], SCHEMA), [])
        for c in CASOS["casos"]:
            with self.subTest(caso=c["id"]):
                self.assertEqual(validate(merged(CASOS["base"], c["estado"]), SCHEMA), [])

    def test_layers_exist_and_declare_nature(self):
        natures = set(SCHEMA["$defs"]["naturaleza"]["enum"])
        for lid, layer in CASOS["capas_catalogo"].items():
            self.assertIn(layer["naturaleza"], natures, lid)
        for c in CASOS["casos"]:
            for layer in merged(CASOS["base"], c["estado"])["capas"]:
                self.assertIn(layer["id"], CASOS["capas_catalogo"], c["id"])

    def test_base_valid_time_is_on_forecast_axis(self):
        self.assertIn(CASOS["base"]["tiempo"]["valido_utc"], CASOS["capas_catalogo"]["viento_nivel"]["eje"])

    def test_ce02_nearest_time_is_computed_not_snapped(self):
        c = self.casos["CE-02"]
        t = utc(merged(CASOS["base"], c["estado"])["tiempo"]["valido_utc"])
        eje = [utc(x) for x in CASOS["capas_catalogo"][c["esperado"]["capa"]]["eje"]]
        self.assertNotIn(t, eje)
        nearest = min(eje, key=lambda x: abs((x - t).total_seconds()))
        self.assertEqual(nearest, utc(c["esperado"]["mas_proxima_utc"]))
        self.assertEqual(abs((nearest - t).total_seconds()) / 60, c["esperado"]["distancia_min"])

    def test_ce03_gap_is_declared_and_not_on_axis(self):
        radar = CASOS["capas_catalogo"]["radar"]
        gap = self.casos["CE-03"]["esperado"]["hueco_visible_utc"]
        self.assertIn(gap, radar["huecos"])
        self.assertNotIn(gap, radar["eje"])

    def test_ce07_shows_real_elevation(self):
        c = self.casos["CE-07"]
        self.assertGreater(merged(CASOS["base"], c["estado"])["camara3d"]["exageracion"], 1)
        self.assertEqual(c["esperado"]["cota_mostrada_m"], 1800)      # alt_ref de font_romeu en core.pois

    def test_ce08_url_keys_exclude_personal_data(self):
        allowed = set(self.casos["CE-08"]["esperado"]["claves_permitidas_en_url"])
        self.assertTrue(allowed <= set(SCHEMA["properties"]))
        self.assertFalse({"gpx", "ruta", "ubicacion"} & allowed)

    def test_observed_and_unknown_states_carry_no_model(self):
        for c in CASOS["casos"]:
            st = merged(CASOS["base"], c["estado"])
            if st["tiempo"]["naturaleza"] in ("observado", "desconocido", "escenario"):
                with self.subTest(caso=c["id"]):
                    self.assertIsNone(st["modelo"])

    def test_reduced_motion_case_starts_paused(self):
        st = merged(CASOS["base"], self.casos["CE-06"]["estado"])
        self.assertTrue(st["movimiento_reducido"])
        self.assertEqual(st["reproduccion"]["estado"], "pausa")

    def test_referenced_ui00_fixtures_exist(self):
        ids = {e["id"] for e in FIXTURES["escenarios"]}
        for c in CASOS["casos"]:
            if "fixture" in c:
                self.assertIn(c["fixture"], ids, c["id"])

    def test_synthetic_label_is_explicit(self):
        self.assertIn("SINTÉTICOS", CASOS["_aviso"])
        self.assertIn("Datos de ejemplo", CASOS["_aviso"])


if __name__ == "__main__":
    unittest.main()
