#!/usr/bin/env python3
"""GEO-07: prepara (y solo con orden expresa ejecuta) las peticiones al CDS para ERA5 y CERRA.

Por defecto **no descarga nada** (`plan`): escribe un manifiesto JSON con una petición por mes, dataset y
nivel, para revisarlo antes de gastar cupo. `run` descarga con `cdsapi` **solo** si:
- el paquete `cdsapi` está instalado;
- las credenciales están fuera del repositorio (`~/.cdsapirc` o las variables `CDSAPI_URL` y `CDSAPI_KEY`
  que define el titular). Este script nunca lee, imprime ni escribe la clave: se la deja a `cdsapi`;
- el titular ha aceptado en la web del CDS la licencia de cada dataset (requisito del propio CDS).

    python scripts/geo07_cds.py plan --out geo07_cds_plan.json [--desde 2015 --hasta 2025] [--datasets era5-pl,era5-sl,cerra-pl]
    python scripts/geo07_cds.py run  --plan geo07_cds_plan.json --dest /ruta/fuera/del/repo [--max N]

Las descargas van fuera del repositorio. Nunca sobrescribe un fichero existente: se reanuda donde se quedó.
Usos (protocolo GEO-07 §6 y §12): clasificación sinóptica (ERA5 700 hPa), perfiles para Fr/N/U⊥ en 2015–2020,
CAPE e IVT. CERRA solo sirve de contraste del método y de su sensibilidad espacial, no como observación.
"""
import argparse
import calendar
import json
import os
import sys
from pathlib import Path

# Caja de GEO-07 (Andorra, Ariège sur, Cerdanya, Capcir y Cadí), con margen. CDS: [N, W, S, E].
AREA = [43.05, 1.20, 42.15, 2.60]
LEVELS = ["500", "600", "700", "850", "925"]
HOURS = [f"{h:02d}:00" for h in range(24)]
CERRA_HOURS = [f"{h:02d}:00" for h in range(0, 24, 3)]

DATASETS = {
    "era5-pl": {
        "dataset": "reanalysis-era5-pressure-levels",
        "base": {"product_type": ["reanalysis"], "pressure_level": LEVELS, "time": HOURS,
                 "variable": ["geopotential", "temperature", "relative_humidity", "specific_humidity",
                              "u_component_of_wind", "v_component_of_wind", "vertical_velocity"]},
        "uso": "Régimen a 700 hPa; perfiles para Fr, N y U⊥; velocidad vertical",
    },
    "era5-sl": {
        "dataset": "reanalysis-era5-single-levels",
        "base": {"product_type": ["reanalysis"], "time": HOURS,
                 "variable": ["convective_available_potential_energy", "surface_pressure", "2m_temperature",
                              "2m_dewpoint_temperature", "10m_u_component_of_wind", "10m_v_component_of_wind",
                              "vertical_integral_of_eastward_water_vapour_flux",
                              "vertical_integral_of_northward_water_vapour_flux"]},
        "uso": "CAPE (régimen convectivo), IVT, presión en superficie",
    },
    "cerra-pl": {
        "dataset": "reanalysis-cerra-pressure-levels",
        "base": {"data_type": ["reanalysis"], "product_type": ["analysis"], "pressure_level": LEVELS,
                 "time": CERRA_HOURS,
                 "variable": ["geopotential", "temperature", "relative_humidity",
                              "u_component_of_wind", "v_component_of_wind"]},
        "uso": "Contraste del método de clasificación y de su sensibilidad espacial (no es observación)",
        "sin_area": True,     # CERRA se sirve en su malla europea completa; el recorte se hace después
    },
}


def plan(start, end, keys):
    reqs = []
    for key in keys:
        spec = DATASETS[key]
        for year in range(start, end + 1):
            for month in range(1, 13):
                days = [f"{d:02d}" for d in range(1, calendar.monthrange(year, month)[1] + 1)]
                req = {**spec["base"], "year": [str(year)], "month": [f"{month:02d}"], "day": days,
                       "data_format": "netcdf", "download_format": "unarchived"}
                if not spec.get("sin_area"):
                    req["area"] = AREA
                reqs.append({"id": f"{key}-{year}-{month:02d}", "dataset": spec["dataset"], "uso": spec["uso"],
                             "fichero": f"{key}/{year}/{key}-{year}-{month:02d}.nc", "request": req})
    return {"version": 1, "area_N_W_S_E": AREA, "desde": start, "hasta": end, "peticiones": reqs,
            "nota": "Plan sin ejecutar. Requiere clave CDS del titular y licencias aceptadas en la web del CDS."}


def credentials_present():
    """Solo comprueba que existen; no las lee."""
    return (Path.home() / ".cdsapirc").is_file() or bool(os.environ.get("CDSAPI_KEY"))


def run(plan_doc, dest, max_n=None, client=None):
    dest = Path(dest).resolve()
    repo = Path(__file__).resolve().parents[1]
    if dest == repo or repo in dest.parents:
        raise SystemExit("el destino debe estar fuera del repositorio")
    if client is None:
        if not credentials_present():
            raise SystemExit("sin credenciales del CDS (~/.cdsapirc o CDSAPI_KEY); no se descarga nada")
        try:
            import cdsapi  # noqa: PLC0415
        except ImportError:
            raise SystemExit("falta el paquete cdsapi (pip install cdsapi)") from None
        client = cdsapi.Client(quiet=True)
    done, skipped = [], []
    for r in plan_doc["peticiones"]:
        out = dest / r["fichero"]
        if out.exists():
            skipped.append(r["id"])
            continue
        if max_n is not None and len(done) >= max_n:
            break
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".part")
        client.retrieve(r["dataset"], r["request"], str(tmp))
        tmp.rename(out)
        done.append(r["id"])
    return {"descargadas": done, "ya_existian": skipped}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--desde", type=int, default=2015)
    p.add_argument("--hasta", type=int, default=2025)
    p.add_argument("--datasets", default="era5-pl,era5-sl,cerra-pl")
    r = sub.add_parser("run")
    r.add_argument("--plan", type=Path, required=True)
    r.add_argument("--dest", type=Path, required=True)
    r.add_argument("--max", type=int, default=None)
    a = ap.parse_args(argv)
    if a.cmd == "plan":
        keys = [k for k in a.datasets.split(",") if k]
        unknown = [k for k in keys if k not in DATASETS]
        if unknown:
            raise SystemExit("datasets desconocidos: " + ", ".join(unknown))
        doc = plan(a.desde, a.hasta, keys)
        a.out.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{len(doc['peticiones'])} peticiones planificadas en {a.out} (nada descargado)")
        return 0
    res = run(json.loads(a.plan.read_text(encoding="utf-8")), a.dest, a.max)
    print(f"{len(res['descargadas'])} descargadas; {len(res['ya_existian'])} ya existían")
    return 0


if __name__ == "__main__":
    sys.exit(main())
