"""Recupera las horas LI/FCI que GitHub no llegó a programar. Experimental; no son evidencia horaria.

Cada hora recuperada se guarda con su fecha (AAAAMMDDHH) en lugar del número de ejecución: usa las mismas
funciones de captura, archivo y relectura, y no puede confundirse con una ejecución programada. Nunca
sobrescribe: lo que quedó a medias se declara y se deja como está.
"""
import argparse
import json
import os
import re
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import li_drive_reconcile_v3 as v3
import li_fci_crop as fci
import li_gap_recovery as gap
import li_v3_joint as joint
import li_v3_native_persist as native
import li_v3_persistence_trial as trial
from archive_store import GDriveStore
from li_v3_archive_auth import ArchiveReadSession, archive_root

START = datetime(2026, 12, 24, 12, tzinfo=timezone.utc)  # activación: no se reconstruye nada anterior
LOOKBACK = 72
LIMIT = 10
BUDGET_S = 30 * 60
RUNS = ("https://api.github.com/repos/" + joint.REPO + "/actions/workflows/"
        + joint.WORKFLOW.rsplit("/", 1)[1] + "/runs")


def key(hour):
    return hour.strftime("%Y%m%d%H")


def hour_of(text):
    v3.require(re.fullmatch(r"[0-9]{10}", text), "hour key")
    return datetime.strptime(text, "%Y%m%d%H").replace(tzinfo=timezone.utc)


def candidates(now):
    """Horas cerradas dentro de la ventana, de la más reciente a la más antigua."""
    end = joint.hour_for({"created_at": now.isoformat()})[1]
    hours = [end - i * gap.HOUR for i in range(1, LOOKBACK + 1)]
    return [h for h in hours if h >= START]


def scheduled_runs(session, token, now):
    """Ejecuciones programadas de la ventana y la hora que correspondía a cada una."""
    response = session.get(RUNS, params={
        "event": "schedule", "branch": "main", "per_page": 100,
        "created": ">=" + (now - (LOOKBACK + 2) * gap.HOUR).strftime("%Y-%m-%dT%H:%M:%SZ")},
        headers={"Accept": "application/vnd.github+json", "Authorization": "Bearer " + token},
        timeout=(10, 30), allow_redirects=False)
    v3.require(response.status_code == 200, "GitHub run list unavailable")
    doc = response.json()
    v3.require(doc["total_count"] == len(doc["workflow_runs"]), "run list incomplete")
    return {str(r["id"]): joint.hour_for(r)[0] for r in doc["workflow_runs"]}


def present(drive, parent, name, marker):
    """None si no existe, True si terminó y False si quedó a medias."""
    folder = drive.find(parent, name)
    if folder is None:
        return None
    return drive.find(v3.check_item(folder, parent, name, True), marker) is not None


def plan(drive, root, runs, hours):
    covered = {hour for run, hour in runs.items()
               if present(drive, root, joint.joint_name(run), "evidence.json")}
    pending, blocked = [], []
    for hour in hours:
        if hour in covered:
            continue
        parts = {"li": present(drive, root, trial.trial_name(key(hour)), "trial.json"),
                 "fci": present(drive, root, fci.name(key(hour)), "receipt.json")}
        if False in parts.values():
            blocked.append(key(hour))
        missing = [p for p in ("li", "fci") if parts[p] is None]
        if missing:
            pending.append((hour, missing))
    return {"covered": len(covered & set(hours)), "pending": in_turn(pending), "blocked": blocked}


def in_turn(pending):
    """Alterna la más reciente y la más antigua, para que unas horas sin datos no agoten siempre el cupo.

    Al final van las que ya tienen una mitad: su otra parte ha fallado al menos una vez.
    """
    whole = [p for p in pending if len(p[1]) == 2]
    ends = [whole[i // 2] if i % 2 == 0 else whole[-1 - i // 2] for i in range(len(whole))]
    return ends + [p for p in pending if len(p[1]) < 2]


def recover(pending, writers, clock=time.monotonic, limit=LIMIT, budget=BUDGET_S):
    """Una hora fallida no impide intentar la siguiente; nada se reintenta en la misma ejecución."""
    started, rows = clock(), []
    for hour, missing in pending[:limit]:
        if clock() - started > budget:
            break
        row = {"hour": key(hour)}
        for part in missing:
            try:
                row[part] = writers[part](hour)
            except Exception as exc:  # solo el tipo: el mensaje podría llevar rutas o direcciones firmadas
                row[part] = "FAILED_" + type(exc).__name__
        rows.append(row)
    return rows


def failed(row):
    return any(str(row.get(p, "")).startswith("FAILED_") for p in ("li", "fci"))


def reread(drive, root, hour, archive, restore):
    """En otra máquina: repite la lectura de rayos y del recorte, y exige que sean de la misma hora."""
    report = native.restore_native(drive, root, key(hour), archive, restore, hour)
    doc = joint.fci_read(drive, root, key(hour), archive)
    stop = hour + gap.HOUR
    delay = (stop - joint.utc(doc["source"]["sensing_end"])).total_seconds()
    v3.require(report["complete_capture_restored"] is True, "recovered hour incomplete")
    v3.require(doc["source"]["target_utc"] == stop.isoformat() and 0 <= delay <= 600, "recovered hour mismatch")
    return {"hour": key(hour), "li_complete": True, "fci_delay_s": delay}


def release_memory():
    """El lector FCI copia los archivos a un sistema en memoria que no se vacía solo entre horas."""
    module = sys.modules.get("fsspec.implementations.memory")
    if module is not None:
        module.MemoryFileSystem.store.clear()


def live_writers(store, session, root, archive):
    import geo_obs_li_hourly as hourly
    import geo_obs_li_sequence as sequence

    def li(hour):
        drive = trial.NewNamespace(trial.CreateSession(store, session), root, trial.trial_name(key(hour)))
        with tempfile.TemporaryDirectory(prefix="li-backfill-") as tmp:
            source, result = native.acquire(Path(tmp), hourly, sequence, native.provider_collection, hour)
            # Guardar un intento incompleto la daría por hecha: sin captura completa, la hora sigue pendiente.
            v3.require(result["state"] == "CAPTURE_RESTORED_COMPLETE", "incomplete hour stays pending")
            return native.write_native(drive, root, key(hour), source, archive)["state"]

    def crop(hour):
        import eumdac
        stop = hour + gap.HOUR
        collection = eumdac.DataStore(fci.source.oauth_token()).get_collection("EO:EUM:DAT:0662")
        product = fci.select_product(collection, datetime.now(timezone.utc), stop)
        with tempfile.TemporaryDirectory(prefix="fci-backfill-") as tmp:
            try:
                raw, meta = fci.acquire(product, Path(tmp))
            finally:
                release_memory()
        meta.update(sensing_end=fci.scene_end(product).isoformat(), target_utc=stop.isoformat())
        doc = fci.make_receipt(raw, meta, key(hour), archive)
        drive = fci.CropDrive(trial.CreateSession(store, session), root, fci.name(key(hour)))
        return fci.persist(drive, root, key(hour), raw, doc, archive)["state"]

    return {"li": li, "fci": crop}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("write", "read"))
    parser.add_argument("--run-id")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--hours", default="")
    a = parser.parse_args()
    if a.execute != (a.mode == "write") or bool(a.run_id) != (a.mode == "write"):
        parser.error("write needs --run-id and --execute; read forbids both")
    try:
        from requests import Session
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
        import geo_obs_li_archive as archive
        import geo_obs_li_restore_check as restore
        root, store = archive_root(os.environ), GDriveStore()
        with Session() as session, Session() as github:
            reader = v3.Drive(ArchiveReadSession(store, session))
            if a.mode == "write":
                token, now = os.environ["GITHUB_TOKEN"], datetime.now(timezone.utc)
                joint.require_scheduled_write(joint.run_info(a.run_id, github, token))
                todo = plan(reader, root, scheduled_runs(github, token, now), candidates(now))
                rows = recover(todo["pending"], live_writers(store, session, root, archive))
                good = [r["hour"] for r in rows if not failed(r)]
                result = {"state": "BACKFILL_FAILED" if rows and not good else "BACKFILL_DONE",
                          "covered_by_schedule": todo["covered"], "blocked": todo["blocked"], "attempted": rows,
                          "left_for_next_run": len(todo["pending"]) - len(rows)}
                if os.getenv("GITHUB_OUTPUT"):
                    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
                        out.write("hours=" + ",".join(good) + "\n")
            else:
                hours = [hour_of(x) for x in a.hours.split(",")]
                v3.require(len(set(hours)) == len(hours) <= LIMIT, "hour list")
                result = {"state": "BACKFILL_READBACK_PASS",
                          "hours": [reread(reader, root, h, archive, restore) for h in hours]}
    except Exception as exc:
        result = {"state": "UNKNOWN", "error_type": type(exc).__name__}
    result.update(operational=False, scheduled_evidence=False)
    print(json.dumps(result, indent=2, allow_nan=False))
    return 2 if result["state"] in ("UNKNOWN", "BACKFILL_FAILED") else 0


if __name__ == "__main__":
    raise SystemExit(main())
