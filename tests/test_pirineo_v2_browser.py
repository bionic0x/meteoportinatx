"""Consola Pirineo (/pirineo/, antes /pirineo/v2/): estructura de Portinatx sin el mar, pestaña Nieve y esquí y parte opcional.

Datos SINTÉTICOS: ningún valor procede de una estación real. Comprueba en navegador real que
- las once pestañas siguen el orden de Portinatx con «Nieve y esquí» en lugar de «Mar»;
- sin parte de esquí, pistas y remontes son UNKNOWN (nunca cero ni «cerrado») y el motor sigue mostrando el territorio;
- con parte, un null se pinta «no publicado» y el nivel de aludes ausente no se colorea como nivel 1;
- un parte viejo queda marcado como no vigente;
- el eje de diagnóstico propio no usa colores de aviso;
- un parte manipulado no inyecta HTML ni enlaces javascript:.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from browser_support import NODE, ROOT, require_browser  # noqa: E402
import pirineo_esqui  # noqa: E402

JS = r'''
const {chromium} = require('playwright');
const fs = require('node:fs');
const assert = require('node:assert/strict');
const [chrome, root, fixturesPath] = process.argv.slice(1);
const F = JSON.parse(fs.readFileSync(fixturesPath, 'utf8'));
const files = {'/pirineo/pirineo_asi.js':'lab/v07/asi.js','/pirineo/': 'src/pirineo_app.html', '/pirineo/clasica/': 'src/pirineo_clasica.html', '/pirineo/v2/': 'src/pirineo_v2_app.html', '/public_fetch.js': 'src/public_fetch.js',
  '/pirineo/pirineo_observatory.js': 'src/pirineo_observatory.js', '/pirineo/pirineo_atmos.js': 'src/pirineo_atmos.js'};
(async () => {
 const browser = await chromium.launch({executablePath:chrome, headless:true, args:['--no-sandbox']});
 try {
  async function open(ski, url='http://meteo.test/pirineo/#esqui') {
   const page = await browser.newPage({viewport:{width:1300, height:900}});
   const errors = []; page.on('pageerror', e => errors.push(e.message));
   await page.route('**/*', route => {
    const u = new URL(route.request().url());
    if (u.host !== 'meteo.test') return route.abort();
    if (files[u.pathname]) return route.fulfill({body: fs.readFileSync(root + '/' + files[u.pathname]), contentType: u.pathname.endsWith('.js') ? 'text/javascript' : 'text/html'});
    if (u.pathname === '/public_config.js') return route.fulfill({body: 'window.METEO_BACKEND_URL="";', contentType: 'text/javascript'});
    const m = u.pathname.match(/^\/pirineo\/api\/(\w+)\.json$/);
    if (m && m[1] === 'esqui') return ski ? route.fulfill({json: ski}) : route.fulfill({status: 404, body: ''});
    if (m && F[m[1]]) return route.fulfill({json: F[m[1]]});
    return route.fulfill({status: 404, body: ''});
   });
   await page.goto(url);
   await page.waitForFunction(() => document.querySelector('#m-issued')?.textContent.startsWith('Ciclo'));
   return {page, errors};
  }
  let page, errors;
  // 0 · Rutas reales: la clásica en /pirineo/clasica/ carga datos con sus rutas ../; /pirineo/v2/ redirige con la pestaña
  ({page, errors} = await open(null, 'http://meteo.test/pirineo/clasica/'));
  assert.match(await page.locator('h1').textContent(), /Observatorio/);
  assert.match(await page.locator('#m-issued').textContent(), /^Ciclo/);
  assert.deepEqual(errors, []);
  await page.close();
  ({page, errors} = await open(null, 'http://meteo.test/pirineo/v2/#esqui'));
  assert.equal(new URL(page.url()).pathname + new URL(page.url()).hash, '/pirineo/#esqui');
  assert.equal(await page.locator('#tab-esqui').isVisible(), true);
  assert.deepEqual(errors, []);
  await page.close();
  // Explorador, campos opcionales, cambio de hora y degradación.
  ({page, errors} = await open(F.ski, 'http://meteo.test/pirineo/#vigilancia'));
  await page.waitForSelector('#space-views:not([hidden])');
  await page.setViewportSize({width:360,height:800});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),360);
  assert.match(await page.locator('#point-ski').textContent(), /30–80 cm/);
  assert.match(await page.locator('#point-models').textContent(), /GFS global/);
  assert.match(await page.locator('#point-models').textContent(), /—/);
  const old = await page.locator('#asi-cut').getAttribute('aria-label');
  await page.locator('#hour').press('ArrowRight');
  assert.notEqual(await page.locator('#asi-cut').getAttribute('aria-label'), old);
  await page.selectOption('#focus-point','tossa_alp');
  assert.match(await page.locator('#point-meta').textContent(), /Tossa/);
  assert.match(await page.locator('#asi-surf').getAttribute('aria-label'), /Tossa/);
  await page.click('#space-next');
  assert.equal(await page.inputValue('#hour'),'2');
  await page.selectOption('#space-hour','0');
  assert.equal(await page.inputValue('#hour'),'0');
  assert.equal(await page.isDisabled('#space-prev'),true);
  assert.equal(await page.locator('#thermal-slots td').count(),8);
  await page.click('#water-sim summary');
  assert.match(await page.textContent('#water-result'),/72.0 m³.*138.4 kWh.*9.0 cm/);
  await page.fill('#water-area','0');
  assert.match(await page.textContent('#water-result'),/Revisa/);
  await page.fill('#water-area','1500');
  await page.fill('#water-hours','0');
  assert.match(await page.textContent('#water-result'),/0.0 m³.*0.0 kWh.*0.0 cm/);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),360);
  await page.evaluate(()=>{packetV2.fields.perfiles.tiempos[S.k]="otro";renderExplorer();});
  assert.equal(await page.locator('#asi-cut').isVisible(),false);
  assert.equal(await page.locator('#asi-surf').isVisible(),true);
  await page.evaluate(()=>{delete packetV2.fields.meso;renderExplorer();});
  assert.equal(await page.locator('#asi-3d').isVisible(),false);
  assert.equal(await page.locator('#asi-front').isVisible(),true);
  await page.evaluate(()=>{delete packetV2.fields.sinoptica;renderExplorer();});
  assert.equal(await page.locator('#space-views').isVisible(),false);
  assert.equal(await page.evaluate(()=>gridVal("temperature_2m",43,1.9,0)),null);
  assert.deepEqual(errors,[]);
  await page.close();
  // 1 · Sin parte
  ({page, errors} = await open(null));
  const tabs = await page.locator('nav.tabs a').allTextContents();
  assert.deepEqual(tabs.map(t => t.trim()), ['Vigilancia','Satélite','Atmósfera','Territorio','Nieve y esquí','Superficie','Modelos','Ensemble','Forense','Gobernanza','Laboratorio']);
  assert.equal(await page.locator('#tab-esqui').isVisible(), true);
  assert.match(await page.textContent('#ski-forecast tbody'),/Masella/);
  assert.equal(await page.locator('#ski-forecast tbody td').nth(1).textContent(),'—');
  await page.setViewportSize({width:360,height:800});
  await page.waitForFunction(()=>document.querySelector('#ski-model option[value="gfs_global"]'));
  await page.selectOption('#ski-model','gfs_global');
  assert.equal(await page.locator('#ski-forecast tbody td').nth(1).textContent(),'0.0 cm');
  assert.ok(await page.evaluate(()=>document.querySelector('#ski-forecast').scrollWidth<=innerWidth));
  const weather = await page.evaluate(()=>{
    const time=S.times.slice(0,8), snowfall=Array(8).fill(0);
    const series={time,m:{test:{snowfall}}};
    const zero=stationWeather(series,"test",time).snow;
    snowfall[4]=null;
    return [zero,stationWeather(series,"test",time).snow,stationWeather(series,"test",time.slice(1)).snow,
            skiNight("2026-12-16T19:00")===skiNight("2026-12-17T04:00"),skiNight("2026-12-17T12:00")];
  });
  assert.deepEqual(weather,[0,null,null,true,null]);
  // Own forecast must not depend on an external ski report.
  const own = await page.evaluate(()=>{
    const day=new Date(Date.parse(new Date().toISOString().slice(0,10)+"T00:00:00Z")+86400000).toISOString().slice(0,10);
    D.extended={issued_utc:new Date().toISOString(),deterministic:{ecmwf_ifs:{"masella:base":{[day]:{snow_cm:0,tw_min_c:-3}}}},
      stations:{masella:{base:{[day]:{snow_ge5_member_fraction:0,snow_ge10_member_fraction:null,metric_support:{snow_ge5_member_fraction:{n_families:2}}}}}}};
    renderSkiOwn();
    const rows=[...document.querySelectorAll("#ski-own-table tbody tr")].map(r=>[...r.cells].map(c=>c.textContent));
    D.extended.issued_utc=new Date(Date.now()-7*3600000).toISOString();
    renderSkiOwn();
    return {rows,stale:document.querySelector("#ski-own-table tbody").textContent};
  });
  assert.equal(own.rows.length,10);
  assert.deepEqual(own.rows[0].slice(1),["0.0","-3.0","0%","2","—","—"]);
  assert.deepEqual(own.rows[1].slice(1),["—","—","—","—","—","—"]);
  assert.match(own.stale,/UNKNOWN/);
  const op = await page.evaluate(()=>{
    const p=Object.fromEntries(new Intl.DateTimeFormat("en-GB",{timeZone:"Europe/Madrid",year:"numeric",month:"2-digit",day:"2-digit"}).formatToParts(new Date()).map(x=>[x.type,x.value]));
    const row={state:"DECLARED_DAILY",report_date:p.year+"-"+p.month+"-"+p.day,retrieved_at:new Date().toISOString(),pistes_open_declared:0,km_open_declared:12.5,lifts_running_declared:null};
    D.core.ski_operator_daily={schema:"ski-operator-daily/1",semantic:"daily_operator_declaration_not_live",records:{masella:row}};
    renderOperatorDaily();
    const cells=()=>[...document.querySelectorAll("#operator-table tbody tr:first-child td")].map(x=>x.textContent);
    const current=cells();
    row.report_date="2000-01-01";renderOperatorDaily();
    return {current,expired:cells()};
  });
  assert.deepEqual(op.current.slice(2,5),["0","12.5","—"]);
  assert.deepEqual(op.expired.slice(2,5),["—","—","—"]);
  assert.match(op.expired[5],/UNKNOWN/);
  assert.match(await page.locator('#t-ski tbody').textContent(), /UNKNOWN/);
  assert.match(await page.locator('#ski-st').textContent(), /UNKNOWN/);
  assert.match(await page.locator('#t-terr tbody').textContent(), /Masella/);         // el territorio sigue con el motor
  // Encuadres del mapa: proporción geográfica sin deformar, y un punto fuera del encuadre no se dibuja ni se rotula.
  const views = await page.evaluate(() => {
    showTab('vigilancia');
    const nlat=14, nlon=45, step=0.04, raw=new Uint8Array(nlat*nlon*2);
    D.dem={lat_n:42.80, lon_w:0.45, step, nlat, nlon, enc:'uint16le_base64', data:btoa(String.fromCharCode(...raw)), fuente:'SINTÉTICO'};
    S.Z=null;
    const out={};
    for(const v of ['oriental','central','todo']){ document.querySelector(`[data-view="${v}"]`).click();
      out[v]=parseFloat(document.getElementById('map').parentElement.style.aspectRatio); }
    return out;
  });
  assert.ok(Math.abs(views.oriental-0.82*Math.cos(42.5*Math.PI/180)/0.52) < 0.12, JSON.stringify(views));
  assert.ok(views.todo > views.central && views.central > views.oriental, JSON.stringify(views));
  assert.equal(await page.locator('[data-view][aria-pressed="true"]').count(), 1);
  // «mar» en una fecha es martes, no el mar. Solo se neutraliza cuando va seguido de una
  // fecha completa (hora o mes), para que «Mar 2 m» o «Mar · PORTUS» sigan detectándose.
  const withoutTuesdayDate = text => text.replace(/\bmar\.?(?=,?\s+\d{1,2}(?:,\s+\d{2}:\d{2}|\s+(?:ene|feb|mar|abr|may|jun|jul|ago|sept?|oct|nov|dic))\b)/gi, 'martes');
  const marineTerms = /\bMar\b|PORTUS|boya/i;
  for (const date of ['a mar 22, 00:00', 'mar, 22 dic', 'mar. 22 dic', 'mar., 22 dic',
    'nieve de lun 21, 00:00 a mar 22, 00:00', 'Masella lun, 21 dic, mar, 22 dic']) {
    assert.doesNotMatch(withoutTuesdayDate(date), marineTerms);
  }
  for (const marine of ['Mar', 'Estado del mar', 'PORTUS', 'boya', 'Mar · PORTUS · boya', 'Mar 2 m',
    'mar 22, 00:00 · boya', 'mar, 22 dic · boya', 'mar, 22 dic · PORTUS']) {
    assert.match(withoutTuesdayDate(marine), marineTerms);
  }
  assert.doesNotMatch(withoutTuesdayDate(await page.locator('#tab-esqui').textContent()), marineTerms);
  assert.equal(await page.locator('#ax-pre').getAttribute('class'), 'card axis l-diag');
  const es = await page.evaluate(() => { const c={avisos:[{evento:'Moderate snow warning',pais:'spain',nivel:'amarillo'},{evento:'Aviso de nevadas',pais:'spain'}]}; spanishWarnings(c); spanishWarnings(c); return c.avisos; });
  assert.equal(es[0].evento, 'Nieve · moderado (original: Moderate snow warning)');   // idempotente, conserva el original
  assert.equal(es[0].fuente, 'MeteoAlarm · España');
  assert.equal(es[0].nivel, 'amarillo');
  assert.equal(es[1].evento, 'Aviso de nevadas');                                      // lo que no reconoce, intacto
  assert.deepEqual(errors, []);
  await page.close();
  // 2 · Con parte vigente
  ({page, errors} = await open(F.ski));
  assert.match(await page.locator('#ski-st').textContent(), /PARTE ORIENTATIVO/);
  const masella = page.locator('#t-ski tbody tr').first();
  assert.match(await masella.textContent(), /40 \/ 65/);
  assert.match(await masella.locator('td').nth(7).textContent(), /no publicado/);    // forfait null
  const pas = page.locator('#t-ski tbody tr.sub').first();
  assert.equal((await pas.locator('td').nth(1).textContent()).trim(), 'no publicado');
  assert.equal(await page.locator('#ava .ava-null').count(), 1);
  assert.equal(await page.locator('#ava .ava-1').count(), 0);
  assert.match(await page.locator('#ski-links').textContent(), /NO PUBLICADO/);
  await page.locator('[data-tab="vigilancia"]').click();
  assert.match(await page.locator('#ski-mini').textContent(), /Masella/);
  assert.match(await page.locator('#off-aludes').textContent(), /boletín oficial/);   // sin niveles transcritos en el eje oficial
  await page.locator('[data-tab="gobernanza"]').click();
  assert.match(await page.locator('#pov-source-rows').textContent(), /parte_esqui/);
  assert.deepEqual(errors, []);
  await page.close();
  // 3 · Parte viejo
  ({page, errors} = await open(F.ski_old));
  assert.match(await page.locator('#ski-st').textContent(), /NO VIGENTE/);
  assert.equal(await page.locator('#ski-summary .banner').count(), 1);
  assert.doesNotMatch(await page.textContent('#t-ski tbody'), /40 \/ 65/);
  assert.deepEqual(errors, []);
  await page.close();
  // 4 · Parte manipulado (sin pasar por el validador): ni HTML ni script desde campos que no son texto escapado
  ({page, errors} = await open(F.ski_evil));
  assert.equal(await page.evaluate(() => window.__x), undefined);
  assert.equal(await page.locator('#ava img').count(), 0);
  assert.equal(await page.locator('#ava .ava-null').count(), 1);
  assert.equal(await page.locator('#t-ski a[href^="javascript"]').count(), 0);
  assert.match(await page.locator('#ski-links').textContent(), /NO PUBLICADO/);
  assert.deepEqual(errors, []);
 } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exit(1); });
'''


def fixtures() -> dict:
    now = datetime.now(timezone.utc)
    t0 = now.replace(minute=0, second=0, microsecond=0)
    times = [(t0 + timedelta(hours=3 * i)).strftime("%Y-%m-%dT%H:%M") for i in range(8)]
    pois = [{"id": "masella", "nombre": "Masella", "lat": 42.35, "lon": 1.9, "tipo": "estacion", "zona": "Cerdanya",
             "alt_ref": 1600, "alt_dem": 1620},
            {"id": "tossa_alp", "nombre": "Tossa d'Alp", "lat": 42.32, "lon": 1.89, "tipo": "cima", "zona": "Cerdanya",
             "alt_ref": 2531, "alt_dem": 2530}]
    model = {"T": -1.0, "Tw": -2.0, "pr24": 1.0, "nieve24_cm": None, "nieve72_cm": None, "racha24": 55.0,
             "viento_ahora": 10.0, "dir_ahora": 300, "tmin24": -4.0, "tmax24": 1.0}
    serie = {"time": times, "m": {"icon_eu": {"temperature_2m": [-3.0] * 8, "dew_point_2m": [-6.0] * 8,
                                              "wind_gusts_10m": [40.0] * 8, "precipitation": [0.0] * 8,
                                              "snowfall": [None] * 8}}}
    core = {"issued": now.isoformat(), "engine": "prueba", "pois": pois, "corte": [], "modelos": ["icon_eu"],
            "modelo_nombre": {"icon_eu": "ICON-EU 7 km"}, "modelo_puntos": "SINTÉTICO", "fuentes": {"puntos": "ok"},
            "fuentes_edad_min": {"puntos": 5}, "puntos": [{"id": p["id"], "modelos": {"icon_eu": model}} for p in pois],
            "perfil": {}, "avisos": [], "obs": [], "metar": [], "foehn": [], "enlaces": {"aludes_meteocat": "https://example.org/"},
            "orografia": {"estaciones_esqui": {"nota": "SINTÉTICO", "estaciones": {
                "est_masella": {"nombre": "Masella", "zona": "Cerdanya", "base_m": 1600, "techo_m": 2535, "estado": "UNKNOWN",
                                "fraccion_sobre_cota": None}}}},
            "carreteras": {"oficial": {"fuentes": {}}, "exposicion": {"carreteras": {}}}}
    ski = pirineo_esqui.ejemplo(now)
    old = pirineo_esqui.ejemplo(now - timedelta(days=3))
    evil = pirineo_esqui.ejemplo(now)
    evil["aludes"][0]["nivel"] = '<img src=x onerror="window.__x=1">'
    evil["estaciones"][0]["fuente"]["url"] = "javascript:window.__x=1"
    evil["estaciones"][1]["enlaces"][0]["estado"] = None
    # Campos de archivo con horas sintéticas solo para la prueba de sincronización.
    fields = json.loads((ROOT / "lab/v07/datos/campos.json").read_text())
    for name in ("meso", "sinoptica", "perfiles"):
        fields[name]["tiempos"] = times
    fields["generado_utc"] = core["issued"]
    espacio = {"schema": "pirineo-v2/1", "issued": core["issued"], "fields": fields,
               "extra": {"gfs_global": {"masella": {"time": times, "m": {"gfs_global": {"snowfall": [0]*8}}}}}}
    return {"espacio": espacio, "ski_evil": evil, "core": core, "series": {p["id"]: serie for p in pois}, "dem": {}, "grid": {}, "extended": {},
            "ski": ski, "ski_old": old}


class PirineoV2Browser(unittest.TestCase):
    def test_v2_ski_tab_and_unknown_semantics(self):
        chrome = require_browser(self)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "fixtures.json"
        path.write_text(json.dumps(fixtures()), encoding="utf-8")
        proc = subprocess.run([NODE, "-e", JS, chrome, str(ROOT), str(path)], cwd=ROOT, capture_output=True,
                              text=True, timeout=60, env=os.environ.copy())
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)


if __name__ == "__main__":
    unittest.main()
