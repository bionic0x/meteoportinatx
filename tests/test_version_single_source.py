"""Fuente única de versión: el código de producto, el manifiesto y RELEASE_STATUS no divergen."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import meteo_version  # noqa: E402
import nowcast  # noqa: E402
import nowcast_backend  # noqa: E402
import pirineo  # noqa: E402
import pirineo_meta  # noqa: E402
import portinatx_degen  # noqa: E402

STATUS = json.loads((ROOT / "RELEASE_STATUS.json").read_text(encoding="utf-8"))


class SingleSource(unittest.TestCase):
    def test_product_modules_share_one_version(self):
        versions = {m.__name__: m.VERSION for m in (nowcast, nowcast_backend, pirineo, pirineo_meta, portinatx_degen)}
        self.assertEqual(set(versions.values()), {meteo_version.PRODUCT_VERSION}, versions)

    def test_release_status_matches_source(self):
        self.assertEqual(STATUS["release"], meteo_version.LAST_RELEASE)
        self.assertEqual(STATUS["working_version"], meteo_version.PRODUCT_VERSION)
        self.assertEqual(set(STATUS["components"].values()), {meteo_version.PRODUCT_VERSION})

    def test_dev_suffix_never_claims_a_release(self):
        # Una versión de trabajo lleva «-dev» mientras no se declare release; al declararla,
        # PRODUCT_VERSION y LAST_RELEASE deben coincidir.
        pv, lr = meteo_version.PRODUCT_VERSION, meteo_version.LAST_RELEASE
        self.assertTrue(pv.endswith("-dev") or pv == lr, (pv, lr))
        # decision_cards.js descarta core.engine fuera de ^[\w.-]{1,20}$
        self.assertRegex(pv, r"^[\w.-]{1,20}$")

    def test_hub_footer_shows_working_version(self):
        html = (ROOT / "src" / "nowcast_hub.html").read_text(encoding="utf-8")
        shown = set(re.findall(r"v(\d+\.\d+\.\d+(?:-dev)?) \(", html))
        self.assertEqual(shown, {meteo_version.PRODUCT_VERSION})
        prepared = STATUS.get("release_preparation", {}).get("state") == "TAG_AND_ACCEPTANCE_REQUIRED"
        if prepared:
            declared = set(re.findall(r"(?:candidato preparado|prepared candidate) (\d+\.\d+\.\d+)\)", html))
            published = set(re.findall(r"(?:última release publicada|last published release) (\d+\.\d+\.\d+)", html))
            self.assertEqual(declared, {meteo_version.LAST_RELEASE})
            self.assertEqual(published, {STATUS["previous_published_release"]["version"]})
            self.assertNotRegex(html, r"(?:última release|last release) " + re.escape(meteo_version.LAST_RELEASE) + r"\)")
        else:
            last = set(re.findall(r"(?:última release|last release) (\d+\.\d+\.\d+)\)", html))
            self.assertEqual(last, {meteo_version.LAST_RELEASE})

    def test_bundle_ships_the_version_module(self):
        build = (ROOT / "scripts" / "build.py").read_text(encoding="utf-8")
        self.assertIn('"meteo_version.py"', build)


if __name__ == "__main__":
    unittest.main()
