#!/usr/bin/env python3
"""MeteoPortinatx P0: immutable, auditable forecast/observation pairing.

This standalone *local* research ledger does not change alerts, run in Render,
or claim external attestation. Only locally captured, pre-validity forecasts
can enter prospective descriptive scores. No contact with outside providers.
Python 3.10+, stdlib only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = 1  # legacy record and bundle format; never reinterpret v1 bytes
A1_SCHEMA = 2
SUPPORTED_SCHEMAS = (SCHEMA, A1_SCHEMA)
ENSEMBLE_MAX = 100          # miembros por registro (ECMWF ENS = 51)
TOKEN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,95}$")
HEX = re.compile(r"^[a-f0-9]{64}$")
VARIABLES = {
    "precipitation_mm": ("mm", True),
    "snowfall_cm": ("cm", True),
    "temperature_c": ("C", False),
    "wind_gust_mps": ("m/s", True),
    "wave_height_m": ("m", True),
    # 30-11-2026 (experimental, Pirineo): bulbo húmedo, presión y ventanas continuas de producción de nieve.
    "wet_bulb_c": ("C", False),
    "pressure_hpa": ("hPa", True),
    "tw_run_le_m2_h": ("h", True),      # racha continua más larga con Tw <= -2 °C en la noche 17–09 UTC
    "tw_run_le_m4_h": ("h", True),
    "tw_run_le_m6_h": ("h", True),
}
FORECAST_FIELDS = frozenset((
    "event_id", "domain", "site_id", "lat", "lon", "valid_from", "valid_to",
    "issued_at", "provider_run_at", "provider", "model", "family", "variable",
    "unit", "mode", "prediction", "threshold", "probability_raw", "source_id",
    "source_license", "config_sha256", "dataset_sha256", "code_sha256", "baseline", "provenance",
))
OBSERVATION_FIELDS = frozenset((
    "event_id", "domain", "site_id", "lat", "lon", "observed_from", "observed_to",
    "station_id", "variable", "unit", "value", "qc", "source_type", "source_id", "source_license",
    "dataset_sha256", "provenance",
))
A1_COMMON = frozenset((
    "campaign_id", "station_manifest_sha256", "station_version", "station_alt_m",
    "aggregation", "sample_at", "source_window_spec_id", "episode_policy_id", "acquired_at",
))
A1_FORECAST_FIELDS = FORECAST_FIELDS | A1_COMMON | frozenset((
    "station_id", "forecast_group_id", "prediction_variant", "provider_run_id", "run_provenance",
    "provider_available_at", "model_orography_m", "model_grid_lat", "model_grid_lon",
    "grid_distance_km", "delta_z_m", "vertical_reference", "correction_id", "parent_forecast_id",
    "reference_id", "reference_cutoff_at",
))
A1_OBSERVATION_FIELDS = OBSERVATION_FIELDS | A1_COMMON | frozenset((
    "source_qc_code", "qc_policy_id", "source_published_at", "source_timestamp",
    "measurement_type",
))
A1_AGGREGATION = {"temperature_c": "INSTANT", "precipitation_mm": "SUM", "wind_gust_mps": "MAX"}
A1_VARIANTS = frozenset(("NATIVE_RAW", "RAW_PROVIDER_GRID", "PROVIDER_DOWNSCALED",
                        "SYSTEM_OPERATIONAL", "BASELINE_PERSISTENCE", "BASELINE_CLIMATOLOGY"))
A1_REFERENCE_VARIANTS = frozenset(("BASELINE_PERSISTENCE", "BASELINE_CLIMATOLOGY"))
JOURNAL_STATES = frozenset(("OK", "NO_DATA", "DEGRADED", "ERROR"))
JOURNAL_FIELDS = frozenset(("seq", "timestamp", "state", "added_ids", "added_sha256", "prev_hash", "hash"))
JOURNAL_FIELDS_LEGACY = JOURNAL_FIELDS - {"added_sha256"}   # first format: ids without file hashes
RECEIPTS_DIR = "restore-receipts"
GENESIS = "0" * 64
COMMON_REQUIRED = ("event_id", "domain", "site_id", "lat", "lon", "variable", "unit", "source_id", "source_license")
UTC = timezone.utc


class ValidationError(ValueError):
    """Input or on-disk integrity is insufficient for verification."""


class ConflictError(ValidationError):
    """Identity has already been captured with different values."""


def _canonical(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                       allow_nan=False) + "\n").encode("utf-8")


def _hash(raw):
    return hashlib.sha256(raw).hexdigest()


def receipt_digest(receipt):
    """Canonical SHA-256 of a restore receipt, excluding its own `sha256` field."""
    return _hash(_canonical({k: v for k, v in receipt.items() if k != "sha256"}))


def _date(value, field):
    if not isinstance(value, str):
        raise ValidationError(field + " must be timezone-aware ISO 8601")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValidationError(field + " invalid timestamp") from exc
    if dt.tzinfo is None:
        raise ValidationError(field + " must include offset")
    return dt.astimezone(UTC)


def _iso(dt):
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _number(value, field, *, lower=None, upper=None):
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
        raise ValidationError(field + " must be a finite number")
    if lower is not None and value < lower or upper is not None and value > upper:
        raise ValidationError(field + " outside allowed range")
    return float(value)


def _token(value, field):
    if not isinstance(value, str) or not TOKEN.fullmatch(value):
        raise ValidationError(field + " must be a short, non-personal identifier")
    return value


def _sha_field(value, field):
    if value is not None and (not isinstance(value, str) or not HEX.fullmatch(value)):
        raise ValidationError(field + " must be SHA-256 hex")
    return value


def _common(payload):
    for key in COMMON_REQUIRED:
        if key not in payload:
            raise ValidationError("missing " + key)
    for key in ("event_id", "domain", "site_id", "source_id", "source_license"):
        _token(payload[key], key)
    if payload["domain"] not in ("portinatx", "pirineo"):
        raise ValidationError("unknown domain")
    _number(payload["lat"], "lat", lower=-90, upper=90)
    _number(payload["lon"], "lon", lower=-180, upper=180)
    if (not isinstance(payload["variable"], str) or payload["variable"] not in VARIABLES
            or payload["unit"] != VARIABLES[payload["variable"]][0]):
        raise ValidationError("variable and canonical unit mismatch")
    _sha_field(payload.get("dataset_sha256"), "dataset_sha256")
    if "provenance" in payload:          # p. ej. «tw-psicro.p-estandar-cota»: cómo se obtuvo el valor
        _token(payload["provenance"], "provenance")


def _validate(kind, data, now, schema=SCHEMA):
    if type(schema) is not int or schema not in SUPPORTED_SCHEMAS:
        raise ValidationError("unsupported record schema")
    if not isinstance(data, dict):
        raise ValidationError("record must be JSON object")
    if schema == A1_SCHEMA:
        permitted = A1_FORECAST_FIELDS if kind == "forecast" else A1_OBSERVATION_FIELDS
    else:
        permitted = FORECAST_FIELDS if kind == "forecast" else OBSERVATION_FIELDS
    if set(data) - permitted:
        raise ValidationError("unknown/unreviewed fields: " + ", ".join(sorted(set(data) - permitted)))
    _common(data)
    data = dict(data)
    if kind == "forecast":
        for key in ("valid_from", "valid_to", "issued_at", "provider_run_at", "provider", "model", "family", "mode", "prediction"):
            if key not in data:
                raise ValidationError("missing " + key)
        for key in ("provider", "model", "family"):
            _token(data[key], key)
        for key in ("config_sha256", "code_sha256"):
            _sha_field(data.get(key), key)
        t0, t1 = _date(data["valid_from"], "valid_from"), _date(data["valid_to"], "valid_to")
        issue = _date(data["issued_at"], "issued_at")
        run = (None if schema == A1_SCHEMA and data["provider_run_at"] is None
               else _date(data["provider_run_at"], "provider_run_at"))
        if t0 >= t1 or issue > now or (run is not None and run > issue):
            raise ValidationError("invalid forecast chronology")
        if data["mode"] not in ("amount", "threshold", "ensemble"):
            raise ValidationError("mode must be amount, threshold or ensemble")
        if data["mode"] == "ensemble":
            # miembros del conjunto para CRPS empírico; sin umbral ni probabilidad (no es un forecast de evento)
            if "threshold" in data or "probability_raw" in data:
                raise ValidationError("ensemble forecast cannot contain threshold/probability")
            members = data["prediction"]
            if not isinstance(members, list) or not 2 <= len(members) <= ENSEMBLE_MAX:
                raise ValidationError("ensemble prediction must be a list of 2..%d members" % ENSEMBLE_MAX)
            data["prediction"] = [_number(m, "prediction", lower=0 if VARIABLES[data["variable"]][1] else None) for m in members]
        elif data["mode"] == "amount":
            if "threshold" in data or "probability_raw" in data:
                raise ValidationError("amount forecast cannot contain threshold/probability")
            _number(data["prediction"], "prediction", lower=0 if VARIABLES[data["variable"]][1] else None)
        else:
            if not isinstance(data["prediction"], bool):
                raise ValidationError("threshold prediction must be boolean")
            _number(data.get("threshold"), "threshold", lower=0 if VARIABLES[data["variable"]][1] else None)
            if "probability_raw" in data:
                _number(data["probability_raw"], "probability_raw", lower=0, upper=1)
        if "baseline" in data and not isinstance(data["baseline"], bool):
            raise ValidationError("baseline must be boolean")
        for k, t in (("valid_from", t0), ("valid_to", t1), ("issued_at", issue), ("provider_run_at", run)):
            data[k] = _iso(t) if t is not None else None
        status = "PROSPECTIVE" if now < t0 and issue < t0 else "HINDCAST"
        identity_fields = ("event_id", "domain", "site_id", "valid_from", "valid_to",
                           "issued_at", "provider", "model", "variable", "mode", "threshold")
    else:
        for key in ("observed_from", "observed_to", "station_id", "value", "qc", "source_type"):
            if key not in data:
                raise ValidationError("missing " + key)
        _token(data["station_id"], "station_id")
        t0, t1 = _date(data["observed_from"], "observed_from"), _date(data["observed_to"], "observed_to")
        if t0 >= t1 or t1 > now:
            raise ValidationError("observation window invalid or in the future")
        _number(data["value"], "value", lower=0 if VARIABLES[data["variable"]][1] else None)
        if data["qc"] not in ("INSTRUMENT_QC_PASS", "UNKNOWN", "REJECTED"):
            raise ValidationError("qc must be INSTRUMENT_QC_PASS, UNKNOWN or REJECTED")
        if data["source_type"] not in ("instrument", "community"):
            raise ValidationError("source_type must be instrument or community")
        if data["source_type"] == "community" and data["qc"] == "INSTRUMENT_QC_PASS":
            raise ValidationError("community reports cannot be instrument-QC verified")
        data["observed_from"], data["observed_to"] = _iso(t0), _iso(t1)
        status = "OBSERVED"
        identity_fields = ("event_id", "domain", "site_id", "station_id", "observed_from",
                           "observed_to", "variable")
    identity = {k: data.get(k) for k in identity_fields}
    if schema == A1_SCHEMA:
        _validate_a1(kind, data, now, t0, t1)
        identity.update({"schema": schema, "campaign_id": data["campaign_id"],
                         "station_version": data["station_version"],
                         "station_manifest_sha256": data["station_manifest_sha256"],
                         "aggregation": data["aggregation"]})
        if kind == "forecast":
            identity.update({"prediction_variant": data["prediction_variant"],
                             "station_id": data["station_id"]})
    return data, status, identity


def _a1_hash(data, key):
    if data.get(key) is None:
        raise ValidationError("A1 missing " + key)
    _sha_field(data[key], key)


def _a1_time(data, key, *, nullable=False):
    if key not in data:
        raise ValidationError("A1 missing " + key)
    value = data[key]
    if value is None and nullable:
        return None
    dt = _date(value, key)
    data[key] = _iso(dt)
    return dt


def _validate_a1(kind, data, now, t0, t1):
    """Opt-in A1 envelope. Structural validation is not attestation of source metadata."""
    from datetime import timedelta

    if data["domain"] != "pirineo":
        raise ValidationError("A1.1 only supports Pirineo; PORTUS excluded")
    if data["variable"] not in A1_AGGREGATION or data.get("aggregation") != A1_AGGREGATION[data["variable"]]:
        raise ValidationError("A1 variable/aggregation mismatch")
    if t1 - t0 != timedelta(hours=1) or t0.minute or t0.second or t0.microsecond:
        raise ValidationError("A1 requires exact UTC hourly window")
    for key in ("campaign_id", "station_version", "source_window_spec_id", "episode_policy_id", "station_id"):
        _token(data.get(key), key)
    if data["site_id"] != data["station_id"]:
        raise ValidationError("A1 requires station-aligned site identity")
    for key in ("station_manifest_sha256", "dataset_sha256"):
        _a1_hash(data, key)
    _number(data.get("station_alt_m"), "station_alt_m", lower=-500, upper=9000)
    sample = _a1_time(data, "sample_at", nullable=True)
    if (data["aggregation"] == "INSTANT" and sample != t0) or (data["aggregation"] != "INSTANT" and sample is not None):
        raise ValidationError("A1 instant vs interval sample mismatch")
    acquired = _a1_time(data, "acquired_at")
    if acquired > now:
        raise ValidationError("A1 acquisition after capture")
    if kind == "observation":
        published = _a1_time(data, "source_published_at", nullable=True)
        _a1_time(data, "source_timestamp")
        if acquired < (sample if sample is not None else t1):
            raise ValidationError("A1 observation acquired before measurement")
        if published is not None and not (sample if sample is not None else t1) <= published <= acquired:
            raise ValidationError("A1 observation publication chronology")
        _token(data.get("qc_policy_id"), "qc_policy_id")
        if "source_qc_code" not in data:
            raise ValidationError("A1 missing original QC code")
        if data["source_qc_code"] is not None:
            _token(data["source_qc_code"], "source_qc_code")
        if data.get("measurement_type") not in ("DIRECT", "DERIVED"):
            raise ValidationError("A1 unknown measurement type")
        if data["qc"] == "INSTRUMENT_QC_PASS" and (
            data["measurement_type"] != "DIRECT" or data["source_qc_code"] is None
        ):
            raise ValidationError("A1 direct QC evidence required")
        if (data["source_id"] == "meteo-france-base-horaire" and
                data["qc"] == "INSTRUMENT_QC_PASS" and data["source_qc_code"] not in ("0", "1")):
            raise ValidationError("A1 Météo-France QC not accepted")
        return

    issue = _date(data["issued_at"], "issued_at")
    run = _date(data["provider_run_at"], "provider_run_at") if data["provider_run_at"] else None
    available = _a1_time(data, "provider_available_at", nullable=True)
    if not acquired <= issue <= now or (available is not None and available > acquired):
        raise ValidationError("A1 forecast acquisition chronology")
    if run is not None and (run > acquired or (available is not None and run > available)):
        raise ValidationError("A1 run chronology")
    for key in ("config_sha256", "code_sha256"):
        _a1_hash(data, key)
    _token(data.get("forecast_group_id"), "forecast_group_id")
    variant = data.get("prediction_variant")
    if variant not in A1_VARIANTS:
        raise ValidationError("A1 unknown prediction variant")
    reference = variant in A1_REFERENCE_VARIANTS
    if data.get("baseline", False) != reference:
        raise ValidationError("A1 baseline flag and variant mismatch")
    if "provider_run_id" not in data:
        raise ValidationError("A1 missing run identity")
    state = data.get("run_provenance")
    if state == "VERIFIED":
        if reference or run is None:
            raise ValidationError("A1 verified NWP run required")
        _token(data["provider_run_id"], "provider_run_id")
    elif state == ("NOT_APPLICABLE" if reference else "UNKNOWN"):
        if run is not None or data["provider_run_id"] is not None:
            raise ValidationError("A1 unknown/non-NWP run cannot carry invented identity")
    else:
        raise ValidationError("A1 invalid run provenance")
    for key in ("model_orography_m", "model_grid_lat", "model_grid_lon", "grid_distance_km", "delta_z_m"):
        if key not in data:
            raise ValidationError("A1 missing " + key)
    grid = [data[k] for k in ("model_orography_m", "model_grid_lat", "model_grid_lon", "grid_distance_km", "delta_z_m")]
    if all(v is None for v in grid):
        if data.get("vertical_reference") != "UNKNOWN":
            raise ValidationError("A1 missing grid metadata must be UNKNOWN")
    elif any(v is None for v in grid) or reference:
        raise ValidationError("A1 incomplete or inappropriate grid metadata")
    else:
        z = _number(grid[0], "model_orography_m", lower=-500, upper=9000)
        lat = _number(grid[1], "model_grid_lat", lower=-90, upper=90)
        lon = _number(grid[2], "model_grid_lon", lower=-180, upper=180)
        distance = _number(grid[3], "grid_distance_km", lower=0)
        dz = _number(grid[4], "delta_z_m")
        _token(data.get("vertical_reference"), "vertical_reference")
        if data["vertical_reference"] == "UNKNOWN":
            raise ValidationError("A1 vertical datum not comparable")
        if abs(dz - (data["station_alt_m"] - z)) > 0.1:
            raise ValidationError("A1 inconsistent delta_z_m")
        if abs(distance - _haversine(data["lat"], data["lon"], lat, lon)) > 0.1:
            raise ValidationError("A1 inconsistent grid distance")
    for key in ("correction_id", "parent_forecast_id", "reference_id"):
        if key not in data:
            raise ValidationError("A1 missing " + key)
    if data["correction_id"] is not None:
        _token(data["correction_id"], "correction_id")
    if data["parent_forecast_id"] is not None:
        _sha_field(data["parent_forecast_id"], "parent_forecast_id")
    if variant == "SYSTEM_OPERATIONAL" and (data["correction_id"] is None or data["parent_forecast_id"] is None):
        raise ValidationError("A1 operational correction requires parent and version")
    cutoff = _a1_time(data, "reference_cutoff_at", nullable=True)
    if reference and (cutoff is None or cutoff > issue or data["reference_id"] is None):
        raise ValidationError("A1 baseline cutoff/identity missing or after issue")
    if data["reference_id"] is not None:
        _token(data["reference_id"], "reference_id")
    if cutoff is not None and cutoff > issue:
        raise ValidationError("A1 future reference cutoff")


def _haversine(a_lat, a_lon, b_lat, b_lon):
    from math import atan2, cos, radians, sin, sqrt
    dlat, dlon = radians(b_lat-a_lat), radians(b_lon-a_lon)
    x = sin(dlat/2)**2+cos(radians(a_lat))*cos(radians(b_lat))*sin(dlon/2)**2
    return 6371.0088 * 2 * atan2(sqrt(x), sqrt(max(0,1-x)))


def crps_ensemble(members, observed):
    """CRPS empírico de un conjunto: E|X-y| - 0.5·E|X-X'| (sin corrección de muestra finita; con ≥2 miembros)."""
    n = len(members)
    a = sum(abs(x - observed) for x in members) / n
    b = sum(abs(x - y) for x in members for y in members) / (n * n)
    return a - 0.5 * b


def _blocks(mode, rows):
    """Puntuación por bloque de episodio (event_id): los pares de un mismo episodio no son independientes, así que se
    informa cada bloque por separado además del global. Con pocos bloques las cifras son descriptivas, no habilidad."""
    by_event = defaultdict(list)
    for r in rows:
        by_event[r["event_id"]].append(r)
    out = []
    for event, rs in sorted(by_event.items()):
        b = {"event_id": event, "n_pairs": len(rs)}
        if mode == "amount":
            b["mae"] = sum(abs(r["forecast"] - r["observed"]) for r in rs) / len(rs)
        elif mode == "ensemble":
            b["crps"] = sum(crps_ensemble(r["forecast"], r["observed"]) for r in rs) / len(rs)
        else:
            tp = sum(r["forecast"] and r["event_observed"] for r in rs)
            fp = sum(r["forecast"] and not r["event_observed"] for r in rs)
            fn = sum(not r["forecast"] and r["event_observed"] for r in rs)
            b.update({"TP": tp, "FP": fp, "FN": fn, "TN": len(rs) - tp - fp - fn,
                      "CSI": tp / (tp + fp + fn) if tp + fp + fn else None})
        out.append(b)
    return out


class Ledger:
    """Immutable records on *local* filesystem; not a remotely notarized archive."""

    def __init__(self, root, *, clock=None):
        self.root = Path(root)
        self.clock = clock or (lambda: datetime.now(UTC))
        if self.root.is_symlink():
            raise ValidationError("ledger root must not be symlink")
        self.root.mkdir(parents=True, exist_ok=True)

    def _now(self):
        now = self.clock()
        if not isinstance(now, datetime) or now.tzinfo is None:
            raise ValidationError("clock must be aware datetime")
        return now.astimezone(UTC)

    def _place(self, section, kind, key):
        if section not in ("local", "imported") or kind not in ("forecast", "observation") or not HEX.fullmatch(key):
            raise ValidationError("invalid storage path")
        return self.root / section / kind / (key + ".json")

    @staticmethod
    def _link_immutable(path, data):
        """Write fsynced temp and atomically link it; never replace an existing record."""
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".writing-", delete=False) as fh:
            temp = Path(fh.name)
            try:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            except BaseException:
                temp.unlink(missing_ok=True)
                raise
        try:
            try:
                os.link(temp, path)
            except FileExistsError:
                if path.read_bytes() != data:
                    raise ConflictError("same identity already exists with different data")
        finally:
            temp.unlink(missing_ok=True)

    def add(self, kind, payload, *, schema=SCHEMA):
        if kind not in ("forecast", "observation"):
            raise ValidationError("invalid kind")
        now = self._now()
        normalized, status, identity = _validate(kind, payload, now, schema)
        key = _hash(_canonical({"kind": kind, "identity": identity}))
        path = self._place("local", kind, key)
        if path.exists():
            existing = self._load_file(path)
            if existing["data"] != normalized:
                raise ConflictError("same identity cannot be overwritten")
            return {"id": key, "status": existing["status"], "replay": True}
        value = {"schema": schema, "kind": kind, "id": key, "status": status,
                 "captured_at": _iso(now), "data": normalized}
        self._link_immutable(path, _canonical(value))
        return {"id": key, "status": status, "replay": False}

    def _load_file(self, path):
        record = json.loads(path.read_bytes())
        if not isinstance(record, dict) or set(record) != {"schema", "kind", "id", "status", "captured_at", "data"}:
            raise ValidationError("invalid saved record shape")
        if (type(record["schema"]) is not int or record["schema"] not in SUPPORTED_SCHEMAS
                or record["kind"] not in ("forecast", "observation") or record["kind"] != path.parent.name):
            raise ValidationError("unsupported saved record version or incorrect kind directory")
        now = _date(record["captured_at"], "captured_at")
        data, status, identity = _validate(record["kind"], record["data"], now, record["schema"])
        expected = _hash(_canonical({"kind": record["kind"], "identity": identity}))
        if expected != record["id"] or path.name != expected + ".json" or data != record["data"] or status != record["status"]:
            raise ValidationError("stored record identity/status mismatch")
        if path.read_bytes() != _canonical(record):
            raise ValidationError("stored record noncanonical")
        return record

    def records(self, kind=None, include_imported=True):
        kinds = (kind,) if kind else ("forecast", "observation")
        sections = ("local", "imported") if include_imported else ("local",)
        for section in sections:
            for k in kinds:
                for path in sorted((self.root / section / k).glob("*.json")):
                    yield section, self._load_file(path)

    @property
    def journal_path(self):
        return self.root / "journal" / "cycles.jsonl"

    def _local_file_sha(self, key):
        """SHA-256 of the stored bytes of a local record, or None if it does not exist."""
        for kind in ("forecast", "observation"):
            path = self._place("local", kind, key)
            if path.is_file():
                return _hash(path.read_bytes())
        return None

    def _journal_tail(self):
        """Last complete line of the journal (reads only the end of the file), or a tail problem."""
        path = self.journal_path
        if not path.exists() or path.stat().st_size == 0:
            return None, None
        size, chunk = path.stat().st_size, 65536
        with path.open("rb") as fh:
            while True:
                fh.seek(max(0, size - chunk))
                data = fh.read()
                if not data.endswith(b"\n"):
                    return None, "COLA_INCOMPLETA"
                lines = data.splitlines()
                if len(lines) > 1 or chunk >= size:
                    return lines[-1], None
                chunk *= 2

    def append_journal(self, state, added_ids):
        """Append-only, hash-chained cycle entry, written for every cycle (also NO_DATA/ERROR).
        Each added id is stored with the SHA-256 of its record file, so later edits are detectable.
        An incomplete or unreadable tail is never deleted or repaired here: nothing is written and
        {"estado": "DIARIO_COLA_INCOMPLETA" | "DIARIO_ILEGIBLE"} is returned (manual recovery, docs §5)."""
        if state not in JOURNAL_STATES:
            raise ValidationError("invalid journal state")
        ids = sorted(set(added_ids))
        if any(not isinstance(i, str) or not HEX.fullmatch(i) for i in ids):
            raise ValidationError("journal ids must be SHA-256 hex")
        shas = {i: self._local_file_sha(i) for i in ids}
        if any(v is None for v in shas.values()):
            raise ValidationError("journal id without local record")
        last, problem = self._journal_tail()
        if problem:
            return {"estado": "DIARIO_" + problem}
        prev, seq = GENESIS, 0
        if last is not None:
            try:
                tail = json.loads(last)
                prev, seq = tail["hash"], tail["seq"] + 1
            except (ValueError, KeyError, TypeError):
                return {"estado": "DIARIO_ILEGIBLE"}
        entry = {"seq": seq, "timestamp": _iso(self._now()), "state": state,
                 "added_ids": ids, "added_sha256": shas, "prev_hash": prev}
        entry["hash"] = _hash(_canonical(entry))
        self.journal_path.parent.mkdir(parents=True, exist_ok=True)
        with self.journal_path.open("ab") as fh:
            fh.write(_canonical(entry))
            fh.flush()
            os.fsync(fh.fileno())
        return {"estado": "OK", **entry}

    def journal(self):
        """(entries, None) if intact; (None, reason) if absent ("SIN_DIARIO") or altered."""
        path = self.journal_path
        if not path.exists():
            return None, "SIN_DIARIO"
        raw = path.read_bytes()
        if raw and not raw.endswith(b"\n"):
            return None, "COLA_INCOMPLETA"
        entries, prev, last_t, cited = [], GENESIS, None, set()
        for seq, line in enumerate(raw.splitlines()):
            try:
                entry = json.loads(line)
            except ValueError:
                return None, "JSON_INVALIDO seq=" + str(seq)
            if not isinstance(entry, dict) or set(entry) not in (JOURNAL_FIELDS, JOURNAL_FIELDS_LEGACY):
                return None, "FORMA_INVALIDA seq=" + str(seq)
            body = {k: v for k, v in entry.items() if k != "hash"}
            if entry["seq"] != seq:
                return None, "SECUENCIA_ROTA seq=" + str(seq)
            if entry["prev_hash"] != prev:
                return None, "PREV_HASH_ROTO seq=" + str(seq)
            if entry["hash"] != _hash(_canonical(body)) or line + b"\n" != _canonical(entry):
                return None, "HASH_ALTERADO seq=" + str(seq)
            if (entry["state"] not in JOURNAL_STATES or not isinstance(entry["added_ids"], list)
                    or ("added_sha256" in entry and (not isinstance(entry["added_sha256"], dict)
                                                     or sorted(entry["added_sha256"]) != entry["added_ids"]))):
                return None, "CAMPO_INVALIDO seq=" + str(seq)
            try:
                when = _date(entry["timestamp"], "timestamp")
            except ValidationError:
                return None, "FECHA_INVALIDA seq=" + str(seq)
            if last_t is not None and when < last_t:
                return None, "TIEMPO_NO_MONOTONO seq=" + str(seq)
            if cited & set(entry["added_ids"]):
                # The same record cannot be counted again as new data in a later cycle.
                return None, "ID_DUPLICADO seq=" + str(seq)
            cited.update(entry["added_ids"])
            entries.append(entry)
            prev, last_t = entry["hash"], when
        return entries, None

    def receipts(self):
        """Restore-drill receipts as (receipt, problem). Not signed: whoever controls the disk can forge one."""
        out = []
        for path in sorted((self.root / "journal" / RECEIPTS_DIR).glob("*.json")):
            try:
                receipt = json.loads(path.read_bytes())
            except (OSError, ValueError):
                out.append((None, "RECIBO_ILEGIBLE"))
                continue
            if (not isinstance(receipt, dict) or receipt.get("sha256") != receipt_digest(receipt)
                    or path.name != str(receipt.get("sha256")) + ".json"):
                out.append((None, "RECIBO_ALTERADO"))
                continue
            out.append((receipt, None))
        return out

    def _journal_check(self, local_ids, captured):
        entries, reason = self.journal()
        if reason == "SIN_DIARIO":
            # Old ledger: absence of a journal is UNKNOWN, not proof of breakage nor of completeness.
            return {"estado": "SIN_DIARIO", "integridad": "UNKNOWN"}
        if reason:
            return {"estado": "ROTO", "motivo": reason}
        missing = sorted({i for e in entries for i in e["added_ids"]} - local_ids)
        if missing:
            return {"estado": "ROTO", "motivo": "ID_AUSENTE n=" + str(len(missing)), "ids_ausentes": missing[:20]}
        altered = sorted(i for e in entries for i, sha in e.get("added_sha256", {}).items()
                         if self._local_file_sha(i) != sha)
        if altered:
            return {"estado": "ROTO", "motivo": "REGISTRO_ALTERADO n=" + str(len(altered)), "ids_alterados": altered[:20]}
        previous = None
        for e in entries:
            when = _date(e["timestamp"], "timestamp")
            late = [i for i in e["added_ids"] if not (previous is None or previous <= captured[i]) or captured[i] > when]
            if late:
                # A record must be captured after the previous entry and no later than its own entry.
                return {"estado": "ROTO", "motivo": "ID_FUERA_DE_INTERVALO seq=" + str(e["seq"]),
                        "ids_fuera_de_intervalo": sorted(late)[:20]}
            previous = when
        by_seq = {e["seq"]: e["hash"] for e in entries}
        for receipt, problem in self.receipts():
            if problem:
                return {"estado": "ROTO", "motivo": problem}
            head, seq = receipt.get("journal_head_sha256"), receipt.get("journal_seq")
            if head is not None and (not isinstance(seq, int) or by_seq.get(seq) != head):
                # Receipt anchored to an entry that no longer exists (e.g. a truncated journal tail).
                return {"estado": "ROTO", "motivo": "RECIBO_HUERFANO"}
        legacy = sum("added_sha256" not in e for e in entries)
        journal = {"estado": "INTEGRO", "entradas": len(entries),
                   "cabeza_sha256": entries[-1]["hash"] if entries else GENESIS,
                   "cabeza_seq": entries[-1]["seq"] if entries else None,
                   "integridad": "VERIFICADA"}
        if legacy:
            # Entries without file hashes: existence is checked, record content is not.
            journal.update(integridad="UNKNOWN", parcial="ASIENTOS_SIN_HASH n=" + str(legacy))
        return journal

    def verify(self):
        counts = Counter()
        seen = set()
        local_ids = set()
        captured = {}
        for section, record in self.records():
            identity = (section, record["kind"], record["id"])
            if identity in seen:
                raise ValidationError("duplicate identity in storage")
            seen.add(identity)
            counts[section + "_" + record["kind"]] += 1
            if section == "local":
                local_ids.add(record["id"])
                captured[record["id"]] = _date(record["captured_at"], "captured_at")
        journal = self._journal_check(local_ids, captured)
        integrity = "ROTA" if journal["estado"] == "ROTO" else journal["integridad"]
        out = {"ok": integrity != "ROTA", "integridad": integrity, "records": sum(counts.values()),
               "counts": dict(sorted(counts.items())), "journal": journal,
               "external_attestation": False, "durability": "USER_MANAGED_FILESYSTEM"}
        if integrity == "ROTA":
            out["motivo"] = "DIARIO_" + journal["motivo"]
        return out

    def export(self, path):
        self.verify()
        items = []
        for section, record in self.records():
            rel = "/".join((section, record["kind"], record["id"] + ".json"))
            raw = _canonical(record)
            items.append({"path": rel, "sha256": _hash(raw), "record": record})
        bundle_schema = A1_SCHEMA if any(i["record"]["schema"] == A1_SCHEMA for i in items) else SCHEMA
        bundle = {"schema": bundle_schema, "format": "MeteoPortinatx-ForecastLedger", "items": items,
                  "external_attestation": False, "note": "Hash integrity is not proof of origin or timestamp"}
        raw = _canonical(bundle)
        output = Path(path)
        if output.exists():
            raise ConflictError("export destination already exists")
        self._link_immutable(output, raw)
        return {"records": len(items), "bundle_sha256": _hash(raw), "path": str(output)}

    def import_bundle(self, path):
        bundle = json.loads(Path(path).read_bytes())
        if not isinstance(bundle, dict) or set(bundle) != {"schema", "format", "items", "external_attestation", "note"}:
            raise ValidationError("invalid bundle schema")
        if (type(bundle["schema"]) is not int or bundle["schema"] not in SUPPORTED_SCHEMAS
                or bundle["format"] != "MeteoPortinatx-ForecastLedger" or bundle["external_attestation"] is not False):
            raise ValidationError("unsupported or untrusted bundle")
        if not isinstance(bundle["items"], list) or len(bundle["items"]) > 100000:
            raise ValidationError("invalid bundle items")
        todo = []
        seen = set()
        for item in bundle["items"]:
            if not isinstance(item, dict) or set(item) != {"path", "sha256", "record"}:
                raise ValidationError("invalid bundle item")
            parts = item["path"].split("/") if isinstance(item["path"], str) else []
            if len(parts) != 3 or parts[0] not in ("local", "imported") or parts[1] not in ("forecast", "observation"):
                raise ValidationError("invalid imported path")
            record = item["record"]
            if not isinstance(record, dict) or record.get("kind") != parts[1] or parts[2] != str(record.get("id")) + ".json":
                raise ValidationError("import identity mismatch")
            if record.get("schema") not in SUPPORTED_SCHEMAS or record["schema"] > bundle["schema"]:
                raise ValidationError("record schema incompatible with bundle")
            raw = _canonical(record)
            if _hash(raw) != item["sha256"]:
                raise ValidationError("bundle SHA-256 mismatch")
            # Validate identity/status before any write; all imported records are untrusted.
            tmp_path = self._place("imported", parts[1], str(record["id"]))
            self._check_record(tmp_path, record)
            if tmp_path in seen:
                raise ValidationError("duplicate record in bundle")
            seen.add(tmp_path)
            todo.append((tmp_path, raw))
        for dest, raw in todo:
            self._link_immutable(dest, raw)
        return {"imported_unattested": len(todo), "eligible_prospective": 0}

    def _check_record(self, path, record):
        if set(record) != {"schema", "kind", "id", "status", "captured_at", "data"}:
            raise ValidationError("invalid record fields")
        when = _date(record["captured_at"], "captured_at")
        if record["kind"] not in ("forecast", "observation"):
            raise ValidationError("unsupported imported kind")
        normalized, status, identity = _validate(record["kind"], record["data"], when, record["schema"])
        key = _hash(_canonical({"kind": record["kind"], "identity": identity}))
        if record["schema"] not in SUPPORTED_SCHEMAS or path.parent.name != record["kind"] or key != record["id"] or record["status"] != status or record["data"] != normalized or path.name != key + ".json":
            raise ValidationError("imported record validation failed")

    def pairs(self, *, max_distance_km=3.0):
        radius = _number(max_distance_km, "max_distance_km", lower=0, upper=100)
        observations = defaultdict(list)
        for origin, record in self.records("observation", include_imported=False):
            if record["schema"] != SCHEMA:
                continue  # A1 needs station/aggregation/run/reference-aware matching
            p = record["data"]
            key = (p["event_id"], p["domain"], p["site_id"], p["variable"], p["unit"],
                   p["observed_from"], p["observed_to"])
            observations[key].append(record)
        excluded = Counter()
        pairs = []
        for origin, forecast in self.records("forecast", include_imported=True):
            if forecast["schema"] != SCHEMA:
                excluded["A1_PENDING_MATCHING_CONTRACT"] += 1
                continue
            p = forecast["data"]
            if origin != "local":
                excluded["IMPORTED_UNATTESTED"] += 1
                continue
            if forecast["status"] != "PROSPECTIVE":
                excluded["HINDCAST_OR_LATE_CAPTURE"] += 1
                continue
            if _date(p["valid_to"], "valid_to") > self._now():
                excluded["PENDING_VALID_WINDOW"] += 1
                continue
            key = (p["event_id"], p["domain"], p["site_id"], p["variable"], p["unit"],
                   p["valid_from"], p["valid_to"])
            candidates = observations.get(key, ())
            if not candidates:
                excluded["NO_EXACT_WINDOW_AND_SITE_OBSERVATION"] += 1
                continue
            valid = [o for o in candidates if o["data"]["qc"] == "INSTRUMENT_QC_PASS" and
                     _haversine(p["lat"], p["lon"], o["data"]["lat"], o["data"]["lon"]) <= radius]
            if not valid:
                excluded["NO_QC_PASS_INSTRUMENT_WITHIN_RADIUS"] += 1
                continue
            if len(valid) != 1:
                excluded["AMBIGUOUS_MULTIPLE_OBSERVATIONS"] += 1
                continue
            o = valid[0]
            observation = o["data"]["value"]
            row = {"forecast_id": forecast["id"], "observation_id": o["id"], "event_id": p["event_id"],
                   "domain": p["domain"], "site_id": p["site_id"], "model": p["model"],
                   "family": p["family"], "mode": p["mode"], "variable": p["variable"],
                   "unit": p["unit"], "forecast": p["prediction"], "observed": observation,
                   "baseline": p.get("baseline", False), "lead_hours": round((_date(p["valid_from"], "valid_from") -
                         _date(p["issued_at"], "issued_at")).total_seconds()/3600, 3)}
            if p["mode"] == "ensemble":
                row["ensemble_size"] = len(p["prediction"])
            if p["mode"] == "threshold":
                row["event_observed"] = observation >= p["threshold"]
                row["threshold"] = p["threshold"]
                if "probability_raw" in p:
                    row["probability_raw_uncalibrated"] = p["probability_raw"]
            pairs.append(row)
        return pairs, dict(sorted(excluded.items()))

    def score(self, *, max_distance_km=3.0):
        pairs, excluded = self.pairs(max_distance_km=max_distance_km)
        by_model = defaultdict(list)
        for row in pairs:
            by_model[(row["domain"], row["model"], row["variable"], row["mode"], row["baseline"], row.get("threshold"))].append(row)
        scores = []
        for (domain, model, variable, mode, baseline, threshold), rows in sorted(by_model.items()):
            entry = {"domain": domain, "model": model, "variable": variable, "mode": mode,
                     "baseline": baseline, "n_pairs": len(rows),
                     "n_independent_events": len({r["event_id"] for r in rows})}
            if mode == "threshold":
                entry["threshold"] = threshold
            if mode == "amount":
                diffs = [r["forecast"]-r["observed"] for r in rows]
                entry.update({"mae": sum(abs(d) for d in diffs)/len(diffs),
                              "signed_bias": sum(diffs)/len(diffs)})
            elif mode == "ensemble":
                crps = [crps_ensemble(r["forecast"], r["observed"]) for r in rows]
                means = [sum(r["forecast"])/len(r["forecast"]) - r["observed"] for r in rows]
                entry.update({"crps": sum(crps)/len(crps), "mae_ensemble_mean": sum(abs(d) for d in means)/len(means),
                              "signed_bias_ensemble_mean": sum(means)/len(means)})
            else:
                tp = sum(r["forecast"] and r["event_observed"] for r in rows)
                fp = sum(r["forecast"] and not r["event_observed"] for r in rows)
                fn = sum(not r["forecast"] and r["event_observed"] for r in rows)
                tn = len(rows)-tp-fp-fn
                entry.update({"TP": tp, "FP": fp, "FN": fn, "TN": tn,
                              "CSI": tp/(tp+fp+fn) if tp+fp+fn else None,
                              "POD": tp/(tp+fn) if tp+fn else None,
                              "FAR": fp/(tp+fp) if tp+fp else None})
                probs = [r for r in rows if "probability_raw_uncalibrated" in r]
                if len(probs) == len(rows):
                    entry["brier_raw_uncalibrated"] = sum((r["probability_raw_uncalibrated"]-float(r["event_observed"]))**2 for r in rows)/len(rows)
            entry["por_episodio"] = _blocks(mode, rows)
            entry["n_blocks"] = len(entry["por_episodio"])
            scores.append(entry)
        # Baseline comparison only on identical verified observations and threshold.
        # Do not compare a model's event A against a baseline's unrelated event B.
        baseline_by_observation = defaultdict(list)
        for row in pairs:
            if row["baseline"]:
                key = (row["observation_id"], row["variable"], row["mode"], row.get("threshold"))
                baseline_by_observation[key].append(row)
        differences = defaultdict(list)
        for row in pairs:
            if row["baseline"]:
                continue
            key = (row["observation_id"], row["variable"], row["mode"], row.get("threshold"))
            candidates = baseline_by_observation.get(key, ())
            if len(candidates) != 1:
                continue
            base = candidates[0]
            score_key = (row["domain"], row["model"], base["model"], row["variable"], row["mode"], row.get("threshold"))
            if row["mode"] == "ensemble":
                candidate_loss = crps_ensemble(row["forecast"], row["observed"])
                baseline_loss = crps_ensemble(base["forecast"], base["observed"])
            elif row["mode"] == "amount":
                candidate_loss = abs(row["forecast"] - row["observed"])
                baseline_loss = abs(base["forecast"] - base["observed"])
            else:
                candidate_loss = float(bool(row["forecast"]) != bool(row["event_observed"]))
                baseline_loss = float(bool(base["forecast"]) != bool(base["event_observed"]))
            differences[score_key].append((row["event_id"], baseline_loss-candidate_loss))
        comparisons = [{"domain": k[0], "model": k[1], "baseline_model": k[2],
                        "variable": k[3], "mode": k[4], "n_matched_pairs": len(v),
                        "n_independent_events": len({event for event, _ in v}),
                        "mean_loss_reduction": sum(d for _, d in v)/len(v),
                        "loss": {"amount": "absolute_error", "ensemble": "crps", "threshold": "classification_error"}[k[4]],
                        **({"threshold": k[5]} if k[4] == "threshold" else {}),
                        "validated_skill": False}
                       for k, v in sorted(differences.items())]
        return {"schema": SCHEMA, "verification_status": "EXPLORATORY_UNCALIBRATED",
                "meteorological_skill_verified": False, "n_pairs": len(pairs),
                "n_independent_events": len({p["event_id"] for p in pairs}),
                "excluded_forecasts_by_reason": excluded, "scores": scores,
                "baseline_comparisons": comparisons,
                "note": "QC flags and locally captured timestamps are not externally attested; matched comparisons are descriptive, not independent model skill"}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Immutable local forecast-observation evidence ledger")
    parser.add_argument("--root", required=True, type=Path, help="Local, private archive directory")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("add-forecast", "add-observation"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--json", required=True, type=Path)
        cmd.add_argument("--schema", type=int, choices=SUPPORTED_SCHEMAS, default=SCHEMA)
    sub.add_parser("verify")
    camp = sub.add_parser("campaign-status", help="estado de la campaña de 90 días, calculado solo del diario")
    camp.add_argument("--max-gap-hours", type=float, default=48.0)
    camp.add_argument("--min-coverage", type=float, default=0.8)
    camp.add_argument("--min-pair-days", type=int, default=10)
    score = sub.add_parser("score")
    score.add_argument("--max-distance-km", type=float, default=3.0)
    exp = sub.add_parser("export")
    exp.add_argument("--out", required=True, type=Path)
    imp = sub.add_parser("import")
    imp.add_argument("--bundle", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        ledger = Ledger(args.root)
        if args.command.startswith("add-"):
            output = ledger.add(args.command[4:], json.loads(args.json.read_text(encoding="utf-8")), schema=args.schema)
        elif args.command == "verify":
            output = ledger.verify()
        elif args.command == "campaign-status":
            import ledger_campaign
            output = ledger_campaign.campaign_status(ledger, max_gap_hours=args.max_gap_hours,
                                                     min_coverage=args.min_coverage,
                                                     min_pair_days=args.min_pair_days)
        elif args.command == "score":
            output = ledger.score(max_distance_km=args.max_distance_km)
        elif args.command == "export":
            output = ledger.export(args.out)
        else:
            output = ledger.import_bundle(args.bundle)
        print(json.dumps(output, ensure_ascii=False, indent=2, sort_keys=True))
        if args.command == "verify":   # 0 VERIFICADA, 1 ROTA, 3 UNKNOWN (p. ej. ledger sin diario)
            return {"VERIFICADA": 0, "ROTA": 1}.get(output["integridad"], 3)
        return 0
    except (ValidationError, OSError, ValueError, json.JSONDecodeError) as exc:
        print(type(exc).__name__ + ": " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
