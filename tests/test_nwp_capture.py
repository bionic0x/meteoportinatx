"""NWP-05: captura prospectiva congelada (sin red: proveedor y metadatos simulados)."""
import gzip
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import nwp_capture as cap  # noqa: E402

UTC = timezone.utc
NOW = datetime(2026, 12, 1, 7, 10, tzinfo=UTC)


def fake_payload(model, kind, n_members=12, with_td=True, hours=6, start="2026-12-01T00:00"):
    t0 = datetime.fromisoformat(start)
    times = [(t0 + timedelta(hours=k)).strftime("%Y-%m-%dT%H:%M") for k in range(hours)]
    rows = []
    for p in cap.points():
        h = {"time": times}
        mids = range(n_members) if kind == "ensemble" else [None]
        for m in mids:
            suf = "" if m is None else (f"_member{m:02d}" if m else "")
            h[f"temperature_2m{suf}"] = [-3.0 + 0.1 * k for k in range(hours)]
            h[f"precipitation{suf}"] = [0.2] * hours
            h[f"snowfall{suf}"] = [0.1] * hours
            h[f"surface_pressure{suf}"] = [800.0] * hours
            if with_td:
                h[f"dew_point_2m{suf}"] = [-5.0] * hours
            h[f"wind_speed_10m{suf}"] = [None] * hours                # todo-null = ausente, no 0
        rows.append({"latitude": p["lat"], "longitude": p["lon"], "elevation": p["elevation"],
                     "hourly_units": {"temperature_2m": "°C"}, "hourly": h})
    return json.dumps(rows).encode()


class Capture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def fetch_ok(self, url):
        model = url.split("models=")[1].split("&")[0]
        kind = "ensemble" if "ensemble-api" in url else "determinista"
        return fake_payload(model, kind, with_td="aigefs" not in model and "icon_eu_eps" not in model)

    def meta_ok(self, url):
        return {"last_run_initialisation_time": int(datetime(2026, 12, 1, 0, tzinfo=UTC).timestamp())}

    def run_capture(self, clock=NOW, fetch=None, meta=None):
        return cap.capture(self.root, fetch=fetch or self.fetch_ok, meta_fetch=meta or self.meta_ok,
                           clock=lambda: clock, days=1)

    def test_tracks_are_separate_and_complete(self):
        res = self.run_capture()
        self.assertEqual({r["estado"] for r in res}, {"escrito"})
        for r in res:
            self.assertTrue(r["ruta"].startswith(r["pista"] + "/"))
        self.assertTrue(all(m in cap.TRACKS["experimental"] for m in ("ncep_aigefs025", "ecmwf_aifs025_single")))
        self.assertFalse(set(cap.TRACKS["operacional"]) & set(cap.TRACKS["experimental"]))
        self.assertTrue(cap.verify(self.root)["integro"])

    def test_original_frozen_and_times_separated(self):
        self.run_capture()
        f = next((self.root / "operacional" / "ecmwf_ifs025_ensemble").rglob("*.json.gz"))
        rec = json.loads(gzip.decompress(f.read_bytes()))
        self.assertEqual(rec["original"]["sha256"], cap.sha256(self.fetch_ok("https://ensemble-api/?models=ecmwf_ifs025_ensemble&x")))
        t = rec["tiempos"]
        self.assertEqual(t["inicializacion_estado"], "OK")
        self.assertNotEqual(t["captura_utc"], t["inicializacion_utc"])        # descarga ≠ ciclo
        self.assertIn("wind_speed_10m", rec["variables_ausentes"])            # todo-null es ausente
        self.assertEqual(rec["puntos"][0]["cota_pedida_m"], cap.points()[0]["elevation"])
        self.assertIn("presión en superficie del miembro", rec["derivados"]["tw_fuentes"])

    def test_no_dewpoint_means_tw_absent_not_zero(self):
        self.run_capture()
        f = next((self.root / "experimental" / "ncep_aigefs025").rglob("*.json.gz"))
        rec = json.loads(gzip.decompress(f.read_bytes()))
        self.assertTrue(all(v == {} for v in rec["derivados"]["tw_c"].values()))
        self.assertIn("dew_point_2m", rec["variables_ausentes"])

    def test_rerun_same_cycle_is_idempotent(self):
        self.run_capture()
        res = self.run_capture(clock=NOW + timedelta(minutes=5))
        self.assertTrue(all(r["estado"] == "omitido" for r in res if r["ruta"] and "ensemble" in r["modelo"]
                            and r.get("ciclo_estado") == "OK"))

    def test_same_cycle_other_content_is_conflict_not_overwrite(self):
        self.run_capture()
        other = lambda url: fake_payload(url.split("models=")[1].split("&")[0],  # noqa: E731
                                         "ensemble" if "ensemble-api" in url else "d", hours=7)
        res = self.run_capture(clock=NOW + timedelta(hours=1), fetch=other)
        conflicts = [r for r in res if r["estado"] == "CONFLICTO"]
        self.assertTrue(conflicts)
        self.assertTrue(cap.verify(self.root)["integro"])                      # lo anterior intacto

    def test_unverified_cycle_keys_by_content(self):
        res = self.run_capture(meta=lambda url: {})                           # sin ciclo declarado
        self.assertTrue(all("/sin-ciclo/" in r["ruta"] for r in res if r["estado"] == "escrito"))

    def test_stale_cycle_is_not_stored(self):
        res = self.run_capture(clock=NOW + timedelta(hours=40))
        self.assertTrue(any(r["estado"] == "tardio" for r in res))

    def test_model_failure_is_unknown(self):
        def fetch(url):
            if "gem_global" in url:
                raise OSError("caído")
            return self.fetch_ok(url)
        res = self.run_capture(fetch=fetch)
        self.assertEqual([r["estado"] for r in res if r["modelo"] == "gem_global_ensemble"], ["UNKNOWN"])

    def test_upload_conflict_does_not_stop_the_rest(self):
        import archive_store

        class Store:
            def __init__(self):
                self.subidos = []

            def put(self, rel, data):
                if "ecmwf_ifs025_ensemble" in rel:
                    raise archive_store.Conflict("otro contenido")
                self.subidos.append(rel)
                return "subido"
        self.run_capture()
        st = Store()
        rep = cap.upload(self.root, st)
        self.assertIn("CONFLICTO", rep.values())
        self.assertTrue(any(r.startswith("capturas/indice/") for r in st.subidos))   # los índices llegan

    def second_capture(self, fetch=None, hours=1):
        """Mismo ciclo desde otro runner, más tarde: otra carpeta de trabajo y otra hora de captura."""
        first, tmp = self.root, tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.run_capture(clock=NOW + timedelta(hours=hours), fetch=fetch)
        second, self.root = self.root, first
        return second

    def archive(self):
        import archive_store as st
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return st.LocalStore(tmp.name), Path(tmp.name) / "capturas"

    def test_repeated_cycle_keeps_the_archive_verifiable(self):
        store, archived = self.archive()
        self.run_capture()
        cap.upload(self.root, store)
        before = {f: f.read_bytes() for f in archived.rglob("*.gz")}
        second = self.second_capture()
        rep = cap.upload(second, store)
        self.assertIn("equivalente", rep.values())
        self.assertNotIn("CONFLICTO", rep.values())
        self.assertTrue(cap.verify(archived)["integro"], cap.verify(archived)["errores"][:3])
        self.assertTrue(all(f.read_bytes() == b for f, b in before.items()))
        self.assertFalse(list(archived.rglob("*.rev-*")))
        self.assertEqual(rep, {**cap.upload(second, store), **{k: v for k, v in rep.items() if v == "subido"}})
        self.assertTrue(cap.verify(archived)["integro"])

    def test_changed_forecast_is_archived_as_a_revision(self):
        def other(url):
            model = url.split("models=")[1].split("&")[0]
            kind = "ensemble" if "ensemble-api" in url else "determinista"
            return fake_payload(model, kind, hours=7)
        store, archived = self.archive()
        self.run_capture()
        cap.upload(self.root, store)
        rep = cap.upload(self.second_capture(other), store)
        self.assertIn("revision", rep.values())
        revisions = list(archived.rglob("*.rev-*.json.gz"))
        self.assertEqual(len(revisions), list(rep.values()).count("revision"))
        self.assertTrue(cap.verify(archived)["integro"], cap.verify(archived)["errores"][:3])
        indexes = [json.loads(f.read_text()) for f in sorted((archived / "indice").glob("*.json"))]
        self.assertNotIn("archivo", indexes[0])
        noted = [v for v in indexes[1]["archivo"].values() if v["estado"] == "revision"]
        self.assertEqual({v["ruta"] for v in noted}, {str(f.relative_to(archived)) for f in revisions})
        self.assertLessEqual({v["ruta"] for v in noted}, set(indexes[1]["ficheros"]))
        # Bajar otra vez la misma revisión no crea una tercera copia.
        rep = cap.upload(self.second_capture(other, hours=2), store)
        self.assertNotIn("CONFLICTO", rep.values())
        self.assertEqual(len(list(archived.rglob("*.rev-*.json.gz"))), len(revisions))
        self.assertTrue(cap.verify(archived)["integro"], cap.verify(archived)["errores"][:3])

    def test_truncated_download_is_never_indexed(self):
        import archive_store

        class Truncated(archive_store.LocalStore):
            def get(self, rel):
                return super().get(rel) + b"\0"           # gzip lo descomprime igual: solo el SHA lo delata
        store, archived = self.archive()
        self.run_capture()
        cap.upload(self.root, store)
        with mock.patch("sys.stderr"):
            rep = cap.upload(self.second_capture(), Truncated(store.root))
        self.assertIn("CONFLICTO", rep.values())
        self.assertNotIn("equivalente", rep.values())
        self.assertTrue(cap.verify(archived)["integro"])

    def test_unresolved_conflict_is_red_and_not_indexed(self):
        import archive_store

        class Broken(archive_store.LocalStore):
            def get(self, rel):
                raise RuntimeError("Drive: descarga fallida (HTTP 500)")
        store, archived = self.archive()
        self.run_capture()
        cap.upload(self.root, store)
        second = self.second_capture()
        with mock.patch("sys.stderr"):
            rep = cap.upload(second, Broken(store.root))
        lost = {r for r, state in rep.items() if state == "CONFLICTO"}
        self.assertTrue(lost)
        index = json.loads(sorted((archived / "indice").glob("*.json"))[-1].read_text())
        self.assertFalse(lost & set(index["ficheros"]))
        self.assertEqual({index["archivo"][r]["ruta"] for r in lost}, {None})
        self.assertTrue(cap.verify(archived)["integro"])
        with mock.patch.object(cap, "upload", return_value=rep), mock.patch("builtins.print"):
            self.assertEqual(cap.main(["upload", "--root", str(second), "--backend", "simulacion"]), 1)

    def test_upload_never_overwrites(self):
        import archive_store as st
        self.run_capture()
        store = st.LocalStore(self.root.parent / (self.root.name + "-dest"))
        first = cap.upload(self.root, store)
        self.assertEqual(set(first.values()), {"subido"})
        self.assertEqual(set(cap.upload(self.root, store).values()), {"omitido"})



class Fetch(unittest.TestCase):
    def test_retries_429_then_succeeds(self):
        import io
        import urllib.error
        calls = []

        def opener(req, timeout):
            calls.append(1)
            if len(calls) < 3:
                raise urllib.error.HTTPError(req.full_url, 429, "x", {}, io.BytesIO())
            return io.BytesIO(b"[]")
        self.assertEqual(cap._get_bytes("https://x", sleep=lambda s: None, opener=opener), b"[]")
        self.assertEqual(len(calls), 3)

    def test_404_is_not_retried(self):
        import io
        import urllib.error

        def opener(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 404, "x", {}, io.BytesIO())
        with self.assertRaises(urllib.error.HTTPError):
            cap._get_bytes("https://x", sleep=lambda s: None, opener=opener)


def _ts(h):
    return int(datetime(2026, 12, 1, h, tzinfo=UTC).timestamp())


class CicloDeterminista(unittest.TestCase):
    """Deterministas y perfiles: ciclo desde meta.json, leído antes y después de la descarga."""
    raw = fake_payload("icon_eu", "determinista")
    dl = "2026-12-01T07:10:00+00:00"

    def inits(self, mod=None, avail=None, **por_comp):
        f = (lambda h: datetime.fromtimestamp(_ts(h), UTC) if h is not None else None)
        return {c: (f(h), f(avail), f(mod)) for c, h in por_comp.items()}

    def test_cota_inferior_de_dos_dias(self):
        viejo = {"dwd_icon_eu": (datetime(2026, 11, 28, 0, tzinfo=UTC), None, None)}
        m = cap.ciclo_determinista("icon_eu", viejo, viejo, self.raw, self.dl)
        self.assertEqual(m["ciclo_estado"], "INCOHERENTE")

    def test_falta_la_lectura_de_antes(self):
        m = cap.ciclo_determinista("icon_eu", self.inits(dwd_icon_eu=None), self.inits(dwd_icon_eu=0), self.raw, self.dl)
        self.assertEqual(m["ciclo_estado"], "UNVERIFIED")
        self.assertIn("ilegible", m["ciclo_motivo"])

    def test_modificacion_durante_la_descarga(self):
        m = cap.ciclo_determinista("icon_eu", self.inits(dwd_icon_eu=0, mod=4), self.inits(dwd_icon_eu=0, mod=5),
                                   self.raw, self.dl)
        self.assertEqual(m["ciclo_estado"], "UNVERIFIED")
        self.assertIn("modificó", m["ciclo_motivo"])

    def test_publicacion_es_la_ultima_disponibilidad(self):
        a = {"ncep_gfs013": (datetime.fromtimestamp(_ts(0), UTC), datetime.fromtimestamp(_ts(4), UTC), None),
             "ncep_gfs025": (datetime.fromtimestamp(_ts(0), UTC), datetime.fromtimestamp(_ts(5), UTC), None)}
        m = cap.ciclo_determinista("ncep_gfs_seamless", a, a, self.raw, self.dl)
        self.assertEqual(m["publicacion_utc"], "2026-12-01T05:00:00+00:00")

    def test_una_lectura_correcta_no_reintenta(self):
        n = []
        cap.leer_inits(("dwd_icon_eu",), lambda url: n.append(url) or {"last_run_initialisation_time": _ts(0)})
        self.assertEqual(len(n), 1)

    def test_presupuesto_agotado_no_reintenta_ni_espera(self):
        t = iter([0, 400])                                                         # la 1.ª lectura tarda 400 s
        f = cap.con_presupuesto(lambda url: {"last_run_initialisation_time": _ts(0)}, 300, reloj=lambda: next(t))
        self.assertIsNotNone(cap.leer_inits(("a",), f, espera_s=60)["a"][0])        # entra: aún no había gasto
        esperas = []
        dormir, cap.time.sleep = cap.time.sleep, esperas.append
        try:
            self.assertEqual(cap.leer_inits(("b",), f, espera_s=60)["b"], (None, None, None))  # t=400: fuera
        finally:
            cap.time.sleep = dormir
        self.assertEqual(esperas, [])                                              # ni reintenta ni espera

    def test_presupuesto_cuenta_solo_las_lecturas_no_las_descargas(self):
        reloj = [0.0]

        def meta(url):
            reloj[0] += 1                                                          # cada lectura: 1 s
            return {"last_run_initialisation_time": _ts(0)}
        f = cap.con_presupuesto(meta, 300, reloj=lambda: reloj[0])
        for _ in range(20):
            reloj[0] += 600                                                        # descargas largas entre lecturas
            self.assertIsNotNone(cap.leer_inits(("a",), f)["a"][0])                # 20 s gastados de 300: sigue

    def test_ensemble_reintenta_meta_json(self):
        n = []

        def meta(url):
            n.append(url)
            if len(n) == 2:                                                        # falla la 1.ª lectura de después
                raise OSError("corte")
            return {"last_run_initialisation_time": _ts(0)}
        dormir, cap.time.sleep = cap.time.sleep, lambda s: None
        try:
            with tempfile.TemporaryDirectory() as d:
                viejo = cap.TRACKS
                try:
                    cap.TRACKS = {"t": {"ecmwf_ifs025_ensemble": ("ensemble", "ecmwf")}}
                    res = cap.capture(Path(d), tracks=("t",), days=1, clock=lambda: NOW, meta_fetch=meta,
                                      fetch=lambda url: fake_payload("ecmwf_ifs025_ensemble", "ensemble"))
                finally:
                    cap.TRACKS = viejo
        finally:
            cap.time.sleep = dormir
        self.assertEqual(len(n), 3)                                                # antes, fallo, reintento
        self.assertEqual(res[0]["ciclo_estado"], "OK")

    def test_carrera_en_un_determinista_dentro_de_capture(self):
        llamadas = []

        def meta(url):
            llamadas.append(url)
            return {"last_run_initialisation_time": _ts(0 if len(llamadas) == 1 else 3)}
        with tempfile.TemporaryDirectory() as d:
            viejo = cap.TRACKS
            try:
                cap.TRACKS = {"t": {"meteofrance_arome_france_hd": ("determinista", "meteofrance")}}
                res = cap.capture(Path(d), tracks=("t",), days=1, clock=lambda: NOW, meta_fetch=meta,
                                  fetch=lambda url: fake_payload("meteofrance_arome_france_hd", "d"))
            finally:
                cap.TRACKS = viejo
            self.assertEqual(len(llamadas), 2)                                    # antes y después
            self.assertEqual(res[0]["ciclo_estado"], "UNVERIFIED")
            self.assertIn("/sin-ciclo/", res[0]["ruta"])

    def test_mismo_ciclo_con_otro_generationtime_se_omite(self):
        with tempfile.TemporaryDirectory() as d:
            def fetch_con(g):
                def f(url):
                    rows = json.loads(fake_payload("icon_eu", "d"))
                    for r in rows:
                        r["generationtime_ms"] = g
                    return json.dumps(rows).encode()
                return f
            viejo = cap.TRACKS
            try:
                cap.TRACKS = {"t": {"icon_eu": ("determinista", "dwd")}}
                kw = dict(tracks=("t",), days=1, meta_fetch=lambda url: {"last_run_initialisation_time": _ts(0)})
                r1 = cap.capture(Path(d), fetch=fetch_con(0.04), clock=lambda: NOW, **kw)
                r2 = cap.capture(Path(d), fetch=fetch_con(0.03), clock=lambda: NOW + timedelta(hours=1), **kw)
            finally:
                cap.TRACKS = viejo
            self.assertEqual((r1[0]["estado"], r2[0]["estado"]), ("escrito", "omitido"))

    def test_un_componente_estable_es_ok(self):
        a = self.inits(dwd_icon_eu=0)
        m = cap.ciclo_determinista("icon_eu", a, a, self.raw, self.dl)
        self.assertEqual((m["ciclo_estado"], m["ciclo_utc"]), ("OK", "2026-12-01T00:00:00+00:00"))

    def test_pasada_nueva_durante_la_descarga_no_se_verifica(self):
        m = cap.ciclo_determinista("icon_eu", self.inits(dwd_icon_eu=0), self.inits(dwd_icon_eu=3), self.raw, self.dl)
        self.assertEqual(m["ciclo_estado"], "UNVERIFIED")
        self.assertIsNone(m["ciclo_utc"])

    def test_seamless_con_componentes_distintos_es_mixto(self):
        a = self.inits(dwd_icon_d2=3, dwd_icon_eu=0, dwd_icon=0)
        m = cap.ciclo_determinista("icon_seamless", a, a, self.raw, self.dl)
        self.assertEqual((m["ciclo_estado"], m["ciclo_utc"]), ("MIXTO", None))
        self.assertEqual(m["ciclo_componentes"]["dwd_icon_d2"], "2026-12-01T03:00:00+00:00")

    def test_seamless_con_el_mismo_ciclo_es_ok(self):
        a = self.inits(ncep_gfs013=0, ncep_gfs025=0)
        self.assertEqual(cap.ciclo_determinista("ncep_gfs_seamless", a, a, self.raw, self.dl)["ciclo_estado"], "OK")

    def test_sin_meta_o_ciclo_futuro(self):
        sin = self.inits(dwd_icon_eu=None)
        self.assertEqual(cap.ciclo_determinista("icon_eu", sin, sin, self.raw, self.dl)["ciclo_estado"], "UNVERIFIED")
        fut = self.inits(dwd_icon_eu=12)                                  # posterior a la descarga de las 07:10
        self.assertEqual(cap.ciclo_determinista("icon_eu", fut, fut, self.raw, self.dl)["ciclo_estado"], "INCOHERENTE")

    def test_meta_json_reintenta_y_luego_es_unknown(self):
        fallos = iter([OSError("cortado"), {"last_run_initialisation_time": _ts(0)}])

        def meta(url):
            x = next(fallos)
            if isinstance(x, Exception):
                raise x
            return x
        r = cap.leer_inits(("dwd_icon_eu",), meta, espera_s=0)
        self.assertEqual(r["dwd_icon_eu"][0], datetime.fromtimestamp(_ts(0), UTC))
        siempre = cap.leer_inits(("dwd_icon_eu",), lambda url: (_ for _ in ()).throw(OSError("x")), espera_s=0)
        self.assertEqual(siempre["dwd_icon_eu"], (None, None, None))

    def test_captura_guarda_por_ciclo_y_declara_componentes(self):
        with tempfile.TemporaryDirectory() as d:
            res = cap.capture(Path(d), tracks=("operacional",), days=1, clock=lambda: NOW,
                              fetch=lambda url: fake_payload(url.split("models=")[1].split("&")[0],
                                                             "ensemble" if "ensemble-api" in url else "d"),
                              meta_fetch=lambda url: {"last_run_initialisation_time": _ts(0)})
            r = next(x for x in res if x["modelo"] == "meteofrance_arome_france_hd")
            self.assertEqual((r["ciclo_estado"], r["ruta"]),
                             ("OK", "operacional/meteofrance_arome_france_hd/2026/12/01/0000Z.json.gz"))
            rec = json.loads(gzip.decompress((Path(d) / r["ruta"]).read_bytes()))
            self.assertEqual(rec["tiempos"]["inicializacion_componentes"],
                             {"meteofrance_arome_france_hd": "2026-12-01T00:00:00+00:00"})

    def test_ensemble_con_pasada_nueva_durante_la_descarga(self):
        llamadas = []

        def meta(url):
            llamadas.append(url)
            return {"last_run_initialisation_time": _ts(0 if len(llamadas) == 1 else 6)}
        with tempfile.TemporaryDirectory() as d:
            pm_ens = {"ecmwf_ifs025_ensemble": ("ensemble", "ecmwf")}
            viejo = cap.TRACKS
            try:
                cap.TRACKS = {"t": pm_ens}
                res = cap.capture(Path(d), tracks=("t",), days=1, clock=lambda: NOW, meta_fetch=meta,
                                  fetch=lambda url: fake_payload("ecmwf_ifs025_ensemble", "ensemble"))
            finally:
                cap.TRACKS = viejo
            self.assertEqual(res[0]["ciclo_estado"], "UNVERIFIED")
            self.assertIn("/sin-ciclo/", res[0]["ruta"])


if __name__ == "__main__":
    unittest.main()
