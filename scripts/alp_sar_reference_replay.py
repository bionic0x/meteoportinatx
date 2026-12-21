"""Prepare immutable ALP reference graphs from hash-pinned dual-pol templates."""
import argparse
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

TEMPLATES = {
    'RD': '0d8811bc65eb35b0659150aae37c6e20ab30ab54284ccf2b772df83e33749f86',
    'RTC': 'e0217e0d120b8eb3104dc739a743b4e45b414de6e7d2a150fe84fa6831fe86ff',
}
AOI = 'POLYGON ((1.40 42.24, 2.15 42.24, 2.15 42.68, 1.40 42.68, 1.40 42.24))'
ARCHIVE_SHA = '5b5b99f038996044f5b752b0d8e03bef42dedaf466f02c06fa97bf11d2ae2025'


def prepare(templates, out):
    templates, out = Path(templates), Path(out)
    graphs = {}
    for kind, expected in TEMPLATES.items():
        raw = (templates / ('dual_'+kind+'.xml')).read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError('Template identity mismatch: '+kind)
        root = ET.fromstring(raw)
        nodes = root.findall('node')
        ops = [n.findtext('operator') for n in nodes]
        required = ['Read','Apply-Orbit-File','ThermalNoiseRemoval','Calibration']
        if kind == 'RTC':
            required.append('Terrain-Flattening')
        required += ['Terrain-Correction','Subset','Write']
        if ops != required:
            raise ValueError('Unexpected processing sequence')
        tc = next(n for n in nodes if n.findtext('operator')=='Terrain-Correction')
        for name in ('saveDEM','saveLocalIncidenceAngle','saveLayoverShadowMask','alignToStandardGrid'):
            if tc.findtext('parameters/'+name)!='true':
                raise ValueError('Missing terrain output: '+name)
        if tc.findtext('parameters/applyRadiometricNormalization')!='false':
            raise ValueError('Unexpected normalization')
        tc.find('parameters/pixelSpacingInMeter').text = '20'
        sub = next(n for n in nodes if n.findtext('operator')=='Subset')
        sub.find('parameters/geoRegion').text = AOI
        root.set('id','MeteoPortinatx-ALP-REF-01-'+kind+'-20m')
        ET.indent(root)
        graphs[kind] = ET.tostring(root, encoding='utf-8', xml_declaration=True)
    out.mkdir(parents=True, exist_ok=False)
    for kind, raw in graphs.items():
        (out / ('ALP_REF_01_'+kind+'.xml')).write_bytes(raw)
    receipt = {'schema':'alp-sar-reference-graph-v1','source_archive_sha256':ARCHIVE_SHA,
               'template_sha256':TEMPLATES,'graph_sha256':{k:hashlib.sha256(v).hexdigest() for k,v in graphs.items()},
               'aoi_wkt':AOI,'spacing_m':20,'horizontal_crs':'EPSG:32631',
               'datum_verified':False,'snap_replay_verified':False,'operational':False,'ledger_eligible':False}
    (out/'graph_receipt.json').write_text(json.dumps(receipt,indent=2,allow_nan=False))
    return receipt


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--templates',required=True,type=Path)
    p.add_argument('--out',required=True,type=Path)
    a = p.parse_args()
    print(json.dumps(prepare(a.templates,a.out),indent=2))
