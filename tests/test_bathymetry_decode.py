"""#253: el GeoTIFF de batimetría de EMODnet se valida antes de leerse y falla con un motivo claro."""
import struct
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import portinatx_degen as d  # noqa: E402


def tiff(values, w, h, *, bo="<", tiles=None, truncate=None):
    """GeoTIFF float32 mínimo sin comprimir, en tiras o en teselas (tw, th)."""
    magic = b"II*\x00" if bo == "<" else b"MM\x00*"
    if tiles:
        tw, th = tiles
        across, down = -(-w // tw), -(-h // th)
        blocks = []
        for ty in range(down):
            for tx in range(across):
                blk = []
                for r in range(th):
                    for q in range(tw):
                        y, x = ty * th + r, tx * tw + q
                        blk.append(values[y * w + x] if y < h and x < w else 0.0)
                blocks.append(struct.pack(bo + "f" * len(blk), *blk))
    else:
        blocks = [struct.pack(bo + "f" * len(values), *values)]
    entries = [(256, 3, 1, w), (257, 3, 1, h), (258, 3, 1, 32), (259, 3, 1, 1), (277, 3, 1, 1), (339, 3, 1, 3)]
    n = len(entries) + 2 + (2 if tiles else 0)
    ifd_end = 8 + 2 + 12 * n + 4
    nblk = len(blocks)
    off_ptr = ifd_end
    cnt_ptr = off_ptr + 4 * nblk
    data_at = cnt_ptr + 4 * nblk
    offsets, pos = [], data_at
    for b in blocks:
        offsets.append(pos)
        pos += len(b)
    counts = [len(b) for b in blocks]

    def ptr_or_value(tag, vals, base):
        return (tag, 4, len(vals), vals[0] if len(vals) == 1 else base)
    if tiles:
        entries += [(322, 3, 1, tiles[0]), (323, 3, 1, tiles[1])]
        entries += [ptr_or_value(324, offsets, off_ptr), ptr_or_value(325, counts, cnt_ptr)]
    else:
        entries += [ptr_or_value(273, offsets, off_ptr), ptr_or_value(279, counts, cnt_ptr)]
    entries.sort()
    out = magic + struct.pack(bo + "I", 8) + struct.pack(bo + "H", len(entries))
    for tag, typ, cnt, val in entries:
        out += struct.pack(bo + "HHI", tag, typ, cnt)
        out += struct.pack(bo + "HH", val, 0) if typ == 3 else struct.pack(bo + "I", val)
    out += b"\x00\x00\x00\x00"
    out += struct.pack(bo + "I" * nblk, *offsets) if nblk > 1 else b"\x00" * (4 * nblk)
    out += struct.pack(bo + "I" * nblk, *counts) if nblk > 1 else b"\x00" * (4 * nblk)
    out += b"".join(blocks)
    return out[:truncate] if truncate else out


class Decode(unittest.TestCase):
    def test_valid_strips_both_byte_orders_and_tiles(self):
        vals = [-12.5, 3.0, -40.0, -1.0, -2.0, -3.0]
        for bo in "<>":
            self.assertEqual(d.parse_tiff_f32(tiff(vals, 3, 2, bo=bo)), (3, 2, vals))
        self.assertEqual(d.parse_tiff_f32(tiff(vals, 3, 2, tiles=(2, 2))), (3, 2, vals))

    def test_reproduces_production_failure_with_a_clear_reason(self):
        # Producción (17-12): «unpack requires a buffer of 2 bytes». Lo produce una
        # respuesta cuyo desplazamiento del directorio cae fuera del archivo.
        blob = tiff([-1.0, -2.0], 2, 1)[:8]
        with self.assertRaises(d.TiffDecodeError) as caught:
            d.parse_tiff_f32(blob)
        self.assertIn("truncado", str(caught.exception))

    def test_truncated_anywhere_is_rejected_not_padded(self):
        full = tiff([-1.0, -2.0, -3.0, -4.0], 2, 2)
        for cut in range(1, len(full)):
            with self.assertRaises(d.TiffDecodeError, msg=cut):
                d.parse_tiff_f32(full[:cut])

    def test_wcs_exception_xml_and_html_are_named(self):
        xml = b'<?xml version="1.0"?><ServiceExceptionReport><ServiceException code="x">Coverage not found</ServiceException></ServiceExceptionReport>'
        with self.assertRaisesRegex(d.TiffDecodeError, "excepción del servicio WCS: Coverage not found"):
            d.parse_tiff_f32(xml)
        with self.assertRaisesRegex(d.TiffDecodeError, "HTML en lugar de un GeoTIFF"):
            d.parse_tiff_f32(b"<html><body>502 Bad Gateway</body></html>")
        with self.assertRaisesRegex(d.TiffDecodeError, "vacía"):
            d.parse_tiff_f32(b"")
        with self.assertRaisesRegex(d.TiffDecodeError, "no es un TIFF"):
            d.parse_tiff_f32(b"\x89PNG\r\n\x1a\n" + b"\x00" * 40)

    def test_padding_in_the_last_strip_is_trimmed(self):
        blob = tiff([-1.0, -2.0, -3.0, -4.0], 3, 1)   # 4 muestras para 3 celdas
        self.assertEqual(d.parse_tiff_f32(blob), (3, 1, [-1.0, -2.0, -3.0]))

    def test_corrupt_offsets_are_rejected(self):
        blob = bytearray(tiff([-1.0, -2.0], 2, 1))
        blob[4:8] = struct.pack("<I", 10_000)
        with self.assertRaises(d.TiffDecodeError):
            d.parse_tiff_f32(bytes(blob))


class Source(unittest.TestCase):
    def _grid(self):
        la0, la1, lo0, lo1 = d.CFG["bathy_box"]
        r = d.CFG["bathy_res"]
        return round((lo1 - lo0) / r), round((la1 - la0) / r)

    def test_all_land_or_nodata_is_an_error_never_calm_sea(self):
        w, h = self._grid()
        with mock.patch.object(d, "http_get", return_value=tiff([5.0] * (w * h), w, h)):
            res = d.run_source("batimetria", "obs", d.src_bathy)
        self.assertEqual(res.status, "error")
        self.assertIn("ninguna celda marina", res.detail)
        self.assertIsNone(res.payload)

    def test_unexpected_grid_size_is_rejected(self):
        with mock.patch.object(d, "http_get", return_value=tiff([-10.0] * 6, 3, 2)):
            res = d.run_source("batimetria", "obs", d.src_bathy)
        self.assertEqual(res.status, "error")
        self.assertIn("no corresponde a la caja pedida", res.detail)

    def test_public_detail_has_reason_and_no_provider_bytes(self):
        with mock.patch.object(d, "http_get", return_value=b"<html><script>secret()</script></html>"):
            res = d.run_source("batimetria", "obs", d.src_bathy)
        self.assertEqual(res.status, "error")
        self.assertIn("HTML en lugar de un GeoTIFF", res.detail)
        self.assertNotIn("script", res.detail)

    def test_native_resolution_is_sampled_to_the_configured_grid(self):
        # WCS 2.0.1 de EMODnet sirve la resolución nativa (~2× la configurada) sin reescalar.
        w, h = self._grid()
        w2, h2 = w * 2 - 9, h * 2 - 7                 # 211×153 real para 110×80
        vals = [-(1.0 + (i % w2)) for i in range(w2 * h2)]   # profundidad = columna + 1
        with mock.patch.object(d, "http_get", return_value=tiff(vals, w2, h2)) as get:
            res = d.src_bathy()
        self.assertIn("version=2.0.1", get.call_args.args[0])
        self.assertIn("coverageId=emodnet__mean", get.call_args.args[0])
        self.assertEqual(res.status, "ok")
        self.assertEqual((res.payload["ncols"], res.payload["nrows"]), (w, h))
        row = res.payload["rows"][0]
        self.assertEqual(row, sorted(row))                    # orden de columnas conservado
        self.assertTrue(set(row) <= {float(c + 1) for c in range(w2)})   # valores medidos, sin promediar

    def test_ows_exception_text_is_reported(self):
        xml = (b'<?xml version="1.0"?><ows:ExceptionReport><ows:Exception exceptionCode="NoApplicableCode">'
               b'<ows:ExceptionText>Could not understand version:1.0.0</ows:ExceptionText></ows:Exception></ows:ExceptionReport>')
        with mock.patch.object(d, "http_get", return_value=xml):
            res = d.run_source("batimetria", "obs", d.src_bathy)
        self.assertEqual(res.status, "error")
        self.assertIn("Could not understand version:1.0.0", res.detail)

    def test_valid_reference_grid_is_ok(self):
        w, h = self._grid()
        vals = [-(i % 50) - 1.0 for i in range(w * h)]
        with mock.patch.object(d, "http_get", return_value=tiff(vals, w, h)):
            res = d.src_bathy()
        self.assertEqual(res.status, "ok")
        self.assertEqual((res.payload["ncols"], res.payload["nrows"]), (w, h))
        self.assertIn("prof. máx 50 m", res.detail)


class DeployCache(unittest.TestCase):
    """EMODnet responde 502 de forma intermitente: el despliegue conserva la última rejilla buena."""

    def _source(self):
        return next(fn for name, _, fn in d.SOURCES if name == "batimetria")

    def test_cached_grid_is_served_labelled_when_emodnet_fails(self):
        import tempfile
        la0, la1, lo0, lo1 = d.CFG["bathy_box"]
        r = d.CFG["bathy_res"]
        w, h = round((lo1 - lo0) / r), round((la1 - la0) / r)
        good = tiff([-12.0] * (w * h), w, h)
        err = d.urllib.error.HTTPError("https://ows.emodnet-bathymetry.eu/wcs", 502, "Bad Gateway", {}, None)
        saved = d.HOME
        with tempfile.TemporaryDirectory() as td:
            d.HOME = Path(td)
            try:
                with mock.patch.object(d, "http_get", side_effect=err):
                    cold = d.run_source("batimetria", "obs", self._source())
                self.assertEqual(cold.status, "error")          # sin copia: error explicado, nunca «mar plano»
                with mock.patch.object(d, "http_get", return_value=good):
                    self.assertEqual(d.run_source("batimetria", "obs", self._source()).status, "ok")
                self.assertTrue((Path(td) / "cache" / "batimetria.json").is_file())
                with mock.patch.object(d, "http_get", side_effect=err) as get:
                    warm = d.run_source("batimetria", "obs", self._source())
                self.assertEqual(warm.status, "ok")
                self.assertIn("caché", warm.detail)               # etiquetada, no presentada como recién medida
                self.assertEqual(get.call_count, 0)               # dentro del TTL ni se pide a EMODnet
            finally:
                d.HOME = saved

    def test_deploy_persists_exactly_the_bathymetry_cache(self):
        wf = (Path(__file__).resolve().parents[1] / ".github/workflows/deploy.yml").read_text(encoding="utf-8")
        self.assertIn("PORTINATX_HOME: './portinatx_state'", wf)
        self.assertIn("path: ${{ github.workspace }}/portinatx_state/cache/batimetria.json", wf)
        self.assertIn("restore-keys: portinatx-bathymetry-v1-", wf)
        self.assertEqual(d._cache_path("batimetria").name, "batimetria.json")


if __name__ == "__main__":
    unittest.main()
