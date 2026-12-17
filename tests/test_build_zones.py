from pathlib import Path
import sys,tempfile,unittest,urllib.error
from unittest import mock
from urllib.parse import urlsplit
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'scripts'),str(Path(__file__).resolve().parents[1]/'src'),str(Path(__file__).resolve().parent)]
from build_zones import stage_zones,step_summary,reason_text,annotation
from zone_fixtures import provider
from zone_engine import fetch_json,retry_delay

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

    def test_http_429_trips_the_breaker_for_that_host_across_zones(self):
        # The Open-Meteo quota is per client: after one 429 no other request to
        # that host is sent in this run, and every affected zone says why (#256).
        calls=[]
        def throttled(url):
            host=urlsplit(url).hostname
            if host=='api.open-meteo.com':
                calls.append(url)
                if urlsplit(url).path=='/v1/forecast' and 'latitude=39.1153' in url:
                    raise urllib.error.HTTPError(url,429,'Too Many Requests',{},None)
            return provider(url)
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);site=root/'site';site.mkdir();(site/'index.html').write_text('<section id="shared-zones" hidden>')
            app=root/'app.pyz';app.write_bytes(b'test application')
            result=stage_zones(site,getter=throttled,application=app)
            self.assertEqual(sum('latitude=39.1153' in u and '/v1/forecast' in u for u in calls),1)
            self.assertFalse(any('latitude=39.1153' not in u for u in calls),'no Open-Meteo request after the 429')
            self.assertEqual(result['portinatx']['missing_forecast'][0]['http_status'],429)
            self.assertEqual(result['pirineo']['missing_forecast'][0]['not_requested'],'host_throttled')
            self.assertNotIn('http_status',result['pirineo']['missing_forecast'][0])
            self.assertIn('HTTP 429',(site/'zones/portinatx/index.html').read_text())
            self.assertIn('no se pidió',(site/'zones/pirineo/index.html').read_text())
            self.assertTrue((site/'downloads/MeteoPortinatx.pyz').is_file())
            table=step_summary(result)
            self.assertIn('Alerta',table)
            self.assertRegex(table,r'\| portinatx \| UNKNOWN \| [1-9]\d* \| [^|]*forecast: [1-9]')

    def test_network_failure_on_one_zone_keeps_the_other(self):
        def broken(url):
            if urlsplit(url).path=='/v1/forecast' and 'latitude=39.1153' in url:
                raise urllib.error.URLError(TimeoutError('timed out'))
            return provider(url)
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);site=root/'site';site.mkdir();(site/'index.html').write_text('<section id="shared-zones" hidden>')
            app=root/'app.pyz';app.write_bytes(b'test application')
            result=stage_zones(site,getter=broken,application=app)
            self.assertEqual(result['portinatx']['status'],'UNKNOWN')
            self.assertNotEqual(result['pirineo']['status'],'UNKNOWN')
            self.assertIn('Descargar datos',(site/'zones/pirineo/index.html').read_text())
            self.assertNotIn('hidden',(site/'index.html').read_text())
            self.assertNotIn('Alerta',step_summary(result))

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


class Retries(unittest.TestCase):
    def test_backoff_is_capped_exponential_with_jitter(self):
        lo=[retry_delay(a,rng=lambda:0.0) for a in range(5)]
        hi=[retry_delay(a,rng=lambda:1.0) for a in range(5)]
        self.assertEqual(lo,[1.0,2.0,4.0,8.0,10.0])
        self.assertEqual(hi,[2.0,4.0,8.0,16.0,20.0])

    def test_retry_after_is_honoured_never_shortened(self):
        self.assertEqual(retry_delay(0,'30',rng=lambda:1.0),30.0)
        self.assertEqual(retry_delay(2,'1',rng=lambda:1.0),1.0)
        self.assertEqual(retry_delay(0,'0',rng=lambda:1.0),1.0)
        self.assertEqual(retry_delay(0,'Thu, 01 Jan 2015 00:00:00 GMT',rng=lambda:1.0),1.0)
        for bad in ('soon','-5','1.5','+3'):
            with self.assertRaises((ValueError,TypeError)): retry_delay(0,bad)

    def test_long_retry_after_gives_up_without_sleeping(self):
        error=urllib.error.HTTPError('https://api.open-meteo.com/v1/forecast',429,'Too Many Requests',{'Retry-After':'3600'},None)
        slept=[]
        with mock.patch('urllib.request.urlopen',side_effect=error):
            with self.assertRaises(urllib.error.HTTPError): fetch_json('https://api.open-meteo.com/v1/forecast',sleep=slept.append)
        self.assertEqual(slept,[])

    def test_non_retryable_status_fails_at_once(self):
        error=urllib.error.HTTPError('https://api.open-meteo.com/v1/forecast',400,'Bad Request',{},None)
        with mock.patch('urllib.request.urlopen',side_effect=error) as opened:
            with self.assertRaises(urllib.error.HTTPError): fetch_json('https://api.open-meteo.com/v1/forecast',sleep=lambda s:None)
        self.assertEqual(opened.call_count,1)


if __name__=='__main__':
    unittest.main()
