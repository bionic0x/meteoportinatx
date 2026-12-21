import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import li_drive_reconcile_v3 as v


class Archive:
    MAX_META=4096
    MAX_TOTAL=4096
    @staticmethod
    def read_bounded(p,cap):
        data=p.read_bytes()
        v.require(len(data)<=cap,'cap')
        return data


class FakeDrive:
    def __init__(self):
        self.items={'root':dict(id='root',name='archive',mimeType=v.FOLDER,parents=[],trashed=False)}
        self.bytes={}
        self.writes=0
        self.reads=0
    def metadata(self,id):
        return self.items[id].copy()
    def find(self,parent,name):
        matches=[i for i in self.items.values() if parent in i['parents'] and i['name']==name]
        v.require(len(matches)<=1,'ambiguous')
        return matches[0].copy() if matches else None
    def make_folder(self,parent,name):
        return self.upload(parent,name,b'',v.FOLDER)
    def upload(self,parent,name,data,mime):
        self.writes+=1
        id='id'+str(self.writes)
        m=dict(id=id,name=name,mimeType=mime,parents=[parent],trashed=False,
               size=str(len(data)),sha256Checksum=v.digest(data))
        self.items[id]=m
        self.bytes[id]=data
        return m.copy()
    def read(self,id,cap):
        self.reads+=1
        data=self.bytes[id]
        v.require(len(data)<=cap,'cap')
        return data


class Reconcile(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.capture=Path(self.tmp.name)/('capture-'+'a'*32)
        self.capture.mkdir()
        self.snapshot=b'synthetic transport fixture, not a meteorological archive'
        self.receipt=dict(state='CAPTURE_RESTORED_COMPLETE',
                          query_start='2026-12-20T13:00:00+00:00',
                          query_end='2026-12-20T14:00:00+00:00',
                          snapshot_sha256=v.digest(self.snapshot),receipt_sha256='a'*64)
        (self.capture/'snapshot.zip').write_bytes(self.snapshot)
        (self.capture/'hourly-receipt.json').write_text(json.dumps(self.receipt))
        self.remote=FakeDrive()
        # Real archive semantics are covered by existing archive tests; mock here isolates transport.
        a=patch.object(v.gap,'signed_receipt',side_effect=lambda raw,archive:json.loads(raw))
        b=patch.object(v.gap,'verify_complete',side_effect=lambda path,r,archive:v.digest((path/'snapshot.zip').read_bytes()))
        a.start();b.start()
        self.addCleanup(a.stop);self.addCleanup(b.stop)
    def reconcile(self,execute=False):
        return v.reconcile(self.remote,'root',self.capture,Archive,execute)
    def test_default_no_writes(self):
        self.assertEqual(self.reconcile()['state'],'MISSING_REMOTE_FOLDER')
        self.assertEqual(self.remote.writes,0)
    def test_upload_and_independent_readback(self):
        r=self.reconcile(True)
        self.assertEqual(r['state'],'REMOTE_BYTE_RESTORE_VERIFIED')
        self.assertTrue(r['cloud_persistence_verified'])
        self.assertFalse(r['recurring_restore_verified'])
        self.assertFalse(r['operational'])
        self.assertEqual(self.remote.writes,3)
        self.assertEqual(self.remote.reads,4)
        self.assertEqual(len(r['files']),2)
    def test_idempotent(self):
        self.reconcile(True)
        r=self.reconcile(True)
        self.assertEqual(self.remote.writes,3)
        self.assertTrue(all(x['state']=='EXISTING_VERIFIED' for x in r['files']))
    def test_conflict_preserved(self):
        folder=self.remote.make_folder('root',self.capture.name)['id']
        bad=self.remote.upload(folder,'snapshot.zip',b'conflict','application/zip')['id']
        with self.assertRaises(ValueError):
            self.reconcile(True)
        self.assertEqual(self.remote.bytes[bad],b'conflict')
        self.assertEqual(self.remote.writes,2)
    def test_partial_remote_resumes(self):
        folder=self.remote.make_folder('root',self.capture.name)['id']
        self.remote.upload(folder,'snapshot.zip',self.snapshot,'application/zip')
        self.assertEqual(self.reconcile()['state'],'MISSING_REMOTE_FILES')
        self.assertEqual(self.remote.writes,2)
        self.assertEqual(self.reconcile(True)['state'],'REMOTE_BYTE_RESTORE_VERIFIED')
        self.assertEqual(self.remote.writes,3)
    def test_duplicates_fail_closed(self):
        self.remote.make_folder('root',self.capture.name)
        self.remote.make_folder('root',self.capture.name)
        with self.assertRaises(ValueError):
            self.reconcile(True)
        self.assertEqual(self.remote.writes,2)
    def test_bad_destination(self):
        self.remote.items['root']['mimeType']='application/zip'
        with self.assertRaises(ValueError):
            self.reconcile(True)
        self.assertEqual(self.remote.writes,0)
    def test_remote_bytes_disagree_despite_metadata(self):
        r=self.reconcile(True)
        id=next(x['id'] for x in r['files'] if x['name']=='snapshot.zip')
        self.remote.bytes[id]=b'x'*len(self.snapshot)
        with self.assertRaises(ValueError):
            self.reconcile()
        self.assertEqual(self.remote.writes,3)

    def queue_fixture(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute('CREATE TABLE hours (start TEXT PRIMARY KEY, complete INTEGER)')
        key=self.receipt['query_start']
        db.execute('INSERT INTO hours VALUES (?,1)',(key,))
        db.commit()
        self.now=datetime(2026,12,21,10,tzinfo=timezone.utc)
        self.certifications=[]
        candidate=dict(capture=self.capture.name,archive_verified=True,
                       snapshot_sha256=self.receipt['snapshot_sha256'],
                       receipt_sha256=self.receipt['receipt_sha256'])
        row=dict(state='COMPLETE_LOCAL_ARCHIVE_VERIFIED',query_start=key,
                 attempts=[candidate])
        p=patch('li_tick_v21.one',return_value=row)
        p.start()
        self.addCleanup(p.stop)
        return db,row

    def queue_sync(self,db,certify=None):
        def journal(report,started):
            self.certifications.append((report.copy(),started))
            return v.digest(str(len(self.certifications)).encode())
        return v.sync_queue(self.remote,'root',self.capture.parent,db,Archive,
                            certify or journal,clock=lambda:self.now)

    def test_queue_ack_after_readback_and_idempotent(self):
        db,_=self.queue_fixture()
        report=self.queue_sync(db)
        self.assertEqual(report['state'],'QUEUE_PASS')
        self.assertFalse(report['cloud_persistence_verified'])
        self.assertFalse(report['recurring_restore_verified'])
        self.assertEqual(db.execute('SELECT state,capture FROM cloud_v3').fetchone(),
                         ('REMOTE_BYTE_RESTORE_VERIFIED',self.capture.name))
        self.assertEqual(len(self.certifications),1)
        self.assertEqual(self.queue_sync(db)['state'],'QUEUE_IDLE')
        self.assertEqual(self.remote.writes,3)

    def test_queue_failure_backoff_and_retry(self):
        db,_=self.queue_fixture()
        self.remote.items['root']['mimeType']='application/zip'
        self.assertEqual(self.queue_sync(db)['state'],'QUEUE_DEGRADED')
        self.assertEqual(db.execute('SELECT state,tries FROM cloud_v3').fetchone(),('UNKNOWN',1))
        self.assertEqual(self.queue_sync(db)['state'],'QUEUE_IDLE')
        self.now+=timedelta(minutes=16)
        self.remote.items['root']['mimeType']=v.FOLDER
        self.assertEqual(self.queue_sync(db)['state'],'QUEUE_PASS')
        self.assertEqual(db.execute('SELECT tries FROM cloud_v3').fetchone(),(2,))

    def test_queue_conflicting_snapshots_fail_closed(self):
        db,row=self.queue_fixture()
        row['attempts'].append(dict(row['attempts'][0],capture='capture-'+'b'*32,
                                    snapshot_sha256='b'*64))
        self.assertEqual(self.queue_sync(db)['state'],'QUEUE_DEGRADED')
        self.assertEqual(self.remote.writes,0)

    def test_queue_no_ack_if_journal_fails(self):
        db,_=self.queue_fixture()
        def fail(report,started):
            raise OSError('synthetic journal failure')
        with self.assertRaises(OSError):
            self.queue_sync(db,fail)
        self.assertEqual(db.execute('SELECT count(*) FROM cloud_v3').fetchone(),(0,))
        self.assertEqual(self.remote.writes,3)
        self.assertEqual(self.queue_sync(db)['state'],'QUEUE_PASS')
        self.assertEqual(self.remote.writes,3)

    def test_queue_oldest_pending_not_starved_by_new_hour(self):
        db,row=self.queue_fixture()
        newer='2026-12-20T14:00:00+00:00'
        db.execute('INSERT INTO hours VALUES (?,1)',(newer,))
        db.commit()
        report=self.queue_sync(db)
        self.assertEqual(report['state'],'QUEUE_PASS')
        self.assertEqual(report['attempts'][0]['query_start'],row['query_start'])
        self.assertEqual(db.execute('SELECT start FROM cloud_v3').fetchall(),
                         [(row['query_start'],)])

    def test_queue_backoff_does_not_block_other_due_hours(self):
        db,row=self.queue_fixture()
        self.remote.items['root']['mimeType']='application/zip'
        self.assertEqual(self.queue_sync(db)['state'],'QUEUE_DEGRADED')
        newer='2026-12-20T14:00:00+00:00'
        db.execute('INSERT INTO hours VALUES (?,1)',(newer,))
        db.commit()
        report=self.queue_sync(db)
        self.assertEqual(report['attempts'][0]['query_start'],newer)
        self.assertEqual(db.execute('SELECT tries FROM cloud_v3 WHERE start=?',
                                    (row['query_start'],)).fetchone(),(1,))

    def test_queue_stale_local_completion(self):
        db,row=self.queue_fixture()
        row['state']='MISSING_NO_RECEIPT'
        self.assertEqual(self.queue_sync(db)['state'],'QUEUE_DEGRADED')
        self.assertEqual(self.remote.writes,0)


    def coverage_rows(self, second_hash='a'*64, include_gap=False):
        rows=[
            dict(query_start='2026-12-20T13:00:00+00:00',
                 query_end='2026-12-20T14:00:00+00:00',state='COVERED_NATIVE_ARCHIVE',
                 products={'a':'a'*64,'b':'b'*64}),
            dict(query_start='2026-12-20T14:00:00+00:00',
                 query_end='2026-12-20T15:00:00+00:00',state='COVERED_NATIVE_ARCHIVE',
                 products={'a':second_hash,'c':'c'*64})]
        if include_gap:
            rows.append(dict(query_start='2026-12-20T15:00:00+00:00',
                             query_end='2026-12-20T16:00:00+00:00',state='MISSING_NO_RECEIPT'))
        return rows

    def test_coverage_exact_boundary_overlap(self):
        r=v.coverage_index(self.coverage_rows())
        self.assertEqual((r['native_product_slots'],r['unique_nonconflicting_products'],
                          r['exact_overlap_slots'],r['covered_hours']),(4,3,1,2))
        self.assertFalse(r['flash_deduplication_verified'])
        self.assertFalse(r['detection_coverage_verified'])

    def test_coverage_conflicting_native_identity(self):
        r=v.coverage_index(self.coverage_rows('d'*64))
        self.assertEqual((r['covered_hours'],r['unknown_hours']),(0,2))
        self.assertEqual(r['unique_nonconflicting_products'],2)
        self.assertEqual(r['conflicting_products'][0]['product'],'a')
        self.assertEqual(r['exact_overlap_slots'],0)

    def test_coverage_gap_not_zero_lightning(self):
        r=v.coverage_index(self.coverage_rows(include_gap=True))
        self.assertEqual((r['expected_hours'],r['covered_hours'],r['unknown_hours']),(3,2,1))
        self.assertAlmostEqual(r['archive_hour_coverage'],2/3)
        self.assertEqual(r['windows'][2]['state'],'MISSING_NO_RECEIPT')

    def test_coverage_invalid_sha_rejected(self):
        with self.assertRaises(ValueError):
            v.coverage_index(self.coverage_rows('invalid'))


if __name__=='__main__':
    unittest.main()
