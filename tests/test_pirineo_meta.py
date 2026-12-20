import json
import sys
import unittest
from urllib.error import HTTPError
from email.message import Message
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import pirineo_meta as pm

UTC = timezone.utc


def fixture(model='ecmwf_ifs025_ensemble', n=12, days=15, cold=True):
    start = datetime(2026, 11, 10, tzinfo=UTC)
    times = [(start + timedelta(hours=i)).strftime('%Y-%m-%dT%H:%M') for i in range(days*24)]
    result=[]
    for point in pm._point_coords():
        base = -3 if cold else 6
        h={'time': times}
        for j in range(n):
            tag=f'_member{j:02d}_{model}'
            h['temperature_2m'+tag]=[base+((j % 3) - 1)]*len(times)
            h['dew_point_2m'+tag]=[base-2]*len(times)
            h['precipitation'+tag]=[.5 if k%24 < 6 else 0 for k in range(len(times))]
            h['snowfall'+tag]=[1.1 if (cold and k%24<6) else 0 for k in range(len(times))]
        result.append({'hourly':h, 'elevation':point['elevation']})
    return result


class MetaTests(unittest.TestCase):
    def test_received_empty_model_is_unknown_and_cannot_vote(self):
        def get(url):
            model = parse_qs(urlsplit(url).query)["models"][0]
            rows = fixture(model=model, days=1)
            if model != "ecmwf_ifs025_ensemble":
                for row in rows:
                    for key in row["hourly"]:
                        if key != "time":
                            row["hourly"][key] = [None] * 24
            return rows
        result = pm.run(fetch_json=get, now=datetime(2026, 11, 10, tzinfo=UTC),
                        include_deterministic=False)
        self.assertEqual(result["status"], "PARTIAL")
        self.assertEqual(set(result["model_families"]), {"ecmwf"})
        self.assertEqual(result["acquisition"]["ensemble"]["received"], 3)
        self.assertEqual(result["acquisition"]["ensemble"]["zero_support"], 2)
        row = result["sources"]["ncep_gefs_seamless"]
        self.assertEqual(row["state"], "UNKNOWN")
        self.assertEqual(row["reason"], "NO_VALID_POINT_DAYS")
        self.assertEqual(row["daily_support"]["expected_point_days"], 180)
        self.assertEqual(row["daily_support"]["usable_point_days"], 0)

    def test_missing_deterministic_snow_keeps_real_zero_precipitation(self):
        times = [(datetime(2026, 11, 10, tzinfo=UTC) + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M")
                 for i in range(24)]
        sample = [{"hourly": {"time": times, "precipitation": [0] * 24,
                              "temperature_2m": [-3] * 24, "dew_point_2m": [-5] * 24}}
                  for _ in pm._point_coords()]
        parsed = pm.parse_deterministic(sample, "meteofrance_arome_france_hd")
        self.assertEqual(parsed["masella:upper"]["2026-11-10"]["precip_mm"], 0)
        self.assertIsNone(parsed["masella:upper"]["2026-11-10"]["snow_cm"])
        support = pm.daily_support(parsed, "deterministic", datetime(2026, 11, 10, tzinfo=UTC))
        self.assertEqual(support["fields"]["snowfall"]["state"], "UNKNOWN")
        self.assertEqual(support["fields"]["precipitation"]["valid_point_days"], 12)
        self.assertEqual(support["state"], "DEGRADED")
        self.assertEqual(pm.daily_support(parsed, "deterministic", datetime(2026, 11, 11, tzinfo=UTC))["state"], "UNKNOWN")

    def test_partial_snow_is_unknown_but_complete_zero_is_zero(self):
        model = 'ecmwf_ifs025_ensemble'
        for snow, expected in [([0] + [None]*23, None), ([0]*24, 0),
                               ([0]*23 + [float('nan')], None)]:
            sample = fixture(days=1)
            for row in sample:
                for key in row['hourly']:
                    if key.startswith('snowfall'):
                        row['hourly'][key] = snow
            summary = pm.family_summaries(pm.parse_ensemble(sample, model), model)
            day = summary['masella:upper']['2026-11-10']
            self.assertEqual(day['snow_ge5_fraction'], expected)
            self.assertEqual(day['snow_cm']['p50'], expected)
            self.assertIsNotNone(day['precip_mm']['p50'])

    def test_partial_or_duplicate_day_does_not_form_total(self):
        model = 'ecmwf_ifs025_ensemble'
        for duplicate in [False, True]:
            sample = fixture(days=1)
            for row in sample:
                h = row['hourly']
                if duplicate:
                    h['time'][-1] = h['time'][-2]
                else:
                    for key in h:
                        h[key] = h[key][:12]
            day = pm.family_summaries(pm.parse_ensemble(sample, model), model)['masella:upper']['2026-11-10']
            self.assertIsNone(day['snow_ge5_fraction'])
            self.assertIsNone(day['precip_mm']['p50'])

    def test_family_support_is_specific_to_metric(self):
        a = pm.family_summaries(pm.parse_ensemble(fixture(days=1), 'ecmwf_ifs025_ensemble'), 'ecmwf_ifs025_ensemble')
        b = pm.family_summaries(pm.parse_ensemble(fixture(days=1, model='ncep_gefs_seamless'), 'ncep_gefs_seamless'), 'ncep_gefs_seamless')
        for days in b.values():
            for row in days.values():
                row['snow_ge5_fraction'] = row['snow_ge10_fraction'] = None
        result, _ = pm.combine({'ecmwf_ifs025_ensemble': a, 'ncep_gefs_seamless': b})
        day = result['masella']['upper']['2026-11-10']
        self.assertEqual(day['metric_support']['snow_ge5_member_fraction']['families'], ['ecmwf'])
        self.assertEqual(day['metric_support']['wet_bulb_le0_member_fraction']['n_families'], 2)
        self.assertEqual(day['n_independent_families'], 1)

    def test_short_range_incomplete_accumulation_is_unknown(self):
        import pirineo
        from unittest.mock import patch
        start = datetime(2026, 11, 11, tzinfo=UTC)
        times = [(start + timedelta(hours=k)).strftime('%Y-%m-%dT%H:%M') for k in range(24)]
        fields = {'temperature_2m':[4]*24, 'dew_point_2m':[2]*24, 'snowfall':[0]+[None]*23,
                  'precipitation':[1]*24, 'wind_speed_10m':[10]*24, 'wind_direction_10m':[0]*24}
        point = {'id':'p','alt_dem':1000,'alt_ref':1000,'tipo':'pueblo'}
        with patch.object(pirineo.pd, 'now_utc', return_value=start):
            row = pirineo.summarize_points({'p':{'time':times,'m':{'m':fields}}}, [point], [])[0]['modelos']['m']
        self.assertIsNone(row['nieve24_cm'])
        self.assertIsNone(row['pr72'])
        self.assertEqual(row['pr24'],24)
        self.assertFalse(row['coverage']['snowfall:0-24h']['complete'])

    def test_url_families_and_reject_unknown(self):
        d = parse_qs(urlsplit(pm.build_url('ecmwf_ifs025_ensemble')).query)
        self.assertEqual(int(d['forecast_days'][0]), 15)
        self.assertEqual(len(d['latitude'][0].split(',')), len(pm.STATIONS)*2)
        self.assertRaises(ValueError, pm.build_url, 'not-a-model')

    def test_parse_and_15day_snow(self):
        data=pm.parse_ensemble(fixture(), 'ecmwf_ifs025_ensemble')
        self.assertEqual(len(data), 12)
        s=pm.family_summaries(data,'ecmwf_ifs025_ensemble')
        self.assertEqual(len(s['masella:upper']),15)
        self.assertEqual(s['masella:upper']['2026-11-10']['n_members'],12)
        self.assertEqual(s['masella:upper']['2026-11-10']['snow_ge5_fraction'],1)

    def test_corrupt_member_never_increases_confidence(self):
        sample=fixture(n=12)
        # One incomplete member -> rejects mismatch rather than truncating silently.
        sample[0]['hourly']['precipitation_member01_ecmwf_ifs025_ensemble']=[.3]
        with self.assertRaisesRegex(ValueError, 'time size mismatch'):
            pm.parse_ensemble(sample,'ecmwf_ifs025_ensemble')
        with self.assertRaisesRegex(ValueError,'only 2 actual members'):
            pm.parse_ensemble(fixture(n=2),'ecmwf_ifs025_ensemble')

    def test_independent_families_equal_weights_and_no_fake_zero(self):
        a=pm.family_summaries(pm.parse_ensemble(fixture(cold=True), 'ecmwf_ifs025_ensemble'), 'ecmwf_ifs025_ensemble')
        b=pm.family_summaries(pm.parse_ensemble(fixture(model='ncep_gefs_seamless',cold=False), 'ncep_gefs_seamless'), 'ncep_gefs_seamless')
        stations,w=pm.combine({'ecmwf_ifs025_ensemble':a,'ncep_gefs_seamless':b})
        self.assertEqual(w['ecmwf'],.5)
        self.assertEqual(w['ncep'],.5)
        row=stations['masella']['upper']['2026-11-10']
        self.assertEqual(row['n_independent_families'],2)
        self.assertEqual(row['snow_ge5_member_fraction'],.5)
        # no GFS: only ECMWF, not ECMWF 0.5 + missing GFS=0
        only,_=pm.combine({'ecmwf_ifs025_ensemble':a})
        self.assertEqual(only['masella']['upper']['2026-11-10']['snow_ge5_member_fraction'],1.0)

    def test_teleconnections_cannot_modify_model_probability(self):
        a=pm.classify_teleconnections({'enso_nino34':{'source':'NOAA','valid_at':'2026-10-08','value':2.1}},now=datetime(2026,11,10,tzinfo=UTC))
        self.assertEqual(a['enso_nino34']['state'],'CONTEXT_ONLY')
        self.assertFalse(a['enso_nino34']['used_in_local_probability'])
        self.assertEqual(a['nao']['state'],'UNKNOWN')
        stale=pm.classify_teleconnections({'nao':{'source':'NOAA','valid_at':'2026-09-01','value':-1}},now=datetime(2026,11,10,tzinfo=UTC))
        self.assertEqual(stale['nao']['state'],'STALE_OR_FUTURE')
        self.assertEqual(pm.contrarian_diagnostic([],a)['snowfall_probability_adjustment'],0)

    def test_future_information_rejected_and_weight_gate(self):
        rows=[]
        for d in range(45):
            day=datetime(2026,1,1,tzinfo=UTC)+timedelta(days=d)
            rows.append({'family':'ecmwf','issued_at':(day-timedelta(days=2)).isoformat(),
                         'valid_at':day.isoformat(),'observed_at':(day+timedelta(hours=1)).isoformat(),
                         'fraction':0.7,'observation':1})
        rows.append({'family':'ncep','issued_at':'2026-02-10T00:00:00+00:00',
                     'valid_at':'2026-02-09T00:00:00+00:00', 'observed_at':'2026-02-10T00:00:00+00:00',
                     'fraction':1.0,'observation':1})
        r=pm.score_replay(rows)
        self.assertTrue(r['ecmwf']['eligible_for_weighting'])
        self.assertNotIn('ncep',r)

    def test_revision_same_day_only_and_immutable_archive(self):
        def get(url):
            model=parse_qs(urlsplit(url).query)['models'][0]
            return fixture(model=model)
        now=datetime(2026,11,10,8,tzinfo=UTC)
        first=pm.run(fetch_json=get,now=now,include_deterministic=False)
        second=pm.run(fetch_json=get, now=now+timedelta(hours=6),previous=first,include_deterministic=False)
        self.assertEqual(first['status'],'OK')
        self.assertEqual(first['stations']['masella']['base']['2026-11-10']['n_independent_families'],3)
        self.assertEqual(len(second['run_revisions']),6*2*15)
        self.assertEqual(first['contrarian']['state'],'UNCONFIRMED')
        with TemporaryDirectory() as path:
            a=pm.save_archive(first,path)
            self.assertTrue(a.exists())
            self.assertEqual(a, pm.save_archive(first,path))
            self.assertEqual(json.loads(a.read_text())['content_sha256'], first['content_sha256'])

    def test_two_family_contrarian_required(self):
        single=[{'point':'masella:upper','day':'2026-11-22','family':'ecmwf','delta':0.3}]
        one=pm.contrarian_diagnostic(single,{})
        self.assertEqual(one['state'],'UNCONFIRMED')
        two=pm.contrarian_diagnostic(single+[{'point':'masella:upper','day':'2026-11-22','family':'ncep','delta':.4}],{})
        self.assertEqual(two['state'],'WATCH_2_INDEPENDENT_FAMILIES')
        self.assertEqual(two['snowfall_probability_adjustment'],0)

    def test_deterministic_15day_weather(self):
        times=[(datetime(2026,11,10,tzinfo=UTC)+timedelta(hours=i)).strftime('%Y-%m-%dT%H:%M') for i in range(15*24)]
        sample=[{'hourly':{'time':times,'temperature_2m':[-2]*len(times),
                  'dew_point_2m':[-4]*len(times),'precipitation':[.5]*len(times),
                  'snowfall':[.4]*len(times)}} for p in pm._point_coords()]
        data=pm.parse_deterministic(sample,'ncep_gfs_seamless')
        self.assertEqual(len(data['masella:upper']),15)
        self.assertAlmostEqual(data['masella:upper']['2026-11-10']['snow_cm'],9.6)
        self.assertEqual(parse_qs(urlsplit(pm.build_deterministic_url('ncep_gfs_seamless')).query)['forecast_days'],['15'])

    def test_failure_isolation_and_unknown(self):
        def get(url):
            m=parse_qs(urlsplit(url).query)['models'][0]
            if m!='ecmwf_ifs025_ensemble':
                raise TimeoutError('injected')
            return fixture(model=m)
        r=pm.run(fetch_json=get,now=datetime(2026,11,10,tzinfo=UTC),include_deterministic=False)
        self.assertEqual(r['status'],'PARTIAL')
        self.assertEqual(len(r['model_families']),1)
        self.assertEqual(r['sources']['ncep_gefs_seamless']['state'],'UNKNOWN')
        def none(url): raise TimeoutError('injected')
        r2=pm.run(fetch_json=none,now=datetime(2026,11,10,tzinfo=UTC),include_deterministic=False)
        self.assertEqual(r2['status'],'UNKNOWN')
        self.assertIsNone(r2['stations']['masella']['base'].get('2026-11-10'))

    def test_deterministic_rate_limits_do_not_erase_ensemble_health(self):
        calls = []
        def get(url):
            model = parse_qs(urlsplit(url).query)["models"][0]
            calls.append(model)
            if model in pm.DETERMINISTIC:
                headers = Message()
                headers["Retry-After"] = "600"
                raise HTTPError(url, 429, "Too Many Requests", headers, None)
            return fixture(model=model, n=12, days=2)
        r = pm.run(fetch_json=get, now=datetime(2026, 11, 10, tzinfo=UTC))
        self.assertEqual(r["status"], "OK")
        self.assertEqual(r["status_scope"], "ensemble_family_availability")
        self.assertEqual(r["acquisition"]["state"], "PARTIAL")
        self.assertEqual(r["acquisition"]["ensemble"]["available"], 3)
        self.assertEqual(r["acquisition"]["deterministic"]["state"], "UNKNOWN")
        self.assertEqual(r["acquisition"]["deterministic"]["rate_limited"], 1)
        self.assertEqual(r["acquisition"]["deterministic"]["deferred"], 4)
        self.assertEqual(r["deterministic"], {})
        first_det = next(iter(pm.DETERMINISTIC))
        self.assertCountEqual(calls, list(pm.ENSEMBLES) + [first_det])
        self.assertEqual(r["sources"][first_det]["http_status"], 429)
        self.assertEqual(r["sources"][first_det]["retry_after"], "600")
        for model in pm.DETERMINISTIC:
            if model != first_det:
                self.assertEqual(r["sources"][model]["reason"], "QUOTA_BACKOFF")
                self.assertNotIn("http_status", r["sources"][model])
        self.assertEqual(pm.run(fetch_json=get, now=datetime(2026, 11, 10, tzinfo=UTC),
                                include_deterministic=False)["acquisition"]["deterministic"]["state"], "DISABLED")

    def test_quota_backoff_preserves_other_scope(self):
        now = datetime(2026, 11, 10, tzinfo=UTC)
        calls = []
        def get(url):
            model = parse_qs(urlsplit(url).query)["models"][0]
            calls.append(model)
            if model in pm.DETERMINISTIC:
                headers = Message()
                headers["Retry-After"] = "3600"
                raise HTTPError(url, 429, "Too Many Requests", headers, None)
            return fixture(model=model, n=12, days=2)
        first = pm.run(fetch_json=get, now=now)
        self.assertIn("deterministic", first["quota_backoff"])
        calls.clear()
        second = pm.run(fetch_json=get, now=now+pm.timedelta(minutes=1), previous=first)
        self.assertCountEqual(calls, list(pm.ENSEMBLES))
        self.assertEqual(second["status"], "OK")
        self.assertEqual(second["acquisition"]["deterministic"]["deferred"], len(pm.DETERMINISTIC))
        self.assertEqual(second["acquisition"]["deterministic"]["rate_limited"], 0)
        self.assertEqual(second["deterministic"], {})
        self.assertEqual(second["quota_backoff"], first["quota_backoff"])
        calls.clear()
        pm.run(fetch_json=get, now=now+pm.timedelta(hours=1), previous=second)
        self.assertCountEqual(calls, list(pm.ENSEMBLES)+[next(iter(pm.DETERMINISTIC))])

    def test_ensemble_limit_defers_shadow_without_erasing_other_scope(self):
        calls = []
        def get(url):
            model = parse_qs(urlsplit(url).query)["models"][0]
            calls.append(model)
            if model in pm.ENSEMBLES:
                raise HTTPError(url, 429, "Too Many Requests", Message(), None)
            # Deterministic parser failure is independent of the ensemble quota.
            return {}
        shadow = {}
        result = pm.run(fetch_json=get, now=datetime(2026, 11, 10, tzinfo=UTC), shadow=shadow)
        self.assertCountEqual(calls, [next(iter(pm.ENSEMBLES))] + list(pm.DETERMINISTIC))
        self.assertEqual(result["acquisition"]["ensemble"]["rate_limited"], 1)
        self.assertEqual(result["acquisition"]["ensemble"]["deferred"], len(pm.ENSEMBLES)-1)
        self.assertTrue(all(v["reason"] == "QUOTA_BACKOFF" for v in shadow["modelos"].values()))
        self.assertNotIn("deterministic", result["quota_backoff"])

    def test_quota_deadline_policy(self):
        now = datetime(2026, 11, 10, tzinfo=UTC)
        self.assertEqual(pm.quota_deadline("Tue, 10 Nov 2026 01:00:00 GMT", now), now+pm.timedelta(hours=1))
        self.assertEqual(pm.quota_deadline(None, now), now+pm.timedelta(seconds=900))
        self.assertEqual(pm.quota_deadline("bad", now), now+pm.timedelta(seconds=900))
        self.assertEqual(pm.quota_deadline("9999999999", now), now+pm.timedelta(days=1))
        self.assertEqual(pm.quota_deadline("0", now), now)
        self.assertEqual(pm.quota_from_previous({"quota_backoff":{"ensemble":"bad","deterministic":"2099-01-01T00:00:00Z"}},now),{})

    def test_low_memory_workers_preserve_ensemble_result(self):
        from unittest.mock import patch
        now = datetime(2026, 11, 10, tzinfo=UTC)
        def get(url):
            return fixture(model=parse_qs(urlsplit(url).query)["models"][0], n=12, days=2)
        with patch.dict("os.environ", {"PIRINEO_META_WORKERS": "8"}):
            parallel = pm.run(fetch_json=get, now=now, include_deterministic=False)
        with patch.dict("os.environ", {"PIRINEO_META_WORKERS": "1"}):
            self.assertEqual(pm.acquisition_workers(), 1)
            serial = pm.run(fetch_json=get, now=now, include_deterministic=False)
        self.assertEqual(parallel, serial)
        self.assertEqual(serial["acquisition"]["ensemble"]["available"], 3)
        self.assertTrue(all(row["locations"] == 12 for row in serial["sources"].values()))

    def test_worker_configuration_bounds(self):
        from unittest.mock import patch
        for bad in ("0", "9", "NaN", "-1"):
            with patch.dict("os.environ", {"PIRINEO_META_WORKERS": bad}), self.assertRaises(ValueError):
                pm.acquisition_workers()

    def test_aifs_shadow_never_changes_operational_result(self):
        def get(url):
            return fixture(model=parse_qs(urlsplit(url).query)['models'][0])
        now=datetime(2026,11,10,tzinfo=UTC)
        base=pm.run(fetch_json=get,now=now,include_deterministic=False)
        sh={}
        with_shadow=pm.run(fetch_json=get,now=now,include_deterministic=False,shadow=sh)
        self.assertEqual(json.dumps(base,sort_keys=True),json.dumps(with_shadow,sort_keys=True))
        self.assertNotIn('ecmwf_aifs025_ensemble',with_shadow['sources'])
        self.assertEqual(sh['modelos']['ecmwf_aifs025_ensemble']['state'],'OK')
        # AIFS dentro de ECMWF y AIGEFS dentro de NCEP; CMC y UKMO son familias nuevas e independientes
        self.assertEqual(sorted(sh['pesos_familia']),sorted(list(base['model_families'])+['cmc','ukmo']))
        self.assertEqual(sh['familias']['ecmwf_aifs025_ensemble'],'ecmwf')
        self.assertEqual(sh['familias']['ncep_aigefs025'],'ncep')
        self.assertAlmostEqual(sum(sh['pesos_familia'].values()),1.0,places=6)
        self.assertIn('ecmwf_aifs025_ensemble',sh['model_daily'])
        md=sh['metadatos_modelos']['gem_global_ensemble']
        self.assertEqual(md['ciclo_estado'],'UNVERIFIED')          # la prueba no sirve meta.json: no se inventa
        self.assertGreaterEqual(md['miembros'],10)
        self.assertIn('temperature_2m',md['variables'])

    def test_model_metadata_cycle_states(self):
        parsed={'p':{'time':['2026-11-30T00:00','2026-11-30T01:00'],
                     'members':{i:{'temperature_2m':[1,None],'dew_point_2m':[None,None],'precipitation':[0,0],'snowfall':[0,0]} for i in range(10)}}}
        ok=pm.model_metadata('gem_global_ensemble',parsed,lambda u:{'last_run_initialisation_time':1795996800},'x')
        self.assertEqual((ok['ciclo_estado'],ok['horizonte_ultimo_utc']),('OK','2026-11-30T00:00'))
        self.assertNotIn('dew_point_2m',ok['variables'])
        stale=pm.model_metadata('dwd_icon_eu_eps',parsed,lambda u:{'last_run_initialisation_time':1791244800},'x')
        self.assertEqual(stale['ciclo_estado'],'INCOHERENTE')
        none=pm.model_metadata('ncep_gefs_seamless',parsed,lambda u:1/0,'x')
        self.assertEqual(none['ciclo_estado'],'UNVERIFIED')
        self.assertIsNone(stale['ciclo_inferido_utc'])          # 00:00 − 120 h cae antes de los datos: no se infiere

    def test_nwp06_times_are_separated_and_inference_is_not_ok(self):
        """NWP-06: ICON-EU-EPS con meta.json congelado; datos de hoy que terminan a las 06 UTC de D+5."""
        times=[f'2026-11-{d:02d}T{h:02d}:00' for d in (30,) for h in range(24)]+\
              [f'2026-12-{d:02d}T{h:02d}:00' for d in range(1,8) for h in range(24)]
        end=times.index('2026-12-05T06:00')
        mem={i:{'temperature_2m':[1.0 if k<=end else None for k in range(len(times))],
                'dew_point_2m':[None]*len(times),'precipitation':[0]*len(times),'snowfall':[0]*len(times)} for i in range(10)}
        parsed={'p':{'time':times,'members':mem}}
        md=pm.model_metadata('dwd_icon_eu_eps',parsed,lambda u:{'last_run_initialisation_time':1791244800,
                                                                 'last_run_availability_time':1791255000},
                             '2026-11-30T13:50:00+00:00')
        self.assertEqual(md['ciclo_estado'],'INCOHERENTE')                       # sigue sin verificar
        self.assertEqual(md['ciclo_inferido_utc'],'2026-11-30T06:00:00+00:00')
        self.assertIsNone(md['publicacion_utc'])                                 # publicación de un meta no OK: no se da
        self.assertNotEqual(md['descargado_utc'],md['ciclo_inferido_utc'])
        # inferencia imposible si la serie llega al final del eje pedido (no la corta el alcance)
        full={i:{**v,'temperature_2m':[1.0]*len(times)} for i,v in mem.items()}
        md2=pm.model_metadata('dwd_icon_eu_eps',{'p':{'time':times,'members':full}},lambda u:{},'x')
        self.assertIsNone(md2['ciclo_inferido_utc'])
        # un modelo OK publica su hora de disponibilidad y no infiere
        ok=pm.model_metadata('gem_global_ensemble',parsed,lambda u:{'last_run_initialisation_time':1795996800,
                                                                     'last_run_availability_time':1796026140},'x')
        self.assertEqual(ok['ciclo_estado'],'OK')
        self.assertEqual(ok['publicacion_utc'],'2026-11-30T08:09:00+00:00')
        self.assertIsNone(ok['ciclo_inferido_utc'])

    def test_gefs_seamless_reads_gefs025_meta(self):
        self.assertEqual(pm._meta_url('ncep_gefs_seamless'),
                         'https://ensemble-api.open-meteo.com/data/ncep_gefs025/static/meta.json')

    def test_shadow_failure_is_isolated(self):
        def get(url):
            m=parse_qs(urlsplit(url).query)['models'][0]
            if m=='ecmwf_aifs025_ensemble':
                raise TimeoutError('injected')
            return fixture(model=m)
        sh={}
        r=pm.run(fetch_json=get,now=datetime(2026,11,10,tzinfo=UTC),include_deterministic=False,shadow=sh)
        self.assertEqual(r['status'],'OK')
        self.assertEqual(sh['modelos']['ecmwf_aifs025_ensemble']['state'],'UNKNOWN')
        self.assertNotIn('ecmwf_aifs025_ensemble',sh['model_daily'])

if __name__=='__main__': unittest.main()
