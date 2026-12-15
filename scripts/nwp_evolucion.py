#!/usr/bin/env python3
"""NWP-EVO: evolución de las predicciones entre pasadas (multinivel, multivariable, vectorial, multidimensional).

    python scripts/nwp_evolucion.py analiza --root DIR [--pista perfiles] [--modelo M] [--paso-h 6]
                                            [--out informe.json] [--md informe.md]

Lee las capturas congeladas de NWP-05 (`scripts/nwp_capture.py`, `DIR/<pista>/<modelo>/AAAA/MM/DD/HHMMZ.json.gz`)
y, para cada **punto × variable × nivel × hora válida**, ordena las pasadas por su inicialización verificada y mide
cómo ha ido cambiando la previsión del mismo instante (el «dprog/dt» de los predictores):

- **Multidimensional:** el tensor es pasada × plazo × nivel × variable × punto × miembro × modelo.
- **Multinivel:** superficie y niveles de presión (1000–500 hPa) de la pista `perfiles`. Un nivel cuya altura
  geopotencial queda por debajo de la superficie del modelo es extrapolado por el proveedor y se descarta (UNKNOWN).
  Derivados de columna por miembro: **isocero** (altura de 0 °C, interpolada en altura geopotencial y anclada en la
  T a 2 m sobre la superficie del modelo; la columna helada es un valor censurado y no entra en medias),
  **fracción de columna helada**, **capa cálida en altura** (riesgo de lluvia engelante) y **gradiente térmico
  850–500 hPa** (°C/km, estabilidad). Un nivel sin altura geopotencial para comprobarlo es UNKNOWN.
- **Multivariable:** T, Td, HR, Tw (derivada en la captura), presión a nivel del mar, precipitación y nieve
  (acumuladas por día UTC con la convención de NWP-SOMBRA), racha, altura geopotencial.
- **Vectorial:** el viento se trata como vector (u, v) en m/s, no como dos escalares: la media del conjunto es la
  media vectorial, la dispersión es la distancia cuadrática media al vector medio y la revisión entre pasadas es
  el módulo del vector diferencia, con el giro de dirección cuando ambos vientos superan 1 m/s.

Métricas por serie (pasadas ordenadas): revisiones sucesivas, cambio neto, variación total, **consistencia**
(|neto| / variación total: 1 = deriva monótona, 0 = vaivén puro), fracción de **cambios de signo** (Zsótér,
Buizza y Richardson 2009, «jumpiness»), pendiente por 24 h, evolución de la **dispersión** (converge/diverge) y
último salto frente a la dispersión previa. Clasificación: INSUFICIENTE (<3 pasadas), ESTABLE, DERIVA, OSCILA o MIXTA.

**¿Se puede predecir la siguiente revisión?** En un sistema bien calibrado, las previsiones sucesivas del mismo
instante forman una martingala: la siguiente revisión no es predecible y la última pasada es la mejor estimación.
Por eso no se extrapola la deriva ni se da una «revisión esperada». Se contrasta, por pista × modelo × variable ×
nivel, si las revisiones son predecibles: **autocorrelación** de revisiones consecutivas y **sesgo** (media
distinta de cero). El tamaño efectivo es el número de pasadas distintas, sin multiplicar por puntos ni horas,
que comparten el error de su pasada, y el nivel global se reparte entre todas las pruebas (Bonferroni).

Multimodelo: con la última pasada de cada modelo, dispersión entre modelos y acuerdo en el sentido del cambio
neto (CONSENSO / DISCREPANCIA / UNKNOWN).

Reglas: solo lectura del archivo; capturas sin ciclo verificado se excluyen y se declaran; un dato ausente es
UNKNOWN, nunca 0; nada de esto entra en el motor, en la web, en los pesos ni en los avisos. Proyecto experimental:
no sustituye a AEMET, Meteocat, SMA ni Météo-France.
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import nwp_capture as cap  # noqa: E402

UTC = timezone.utc
VERSION = "nwp-evolucion/0.1"
AVISO = ("Diagnóstico experimental de la evolución entre pasadas de modelos numéricos. No es un aviso oficial ni "
         "sustituye a AEMET, Meteocat, SMA ni Météo-France. Un dato ausente es UNKNOWN, no cero.")
NIVELES = cap.PERFIL_NIVELES

# variable canónica → (unidad de salida, umbral de cambio relevante, tipo)
# tipo: "escalar" | "vector" | "acumulado"
VARIABLES = {
    "t": ("°C", 1.0, "escalar"), "td": ("°C", 1.0, "escalar"), "tw": ("°C", 0.5, "escalar"),
    "hr": ("%", 10.0, "escalar"), "pmsl": ("hPa", 2.0, "escalar"), "z": ("m", 20.0, "escalar"),
    "racha": ("m/s", 4.0, "escalar"), "viento": ("m/s", 3.0, "vector"),
    "precip": ("mm/día", 3.0, "acumulado"), "nieve": ("cm/día", 3.0, "acumulado"),
    "isocero": ("m", 150.0, "escalar"), "gamma_850_500": ("°C/km", 0.5, "escalar"),
    "columna_helada": ("fracción de miembros", 0.25, "escalar"), "capa_calida": ("fracción de miembros", 0.25, "escalar"),
}
SUPERFICIE = {"t": "temperature_2m", "td": "dew_point_2m", "hr": "relative_humidity_2m", "pmsl": "pressure_msl",
              "precip": "precipitation", "nieve": "snowfall", "racha": "wind_gusts_10m"}
NIVEL_VAR = {"t": "temperature", "hr": "relative_humidity", "z": "geopotential_height"}
N_EF_MIN = 5  # ternas de pasadas distintas mínimas para dar un veredicto sobre la martingala
ALFA = 0.05   # nivel global; se reparte entre todas las pruebas (Bonferroni)
UNIDAD_ESPERADA = {"t": "°C", "td": "°C", "hr": "%", "pmsl": "hPa", "precip": "mm", "nieve": "cm", "z": "m"}
VELOCIDAD = {"m/s": 1.0, "ms": 1.0, "km/h": 1 / 3.6, "kmh": 1 / 3.6, "kn": 0.514444, "mph": 0.44704}


# ───────────────────────────── lectura ─────────────────────────────

def _dt(s: str) -> datetime:
    # Python 3.10 no acepta el sufijo «Z» en fromisoformat (lo hace desde 3.11)
    d = datetime.fromisoformat(s[:-1] + "+00:00" if s.endswith("Z") else s)
    return d.replace(tzinfo=UTC) if d.tzinfo is None else d.astimezone(UTC)


def carga(root, pista=None, modelo=None):
    """Capturas con ciclo verificado. Devuelve (registros, excluidos). No modifica nada."""
    root = Path(root)
    regs, excl = [], []
    for f in sorted(root.glob("*/*/**/*.json.gz")):
        rel = f.relative_to(root).as_posix()
        partes = rel.split("/")
        if partes[0] == "indice" or (pista and partes[0] != pista) or (modelo and partes[1] != modelo):
            continue
        if "sin-ciclo" in partes:
            excl.append({"ruta": rel, "motivo": "sin ciclo verificado (la hora de descarga no es un ciclo)"})
            continue
        try:
            rec = json.loads(gzip.decompress(f.read_bytes()))
        except (OSError, ValueError) as e:
            excl.append({"ruta": rel, "motivo": f"ilegible: {type(e).__name__}"})
            continue
        t = rec.get("tiempos") or {}
        if t.get("inicializacion_estado") != "OK" or not t.get("inicializacion_utc"):
            excl.append({"ruta": rel, "motivo": "ciclo no verificado"})
            continue
        regs.append(rec)
    return regs, excl


def _unidad_ok(rec, var, esperada):
    """Unidad declarada por el proveedor. Si la declara y no es la esperada, la variable se descarta (UNKNOWN)."""
    u = (rec.get("unidades") or {}).get(var)
    return esperada is None or u is None or str(u).replace(" ", "") == esperada


def _factor_velocidad(rec, var):
    u = (rec.get("unidades") or {}).get(var)
    return VELOCIDAD.get(str(u).replace(" ", "").lower()) if u is not None else None


def _vec(s, d):
    """Viento meteorológico (de dónde sopla) → componentes (u, v) hacia donde va."""
    if s is None or d is None:
        return None
    r = math.radians(d)
    return (-s * math.sin(r), -s * math.cos(r))


def _serie(h, var, modelo):
    return cap._series(h, var, modelo)


def extrae(rec):
    """{(punto, variable, nivel): {"horas": [...], "miembros": {mid: [valores]}}} con unidades homogéneas.

    Niveles: "sfc" (superficie), int hPa, o "col" (derivados de columna). Vectores como tuplas (u, v) en m/s.
    """
    modelo = rec["modelo"]
    filas = rec["original"]["json"]
    filas = filas if isinstance(filas, list) else [filas]
    superf = (rec.get("perfil") or {}).get("superficie_modelo_m") or {}
    out = {}
    for p, fila in zip(rec["puntos"], filas):
        pid = p["id"]
        h = fila.get("hourly") or {}
        horas = h.get("time") or []
        n = len(horas)

        def put(var, nivel, miembros):
            miembros = {m: v for m, v in miembros.items() if any(x is not None for x in v)}
            if miembros:
                out[(pid, var, nivel)] = {"horas": horas, "miembros": miembros}

        for var, om in SUPERFICIE.items():
            if not _unidad_ok(rec, om, UNIDAD_ESPERADA.get(var)):
                continue
            s = _serie(h, om, modelo)
            if var == "racha":
                f = _factor_velocidad(rec, om)
                if f is None:
                    continue
                s = {m: [None if x is None else x * f for x in v] for m, v in s.items()}
            put(var, "sfc", s)
        tw = ((rec.get("derivados") or {}).get("tw_c") or {}).get(pid) or {}
        put("tw", "sfc", {int(m): v for m, v in tw.items()})
        f10 = _factor_velocidad(rec, "wind_speed_10m")
        if f10 is not None:
            sp, di = _serie(h, "wind_speed_10m", modelo), _serie(h, "wind_direction_10m", modelo)
            put("viento", "sfc", {m: [_vec(None if a is None else a * f10, b) for a, b in zip(sp[m], di[m])]
                                  for m in sp if m in di})

        sup = superf.get(pid)
        z = {p_: _serie(h, f"geopotential_height_{p_}hPa", modelo) for p_ in NIVELES}

        def valido(p_, m, k):
            """True solo si se puede comprobar: altura geopotencial y superficie del modelo conocidas y el nivel no
            queda por debajo (extrapolado). Sin datos para comprobarlo: UNKNOWN, no se da por bueno."""
            zz = z[p_].get(m)
            return sup is not None and bool(zz) and k < len(zz) and zz[k] is not None and zz[k] >= sup

        for p_ in NIVELES:
            for var, om in NIVEL_VAR.items():
                if not _unidad_ok(rec, f"{om}_{p_}hPa", UNIDAD_ESPERADA.get(var)):
                    continue
                s = _serie(h, f"{om}_{p_}hPa", modelo)
                put(var, p_, {m: [x if x is not None and valido(p_, m, k) else None for k, x in enumerate(v)]
                              for m, v in s.items()})
            fv = _factor_velocidad(rec, f"wind_speed_{p_}hPa")
            if fv is not None:
                sp = _serie(h, f"wind_speed_{p_}hPa", modelo)
                di = _serie(h, f"wind_direction_{p_}hPa", modelo)
                put("viento", p_, {m: [_vec(None if a is None else a * fv, b) if valido(p_, m, k) else None
                                       for k, (a, b) in enumerate(zip(sp[m], di[m]))] for m in sp if m in di})

        # Derivados de columna (solo con niveles: pista de perfiles)
        tniv = {p_: _serie(h, f"temperature_{p_}hPa", modelo) for p_ in NIVELES}
        t2 = _serie(h, "temperature_2m", modelo)
        if any(tniv.values()):
            miembros = set().union(*[set(v) for v in tniv.values()])
            iso, hel, cal, gam = {}, {}, {}, {}
            for m in miembros:
                iso[m], hel[m], cal[m] = [], [], []
                for k in range(n):
                    col = _columna(tniv, z, m, k, valido)
                    t2k = (t2.get(m) or [None] * n)[k]
                    valor, estado = isocero(col, sup, t2k)
                    iso[m].append(valor if estado == "ok" else None)  # censurado o sin techo: no entra en medias
                    hel[m].append(None if estado is None else 1.0 if estado == "helada" else 0.0)
                    cal[m].append(capa_calida(col, sup, t2k))
                gam[m] = [gradiente_850_500(tniv, z, m, k, valido) for k in range(n)]
            put("isocero", "col", iso)
            put("columna_helada", "col", hel)
            put("capa_calida", "col", cal)
            put("gamma_850_500", "col", gam)
    return out


def _columna(tniv, z, m, k, valido):
    col = []
    for p_ in NIVELES:
        t = (tniv[p_].get(m) or [None] * (k + 1))[k]
        zz = (z[p_].get(m) or [None] * (k + 1))[k]
        if t is not None and zz is not None and valido(p_, m, k):
            col.append((zz, t))
    return sorted(col)


def _perfil_desde_superficie(col, superficie_m, t2m):
    if superficie_m is None or t2m is None:
        return []
    return [(superficie_m + 2.0, t2m)] + [c for c in col if c[0] > superficie_m + 2.0]


def isocero(col, superficie_m, t2m):
    """(altura, estado) del primer paso de T>0 a T≤0 subiendo desde T a 2 m sobre la superficie del modelo.

    estado: "ok" (interpolado en altura geopotencial), "helada" (columna ≤ 0 °C ya en superficie: valor censurado,
    se da la superficie solo como referencia), "sobre_techo" (sin paso hasta el nivel más alto), None (sin datos).
    Con capa cálida en altura cuenta el primer paso (el más bajo); la capa cálida se marca aparte.
    """
    pts = _perfil_desde_superficie(col, superficie_m, t2m)
    if len(pts) < 2:
        return None, None
    if pts[0][1] <= 0:
        return round(pts[0][0], 1), "helada"
    for (z0, t0), (z1, t1) in zip(pts, pts[1:]):
        if t0 > 0 >= t1:
            return round(z0 + (z1 - z0) * t0 / (t0 - t1), 1), "ok"
    return None, "sobre_techo"


def capa_calida(col, superficie_m, t2m):
    """1 si hay una capa con T > 0 °C por encima de otra con T ≤ 0 °C (riesgo de lluvia engelante), 0 si no."""
    pts = _perfil_desde_superficie(col, superficie_m, t2m)
    if len(pts) < 2:
        return None
    frio = False
    for _, t in pts:
        if t <= 0:
            frio = True
        elif frio:
            return 1.0
    return 0.0


def gradiente_850_500(tniv, z, m, k, valido):
    try:
        t85, t50 = tniv[850][m][k], tniv[500][m][k]
        z85, z50 = z[850][m][k], z[500][m][k]
    except (KeyError, IndexError, TypeError):
        return None
    if None in (t85, t50, z85, z50) or not valido(850, m, k) or not valido(500, m, k) or z50 <= z85:
        return None
    return round((t85 - t50) / (z50 - z85) * 1000.0, 3)


# ───────────────────────────── agregación temporal ─────────────────────────────

def ventanas(horas, miembros, tipo, paso_h):
    """{clave_valida: (inicio_ventana_dt, {mid: valor})}.

    Instantáneas: solo horas múltiplo de paso_h. Acumulados: suma por día UTC con la hora t como fin del intervalo
    [t−1 h, t) (día D = horas D 01:00 … D+1 00:00); un día incompleto o con huecos es UNKNOWN, no se rellena.
    """
    dts = [_dt(x) for x in horas]
    out = {}
    if tipo != "acumulado":
        for k, d in enumerate(dts):
            if d.hour % paso_h == 0 and d.minute == 0:
                vals = {m: v[k] for m, v in miembros.items() if k < len(v) and v[k] is not None}
                if vals:
                    out[d.isoformat().replace("+00:00", "Z")] = (d, vals)
        return out
    cubos = defaultdict(lambda: defaultdict(list))
    for k, d in enumerate(dts):
        dia = (d - timedelta(hours=1)).date()
        for m, v in miembros.items():
            cubos[dia][m].append(v[k] if k < len(v) else None)
    for dia, porm in cubos.items():
        vals = {m: round(sum(xs), 2) for m, xs in porm.items() if len(xs) == 24 and None not in xs}
        if vals:
            ini = datetime(dia.year, dia.month, dia.day, tzinfo=UTC)
            out[dia.isoformat()] = (ini, vals)
    return out


# ───────────────────────────── estadística ─────────────────────────────

def _cuantil(xs, q):
    xs = sorted(xs)
    if len(xs) == 1:
        return xs[0]
    i = q * (len(xs) - 1)
    lo = int(math.floor(i))
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (i - lo)


def resume_conjunto(vals, tipo):
    """Estadística del conjunto para un instante. Determinista (1 miembro): dispersión None (UNKNOWN)."""
    v = list(vals.values())
    n = len(v)
    if tipo == "vector":
        mu = (sum(a for a, _ in v) / n, sum(b for _, b in v) / n)
        # misma convención muestral (n − 1) que la desviación típica de los escalares
        disp = math.sqrt(sum((a - mu[0]) ** 2 + (b - mu[1]) ** 2 for a, b in v) / (n - 1)) if n > 1 else None
        vel = math.hypot(*mu)
        dir_ = (math.degrees(math.atan2(-mu[0], -mu[1])) % 360) if vel > 0 else None
        return {"n": n, "u": round(mu[0], 2), "v": round(mu[1], 2), "velocidad": round(vel, 2),
                "direccion": None if dir_ is None else round(dir_, 1),
                "dispersion": None if disp is None else round(disp, 2)}
    mu = statistics.fmean(v)
    return {"n": n, "media": round(mu, 3),
            "dispersion": round(statistics.stdev(v), 3) if n > 1 else None,
            "p10": round(_cuantil(v, 0.1), 3) if n > 1 else None,
            "p90": round(_cuantil(v, 0.9), 3) if n > 1 else None}


def _pendiente(xs, ys):
    if len(xs) < 2:
        return None
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    return None if sxx == 0 else sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx


def _giro(d0, d1):
    if d0 is None or d1 is None:
        return None
    return round((d1 - d0 + 180.0) % 360.0 - 180.0, 1)


def evoluciona(pasadas, tipo, umbral):
    """Métricas de evolución de una serie de pasadas ordenadas por ciclo (cada una con su resumen de conjunto)."""
    n = len(pasadas)
    res = {"n_pasadas": n}
    if n < 2:
        res["clasificacion"] = "INSUFICIENTE"
        return res
    dias = [(_dt(p["ciclo"]) - _dt(pasadas[0]["ciclo"])).total_seconds() / 86400 for p in pasadas]
    if tipo == "vector":
        us, vs = [p["u"] for p in pasadas], [p["v"] for p in pasadas]
        revs = [math.hypot(us[i + 1] - us[i], vs[i + 1] - vs[i]) for i in range(n - 1)]
        comp = list(zip([us[i + 1] - us[i] for i in range(n - 1)], [vs[i + 1] - vs[i] for i in range(n - 1)]))
        neto = math.hypot(us[-1] - us[0], vs[-1] - vs[0])
        su, sv = _pendiente(dias, us), _pendiente(dias, vs)
        pend = None if su is None else math.hypot(su, sv)
        giros = [_giro(a["direccion"], b["direccion"]) if a["velocidad"] >= 1 and b["velocidad"] >= 1 else None
                 for a, b in zip(pasadas, pasadas[1:])]
        res["giro_neto_grados"] = (_giro(pasadas[0]["direccion"], pasadas[-1]["direccion"])
                                   if pasadas[0]["velocidad"] >= 1 and pasadas[-1]["velocidad"] >= 1 else None)
        res["giros_grados"] = giros
        # cambios de signo: proyección de cada revisión sobre la anterior
        signos = [comp[i][0] * comp[i + 1][0] + comp[i][1] * comp[i + 1][1] for i in range(len(comp) - 1)
                  if revs[i] > umbral * 0.25 and revs[i + 1] > umbral * 0.25]
        res["revisiones"] = [round(r, 2) for r in revs]
        res["revisiones_uv"] = [[round(a, 2), round(b, 2)] for a, b in comp]
    else:
        ms = [p["media"] for p in pasadas]
        revs = [ms[i + 1] - ms[i] for i in range(n - 1)]
        neto = ms[-1] - ms[0]
        pend = _pendiente(dias, ms)
        signos = [revs[i] * revs[i + 1] for i in range(len(revs) - 1)
                  if abs(revs[i]) > umbral * 0.25 and abs(revs[i + 1]) > umbral * 0.25]
        res["revisiones"] = [round(r, 3) for r in revs]
    total = sum(abs(r) for r in revs)
    res["neto"] = round(neto, 3)
    res["variacion_total"] = round(total, 3)
    res["consistencia"] = round(abs(neto) / total, 3) if total > 0 else None  # sin cambios: no definida
    res["cambios_signo"] = round(sum(1 for s in signos if s < 0) / len(signos), 3) if signos else None
    res["pendiente_24h"] = None if pend is None else round(pend, 3)
    disp = [p.get("dispersion") for p in pasadas]
    d_ok = [(x, d) for x, d in zip(dias, disp) if d is not None]
    if len(d_ok) >= 2:
        d0, d1 = d_ok[0][1], d_ok[-1][1]
        res["dispersion_inicial"], res["dispersion_final"] = d0, d1
        res["dispersion_pendiente_24h"] = round(_pendiente([x for x, _ in d_ok], [d for _, d in d_ok]) or 0, 3)
        res["dispersion_tendencia"] = ("converge" if d1 < 0.8 * d0 else "diverge" if d1 > 1.2 * d0 else "estable")
    else:
        res["dispersion_tendencia"] = "UNKNOWN"
    prev = pasadas[-2].get("dispersion")
    ultimo = abs(revs[-1])
    res["ultimo_salto_sobre_dispersion"] = round(ultimo / prev, 2) if prev else None
    if n < 3:
        res["clasificacion"] = "INSUFICIENTE"
    elif total < umbral:
        res["clasificacion"] = "ESTABLE"
    elif res["consistencia"] >= 0.7 and abs(neto) >= umbral:
        res["clasificacion"] = "DERIVA"
    elif res["cambios_signo"] is not None and res["cambios_signo"] >= 0.5 and res["consistencia"] < 0.4:
        res["clasificacion"] = "OSCILA"
    else:
        res["clasificacion"] = "MIXTA"
    if tipo != "vector" and res["clasificacion"] == "DERIVA":
        res["sentido"] = "al alza" if neto > 0 else "a la baja"
    return res


def correlacion(pares):
    if len(pares) < 3:
        return None
    xs, ys = [a for a, _ in pares], [b for _, b in pares]
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if sx == 0 or sy == 0:
        return None
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy)


def _sesgo(xs):
    """(media, t) de las revisiones. Desviación nula con media no nula: t infinito (deriva perfecta)."""
    if len(xs) < 2:
        return None, None
    mu, sd = statistics.fmean(xs), statistics.stdev(xs)
    return mu, (math.inf if mu else 0.0) if sd == 0 else mu / (sd / math.sqrt(len(xs)))


def martingala(series):
    """¿Son predecibles las revisiones? Por pista × modelo × variable × nivel, dos contrastes:

    - autocorrelación r de revisiones consecutivas (persistencia o vaivén);
    - sesgo: media de las revisiones distinta de cero (las pasadas se corrigen siempre en el mismo sentido).

    Todos los puntos y horas válidas de una misma pasada comparten su error sinóptico: no son muestras
    independientes. El tamaño efectivo es el número de ternas (autocorrelación) o pares (sesgo) de pasadas
    distintas, sin multiplicar por puntos ni horas. Para el sesgo se promedian primero las revisiones de cada par
    de pasadas. El nivel global ALFA se reparte entre todas las pruebas (Bonferroni). No detectar nada no demuestra
    que sea una martingala: solo que no hay evidencia en contra con esta muestra.
    """
    pares, ternas, revs = defaultdict(list), defaultdict(set), defaultdict(lambda: defaultdict(list))
    for s in series:
        ev = s["evolucion"]
        clave = (s["pista"], s["modelo"], s["variable"], s["nivel"])
        ciclos_ = [p["ciclo"] for p in s["pasadas"]]
        vec = VARIABLES[s["variable"]][2] == "vector"
        r = (ev.get("revisiones_uv") or []) if vec else (ev.get("revisiones") or [])
        for i, x in enumerate(r):
            comps = x if vec else [x]
            for c, val in enumerate(comps):
                revs[clave][(c, ciclos_[i], ciclos_[i + 1])].append(val)
        for i, (a, b) in enumerate(zip(r, r[1:])):
            pares[clave].extend(zip(a, b) if vec else [(a, b)])
            ternas[clave].add(tuple(ciclos_[i:i + 3]))
    claves = sorted(set(pares) | set(revs), key=lambda k: tuple(map(str, k)))
    calc = {}
    for clave in claves:
        n_ef = len(ternas[clave])
        r = correlacion(pares[clave]) if n_ef >= N_EF_MIN else None
        por_comp = defaultdict(list)
        for (c, _, _), vals in revs[clave].items():
            por_comp[c].append(statistics.fmean(vals))
        n_par = min((len(v) for v in por_comp.values()), default=0)
        sesgos = [_sesgo(v) for v in por_comp.values()] if n_par >= N_EF_MIN else []
        sesgos = [x for x in sesgos if x[1] is not None]
        calc[clave] = (n_ef, r, n_par, max(sesgos, key=lambda x: abs(x[1])) if sesgos else (None, None))
    n_pruebas = sum((c[1] is not None) + (c[3][1] is not None) for c in calc.values())
    z = statistics.NormalDist().inv_cdf(1 - ALFA / (2 * max(n_pruebas, 1)))
    out = {}
    for clave, (n_ef, r, n_par, (mu, t)) in calc.items():
        pista, mod, var, niv = clave
        banda = z / math.sqrt(n_ef) if n_ef else None
        auto = None if r is None else ("persistente" if r > banda else "vaiven" if r < -banda else "no_detectada")
        sesgo = None if t is None else (("al_alza" if mu > 0 else "a_la_baja") if abs(t) > z else "no_detectado")
        partes = []
        if auto == "persistente":
            partes.append("persistente: la siguiente revisión tiende a seguir a la anterior")
        elif auto == "vaiven":
            partes.append("vaivén: la siguiente revisión tiende a deshacer la anterior")
        if sesgo in ("al_alza", "a_la_baja"):
            partes.append("sesgo de revisión " + sesgo.replace("_", " ") + ": las pasadas se corrigen siempre en ese "
                          "sentido")
        if partes:
            veredicto = "; ".join(partes)
        elif auto is None and sesgo is None:
            veredicto = "UNKNOWN (muestra insuficiente)"
        else:
            veredicto = ("sin autocorrelación ni sesgo detectados: compatible con martingala (no lo demuestra); "
                         "la última pasada sigue siendo la referencia")
        out["|".join(map(str, clave))] = {
            "pista": pista, "modelo": mod, "variable": var, "nivel": niv, "n_pares": len(pares[clave]),
            "n_efectivo": n_ef, "r": None if r is None else round(r, 3),
            "banda": None if banda is None else round(banda, 3), "autocorrelacion": auto or "UNKNOWN",
            "n_pares_pasadas": n_par, "sesgo_medio": None if mu is None else round(mu, 3),
            "t_sesgo": None if t is None else (round(t, 2) if math.isfinite(t) else "infinito"),
            "sesgo": sesgo or "UNKNOWN", "umbral_z": round(z, 2), "n_pruebas": n_pruebas,
            "veredicto": veredicto, "significativo": bool(partes)}
    return out


def multimodelo(series):
    """Por punto × variable × nivel × hora válida: dispersión entre modelos (última pasada) y acuerdo del cambio."""
    grupos = defaultdict(list)
    for s in series:
        grupos[(s["punto"], s["variable"], s["nivel"], s["valida"])].append(s)
    out = []
    for (pt, var, niv, val), ss in sorted(grupos.items(), key=lambda kv: tuple(map(str, kv[0]))):
        if len({s["modelo"] for s in ss}) < 2:
            continue
        unidad, umbral, tipo = VARIABLES[var]
        ult = {s["modelo"]: s["pasadas"][-1] for s in ss}
        if tipo == "vector":
            us = [p["u"] for p in ult.values()]
            vs = [p["v"] for p in ult.values()]
            mu = (statistics.fmean(us), statistics.fmean(vs))
            dis = math.sqrt(statistics.fmean([(a - mu[0]) ** 2 + (b - mu[1]) ** 2 for a, b in zip(us, vs)]))
            sentidos = []
        else:
            dis = statistics.pstdev([p["media"] for p in ult.values()])
            sentidos = [math.copysign(1, s["evolucion"]["neto"]) for s in ss
                        if s["evolucion"].get("n_pasadas", 0) >= 3 and abs(s["evolucion"].get("neto", 0)) >= umbral]
        if len(sentidos) >= 2:
            acuerdo = "CONSENSO" if len(set(sentidos)) == 1 else "DISCREPANCIA"
        else:
            acuerdo = "UNKNOWN"
        ciclos_ = {m: p["ciclo"] for m, p in ult.items()}
        out.append({"punto": pt, "variable": var, "nivel": niv, "valida": val, "unidad": unidad,
                    "modelos": sorted(ult), "ciclos": ciclos_, "plazos_h": {m: p["plazo_h"] for m, p in ult.items()},
                    "ciclos_distintos": len(set(ciclos_.values())) > 1,
                    "dispersion_entre_modelos": round(dis, 3), "acuerdo_en_el_cambio": acuerdo})
    return out


# ───────────────────────────── informe ─────────────────────────────

def construye_series(regs, paso_h=6):
    """Ensambla el tensor y calcula la evolución de cada serie (modelo, punto, variable, nivel, hora válida)."""
    tensor = defaultdict(list)  # (modelo, pista, punto, var, nivel, valida) → [(ciclo_dt, resumen)]
    for rec in regs:
        ciclo = _dt(rec["tiempos"]["inicializacion_utc"])
        for (pt, var, niv), d in extrae(rec).items():
            tipo = VARIABLES[var][2]
            for clave, (ini, vals) in ventanas(d["horas"], d["miembros"], tipo, paso_h).items():
                if ini < ciclo:  # la ventana empezó antes del ciclo: no es previsión pura
                    continue
                r = resume_conjunto(vals, tipo)
                r["ciclo"] = ciclo.isoformat().replace("+00:00", "Z")
                r["plazo_h"] = round((ini - ciclo).total_seconds() / 3600, 1)
                tensor[(rec["modelo"], rec["pista"], pt, var, niv, clave)].append((ciclo, r))
    series = []
    for (mod, pista, pt, var, niv, val), lst in sorted(tensor.items(), key=lambda kv: tuple(map(str, kv[0]))):
        lst.sort(key=lambda x: x[0])
        vistos, pasadas = set(), []
        for c, r in lst:
            if c not in vistos:  # un ciclo, una pasada (por construcción no hay duplicados)
                vistos.add(c)
                pasadas.append(r)
        unidad, umbral, tipo = VARIABLES[var]
        series.append({"modelo": mod, "pista": pista, "punto": pt, "variable": var, "nivel": niv, "valida": val,
                       "unidad": unidad, "umbral": umbral, "pasadas": pasadas,
                       "evolucion": evoluciona(pasadas, tipo, umbral)})
    return series


def analiza(root, pista=None, modelo=None, paso_h=6, clock=None):
    regs, excl = carga(root, pista, modelo)
    series = construye_series(regs, paso_h)
    mart = martingala(series)
    cuentas = defaultdict(int)
    for s in series:
        cuentas[s["evolucion"]["clasificacion"]] += 1

    def peso(s):
        ev = s["evolucion"]
        return abs(ev.get("neto") or 0) / s["umbral"] if ev["clasificacion"] in ("DERIVA", "OSCILA", "MIXTA") else 0

    destacadas = [{k: s[k] for k in ("modelo", "punto", "variable", "nivel", "valida", "unidad")} |
                  {k: s["evolucion"].get(k) for k in ("clasificacion", "sentido", "neto", "consistencia",
                                                      "cambios_signo", "dispersion_tendencia")}
                  for s in sorted(series, key=peso, reverse=True) if peso(s) >= 1][:25]
    ciclos = sorted({rec["tiempos"]["inicializacion_utc"] for rec in regs})
    return {
        "version": VERSION, "aviso": AVISO,
        "generado_utc": (clock() if clock else datetime.now(UTC)).isoformat(timespec="seconds"),
        "fuente": {"root": str(root), "pista": pista, "modelo": modelo, "paso_h": paso_h,
                   "capturas_usadas": len(regs), "modelos": sorted({r["modelo"] for r in regs}),
                   "ciclos": ciclos},
        "excluidos": excl,
        "resumen": {"series": len(series), "por_clasificacion": dict(sorted(cuentas.items())),
                    "destacadas": destacadas},
        "martingala": list(mart.values()),
        "multimodelo": multimodelo(series),
        "series": series,
    }


def markdown(inf):
    f = inf["fuente"]
    out = [f"# Evolución de las predicciones entre pasadas ({inf['version']})", "", f"> {inf['aviso']}", "",
           f"- Capturas usadas: **{f['capturas_usadas']}** · modelos: {', '.join(f['modelos']) or '—'} · "
           f"ciclos: {len(f['ciclos'])} · excluidas: {len(inf['excluidos'])}",
           f"- Series (modelo × punto × variable × nivel × hora válida): **{inf['resumen']['series']}**",
           "- Clasificación: " + (", ".join(f"{k} {v}" for k, v in inf["resumen"]["por_clasificacion"].items())
                                  or "—"), "", "## Señales destacadas", ""]
    if inf["resumen"]["destacadas"]:
        out += ["| Modelo | Punto | Variable | Nivel | Válida | Clase | Neto | Consistencia | Dispersión |",
                "|---|---|---|---|---|---|---|---|---|"]
        for d in inf["resumen"]["destacadas"]:
            clase = d["clasificacion"] + (f" ({d['sentido']})" if d.get("sentido") else "")
            out.append(f"| {d['modelo']} | {d['punto']} | {d['variable']} | {d['nivel']} | {d['valida']} | {clase} | "
                       f"{d['neto']} {d['unidad']} | {d['consistencia']} | {d['dispersion_tendencia']} |")
    else:
        out.append("Ninguna señal supera su umbral (o faltan pasadas: con menos de 3 la clase es INSUFICIENTE).")
    out += ["", "## ¿Son predecibles las revisiones? (martingala)", "",
            "| Pista | Modelo | Variable | Nivel | n efectivo | r | Banda | Sesgo medio | t | Veredicto |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for m in inf["martingala"]:
        out.append(f"| {m['pista']} | {m['modelo']} | {m['variable']} | {m['nivel']} | {m['n_efectivo']} | {m['r']} | "
                   f"{m['banda']} | {m['sesgo_medio']} | {m['t_sesgo']} | {m['veredicto']} |")
    disc = [m for m in inf["multimodelo"] if m["acuerdo_en_el_cambio"] == "DISCREPANCIA"]
    out += ["", f"## Multimodelo: {len(inf['multimodelo'])} comparaciones, {len(disc)} con discrepancia en el "
                "sentido del cambio", ""]
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("analiza")
    a.add_argument("--root", required=True)
    a.add_argument("--pista")
    a.add_argument("--modelo")
    a.add_argument("--paso-h", type=int, default=6)
    a.add_argument("--out")
    a.add_argument("--md")
    args = ap.parse_args(argv)
    if args.paso_h <= 0 or 24 % args.paso_h:
        ap.error("--paso-h debe dividir 24")
    inf = analiza(args.root, args.pista, args.modelo, args.paso_h)
    txt = json.dumps(inf, ensure_ascii=False, indent=1)
    if args.out:
        Path(args.out).write_text(txt, encoding="utf-8")
    if args.md:
        Path(args.md).write_text(markdown(inf), encoding="utf-8")
    if not args.out and not args.md:
        print(markdown(inf))
    return 0


if __name__ == "__main__":
    sys.exit(main())
