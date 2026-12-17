"""Stage shared zone reports/downloads using real providers, before Pages upload.

Requires a fresh build_site target. Never imports local observations or archives.
Acquisition is staged separately. A zone whose regional forecast could not be
acquired (HTTP 429, network failure, incomplete payload) is published as an
explicit UNKNOWN notice with its reason instead of aborting the whole site (#256):
the domain cores are staged before this step and pass their own freshness gate.
Programming or rendering errors still abort and leave the existing target intact.
"""
from pathlib import Path
import argparse
import html
import json
import os
import shutil
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from zone_engine import BUILTINS,load_profile,collect,fetch_json
from zone_report import render_report
from zone_packages import read_pack,analysis


DETAIL=('status','error','http_status','network_reason','not_requested','coverage')


def failures(manifest):
    """Entries that were not acquired, with the provider's reason (never their data)."""
    return [{k:e[k] for k in ('point','module','error','http_status','network_reason','not_requested') if e.get(k) is not None}
            for e in manifest['entries'] if e.get('status')!='AVAILABLE']


ERRORS={'ValueError':'respuesta con formato no válido','TypeError':'respuesta con formato no válido',
        'TimeoutError':'tiempo de espera agotado','timeout':'tiempo de espera agotado','HTTPError':'error del proveedor',
        'URLError':'fallo de red','ConnectionError':'conexión interrumpida','OSError':'fallo de red o de disco'}


def reason_text(item):
    """Public, Spanish explanation; the technical name stays in brackets."""
    if item.get('not_requested')=='host_throttled':
        return 'no se pidió: el mismo proveedor ya había respondido HTTP 429 (cuota agotada) en esta edición'
    if item.get('http_status')==429:
        return 'el proveedor respondió HTTP 429 (demasiadas peticiones: cuota agotada)'
    if item.get('http_status'):
        return f"el proveedor respondió con un error (código HTTP {int(item['http_status'])})"
    if item.get('network_reason'):
        return 'fallo de red (técnico: '+str(item['network_reason'])+')'
    if item.get('error'):
        return ERRORS.get(str(item['error']),'respuesta no utilizable')+' (técnico: '+str(item['error'])+')'
    return 'la previsión llegó sin temperatura diaria completa'


def annotation(text):
    return str(text).replace('%','%25').replace('\r','%0D').replace('\n','%0A')


def unavailable_page(profile,manifest,missing):
    esc=html.escape
    rows=''.join(f"<li><b>{esc(m['point'])}</b>: {esc(reason_text(m))}</li>" for m in missing)
    return f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex"><title>Informe regional no disponible · {esc(profile['name'])}</title><style>body{{font:17px/1.6 system-ui;max-width:850px;margin:32px auto;padding:16px;color:#172b3a;background:#f4f7f8}}.unknown{{border-left:6px solid #8a6d00;background:white;padding:12px 16px}}a{{color:#075c83}}</style></head><body>
<nav><a href="../../">Observatorios</a> · <a href="zone.json" download>Perfil editable</a> · <a href="../../downloads/">Modelar mi zona</a></nav>
<main><h1>{esc(profile['name'])}: informe regional no disponible en esta edición</h1>
<p class="unknown" data-state="UNKNOWN"><b>Estado: desconocido.</b> No se pudo obtener la previsión regional al generar esta edición ({esc(manifest['created_at'])}). Desconocido no significa calma ni cero: no hay datos de esta zona en esta edición, y no se muestra un informe anterior como si fuera actual.</p>
<ul>{rows}</ul>
<p>Los observatorios principales de Portinatx y del Pirineo se publican aparte, con su propia comprobación de frescura. Para decisiones, consulta siempre las fuentes oficiales: AEMET, Meteocat, Servei Meteorològic d'Andorra, Météo-France y Protección Civil.</p></main></body></html>'''


def step_summary(summary):
    """Markdown for GitHub's step summary: per-zone status and failures by module."""
    lines=['### Zonas regionales','']
    if summary and all(item['status']=='UNKNOWN' for item in summary.values()):
        lines+=['> **Alerta:** ninguna zona regional tiene previsión en esta edición.','']
    lines+=['| Zona | Estado | Entradas fallidas | HTTP 429 por módulo (y no pedidas tras el corte) |','|---|---|---|---|']
    for name,item in summary.items():
        failed=item.get('failed_entries',[])
        by={};skipped={}
        for f in failed:
            if f.get('http_status')==429:
                by[f['module']]=by.get(f['module'],0)+1
            elif f.get('not_requested'):
                skipped[f['module']]=skipped.get(f['module'],0)+1
        cell=', '.join(f"{k}: {v}" for k,v in sorted(by.items())) or '0'
        if skipped:
            cell+='; no pedidas: '+', '.join(f"{k}: {v}" for k,v in sorted(skipped.items()))
        lines.append(f"| {name} | {item['status']} | {len(failed)} | {cell} |")
    return '\n'.join(lines)+'\n'


def stage_zones(target,*,getter=fetch_json,application=None):
    target=Path(target)
    if not (target/'index.html').is_file():
        raise ValueError('build the base site first')
    if (target/'zones').exists() or (target/'downloads').exists():
        raise ValueError('requires a fresh base site; refusing to overwrite regional outputs')
    application=Path(application or ROOT/'dist/MeteoPortinatx.pyz')
    if not application.is_file():
        raise ValueError('build the portable application first')
    with tempfile.TemporaryDirectory(prefix='regional-site-',dir=target.parent) as td:
        staging=Path(td);zones=staging/'zones';downloads=staging/'downloads'
        zones.mkdir();downloads.mkdir()
        summary={};throttled=set()
        for name in BUILTINS:
            profile=load_profile(name);folder=zones/name;folder.mkdir()
            pack=folder/'zone.zip'
            manifest=collect(profile,pack,getter=getter,throttled=throttled)
            parsed=read_pack(pack);computed=analysis(parsed)
            # A useful regional forecast is required for every configured point.
            # Missing complementary feeds remain explicitly unknown in the report.
            missing=[]
            for point in profile['points']:
                days=computed[point['id']].get('forecast',{})
                if not any(row['values'].get('temperature_2m') is not None for row in days.values()):
                    entry=next(e for e in manifest['entries'] if e['point']==point['id'] and e['module']=='forecast')
                    missing.append({'point':point['id'],**{k:entry.get(k) for k in DETAIL if entry.get(k) is not None}})
            acquisition=failures(manifest)
            if missing:
                # Never publish partial data or a previous report as current.
                pack.unlink()
                (folder/'index.html').write_text(unavailable_page(profile,manifest,missing),encoding='utf-8')
                (folder/'zone.json').write_text(json.dumps(profile,ensure_ascii=False,indent=2),encoding='utf-8')
                summary[name]={'status':'UNKNOWN','created_at':manifest['created_at'],'reason':'regional forecast unavailable',
                               'missing_forecast':missing,'failed_entries':acquisition}
                continue
            document=render_report(pack)
            navigation='<nav><a href="../../">Observatorios</a> · <a href="zone.zip" download>Descargar datos de esta zona</a> · <a href="zone.json" download>Perfil editable</a> · <a href="../../downloads/">Modelar mi zona</a></nav>'
            (folder/'index.html').write_text(document.replace('<main>','<main>'+navigation,1),encoding='utf-8')
            (folder/'zone.json').write_text(json.dumps(profile,ensure_ascii=False,indent=2),encoding='utf-8')
            summary[name]={'status':manifest['status'],'created_at':manifest['created_at'],'sha256':parsed['sha256'],
                           'failed_entries':acquisition}
        shutil.copyfile(application,downloads/'MeteoPortinatx.pyz')
        shutil.copyfile(ROOT/'docs/ZONAS-MODULARES.md',downloads/'guia.md')
        shutil.copyfile(ROOT/'docs/FORECAST-LEDGER-P0.md',downloads/'FORECAST-LEDGER-P0.md')
        (downloads/'index.html').write_text('''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Modelar mi zona · MeteoPortinatx</title><style>body{font:17px/1.6 system-ui;max-width:850px;margin:32px auto;padding:16px;color:#172b3a;background:#f4f7f8}pre{overflow:auto;background:white;padding:16px}a{color:#075c83}</style></head><body>
<a href="../">Observatorios</a><h1>Modelar mi zona</h1><p>Descarga el motor común y selecciona únicamente los datos que necesitas. Requiere Python 3.10 o posterior; sin bibliotecas externas. Las descargas de datos necesitan conexión y respetar las condiciones de cada proveedor.</p>
<p><a href="MeteoPortinatx.pyz" download>Descargar MeteoPortinatx.pyz</a> · <a href="guia.md">Guía completa y flujo forense</a></p><p>Plantillas: <a href="../zones/portinatx/zone.json" download>Portinatx</a> · <a href="../zones/pirineo/zone.json" download>Pirineo (sin mar)</a></p>
<pre>python3 MeteoPortinatx.pyz zone init --id mi_zona --name 'Mi zona' --latitude 42.35 --longitude 1.9 --setting inland --modules forecast,ensemble,terrain --output mi-zona.json
python3 MeteoPortinatx.pyz zone fetch mi-zona.json --output mi-zona.zip
python3 MeteoPortinatx.pyz zone report --pack mi-zona.zip --output mi-zona.html</pre>
<p>Para radar, añade <code>radar</code> a los módulos. Para avisos y observaciones, configura países, áreas y estaciones en el perfil según la guía. Los perfiles interiores excluyen el mar. Un módulo descargado puede contener huecos o datos antiguos: consulta cobertura y fechas.</p><p>Los informes HTML y los paquetes se consultan sin conexión. La evaluación forense se ejecuta localmente con pronósticos archivados antes del episodio y medidas revisadas; no sube tus observaciones a esta web.</p></body></html>''',encoding='utf-8')
        (zones/'manifest.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
        # Everything has passed before any regional content reaches the upload tree.
        zones.replace(target/'zones')
        try:
            downloads.replace(target/'downloads')
        except BaseException:
            shutil.rmtree(target/'zones')
            raise
        index=target/'index.html'
        index.write_text(index.read_text(encoding='utf-8').replace('id="shared-zones" hidden','id="shared-zones"'),encoding='utf-8')
        return summary


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target',type=Path,default=ROOT/'site')
    args=parser.parse_args()
    try:
        result=stage_zones(args.target)
        print(json.dumps(result,indent=2))
        if os.environ.get('GITHUB_STEP_SUMMARY'):
            with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf-8') as handle:
                handle.write(step_summary(result))
        if result and all(item['status']=='UNKNOWN' for item in result.values()):
            # Fail open, alert loudly: the cores stay published, but a run with no
            # regional zone at all must not look like a normal green deploy.
            print('::error title=All regional zones unknown::'+annotation('ninguna zona regional tiene previsión en esta edición; los observatorios principales se publican igualmente'),flush=True)
        for name,item in result.items():
            if item['status']=='UNKNOWN':
                print('::warning title=Regional zone published as unknown::'+annotation(name+': '+'; '.join(m['point']+' '+reason_text(m) for m in item['missing_forecast'])),flush=True)
    except (ValueError,OSError,TypeError) as exc:
        # GitHub's public run view exposes annotations even when logs require login.
        message=annotation(exc)
        print('::error title=Regional acquisition failed::'+message,flush=True)
        raise SystemExit(1)
