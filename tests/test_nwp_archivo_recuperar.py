"""Recuperación de capturas archivadas para NWP-EVO: verificar antes de escribir, nunca sobrescribir (sin red)."""
import gzip
import importlib.util
import io
import json
import tarfile
import tempfile
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _carga(nombre, ruta):
    spec = importlib.util.spec_from_file_location(nombre, ROOT / ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ar = _carga("ar_rec", "scripts/nwp_archivo_release.py")
fx = _carga("evo_fixtures_rec", "tests/test_nwp_evolucion.py")   # solo sus funciones de fixture


def captura(base: Path, marca: str, ficheros: dict) -> tuple:
    """Árbol de una captura (ficheros relativos → bytes) empaquetado como lo haría el workflow."""
    d = base / f"c-{marca}"
    for rel, data in ficheros.items():
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_bytes(data)
    (d / "indice").mkdir(parents=True, exist_ok=True)
    (d / "indice" / f"{marca}.json").write_text(json.dumps({"captura_utc": marca}))
    return ar.empaquetar(d, base / f"p-{marca}")


class Fuente:
    """Releases simuladas: listado paginado y descarga por asset."""

    def __init__(self, paquetes, extra_assets=()):
        self.datos, assets = {}, list(extra_assets)
        for t, m in paquetes:
            for f in (t, m):
                url = f"https://api.github.com/assets/{f.name}"
                self.datos[url] = f.read_bytes()
                assets.append({"name": f.name, "url": url, "size": len(self.datos[url]),
                               "digest": "sha256:" + ar.sha256(self.datos[url])})
        self.rels = [{"tag_name": "archivo-nwp-2026-12", "assets": assets},
                     {"tag_name": "v1.0", "assets": [{"name": "captura-20261201T000000Z.tar.gz", "url": "x"}]}]

    def http(self, method, url, token, body=None, ctype=None):
        assert method == "GET" and "/releases?" in url
        return 200, (self.rels if "page=1" in url else [])

    def bajar(self, asset, token):
        return self.datos[asset["url"]]


def recupera(fuente, dest, **kw):
    return ar.recuperar("o/r", dest, None, http=fuente.http, bajar=fuente.bajar, **kw)


class Recuperar(unittest.TestCase):
    def test_funde_en_orden_y_el_conflicto_conserva_la_primera(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            p1 = captura(d, "20261215T044100Z", {"operacional/m/2026/12/15/0000Z.json.gz": b"primera",
                                                 "operacional/m/2026/12/14/1800Z.json.gz": b"igual"})
            p2 = captura(d, "20261215T104100Z", {"operacional/m/2026/12/15/0000Z.json.gz": b"segunda",
                                                 "operacional/m/2026/12/14/1800Z.json.gz": b"igual",
                                                 "operacional/m/2026/12/15/0600Z.json.gz": b"nueva"})
            dest = d / "rec"
            inf = recupera(Fuente([p2, p1]), dest)
            self.assertEqual(inf["recuperadas"], ["20261215T044100Z", "20261215T104100Z"])
            self.assertEqual((dest / "operacional/m/2026/12/15/0000Z.json.gz").read_bytes(), b"primera")
            self.assertEqual([c["ruta"] for c in inf["conflictos"]], ["operacional/m/2026/12/15/0000Z.json.gz"])
            self.assertTrue((dest / "operacional/m/2026/12/15/0600Z.json.gz").exists())
            self.assertEqual(sorted(p.name for p in (dest / "indice").iterdir()),
                             ["20261215T044100Z.json", "20261215T104100Z.json"])
            again = recupera(Fuente([p1, p2]), dest)                      # idempotente
            self.assertEqual(again["ficheros_nuevos"], 0)

    def test_tar_alterado_se_rechaza_sin_escribir(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            t, m = captura(d, "20261215T044100Z", {"operacional/m/a.json.gz": b"x"})
            f = Fuente([(t, m)])
            url = next(u for u in f.datos if u.endswith(".tar.gz"))
            f.datos[url] = f.datos[url][:-4] + b"zzzz"
            inf = recupera(f, d / "rec")
            self.assertEqual(len(inf["rechazadas"]), 1)
            self.assertFalse((d / "rec" / "operacional").exists())

    def test_ruta_que_sale_del_destino_se_rechaza(self):
        for nombre, tipo in (("../fuera.json.gz", tarfile.REGTYPE), ("/abs.json.gz", tarfile.REGTYPE),
                             ("enlace", tarfile.SYMTYPE)):
            with self.subTest(nombre=nombre), tempfile.TemporaryDirectory() as d:
                d = Path(d)
                raw = io.BytesIO()
                with tarfile.open(fileobj=raw, mode="w") as tf:
                    ti = tarfile.TarInfo(nombre)
                    ti.type = tipo
                    if tipo == tarfile.SYMTYPE:
                        ti.linkname = "/etc/passwd"
                        tf.addfile(ti)
                    else:
                        ti.size = 1
                        tf.addfile(ti, io.BytesIO(b"x"))
                tar = gzip.compress(raw.getvalue(), mtime=0)
                man = {"marca": "20261215T044100Z", "tar": "captura-20261215T044100Z.tar.gz",
                       "tar_sha256": ar.sha256(tar), "ficheros": {nombre: ar.sha256(b"x")}}
                r = ar.extraer(tar, man, d / "rec")
                self.assertTrue(r["errores"])
                self.assertEqual(r["nuevos"], 0)
                self.assertFalse((d / "fuera.json.gz").exists())

    def test_incompletas_y_filtros(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            ps = [captura(d, m, {f"operacional/m/{m}.json.gz": m.encode()})
                  for m in ("20261213T044100Z", "20261214T044100Z", "20261215T044100Z")]
            huerfano = {"name": "captura-20261216T044100Z.tar.gz", "url": "u", "size": 1}
            f = Fuente(ps, extra_assets=[huerfano])
            inf = recupera(f, d / "rec", desde="20261214", ultimas=1)
            self.assertEqual(inf["recuperadas"], ["20261215T044100Z"])
            self.assertEqual(inf["disponibles"], 3)                       # la release «v1.0» no cuenta
            self.assertEqual(inf["incompletas"], [{"marca": "20261216T044100Z", "falta": "manifiesto"}])

    def test_asset_demasiado_grande_no_se_baja(self):
        with self.assertRaises(ValueError):
            ar._bajar({"name": "x", "url": "https://api.github.com/x", "size": ar.MAX_ASSET_BYTES + 1}, None,
                      abrir=lambda *a, **k: self.fail("no debía abrir"))

    def test_el_token_no_viaja_a_otro_servidor(self):
        h = ar._SinTokenFuera()
        req = urllib.request.Request("https://api.github.com/repos/o/r/releases/assets/1",
                                     headers={"Authorization": "Bearer t", "Accept": "application/octet-stream"})
        fuera = h.redirect_request(req, None, 302, "Found", {}, "https://release-assets.githubusercontent.com/x")
        self.assertFalse(fuera.has_header("Authorization"))
        dentro = h.redirect_request(req, None, 302, "Found", {}, "https://api.github.com/otra")
        self.assertTrue(dentro.has_header("Authorization"))


class CircuitoEvo(unittest.TestCase):
    """De la captura archivada al análisis de NWP-EVO: cada pasada en su propia captura."""

    def test_capturas_recuperadas_alimentan_nwp_evo(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            paquetes = []
            for k, c in enumerate(fx.ciclos(4)):
                arbol = d / f"arbol{k}"
                fx.escribe(arbol, c, fx.perfil(-2.0 - 0.5 * k))
                marca = f"{c:%Y%m%dT%H%M%S}Z"
                (arbol / "indice").mkdir(exist_ok=True)
                (arbol / "indice" / f"{marca}.json").write_text(json.dumps({"captura_utc": c.isoformat()}))
                paquetes.append(ar.empaquetar(arbol, d / f"paq{k}"))
            inf = recupera(Fuente(paquetes), d / "rec")
            self.assertEqual((len(inf["recuperadas"]), inf["rechazadas"], inf["conflictos"]), (4, [], []))
            evo = fx.evo.analiza(d / "rec")
            self.assertEqual(evo["fuente"]["capturas_usadas"], 4)
            self.assertEqual(len(evo["fuente"]["ciclos"]), 4)
            self.assertGreater(evo["resumen"]["series"], 0)


if __name__ == "__main__":
    unittest.main()
