"""P0: PORTUS is on hold until the exact service and redistribution rights are verified.

This is a fixed quarantine, not an environment-variable opt-in. The versioned
marker prevents old published snapshots from being promoted, served or archived.
"""
HOLD = "SUSPENDED_PENDING_PERMISSION"
AFFECTED = frozenset(("core", "series", "mar", "forense"))


def require_public_safe(part, data):
    """Fail closed on legacy or inconsistent PORTUS-bearing public payloads."""
    if part not in AFFECTED:
        return
    if not isinstance(data, dict) or data.get("portus_policy") != HOLD:
        raise ValueError(f"PORTUS P0: {part}: legacy or unverified publication")
    if part == "core":
        for src in data.get("sources") or []:
            if src.get("name") == "portus" and (src.get("status") != "deshabilitado" or src.get("data_time")):
                raise ValueError("PORTUS P0: active source or timestamp")
        for ch in data.get("channels") or []:
            if ch.get("name") in ("mar_boyas", "viento_estaciones") and (
                ch.get("available") or ch.get("data_time") or ch.get("pareo_modelo")
            ):
                raise ValueError("PORTUS P0: observed channel or buoy pairing")
        for key in ("mar", "viento"):
            if (data.get("hazard") or {}).get(key, {}).get("estado") not in (None, "UNKNOWN"):
                raise ValueError("PORTUS P0: maritime/wind observation not UNKNOWN")
    elif part == "series" and data.get("portus"):
        raise ValueError("PORTUS P0: raw station series")
    elif part == "mar" and any(data.get(k) for k in ("boyas", "mareografo", "surge")):
        raise ValueError("PORTUS P0: buoy, tide gauge or residual")
    elif part == "forense" and (data.get("oleaje") or (data.get("aprendizaje") or {}).get("factor_oleaje")):
        raise ValueError("PORTUS P0: historical wave observations or derived factors")
