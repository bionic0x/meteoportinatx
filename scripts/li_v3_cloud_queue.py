"""Append-only independent cloud acknowledgements alongside the V2.1 local queue."""
import fcntl
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import li_gap_recovery as gap
import li_drive_reconcile_v3 as v3

SCHEMA='li-v3-cloud-queue-ack-v1'


def init(db):
    # This table is deliberately separate from local hours, mirrored and cloud_v3.
    db.execute("""CREATE TABLE IF NOT EXISTS cloud_native_v3 (
        destination TEXT NOT NULL, run_id TEXT NOT NULL, start TEXT NOT NULL,
        capture TEXT NOT NULL, snapshot TEXT NOT NULL, source_receipt TEXT NOT NULL,
        restore_receipt TEXT NOT NULL, certification TEXT NOT NULL,
        PRIMARY KEY(destination,run_id))""")
    db.commit()


def acknowledge(db,destination,run_id,marker,receipt,replay,archive,journal,write_once):
    v3.require(marker['run_id']==run_id and marker['complete'] is True and
               receipt['state']=='CAPTURE_RESTORED_COMPLETE' and
               receipt['sequence_native_complete'] is True and
               replay['state']=='RESTORED_REPLAY_MATCH','incomplete independent evidence')
    start=gap.utc_hour(receipt['query_start'])
    v3.require(gap.utc_hour(receipt['query_end'])==start+gap.HOUR,'invalid interval')
    v3.require(marker['receipt_sha256']==receipt['receipt_sha256'] and
               marker['snapshot_sha256']==receipt['snapshot_sha256'],'marker mismatch')
    values=(v3.safe_id(destination),run_id,start.isoformat(),marker['source'],
            marker['snapshot_sha256'],marker['receipt_sha256'],replay['receipt_sha256'])
    v3.require(gap.CAPTURE.fullmatch(values[3]) and
               all(gap.HEX.fullmatch(x) for x in values[4:]),'evidence identity')
    previous=db.execute("""SELECT start,capture,snapshot,source_receipt,restore_receipt,certification
        FROM cloud_native_v3 WHERE destination=? AND run_id=?""",values[:2]).fetchone()
    if previous:
        # A new replay receipt can vary in timing; preserve the first certification.
        v3.require(tuple(previous[:4])==values[2:6],'existing run identity conflict')
        saved=archive.strict_json(archive.read_bounded(journal/(previous[5]+'.json'),archive.MAX_META))
        given=saved.pop('receipt_sha256')
        v3.require(given==previous[5]==archive.sha(archive.canonical(saved)) and
                   saved['identity']==list((*values[:6],previous[4])),'missing/corrupt acknowledgement')
        return 'ALREADY_VERIFIED'
    cert=dict(schema=SCHEMA,identity=list(values),verified_utc=datetime.now(timezone.utc).isoformat(),
              operational=False,ledger_eligible=False,scheduled_execution_verified=False)
    sha=archive.sha(archive.canonical(cert))
    cert['receipt_sha256']=sha
    write_once(journal/(sha+'.json'),archive.canonical(cert)+b'\n')
    db.execute('INSERT INTO cloud_native_v3 VALUES (?,?,?,?,?,?,?,?)',(*values,sha))
    db.commit()
    return 'ACKNOWLEDGED'


def summary(db,destination):
    rows=db.execute("""SELECT start,COUNT(DISTINCT snapshot) FROM cloud_native_v3
        WHERE destination=? GROUP BY start""",(destination,)).fetchall()
    return dict(verified_cloud_hours=sum(n==1 for _,n in rows),
                conflicting_cloud_hours=sum(n>1 for _,n in rows),
                scheduled_hours_certified=0)


def queue_restore(root,drive,destination,run_id,archive,restore,expected_hour=None):
    from geo_obs_li_hourly import write_once
    from li_v3_native_persist import restore_native
    root=archive.private_path(root)
    dbpath=root/'li-v21-queue.sqlite3'
    lockpath=root/'tick.lock'
    v3.require(root.is_dir() and dbpath.is_file() and not dbpath.is_symlink() and
               not lockpath.is_symlink(),'existing V2.1 queue required')
    journal=root/'cloud-native-journal'
    journal.mkdir(mode=0o700,exist_ok=True)
    v3.require(journal.is_dir() and not journal.is_symlink(),'private journal required')
    with lockpath.open('a') as lock:
        fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        db=sqlite3.connect(dbpath)
        try:
            # Refuse unrelated SQLite files; never create or modify local hours.
            db.execute('SELECT start,complete FROM hours LIMIT 0')
            init(db)
            outcome=[]
            def certified(marker,receipt,replay):
                outcome.append(acknowledge(db,destination,run_id,marker,receipt,replay,archive,journal,write_once))
            report=restore_native(drive,destination,run_id,archive,restore,expected_hour,certified)
            report['queue_acknowledgement']=outcome[0] if outcome else 'NOT_COMPLETE'
            report.update(summary(db,destination))
            return report
        finally:
            db.close()


def initialize_private(root):
    """Explicit helper for fresh experimental runner; never replace an existing DB."""
    import li_tick_v21 as v21
    root=Path(root)
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    dbpath=root/'li-v21-queue.sqlite3'
    fd=os.open(dbpath,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    os.close(fd)
    with sqlite3.connect(dbpath) as db:
        v21.init(db)
    return root
