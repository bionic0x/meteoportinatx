"""B5: arquitectura multidominio del Pirineo. Publicados: oriental (referencia), y Aran y Benasque desde el 17/12/2026.

El Pirineo oriental (Andorra, Cerdanya, Capcir, Puymorens) es el **dominio científico de referencia** de SEPI. Los
dominios occidentales (Arán, Benasque, Tena, Jacetania) se añaden para **comparar vertientes y regímenes**, no
para heredar resultados: una conclusión de SEPI (cubeta fría, umbrales de T_s, inversiones) **no se extiende** a
otro dominio sin su propio protocolo, sus datos y su verificación (`sepi_applicable`).

Reglas:
- Un dominio `preparado` no entra en la compilación publicada. Pasarlo a `activo` es una decisión del titular,
  registrada en `decision`, y exige al menos una estación con coordenadas y permiso.
- Una estación P1 sin coordenadas del operador queda `PENDIENTE_METADATOS`: no se le asigna una posición inventada.
- Las cajas geográficas son **aproximadas** (SUPUESTO, ±5 km); sirven para asignar estaciones con coordenadas a un
  dominio, no para cartografía. Una estación fuera de todas las cajas queda `FUERA_DE_DOMINIO`.
"""
from __future__ import annotations

from statistics import median

REFERENCE = "oriental"

# (lat_min, lat_max, lon_min, lon_max). El orden importa: la primera caja que contiene el punto gana.
DOMINIOS = {
    "oriental": {
        "nombre": "Pirineo oriental (Andorra, Cerdanya, Capcir, Puymorens)", "caja": (42.25, 42.75, 1.35, 2.25),
        "estado": "activo", "rol": "referencia científica de SEPI",
        "vertientes": {"norte": "Capcir, Puymorens, Ariège", "sur": "Andorra, Cerdanya"},
        "regimen": "Influencia mediterránea (levante, retorno del este) y entradas del norte por los collados",
        "zonas_cnp": ("Andorra",), "decision": "dominio publicado desde v0.6"},
    "aran": {
        "nombre": "Val d'Aran", "caja": (42.62, 42.90, 0.62, 1.05),
        "estado": "activo", "rol": "comparación (vertiente atlántica)",
        "vertientes": {"norte": "valle del Garona (Aran)", "sur": "Pallars por el Port de la Bonaigua"},
        "regimen": "Vertiente atlántica: flujos de N y NW, precipitación de retención",
        "zonas_cnp": ("Aran",), "decision": "17/12/2026, decisión del titular: activo con las estaciones de Clima y Nieve Pirineos de Aran (permiso permisos/cnp.json; coordenadas del operador). Los resultados de SEPI no se extienden (sepi_applicable)."},
    "benasque": {
        "nombre": "Alta Ribagorza (Benasque)", "caja": (42.45, 42.75, 0.35, 0.62),
        "estado": "activo", "rol": "comparación (vertiente sur, alta montaña)",
        "vertientes": {"norte": "Luchonnais", "sur": "valle de Benasque"},
        "regimen": "Vertiente sur bajo el macizo de la Maladeta: derrame del norte y entradas del sur",
        "zonas_cnp": ("Benasque",), "decision": "17/12/2026, decisión del titular: activo con las estaciones de Clima y Nieve Pirineos del valle de Benasque y la Ribagorza (permiso permisos/cnp.json; coordenadas del operador). SEPI no se extiende."},
    "tena": {
        "nombre": "Valle de Tena", "caja": (42.60, 42.85, -0.45, -0.15),
        "estado": "preparado", "rol": "comparación (vertiente sur occidental)",
        "vertientes": {"norte": "Ossau", "sur": "valle de Tena"},
        "regimen": "Vertiente sur con derrame de NW por el Portalet",
        "zonas_cnp": ("Tena",), "decision": None},
    "jacetania": {
        "nombre": "Pirineo aragonés occidental (Canfranc, Candanchú)", "caja": (42.62, 42.90, -0.70, -0.45),
        "estado": "preparado", "rol": "comparación (vertiente sur, influencia atlántica directa)",
        "vertientes": {"norte": "Aspe", "sur": "valle del Aragón"},
        "regimen": "Vertiente sur con influencia atlántica por el Somport",
        "zonas_cnp": ("Aragón",), "decision": None},
}


def domain_of(lat, lon) -> str:
    if lat is None or lon is None:
        return "PENDIENTE_METADATOS"
    for did, d in DOMINIOS.items():
        la0, la1, lo0, lo1 = d["caja"]
        if la0 <= lat <= la1 and lo0 <= lon <= lo1:
            return did
    return "FUERA_DE_DOMINIO"


def domain_from_zone(zona: str | None) -> str | None:
    """Dominio declarado por la zona del registro (p. ej. «Aran · transecto»). Solo orienta: no da coordenadas."""
    head = (zona or "").split("·")[0].strip()
    for did, d in DOMINIOS.items():
        if head in d["zonas_cnp"]:
            return did
    return None


def assign_stations(registry: dict) -> dict:
    """Para cada estación: dominio por coordenadas, dominio declarado por zona y estado de incorporación."""
    out = {}
    for sid, r in registry.items():
        by_xy = domain_of(r.get("lat"), r.get("lon"))
        by_zone = domain_from_zone(r.get("zona"))
        if by_xy == "PENDIENTE_METADATOS":
            state = "PENDIENTE_METADATOS"
        elif by_zone and by_xy != by_zone:
            state = "INCOHERENTE"            # las coordenadas no caen en el dominio de su zona: revisar
        elif not r.get("activa"):
            state = "PREPARADA"
        else:
            state = "ACTIVA"
        out[sid] = {"dominio": by_xy if by_xy != "PENDIENTE_METADATOS" else by_zone, "dominio_por_zona": by_zone,
                    "estado": state, "prioridad": r.get("prioridad")}
    return out


def can_activate(domain_id: str, assigned: dict, permission_active: bool) -> tuple[bool, str]:
    """Un dominio preparado solo puede activarse con decisión del titular, permiso y ≥1 estación con coordenadas."""
    d = DOMINIOS[domain_id]
    if d["estado"] == "activo":
        return True, "ya activo"
    if not d.get("decision"):
        return False, "falta la decisión registrada del titular"
    if not permission_active:
        return False, "falta permiso vigente de la fuente"
    if not any(a["dominio"] == domain_id and a["estado"] in ("PREPARADA", "ACTIVA") for a in assigned.values()):
        return False, "ninguna estación con coordenadas del operador en el dominio"
    return True, "condiciones cumplidas"


def published_domains() -> list[str]:
    return [k for k, d in DOMINIOS.items() if d["estado"] == "activo"]


def sepi_applicable(domain_id: str) -> bool:
    """Los resultados de SEPI solo valen en el dominio de referencia. Fuera de él: False, sin excepciones."""
    return domain_id == REFERENCE


def compare_slopes(records: list[dict], var: str) -> dict:
    """Comparación descriptiva por (dominio, vertiente): n y mediana de `var`. Sin dato → no cuenta (no 0).
    No es una verificación ni una inferencia sobre regímenes: es un cuadro de contraste para el análisis."""
    groups: dict[tuple, list] = {}
    for r in records:
        v = r.get(var)
        if v is None or r.get("dominio") not in DOMINIOS:
            continue
        groups.setdefault((r["dominio"], r.get("vertiente") or "sin vertiente"), []).append(v)
    return {f"{d}/{s}": {"n": len(x), "mediana": round(median(x), 2)} for (d, s), x in sorted(groups.items())}
