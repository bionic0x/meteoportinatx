"""Provider-specific Meteo-France hourly QC; research only, never ledger admission."""
import math

VARIABLES = ("T", "U", "RR1", "GLO", "NEIGETOT")
QC = {"0": "DEFINITIVE", "1": "VALIDATED", "2": "DOUBTFUL", "9": "PRELIMINARY"}
SOURCE = "https://confluence-meteofrance.atlassian.net/wiki/spaces/OpenDataMeteoFrance/pages/669188141"


def classify(value, code, variable):
    """Preserve native QC independently of physical domain and coverage.
    Input is the original CSV string, not an already imputed value.
    """
    if variable not in VARIABLES:
        raise ValueError("unsupported variable")
    if not isinstance(value, str) or not isinstance(code, str):
        raise ValueError("original CSV strings required")
    quality = QC.get(code, "NO_CODE" if not code else "UNKNOWN_CODE")
    result = {"native_qc": code, "producer_quality": quality,
              "variable": variable, "value": None,
              "status": "UNKNOWN_OR_REJECTED", "ledger_eligible": False}
    if not value.strip():
        result["status"] = "MISSING_VALUE"
        return result
    try:
        v = float(value)
    except ValueError:
        result["status"] = "INVALID_NUMBER"
        return result
    if not math.isfinite(v):
        result["status"] = "INVALID_NUMBER"
        return result
    result["value"] = v
    if (variable == "U" and not 0 <= v <= 100) or (variable in ("RR1", "GLO", "NEIGETOT") and v < 0):
        result["status"] = "OUT_OF_DOMAIN"
    elif code in ("0", "1"):
        result["status"] = "PROVIDER_VALIDATED"
    elif code == "9":
        result["status"] = "CONTEXT_ONLY"
    return result


def self_test():
    for q in ("0", "1"):
        assert classify("0", q, "RR1")["status"] == "PROVIDER_VALIDATED"
    for q in ("", "2", "8", " 1"):
        assert classify("5", q, "T")["status"] == "UNKNOWN_OR_REJECTED"
    assert classify("0", "9", "RR1")["status"] == "CONTEXT_ONLY"
    for v in ("nan", "inf", "-inf", "bad"):
        assert classify(v, "0", "T")["status"] == "INVALID_NUMBER"
    assert classify("", "1", "T")["status"] == "MISSING_VALUE"
    assert classify("110", "1", "U")["status"] == "OUT_OF_DOMAIN"
    assert classify("-1", "1", "GLO")["status"] == "OUT_OF_DOMAIN"
    assert classify("-5", "1", "T")["status"] == "PROVIDER_VALIDATED"
    assert classify("0", "0", "NEIGETOT")["ledger_eligible"] is False
    print("Meteo-France native QC contract PASS")


if __name__ == "__main__":
    self_test()
