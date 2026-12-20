"""Offline regression: persistent, read-only API, privacy, atomic published snapshots."""
import gzip
import http.client
import json
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import nowcast_backend as backend
import portinatx_degen as producer
from portus_policy import AFFECTED, HOLD


class PersistentBackend(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.store = backend.Store(self.root / "durable")
        self.app = self.root / "app"
        self.app.mkdir()

    def fixture(self, domain, issued=None, owner="private observation next to my home"):
        issued = issued or backend.iso_utc()
        core = {"issued": issued, "sources": [{"name":"radar","status":"ok","data_time": issued,"detail":"SECRET_API_KEY=private"}],
                "official":{"verificado":False,"level_now":"unknown","all":[]},
                "hazard":{"runoff":{"estado":"OBSERVED","nivel":"alert","evidence":owner}},
                "precaution":{"level":"watch","transition":"UP","decision":{"overridden":[{"motivo":owner}]},"exit_conditions":[owner]},
                "nowcast":{"level":"watch","reasons":[owner]},
                "outlook":{"level":"watch","reasons":[owner]},
                "channels":[{"name":"manual","kind":"obs","level":2,"available":True,"local":True,"evidence":[owner]},
                            {"name":"radar","kind":"obs","level":0,"available":True,"local":False,
                             "data_time":issued}],
                "history":[{"id":"NWC-20261018T120000Z","level":"watch","nowcast":"watch","evidence":owner}],
                "governance":{"dissent":[{"text":owner}],"overrides":{"D1":{"motivo":owner}},
                              "anomalies":[{"text":owner}],"predictions":[{"claim":owner}],
                              "claims":[{"source_root":"owner","text":owner}],"claims_count":{},"bias":{},
                              "episode":{"phase":"ACTIVE","private_notes":owner}}}
        if domain=="pirineo":
            core.update({"puntos": [{"id": "test", "modelos": {"icon_eu": {
            "tmin24": -3., "tmax24": 2., "pr24": 0.,
            "coverage": {"temperature_2m:0-24h": {"valid": 24, "expected": 24, "complete": True},
                         "precipitation:0-24h": {"valid": 24, "expected": 24, "complete": True}}}}}], "modelos": ["icon_eu"], "sources": [], "series": {}})
        for part in backend.PARTS[domain]:
            value = core if part=="core" else ({"secret":""} if part!="extended" else {"status":"UNKNOWN"})
            if domain == "portinatx" and part in AFFECTED:
                value["portus_policy"] = HOLD
            (self.app / (part + ".json")).write_text(json.dumps(value,ensure_ascii=False))
        return core

    def test_portinatx_public_projection_drops_owner_data_but_renders(self):
        self.fixture("portinatx")
        self.store.publish("portinatx",self.app)
        data, freshness, pointer=self.store.read_public("portinatx","core")
        public=json.loads(data)
        self.assertEqual(freshness,"fresh")
        self.assertEqual(public["governance"]["claims"],[])
        self.assertEqual(public["governance"]["dissent"],[])
        self.assertIn("channels",public)
        self.assertIn("hazard",public)
        self.assertIn("precaution",public)
        self.assertIn("history",public)
        self.assertNotIn("private observation",data.decode())
        self.assertNotIn("SECRET_API_KEY",data.decode())
        self.assertEqual(public["hazard"]["runoff"]["estado"],"UNKNOWN")
        self.assertEqual(public["precaution"]["level"],"watch")
        self.assertEqual(pointer["hash_scope"], "public-package-v1")
        manifest = self.store.public / "portinatx" / pointer["version"] / "manifest.json"
        self.assertEqual(pointer["sha256"], backend._sha(manifest.read_bytes()))
        self.assertEqual(json.loads(manifest.read_bytes())["parts"]["core"], backend._sha(data))

    def test_zero_mountain_coverage_does_not_replace_current_snapshot(self):
        core = self.fixture("pirineo")
        first = self.store.publish("pirineo", self.app)
        core["puntos"][0]["modelos"]["icon_eu"]["coverage"] = {}
        (self.app / "core.json").write_text(json.dumps(core))
        with self.assertRaisesRegex(ValueError, "NO_COMPLETE_TEMPERATURE_PRECIPITATION_PAIR"):
            self.store.publish("pirineo", self.app)
        self.assertEqual(self.store.read_public("pirineo", "core")[2]["sha256"], first["sha256"])

    def test_portus_legacy_and_active_payloads_cannot_be_published(self):
        for part, payload in (
            ("core", {"sources": [{"name": "portus", "status": "ok"}]}),
            ("series", {"portus": {"Boya Dragonera": {"rows": [{"hm0": 2}]}}}),
            ("mar", {"boyas": {"Boya Dragonera": [{"hm0": 2}]}}),
            ("forense", {"oleaje": {"model": {"pico_obs": 2}}}),
        ):
            with self.subTest(part=part):
                self.fixture("portinatx")
                file = self.app / (part + ".json")
                obj = json.loads(file.read_text())
                obj.pop("portus_policy")
                file.write_text(json.dumps(obj))
                with self.assertRaisesRegex(ValueError, "PORTUS P0"):
                    self.store.publish("portinatx", self.app)
                obj.update(payload, portus_policy=HOLD)
                file.write_text(json.dumps(obj))
                with self.assertRaisesRegex(ValueError, "PORTUS P0"):
                    self.store.publish("portinatx", self.app)

    def test_portus_old_current_pointer_is_not_served(self):
        self.fixture("portinatx")
        self.store.publish("portinatx", self.app)
        _, _, pointer = self.store.read_public("portinatx", "core")
        folder = self.store.public / "portinatx" / pointer["version"]
        file = folder / "mar.json"
        # Simulate a pre-hold snapshot on disk, not a rewrite in production.
        file.write_text(json.dumps({"boyas": {"old": [{"hm0": 2}]}}))
        with self.assertRaisesRegex(ValueError, "PORTUS P0"):
            self.store.read_public("portinatx", "mar")

    def test_fail_closed_missing_part_keeps_previous_snapshot(self):
        self.fixture("pirineo")
        old=self.store.publish("pirineo",self.app)
        (self.app/"grid.json").unlink()
        with self.assertRaises(FileNotFoundError):
            self.store.publish("pirineo",self.app)
        _,_,ptr=self.store.read_public("pirineo","core")
        self.assertEqual(ptr["sha256"],old["sha256"])

    def test_bad_sourcedata_never_becomes_fake_calm(self):
        core=self.fixture("portinatx")
        core["sources"]=[]
        (self.app/"core.json").write_text(json.dumps(core))
        with self.assertRaisesRegex(ValueError,"no fresh"):
            self.store.publish("portinatx",self.app)
        with self.assertRaises(FileNotFoundError):
            self.store.read_public("portinatx","core")

    def test_zero_coastal_coverage_keeps_previous_snapshot_and_official_axis(self):
        core = self.fixture("portinatx")
        first = self.store.publish("portinatx", self.app)
        core["channels"] = []
        (self.app / "core.json").write_text(json.dumps(core))
        with self.assertRaisesRegex(ValueError, "NO_VALIDATED_CHANNEL"):
            self.store.publish("portinatx", self.app)
        self.assertEqual(self.store.read_public("portinatx", "core")[2]["sha256"], first["sha256"])
        core["official"]["verificado"] = True
        core["sources"].append({"name": "aemet_cap", "status": "ok", "kind": "institutional"})
        core["issued"] = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        (self.app / "core.json").write_text(json.dumps(core))
        self.store.publish("portinatx", self.app)
        public = json.loads(self.store.read_public("portinatx", "core")[0])
        self.assertTrue(public["coastal_coverage"]["official_verified"])
        self.assertEqual(public["coastal_coverage"]["state"], "UNKNOWN")

    def test_timezone_naive_disallowed(self):
        self.fixture("pirineo",issued="2026-11-10T12:00:00")
        with self.assertRaisesRegex(ValueError,"timezone-naive"):
            self.store.publish("pirineo",self.app)

    def test_persistent_sqlite_and_hash_chain_on_restart(self):
        self.fixture("pirineo")
        a=self.store.publish("pirineo",self.app)
        v=json.loads((self.app/"core.json").read_text())
        v["issued"] = backend.iso_utc(datetime.now(timezone.utc))
        v["issued"] = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        (self.app/"core.json").write_text(json.dumps(v))
        b=self.store.publish("pirineo",self.app)
        reopened=backend.Store(self.root/"durable")
        history=reopened.summary("pirineo")
        self.assertEqual(history["cycle_count_in_window"],2)
        self.assertEqual(history["cycles"][0]["sha256"],b["sha256"])
        self.assertEqual(history["cycles"][1]["sha256"],a["sha256"])
        self.assertEqual(history["cycles"][0]["chain_sha256"], backend._sha((history["cycles"][1]["chain_sha256"]+"\npirineo\n"+b["issued"]+"\n"+b["sha256"]).encode()))
        hist=list((self.store.root/"private_history"/"pirineo").glob("*.gz"))
        self.assertEqual(len(hist),2)
        self.assertIn("extended",json.loads(gzip.decompress(hist[-1].read_bytes())))

    def test_core_allowlist_rejects_future_private_fields(self):
        core = self.fixture("portinatx")
        core["new_unreviewed_feature"] = {"owner_quote":"PRIVATE_SENTINEL"}
        core["official"]["unreviewed_owner_description"] = "PRIVATE_SENTINEL"
        core["governance"]["episode"]["secret_comment"] = "PRIVATE_SENTINEL"
        core["hazard"]["unreviewed_feature"] = {"evidence":"PRIVATE_SENTINEL"}
        (self.app/"core.json").write_text(json.dumps(core),encoding="utf-8")
        self.store.publish("portinatx",self.app)
        result,_,_ = self.store.read_public("portinatx","core")
        public=json.loads(result)
        self.assertNotIn(b"PRIVATE_SENTINEL",result)
        self.assertNotIn("new_unreviewed_feature",public)
        self.assertNotIn("unreviewed_feature",public["hazard"])
        self.assertNotIn("unreviewed_owner_description",public["official"])

    def test_real_build_app_hazard_contract_preserves_all_rain_channels(self):
        # Derive the *actual* core schema using the production engine, not an
        # authored JSON fixture whose channel names can drift unnoticed.
        engine_channels = {
            name: producer.Channel(name, level=2, available=True, local=True)
            for name in ("lluvia_pluviometros", "lluvia_metar_aemet", "radar", "rayos", "viento", "mar",
                         "frente_racha")
        }
        hazard = producer.local_hazard_state(engine_channels, {})
        snap = {
            "cycle_id": "NWC-real-producer", "issued_utc": backend.iso_utc(),
            "engine": producer.VERSION,
            "official_warning": {"level_now": "alert", "level_36h": "alert", "verificado": True},
            "warning_changes": [], "observed_local_hazard": hazard,
            "operational_precaution": {"level": "watch", "transition": "UP"},
            "nowcast": {"level": "alert", "proposed": "alert", "transition": "UP"},
            "level": "alert", "proposed": "alert", "transition": "UP", "reasons": [],
            "coverage": 1.0,
            "governance": {"claims": [], "claims_count": {}, "overrides": {},
                           "predictions": {"summary": {}},
                           "bias_radar_gauge": {}, "episode": {"phase": "ACTIVE"}},
            "channels": [], "sources": [], "_srcs": {},
        }
        with patch.object(producer, "HOME", self.root / "private_engine_home"):
            real_core = producer.build_app(snap, {})["core"]
        public = backend._public_view("portinatx", "core", real_core)
        self.assertEqual(set(public["hazard"]), set(real_core["hazard"]))
        for name in engine_channels:
            self.assertEqual(public["hazard"][name]["estado"], "OBSERVED", name)
            self.assertEqual(public["hazard"][name]["nivel"], "alert", name)
            self.assertTrue(public["hazard"][name]["local"], name)
        for name in ("runoff", "flooding"):
            self.assertEqual(public["hazard"][name]["estado"], "UNKNOWN")
        # A missing provider is visible as UNKNOWN instead of silently absent.
        del real_core["hazard"]["lluvia_pluviometros"]
        missing = backend._public_view("portinatx", "core", real_core)
        self.assertEqual(missing["hazard"]["lluvia_pluviometros"]["estado"], "UNKNOWN")

    def test_warning_changes_are_only_verified_institutional_events(self):
        core = self.fixture("portinatx")
        core["official"].update({"verificado": True, "level_now": "alert", "all": [
            {"nivel": "naranja", "tipo": "lluvia", "evento": "Lluvia intensa",
             "desde": "2026-11-10T12:00:00Z", "hasta": "2026-11-10T18:00:00Z",
             "owner_note": "PRIVATE_SENTINEL"},
        ]})
        core["warning_changes"] = [
            {"kind": "NUEVO", "nivel": "naranja", "tipo": "lluvia", "evento": "Lluvia intensa",
             "onset": "2026-11-10T12:00:00Z", "expires": "2026-11-10T18:00:00Z",
             "owner_note": "PRIVATE_SENTINEL"},
            {"kind": "NUEVO", "nivel": "rojo", "tipo": "propietario", "evento": "PRIVATE_SENTINEL",
             "onset": "2026-11-10T12:00:00Z", "expires": "2026-11-10T18:00:00Z"},
            {"kind": "ESCALADA", "de": "watch", "a": "alert", "private": "PRIVATE_SENTINEL"},
        ]
        result = backend._public_view("portinatx", "core", core)
        self.assertEqual([e["kind"] for e in result["warning_changes"]], ["NUEVO", "ESCALADA"])
        self.assertEqual(result["warning_changes"][0]["evento"], "Lluvia intensa")
        self.assertNotIn("PRIVATE_SENTINEL",json.dumps(result))
        core["official"]["verificado"] = False
        self.assertEqual(backend._public_view("portinatx", "core", core)["warning_changes"], [])

    def test_bias_numeric_diagnostics_without_owner_text(self):
        core = self.fixture("portinatx")
        core["governance"]["bias"] = {
            "n": 9, "n_detect_mismatch": 2, "ratio_marshall_palmer": 1.35,
            "n_marshall_palmer": 5, "ratio_tropical": 0.9,
            "flag": "PRIVATE_SENTINEL", "note": "PRIVATE_SENTINEL",
            "station": "PRIVATE_SENTINEL", "n_extra": 10000,
        }
        public = backend._public_view("portinatx", "core", core)
        self.assertEqual(public["governance"]["bias"]["ratio_marshall_palmer"], 1.35)
        self.assertEqual(public["governance"]["bias"]["n_detect_mismatch"], 2)
        self.assertNotIn("flag", public["governance"]["bias"])
        self.assertNotIn("station", public["governance"]["bias"])
        self.assertNotIn("PRIVATE_SENTINEL", json.dumps(public))

    def test_all_parts_have_one_shared_public_snapshot_header(self):
        self.fixture("portinatx")
        self.store.publish("portinatx",self.app)
        _,_,first=self.store.read_public("portinatx","core")
        _,_,second=self.store.read_public("portinatx","radar")
        self.assertEqual(first["version"],second["version"])

    def test_verify_chain_detects_tampered_index_but_is_not_attestation(self):
        self.fixture("portinatx")
        self.store.publish("portinatx", self.app)
        check = self.store.verify_chain()
        self.assertTrue(check["ok"])
        self.assertFalse(check["tamper_evident"])
        with self.store._db() as db:
            db.execute("UPDATE cycles SET sha256=? WHERE domain=?",("0"*64,"portinatx"))
        self.assertFalse(self.store.verify_chain()["ok"])

    def test_no_public_archive_or_path_traversal(self):
        self.fixture("portinatx")
        self.store.publish("portinatx",self.app)
        with self.assertRaises(KeyError):
            self.store.read_public("portinatx","../config.env")
        with self.assertRaises(KeyError):
            self.store.read_public("unknown","core")
        self.assertFalse((self.store.public/"portinatx"/"private_history").exists())

    def test_http_read_only_cors_and_unavailable(self):
        self.fixture("portinatx")
        self.store.publish("portinatx",self.app)
        service=backend.Service(self.store.root,runner=lambda domain:self.app)
        server=ThreadingHTTPServer(("127.0.0.1",0),backend.handler(service))
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        self.addCleanup(lambda:(server.shutdown(),server.server_close(),thread.join(1)))
        def call(method,path,origin=None):
            conn=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=3)
            conn.request(method,path,headers={"Origin":origin} if origin else {})
            response=conn.getresponse()
            result=(response.status,dict(response.getheaders()),response.read())
            conn.close()
            return result
        status,headers,data=call("GET","/v1/portinatx/api/core.json","https://bionic0x.github.io")
        self.assertEqual(status,200)
        self.assertEqual(headers["Access-Control-Allow-Origin"],"https://bionic0x.github.io")
        self.assertEqual(headers["X-Meteo-Freshness"],"fresh")
        self.assertIn("X-Meteo-Freshness", headers["Access-Control-Expose-Headers"])
        self.assertIn("X-Meteo-Snapshot", headers["Access-Control-Expose-Headers"])
        self.assertRegex(headers["X-Meteo-Snapshot"],r"^\d{8}T\d{6}Z-(?:[a-f0-9]{12}|[a-f0-9]{64})$")
        self.assertNotIn(b"private observation",data)
        status,headers,_=call("POST","/v1/portinatx/api/refresh","https://bionic0x.github.io")
        self.assertEqual(status,405)
        status,headers,_=call("GET","/v1/portinatx/api/core.json","https://untrusted.invalid")
        self.assertEqual(status,200)
        self.assertNotIn("Access-Control-Allow-Origin",headers)
        status,_,_=call("GET","/v1/portinatx/api/state.json")
        self.assertEqual(status,404)
        status,_,_=call("GET","/v1/pirineo/api/core.json")
        self.assertEqual(status,503)
        status,_,_=call("GET","/v1/forensics/summary")
        self.assertEqual(status,200)

    def test_same_issue_conflicts_rejected_and_identical_retry_idempotent(self):
        self.fixture("pirineo")
        first = self.store.publish("pirineo", self.app)
        self.assertEqual(self.store.publish("pirineo", self.app), first)
        for part in ("series", "core"):
            path = self.app / (part + ".json")
            original = path.read_text()
            data = json.loads(original)
            data["changed"] = True
            path.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "conflicting content"):
                self.store.publish("pirineo", self.app)
            path.write_text(original)
            self.assertEqual(self.store.read_public("pirineo", "core")[2]["sha256"], first["sha256"])
        self.assertEqual(self.store.summary()["cycle_count_in_window"], 1)

    def test_pointer_failure_can_retry_after_restart(self):
        self.fixture("pirineo")
        original = backend._write_atomic
        def fail_pointer(path, data):
            if path.name == "CURRENT.json":
                raise OSError("simulated interrupted publication")
            return original(path, data)
        with patch.object(backend, "_write_atomic", side_effect=fail_pointer):
            with self.assertRaises(OSError):
                self.store.publish("pirineo", self.app)
        reopened = backend.Store(self.store.root)
        published = reopened.publish("pirineo", self.app)
        self.assertEqual(reopened.summary()["cycle_count_in_window"], 1)
        self.assertEqual(reopened.read_public("pirineo", "core")[2]["sha256"], published["sha256"])

    def test_manifest_covers_non_core_and_canonical_key_order(self):
        self.fixture("pirineo")
        first = self.store.publish("pirineo", self.app)
        path = self.app / "core.json"
        core = json.loads(path.read_text())
        path.write_text(json.dumps(dict(reversed(list(core.items())))))
        self.assertEqual(self.store.publish("pirineo", self.app)["sha256"], first["sha256"])
        manifest = json.loads((self.store.public / "pirineo" /
            self.store.read_public("pirineo", "core")[2]["version"] / "manifest.json").read_text())
        self.assertEqual(set(manifest["parts"]), set(backend.PARTS["pirineo"]))

    def test_failure_tracking_redacts_exception_strings(self):
        service=backend.Service(self.store.root,runner=lambda d:(_ for _ in ()).throw(RuntimeError("secret token")))
        with self.assertRaises(RuntimeError):
            service.collect_once("portinatx")
        self.assertEqual(service.status()["domains"]["portinatx"]["last_error"],"RuntimeError")
        self.assertEqual(service.store.summary("portinatx")["failures_total"],1)



class SeaPairingPublication(unittest.TestCase):
    """#8: the model/buoy pairing of `mar_boyas` is published, validated and nothing else of metrics leaks."""
    BUOY = "Boya Dragonera"

    def core(self, buoy_model_hs=1.734, at_buoy=True, portus_live=True):
        from dataclasses import asdict
        from datetime import timedelta
        t = (producer.now_utc() - timedelta(minutes=20))
        portus = producer.SourceResult("portus", "ok", payload={"stations": {self.BUOY: [
            {"t": t.isoformat(), "hm0": 4.0123, "dmd": 20.0}]}})
        model = {"time": [t.strftime("%Y-%m-%dT%H:%M")], "wave_height": [buoy_model_hs]}
        marine = producer.SourceResult("marine", "ok", "model",
                                       payload={"_buoys": {self.BUOY: model}} if at_buoy else {})
        ch = producer.ch_sea_obs(portus)
        producer.sea_model_check(ch, marine, portus)
        ch.metrics["PRIVATE_SENTINEL"] = "PRIVATE_SENTINEL"
        other = producer.Channel("viento", level=1, available=True)
        other.metrics.update({"sea_model_pairing": "PAIRED", "sea_model_pairs": []})
        snap = {
            "cycle_id": "NWC-sea-pairing", "issued_utc": backend.iso_utc(), "engine": producer.VERSION,
            "official_warning": {"level_now": "unknown", "level_36h": "unknown", "verificado": False},
            "warning_changes": [], "observed_local_hazard": producer.local_hazard_state({}, {}),
            "operational_precaution": {"level": "quiet", "transition": "="},
            "nowcast": {"level": "quiet", "proposed": "quiet", "transition": "="},
            "level": "quiet", "proposed": "quiet", "transition": "=", "reasons": [], "coverage": 1.0,
            "governance": {"claims": [], "claims_count": {}, "overrides": {}, "predictions": {"summary": {}},
                           "bias_radar_gauge": {}, "episode": {"phase": "QUIET"}},
            "channels": [asdict(ch), asdict(other)],
            "sources": [{"name": "portus", "status": "ok" if portus_live else "deshabilitado"}], "_srcs": {},
        }
        with tempfile.TemporaryDirectory() as tmp, patch.object(producer, "HOME", Path(tmp)):
            return producer.build_app(snap, {})["core"]

    def channel(self, core, name="mar_boyas"):
        return next(c for c in core["channels"] if c["name"] == name)

    def test_paired_is_published_rounded_and_survives_public_view(self):
        core = self.core()
        pm = self.channel(core)["pareo_modelo"]
        self.assertEqual(pm["estado"], "PAIRED")
        self.assertEqual(len(pm["pares"]), 1)
        self.assertEqual(set(pm["pares"][0]), {"boya", "t", "obs_hs", "mod_hs"})
        self.assertEqual((pm["pares"][0]["boya"], pm["pares"][0]["obs_hs"], pm["pares"][0]["mod_hs"]),
                         (self.BUOY, 4.01, 1.73))
        public = backend._public_view("portinatx", "core", core)
        self.assertEqual(self.channel(public)["pareo_modelo"], pm)

    def test_no_comparable_is_published_with_empty_pairs(self):
        core = self.core(at_buoy=False)
        self.assertEqual(self.channel(core)["pareo_modelo"], {"estado": "NO_COMPARABLE", "pares": []})
        public = backend._public_view("portinatx", "core", core)
        self.assertEqual(self.channel(public)["pareo_modelo"], {"estado": "NO_COMPARABLE", "pares": []})

    def test_held_portus_publishes_no_pairing_and_passes_p0_gate(self):
        # Regresión del despliegue bloqueado del 16-12-2026: con PORTUS retenido, sea_model_check deja
        # NO_COMPARABLE y build_app lo publicaba, lo que la compuerta P0 rechaza («buoy pairing»).
        from portus_policy import require_public_safe
        for at_buoy in (True, False):
            with self.subTest(at_buoy=at_buoy):
                core = self.core(at_buoy=at_buoy, portus_live=False)
                self.assertNotIn("pareo_modelo", self.channel(core))
                core["portus_policy"] = producer.PORTUS_HOLD
                for ch in core["channels"]:
                    if ch["name"] == "mar_boyas":
                        ch.update(available=False, data_time=None)
                require_public_safe("core", core)

    def test_only_mar_boyas_and_no_other_metrics_leak(self):
        core = self.core()
        self.assertNotIn("pareo_modelo", self.channel(core, "viento"))
        for doc in (core, backend._public_view("portinatx", "core", core)):
            text = json.dumps(doc)
            self.assertNotIn("PRIVATE_SENTINEL", text)
            self.assertNotIn("sea_model_pair", text)
            self.assertNotIn("metrics", json.dumps(doc["channels"]))

    def test_public_view_rejects_non_finite_unknown_buoys_and_bad_states(self):
        good = {"boya": self.BUOY, "t": "2026-11-11T10:00:00+00:00", "obs_hs": 2.0, "mod_hs": 1.0}
        bad = [{**good, "obs_hs": float("nan")}, {**good, "mod_hs": float("inf")}, {**good, "obs_hs": True},
               {**good, "mod_hs": "1.0"}, {**good, "boya": "PRIVATE_SENTINEL"}, {**good, "t": "2026-11-11T10:00"},
               {**good, "t": "PRIVATE_SENTINEL"}, {**good, "extra": "PRIVATE_SENTINEL"}]

        def project(pm):
            core = {"channels": [{"name": "mar_boyas", "level": 1, "pareo_modelo": pm},
                                 {"name": "viento", "pareo_modelo": {"estado": "NO_COMPARABLE", "pares": []}}]}
            return backend._public_view("portinatx", "core", core)["channels"]

        mar, viento = project({"estado": "PAIRED", "pares": bad, "nota": "PRIVATE_SENTINEL"})
        self.assertEqual(mar["pareo_modelo"]["pares"], [good])          # only the extra-key row survives, cleaned
        self.assertNotIn("PRIVATE_SENTINEL", json.dumps(mar))
        self.assertNotIn("pareo_modelo", viento)
        mar, _ = project({"estado": "PAIRED", "pares": bad[:-1]})
        self.assertNotIn("pareo_modelo", mar)                             # PAIRED without a valid pair → UNKNOWN
        for state in ("OK", "PRIVATE_SENTINEL", None, 0):
            mar, _ = project({"estado": state, "pares": [good]})
            self.assertNotIn("pareo_modelo", mar)
        mar, _ = project({"estado": "NO_COMPARABLE", "pares": [good]})
        self.assertEqual(mar["pareo_modelo"], {"estado": "NO_COMPARABLE", "pares": []})

    def test_absent_pairing_is_unknown_not_no_comparable(self):
        self.assertIsNone(producer.sea_pairing_public({}))
        self.assertIsNone(producer.sea_pairing_public(None))
        self.assertEqual(producer.sea_pairing_public({"sea_model_pairing": "PAIRED", "sea_model_pairs": [
            {"boya": self.BUOY, "t": "x", "obs_hs": float("nan"), "mod_hs": 1.0}]})["pares"], [])


if __name__=="__main__":
    unittest.main()
