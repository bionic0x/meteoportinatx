"""GEO-06b: vista previa aislada del explorador (sin red: el descargador se sustituye)."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import build_terrain_preview as b  # noqa: E402

CSS = b"body{margin:0}"
GOOD = ('<html><head><meta name="viewport" content="width=device-width">'
        f'<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/x@1/x.css" integrity="{b.sri_sha384(CSS)}" '
        'crossorigin="anonymous"></head><body><p>hola</p>'
        '<script src="https://cdn.jsdelivr.net/npm/x@1/x.js" integrity="sha384-abc" crossorigin="anonymous"></script>'
        '</body></html>')


class Checks(unittest.TestCase):
    def test_good_page_passes(self):
        self.assertEqual(b.check_html(GOOD), [])

    def test_rejects_foreign_host_missing_sri_or_crossorigin(self):
        errs = b.check_html('<script src="https://evil.example/x.js"></script>')
        self.assertTrue(any("host no permitido" in e for e in errs))
        self.assertTrue(any("SRI" in e for e in errs))
        self.assertTrue(any("crossorigin" in e for e in errs))

    def test_real_explorer_page_passes(self):
        html = (b.SRC / "index.html").read_text(encoding="utf-8")
        self.assertEqual(b.check_html(html), [])
        self.assertEqual(len(b.external_refs(html)), 2)

    def test_inject_is_idempotent(self):
        once = b.inject(GOOD)
        self.assertIn(b.ROBOTS, once)
        self.assertIn('id="preview-banner"', once)
        self.assertEqual(b.inject(once), once)

    def test_localize_css_verifies_sri(self):
        html, files = b.localize_css(GOOD, lambda url: CSS)
        self.assertEqual(files, {"x.css": CSS})
        self.assertIn('href="x.css"', html)
        with self.assertRaises(ValueError):
            b.localize_css(GOOD, lambda url: b"tampered")


class Build(unittest.TestCase):
    def make_src(self, root, extra=None):
        src = Path(root) / "src"
        (src / "data").mkdir(parents=True)
        (src / "index.html").write_text(GOOD, encoding="utf-8")
        (src / "data" / "manifest.json").write_text("{}", encoding="utf-8")
        (src / "README.md").write_text("no se copia", encoding="utf-8")
        for name in extra or []:
            (src / name).write_text("x", encoding="utf-8")
        return src

    def test_build_with_local_css(self):
        with tempfile.TemporaryDirectory() as root:
            src = self.make_src(root)
            out = Path(root) / "out"
            m = b.build(out, css_local=True, fetch=lambda url: CSS if url.endswith(".css") else b"BSD-3", src=src)
            self.assertIn("x.css", m["ficheros"])
            self.assertIn("THIRD_PARTY/maplibre-gl-LICENSE.txt", m["ficheros"])
            self.assertNotIn("README.md", m["ficheros"])
            html = (out / "index.html").read_text(encoding="utf-8")
            self.assertIn("noindex", html)
            self.assertIn("sin datos meteorológicos", html)

    def test_forbidden_files_abort(self):
        with tempfile.TemporaryDirectory() as root:
            src = self.make_src(root, extra=["config.env"])
            with self.assertRaises(ValueError):
                b.build(Path(root) / "out", src=src)

    def test_perf_injected_after_maplibre_only_when_requested(self):
        html = (b.SRC / "index.html").read_text(encoding="utf-8")
        out = b.inject_perf(html)
        i_lib, i_perf = out.index("maplibre-gl.js"), out.index('src="perf.js"')
        self.assertLess(i_lib, i_perf)
        self.assertLess(i_perf, out.index("window.TerrainCore"))      # antes del código de la aplicación
        self.assertEqual(b.inject_perf(out), out)
        self.assertEqual(b.check_html(out), [])                       # perf.js es local: no rompe la política
        with self.assertRaises(ValueError):
            b.inject_perf("<html><body></body></html>")

    def test_build_perf_flag_on_real_explorer(self):
        with tempfile.TemporaryDirectory() as root:
            out = Path(root) / "out"
            m = b.build(out, perf=True)
            self.assertIn("perf.js", m["ficheros"])
            self.assertTrue(m["medida_rendimiento"])
            plain = b.build(Path(root) / "out2")
            self.assertNotIn("perf.js", plain["ficheros"])


if __name__ == "__main__":
    unittest.main()
