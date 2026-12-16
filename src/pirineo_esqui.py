#!/usr/bin/env python3
"""Parte de esquí del Pirineo Oriental (`esqui.json`): esquema, validación e instalación. EXPERIMENTAL.

El parte lo redacta el agente `parte-esqui-pirineo` (`.claude/agents/parte-esqui-pirineo.md`) a partir de las webs
oficiales de las estaciones y de los boletines de aludes. Este módulo no consulta nada en la red: solo comprueba que
el parte cumple el contrato y lo instala junto a los datos del dominio, para que la consola `/pirineo/v2/` lo lea.

    python3 src/pirineo_esqui.py validar parte.json
    python3 src/pirineo_esqui.py instalar parte.json          # → $PIRINEO_HOME/app/esqui.json (atómico)
    python3 src/pirineo_esqui.py selftest

Reglas del contrato (`CLAUDE.md` §6):
- Un dato no publicado es `null` (UNKNOWN), nunca 0 ni texto inventado. La consola lo muestra como «no publicado».
- Cada bloque lleva su fuente (`nombre`, `url` https y `consultado` con zona horaria).
- El riesgo de aludes solo procede de un boletín oficial (BERA, BPA de ICGC/Meteocat, boletín de Andorra) y solo para
  los días que cubre; el resto, `null`.
- Las aperturas futuras solo si la estación las anunció; nunca deducidas de la nieve prevista.
- El parte es orientativo: no es un aviso oficial ni autoriza nada.
- Sin datos personales: las opiniones van sin nombre de usuario y en una frase como máximo.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

SCHEMA = "parte-esqui/1"
MAX_BYTES = 512 * 1024
ESTADOS_ENLACE = ("abierto", "cerrado", "parcial", "desconocido")
ESTADOS_FUENTE = ("ok", "bloqueado", "no_publicado", "error")
PRACTICAS = ("alpino", "nordico", "travesia", "raquetas", "freeride")
ORGANISMOS_ALUDES = ("Météo-France", "ICGC", "Meteocat", "Andorra")   # boletines oficiales admitidos
NUM_ESTADO = ("pistas_abiertas", "pistas_total", "km_abiertos", "km_total", "remontes_abiertos", "remontes_total",
              "cota_min_m", "cota_max_m", "espesor_min_cm", "espesor_max_cm")
NUM_DIA = ("tmin_c", "tmax_c", "nieve_cm", "cota_nieve_m", "isocero_m", "viento_kmh", "racha_kmh")
AVISO = ("Parte orientativo y experimental, redactado por un agente a partir de fuentes públicas. No es un aviso "
         "oficial: mandan el Servei Meteorològic d'Andorra, Meteocat/AEMET y Météo-France. Aludes, solo con el "
         "boletín oficial. Confirma estado y precios en la web de cada estación.")


def _ts(value) -> datetime | None:
    """Fecha y hora ISO 8601 con zona horaria; sin zona no se acepta (no se sabría su edad)."""
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else None


def _day(value) -> date | None:
    try:
        return date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None


def _num_or_null(v) -> bool:
    return v is None or (isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) < 1e6)


def _text_or_null(v, limit=600) -> bool:
    return v is None or (isinstance(v, str) and len(v) <= limit)


def _check_fuente(f, where: str, errs: list[str]) -> None:
    if not isinstance(f, dict):
        errs.append(f"{where}: falta la fuente (nombre, url, consultado)")
        return
    if not isinstance(f.get("nombre"), str) or not f["nombre"].strip():
        errs.append(f"{where}.fuente: falta el nombre")
    url = f.get("url")
    if url is not None and not (isinstance(url, str) and url.startswith("https://")):
        errs.append(f"{where}.fuente: la url debe ser https:// o null")
    if _ts(f.get("consultado")) is None:
        errs.append(f"{where}.fuente: «consultado» debe ser ISO 8601 con zona horaria")


def validar(obj, ahora: datetime | None = None) -> list[str]:
    """Lista de errores; vacía si el parte cumple el contrato `parte-esqui/1`."""
    errs: list[str] = []
    if not isinstance(obj, dict):
        return ["el parte debe ser un objeto JSON"]
    if obj.get("schema") != SCHEMA:
        errs.append(f"schema debe ser «{SCHEMA}»")
    gen = _ts(obj.get("generado"))
    if gen is None:
        errs.append("«generado» debe ser ISO 8601 con zona horaria")
    elif gen > (ahora or datetime.now(timezone.utc)) + timedelta(minutes=10):
        errs.append("«generado» está en el futuro")
    hoy, manana = _day(obj.get("hoy")), _day(obj.get("manana"))
    if hoy is None or manana is None or manana != hoy + timedelta(days=1):
        errs.append("«hoy» y «manana» deben ser fechas AAAA-MM-DD consecutivas")
    if not _text_or_null(obj.get("resumen"), 2000):
        errs.append("«resumen» debe ser texto (≤2000) o null")
    est = obj.get("estaciones")
    if not isinstance(est, list) or not est:
        errs.append("«estaciones» debe ser una lista no vacía")
        est = []
    ids = set()
    for i, e in enumerate(est):
        w = f"estaciones[{i}]"
        if not isinstance(e, dict):
            errs.append(f"{w}: debe ser un objeto")
            continue
        if not isinstance(e.get("id"), str) or not e["id"] or e["id"] in ids:
            errs.append(f"{w}: id ausente o repetido")
        ids.add(e.get("id"))
        if not isinstance(e.get("nombre"), str) or not e["nombre"].strip():
            errs.append(f"{w}: falta el nombre")
        if e.get("practica", "alpino") not in PRACTICAS:
            errs.append(f"{w}: práctica fuera de {PRACTICAS}")
        for j, s in enumerate([e] + list(e.get("sectores") or [])):
            ws = w if j == 0 else f"{w}.sectores[{j - 1}]"
            st = s.get("estado") if isinstance(s, dict) else None
            if st is None:
                if j:
                    errs.append(f"{ws}: falta «estado»")
                continue
            if not isinstance(st, dict):
                errs.append(f"{ws}.estado debe ser un objeto")
                continue
            for k in NUM_ESTADO:
                if not _num_or_null(st.get(k)):
                    errs.append(f"{ws}.estado.{k}: número o null (null = no publicado)")
            for a, b in (("pistas_abiertas", "pistas_total"), ("km_abiertos", "km_total"),
                         ("remontes_abiertos", "remontes_total"), ("espesor_min_cm", "espesor_max_cm"),
                         ("cota_min_m", "cota_max_m")):
                if isinstance(st.get(a), (int, float)) and isinstance(st.get(b), (int, float)) and st[a] > st[b]:
                    errs.append(f"{ws}.estado: {a} mayor que {b}")
            for k in ("calidad", "horario", "restricciones"):
                if not _text_or_null(st.get(k)):
                    errs.append(f"{ws}.estado.{k}: texto o null")
            un = st.get("ultima_nevada")
            if un is not None and not (isinstance(un, dict) and (un.get("fecha") is None or _day(un.get("fecha")))
                                       and _num_or_null(un.get("cm"))):
                errs.append(f"{ws}.estado.ultima_nevada: {{fecha AAAA-MM-DD|null, cm número|null}} o null")
        if e.get("estado") is not None or e.get("forfait") is not None:
            _check_fuente(e.get("fuente"), w, errs)
        ff = e.get("forfait")
        if ff is not None:
            if not isinstance(ff, dict) or not all(_num_or_null(ff.get(k)) for k in ("adulto_online_eur", "adulto_taquilla_eur")):
                errs.append(f"{w}.forfait: precios número o null")
            elif not _text_or_null(ff.get("nota")):
                errs.append(f"{w}.forfait.nota: texto o null")
        for k, en in enumerate(e.get("enlaces") or []):
            if not isinstance(en, dict) or not isinstance(en.get("nombre"), str) or en.get("estado") not in ESTADOS_ENLACE:
                errs.append(f"{w}.enlaces[{k}]: nombre y estado en {ESTADOS_ENLACE}")
        for k, op in enumerate(e.get("opiniones") or []):
            if not isinstance(op, dict) or not isinstance(op.get("texto"), str) or len(op["texto"]) > 240:
                errs.append(f"{w}.opiniones[{k}]: texto de una frase (≤240), sin nombres")
    for i, a in enumerate(obj.get("aludes") or []):
        w = f"aludes[{i}]"
        if not isinstance(a, dict) or not isinstance(a.get("macizo"), str):
            errs.append(f"{w}: falta el macizo")
            continue
        if not any(o in str(a.get("organismo", "")) for o in ORGANISMOS_ALUDES):
            errs.append(f"{w}: el riesgo de aludes solo procede de un boletín oficial ({', '.join(ORGANISMOS_ALUDES)})")
        for k in ("nivel", "nivel_alto"):
            v = a.get(k)
            if v is not None and not (isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 5):
                errs.append(f"{w}.{k}: entero 1–5 o null")
        if a.get("valido") is not None and _day(a.get("valido")) is None:
            errs.append(f"{w}.valido: AAAA-MM-DD o null")
        _check_fuente(a.get("fuente"), w, errs)
    for i, d in enumerate(obj.get("proyeccion") or []):
        w = f"proyeccion[{i}]"
        if not isinstance(d, dict) or _day(d.get("fecha")) is None:
            errs.append(f"{w}: fecha AAAA-MM-DD")
            continue
        if hoy and not (hoy < _day(d["fecha"]) <= hoy + timedelta(days=10)):
            errs.append(f"{w}: fuera del horizonte D+1…D+10")
        for k in NUM_DIA:
            if not _num_or_null(d.get(k)):
                errs.append(f"{w}.{k}: número o null")
        if d.get("aludes") is not None and _day(d["fecha"]) and hoy and _day(d["fecha"]) > hoy + timedelta(days=2):
            errs.append(f"{w}.aludes: más allá de D+2 el riesgo de aludes es null (no se estima)")
        if not _text_or_null(d.get("resumen")):
            errs.append(f"{w}.resumen: texto o null")
    for i, v in enumerate(obj.get("veredicto") or []):
        if not isinstance(v, dict) or not isinstance(v.get("perfil"), str) or not isinstance(v.get("texto"), str):
            errs.append(f"veredicto[{i}]: perfil y texto")
    for i, f in enumerate(obj.get("fuentes") or []):
        w = f"fuentes[{i}]"
        if not isinstance(f, dict) or f.get("estado") not in ESTADOS_FUENTE:
            errs.append(f"{w}: estado en {ESTADOS_FUENTE}")
        elif f.get("estado") == "ok":
            _check_fuente(f, w, errs)
    return errs


def instalar(origen: Path, home: Path) -> Path:
    """Valida y escribe `home/app/esqui.json` de forma atómica; si no valida, no toca el parte anterior."""
    raw = origen.read_bytes()
    if len(raw) > MAX_BYTES:
        raise ValueError(f"parte demasiado grande ({len(raw)} bytes > {MAX_BYTES})")
    obj = json.loads(raw.decode("utf-8"))
    errs = validar(obj)
    if errs:
        raise ValueError("parte no válido:\n  - " + "\n  - ".join(errs))
    obj.setdefault("aviso", AVISO)
    dest = home / "app" / "esqui.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".esqui-", suffix=".json", dir=dest.parent)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, dest)
    return dest


def ejemplo(ahora: datetime | None = None) -> dict:
    """Parte SINTÉTICO para pruebas: cifras inventadas, marcadas como tales; no son datos de ninguna estación."""
    ahora = ahora or datetime.now(timezone.utc)
    hoy = ahora.date()
    t = ahora.isoformat()
    f = {"nombre": "SINTÉTICO (prueba)", "url": "https://example.org/", "consultado": t}
    return {
        "schema": SCHEMA, "generado": t, "autor": "prueba sintética", "hoy": hoy.isoformat(),
        "manana": (hoy + timedelta(days=1)).isoformat(), "resumen": "SINTÉTICO: parte de prueba, cifras inventadas.",
        "estaciones": [
            {"id": "masella", "nombre": "Masella", "zona": "Cerdanya", "poi": "masella", "practica": "alpino",
             "estado": {"pistas_abiertas": 40, "pistas_total": 65, "km_abiertos": 50, "km_total": 74,
                        "remontes_abiertos": 10, "remontes_total": 15, "cota_min_m": 1600, "cota_max_m": 2535,
                        "espesor_min_cm": 30, "espesor_max_cm": 80, "calidad": "polvo en cota alta",
                        "ultima_nevada": {"fecha": hoy.isoformat(), "cm": 10}, "horario": None, "restricciones": None},
             "forfait": {"adulto_online_eur": None, "adulto_taquilla_eur": None, "nota": "no publicado"},
             "fuente": f},
            {"id": "grandvalira", "nombre": "Grandvalira", "zona": "Andorra", "poi": "grau_roig", "practica": "alpino",
             "estado": None, "fuente": f,
             "sectores": [{"id": "pas_casa", "nombre": "Pas de la Casa", "poi": "pas_casa",
                           "estado": {k: None for k in NUM_ESTADO}}],
             "enlaces": [{"nombre": "Pas de la Casa ↔ Grau Roig", "estado": "desconocido", "nota": None}]},
        ],
        "aludes": [{"macizo": "Andorre", "organismo": "Météo-France (BERA)", "nivel": None, "nivel_alto": None,
                    "valido": None, "fuente": f}],
        "proyeccion": [{"fecha": (hoy + timedelta(days=1)).isoformat(), "estacion": "*", "tmin_c": -6, "tmax_c": 1,
                        "nieve_cm": None, "cota_nieve_m": None, "isocero_m": 1500, "viento_kmh": 20, "racha_kmh": 45,
                        "aludes": None, "resumen": "SINTÉTICO"}],
        "veredicto": [{"perfil": "Debutante", "texto": "SINTÉTICO"}],
        "fuentes": [{"nombre": "SINTÉTICO", "url": "https://example.org/", "consultado": t, "estado": "ok"},
                    {"nombre": "www.example.org", "url": None, "consultado": t, "estado": "bloqueado"}],
        "aviso": AVISO,
    }


def selftest() -> int:
    ok = fail = 0

    def check(name, cond):
        nonlocal ok, fail
        print(("  ✔ " if cond else "  ✘ ") + name)
        ok, fail = ok + bool(cond), fail + (not cond)
    good = ejemplo()
    check("el parte sintético cumple el contrato", validar(good) == [])
    bad = json.loads(json.dumps(good))
    bad["estaciones"][0]["estado"]["pistas_abiertas"] = "40"
    check("un número como texto se rechaza", any("pistas_abiertas" in e for e in validar(bad)))
    bad = json.loads(json.dumps(good))
    bad["aludes"][0]["organismo"] = "un agregador"
    check("aludes de una fuente no oficial se rechazan", any("boletín oficial" in e for e in validar(bad)))
    bad = json.loads(json.dumps(good))
    bad["aludes"][0]["nivel"] = 6
    check("nivel de aludes fuera de 1–5 se rechaza", any("nivel" in e for e in validar(bad)))
    bad = json.loads(json.dumps(good))
    bad["proyeccion"][0]["fecha"] = (date.fromisoformat(good["hoy"]) + timedelta(days=5)).isoformat()
    bad["proyeccion"][0]["aludes"] = 2
    check("aludes más allá de D+2 se rechazan", any("D+2" in e for e in validar(bad)))
    bad = json.loads(json.dumps(good))
    bad["generado"] = "2026-12-16T08:00:00"
    check("hora sin zona horaria se rechaza", any("generado" in e for e in validar(bad)))
    bad = json.loads(json.dumps(good))
    bad["estaciones"][0]["estado"]["pistas_abiertas"] = 99
    check("abiertas > total se rechaza", any("mayor que" in e for e in validar(bad)))
    bad = json.loads(json.dumps(good))
    bad["estaciones"][0]["fuente"]["url"] = "http://inseguro"
    check("fuente sin https se rechaza", any("https" in e for e in validar(bad)))
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "p.json"
        src.write_text(json.dumps(good), encoding="utf-8")
        dest = instalar(src, Path(d) / "home")
        check("instalar escribe app/esqui.json", json.loads(dest.read_text())["schema"] == SCHEMA)
        src.write_text(json.dumps(bad), encoding="utf-8")
        try:
            instalar(src, Path(d) / "home")
            check("un parte inválido no sustituye al anterior", False)
        except ValueError:
            check("un parte inválido no sustituye al anterior", json.loads(dest.read_text())["generado"] == good["generado"])
    print(f"\n{ok} OK · {fail} fallos")
    return 1 if fail else 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["selftest"]:
        return selftest()
    if len(argv) == 2 and argv[0] in ("validar", "instalar"):
        path = Path(argv[1])
        try:
            if argv[0] == "validar":
                errs = validar(json.loads(path.read_text(encoding="utf-8")))
                if errs:
                    print("PARTE NO VÁLIDO:\n  - " + "\n  - ".join(errs), file=sys.stderr)
                    return 1
                print("parte válido")
                return 0
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            home = Path(os.environ["PIRINEO_HOME"]) if os.environ.get("PIRINEO_HOME") else None
            if home is None:
                import pirineo
                home = pirineo.HOME
            print(instalar(path, home))
            return 0
        except (OSError, ValueError) as exc:
            print(f"NO INSTALADO: {exc}", file=sys.stderr)
            return 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
