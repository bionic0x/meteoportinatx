from pathlib import Path
import sys,tempfile,unittest,urllib.error
from unittest import mock
from urllib.parse import urlsplit
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'scripts'),str(Path(__file__).resolve().parent)]
from build_zones import stage_zones,step_summary,reason_text,annotation
from zone_fixtures import provider

class RegionalPublishing(unittest.TestCase):
    def test_both_reports_downloads_and_no_private_state(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);site=root/'site';site.mkdir();(site/'index.html').write_text('base')
            app=root/'app.pyz';app.write_bytes(b'test application')
            result=stage_zones(site,getter=provider,application=app)
            self.assertEqual(set(result),{'portinatx','pirineo'})
            for name in result:
                html=(site/'zones'/name/'index.html').read_text()
                self.assertIn('Descargar datos',html)
                self.assertIn('Radar',html)
                self.assertIn('Observaciones',html)
            self.assertNotIn('<h3>Mar</h3>',(site/'zones/pirineo/index.html').read_text())
            self.assertTrue((site/'downloads/MeteoPortinatx.pyz').is_file())
            with self.assertRaises(ValueError): stage_zones(site,getter=provider,application=app)

    def test_failed_acquisition_publishes_explicit_unknown_not_stale(self):
        # #256: an empty or invalid provider answer no longer aborts the site; each
        # zone is an explicit UNKNOWN notice without data or a previous report.
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);site=root/'site';site.mkdir();(site/'index.html').write_text('<section id="shared-zones" hidden>')
            app=root/'app.pyz';app.write_bytes(b'test application')
            result=stage_zones(site,getter=lambda url:{},application=app)
            self.assertEqual({k:v['status'] for k,v in result.items()},{'portinatx':'UNKNOWN','pirineo':'UNKNOWN'})
            for name in result:
                page=(site/'zones'/name/'index.html').read_text()
                self.assertIn('Estado: desconocido',page)
                self.assertIn('no significa calma ni cero',page)
                self.assertNotIn('Descargar datos de esta zona',page)
                self.assertFalse((site/'zones'/name/'zone.zip').exists())
                self.assertTrue((site/'zones'/name/'zone.json').is_file())
            self.assertTrue((site/'downloads/MeteoPortinatx.pyz').is_file())

    def test_http_429_on_one_zone_keeps_the_other_and_reports_it(self):
        def throttled(url):
            # Only the Portinatx point (Ibiza, latitude 39.1153) is throttled.
            if urlsplit(url).path=='/v1/forecast' and 'latitude=39.1153' in url:
                raise urllib.error.HTTPError(url,429,'Too Many Requests',{},None)
            return provider(url)
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);site=root/'site';site.mkdir();(site/'index.html').write_text('<section id="shared-zones" hidden>')
            app=root/'app.pyz';app.write_bytes(b'test application')
            result=stage_zones(site,getter=throttled,application=app)
            self.assertEqual(result['portinatx']['status'],'UNKNOWN')
            self.assertEqual(result['portinatx']['missing_forecast'][0]['http_status'],429)
            self.assertIn('HTTP 429',(site/'zones/portinatx/index.html').read_text())
            self.assertNotEqual(result['pirineo']['status'],'UNKNOWN')
            self.assertIn('Descargar datos',(site/'zones/pirineo/index.html').read_text())
            self.assertIn('id="shared-zones"',(site/'index.html').read_text())
            self.assertNotIn('hidden',(site/'index.html').read_text())
            table=step_summary(result)
            self.assertRegex(table,r'\| portinatx \| UNKNOWN \| [1-9]\d* \| [^|]*forecast: [1-9]')

    def test_rendering_error_still_preserves_existing_site(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);site=root/'site';site.mkdir();(site/'index.html').write_text('original')
            app=root/'app.pyz';app.write_bytes(b'test application')
            with mock.patch('build_zones.render_report',side_effect=ValueError('broken template')):
                with self.assertRaises(ValueError): stage_zones(site,getter=provider,application=app)
            self.assertEqual((site/'index.html').read_text(),'original')
            self.assertEqual([p.name for p in site.iterdir()],['index.html'])


class Reasons(unittest.TestCase):
    def test_public_reasons_are_spanish_and_annotations_are_escaped(self):
        self.assertIn('demasiadas peticiones',reason_text({'http_status':429}))
        self.assertTrue(reason_text({'error':'ValueError'}).startswith('respuesta con formato no válido'))
        self.assertIn('tiempo de espera agotado',reason_text({'error':'TimeoutError'}))
        self.assertEqual(annotation('a%b\nc\rd'),'a%25b%0Ac%0Dd')


if __name__=='__main__':
    unittest.main()
