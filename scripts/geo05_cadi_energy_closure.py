#!/usr/bin/env python3
"""Frozen Cadí 9 November conditional closure; no actual melt or measured flux claim."""
import argparse
import hashlib
import json
import math
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

FILES = {
    'core': ('geo05-xema-november-warm-screen-50493768033.zip', '3335cec84f118bd45cd8fd5483fa16bc1fcdd615f4c4e2f3b5c6becaefb14ce9'),
    'energy': ('geo05-cadi-energy-audit-50494649649.zip', 'cb26776263075ebd9aa63b7dfbb3dc7c905df31f2052ae1a83aa41d7dc4de28e'),
    'wind': ('geo05-cadi-wind-pressure-50495156008.zip', 'ef60c7cea5d1cf758353a14b3e87d504d223275c98d7ac76ef56e0a5d09eb171'),
}
START = datetime(2026, 11, 9)
LABELS = [START + timedelta(minutes=30*i) for i in range(24)]
INTERVAL = ['2026-11-09T00:00:00Z', '2026-11-09T12:00:00Z']
SIGMA = 5.670374419e-8
SECONDS = 43200


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def paired(rows, codes):
    out = {}
    for r in rows:
        t = datetime.fromisoformat(r['data_lectura'])
        k = str(r['codi_variable'])
        if t not in LABELS or k not in codes:
            continue
        key = (t, k)
        if key in out or r['codi_estacio'] != 'Z9' or r['codi_base'] != 'SH' or r['codi_estat'] != 'V':
            raise ValueError('Invalid or duplicate observation')
        v = float(r['valor_lectura'])
        if not math.isfinite(v):
            raise ValueError('Nonfinite observation')
        out[key] = v
    if len(out) != len(LABELS)*len(codes):
        raise ValueError('Incomplete paired observation support')
    return out


def flux(t,rh,u,p,c):
    if not all(math.isfinite(x) for x in (t,rh,u,p,c)) or not -50<t<50 or not 0<rh<=100 or not 0<=u<=100 or not 700<=p<=900 or not 0<c<=.01:
        raise ValueError('Invalid bulk state')
    pa=p*100
    ea=611.2*math.exp(17.67*t/(t+243.5))*rh/100
    es=611.2
    rho=(pa-ea)/(287.05*(t+273.15))+ea/(461.5*(t+273.15))
    def q(e):
        return .622*e/(pa-.378*e)
    mass=rho*c*u*(q(ea)-q(es))
    return rho*1005*c*u*t,2500000*mass


def residual(demand, turbulent, ground=0.):
    q=demand-turbulent-ground*SECONDS
    return {'unresolved_net_energy_j_m2':q,'unresolved_mean_w_m2':q/SECONDS,
            'required_lw_down_w_m2_if_other_terms_zero':SIGMA*273.15**4+q/(SECONDS*.99)}


def run(root):
    z={}
    try:
        for k,(n,s) in FILES.items():
            p=root/n
            if p.stat().st_size>8*1024*1024 or digest(p.read_bytes())!=s:
                raise ValueError('Archive identity mismatch '+k)
            z[k]=zipfile.ZipFile(p)
            if sum(i.file_size for i in z[k].infolist())>16*1024*1024 or z[k].testzip() is not None:
                raise ValueError('Archive CRC or size mismatch')
        r=json.loads(z['core'].read('receipt.json'))
        w=json.loads(z['wind'].read('receipt.json'))
        e=json.loads(z['energy'].read('energy-audit.json'))
        if w['source_sha256']!=FILES['core'][1] or e['source_sha256']!=FILES['core'][1] or w['interval_utc']!=INTERVAL or e['interval_utc']!=INTERVAL or w['operational'] or e['operational']:
            raise ValueError('Provenance mismatch')
        for source,receipt in (('core',r),('wind',w)):
            if digest(z[source].read('variables.json'))!=receipt['metadata_sha256']:
                raise ValueError('Metadata mismatch')
        for station,item in r['stations'].items():
            for chunk in item['chunks']:
                if digest(z['core'].read(chunk['file']))!=chunk['sha256']:
                    raise ValueError('Core member mismatch')
        for station,item in w['stations'].items():
            if digest(z['wind'].read(station+'.json'))!=item['sha256']:
                raise ValueError('Wind member mismatch')
        core=paired(json.loads(z['core'].read('Z9-20261101.json')),('32','33'))
        wind=paired(json.loads(z['wind'].read('Z9.json')),('30',))
        wa=w['stations']['Z9']['analysis']
        if wa['paired_wind_thermodynamic_intervals']!=24 or wa['pressure_reference_verified'] or wa['fields']['34']['known']!=0 or wa['fields']['59']['known']!=0:
            raise ValueError('Unexpected observation availability')
        scenarios={}
        comparisons={}
        for p in (750,800,850):
            for c in (.001,.002,.004):
                k=f'p={p};c={c:g}'
                fs=[flux(core[t,'32'],core[t,'33'],wind[t,'30'],p,c) for t in LABELS]
                h=sum(v[0] for v in fs)*1800
                le=sum(v[1] for v in fs)*1800
                total=h+le
                reported=wa['scenarios'][k]['integrated_H_plus_LE_j_m2']
                if abs(total-reported)>1e-5:
                    raise ValueError('Independent turbulent replay mismatch')
                comparisons[k]={'H_j_m2':h,'LE_j_m2':le,'H_plus_LE_j_m2':total,'receipt_difference_j_m2':total-reported}
                for rho in (100,200,300,400):
                    for alpha in (.5,.8,.9):
                        key=f'rho={rho};alpha={alpha:g};t0=0'
                        d=e['scenarios'][key]
                        net=d['required_net_nonshortwave_j_m2']
                        scenarios[f'{key};{k}']={'assumed_swe_mm':d['initial_swe_mm_assumed'],'absorbed_SW_j_m2':d['absorbed_shortwave_j_m2'],
                            'fusion_demand_j_m2':d['fusion_energy_j_m2'],'H_plus_LE_j_m2':total,
                            'ground_sensitivities':{str(g):residual(net,total,g) for g in (-10,0,10)}}
        return {'schema':'geo05-cadi-conditional-closure/1','operational':False,'interval_utc':INTERVAL,'source_sha256':{k:v[1] for k,v in FILES.items()},
                'paired_intervals':24,'pressure_reference_verified':False,'net_radiation_observed':None,'actual_melt':None,'actual_runoff':None,
                'comparisons':comparisons,'scenarios':scenarios,
                'limitations':['Wet surface at 0 C, initial snow at 0 C, no cold-content trajectory.','Assumed full melt of initial mass, not observed SWE or melt.','Neutral bulk coefficients and prescribed pressure; H/LE are modeled from observations, not measured fluxes.','Unresolved energy is conditional demand, not measured LW or ground flux. Required LW assumes emissivity 0.99 and no other unresolved terms.','No mass correction for vapor or snow redistribution in this algebraic comparison. Not an enthalpy trajectory.']}
    finally:
        for a in z.values():
            a.close()


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    d=run(a.root)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'scenarios':len(d['scenarios']),'max_replay_difference_j_m2':max(abs(v['receipt_difference_j_m2']) for v in d['comparisons'].values()),'reference':d['scenarios']['rho=200;alpha=0.8;t0=0;p=800;c=0.002']}))
