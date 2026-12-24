import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import li_v3_restore_evidence as e


class Evidence(unittest.TestCase):
    def setUp(self):
        self.archive=Mock()
        self.archive.canonical.side_effect=lambda d:json.dumps(d,sort_keys=True,separators=(',',':')).encode()
        self.archive.sha.side_effect=lambda b:hashlib.sha256(b).hexdigest()
        self.hour=e.gap.utc_hour('2026-12-20T14:00:00+00:00')
        self.source=self.sign(dict(state='CAPTURE_RESTORED_COMPLETE',sequence_native_complete=True,
            query_start=self.hour.isoformat(),query_end=(self.hour+e.gap.HOUR).isoformat(),
            snapshot_sha256='a'*64,replay_receipt_sha256='b'*64,decoded_cycles=7,catalogue_cycles=7))
        self.replay=self.sign(dict(state='RESTORED_REPLAY_MATCH',sequence_native_complete=True,
            expected_archive_sha256='a'*64,replay_receipt_sha256='b'*64,decoded_cycles=7,catalogue_cycles=7))
        self.marker=dict(schema=e.native.SCHEMA,run_id='123',complete=True,source='capture-'+'c'*32,
                         snapshot_sha256='a'*64,receipt_sha256=self.source['receipt_sha256'])

    def sign(self,d):
        d=dict(d)
        d.pop('receipt_sha256',None)
        d['receipt_sha256']=self.archive.sha(self.archive.canonical(d))
        return d

    def build(self):
        return e.build(self.archive,'456','123',self.hour,self.marker,self.source,self.replay)

    def test_hash_linked_evidence(self):
        d=self.build()
        self.assertFalse(d['scheduled_execution_verified'])
        self.assertEqual(d['replay'],self.replay)

    def test_mismatch_refused_even_with_new_digest(self):
        self.replay['expected_archive_sha256']='d'*64
        self.replay=self.sign(self.replay)
        with self.assertRaises(ValueError):
            self.build()

    def test_tamper_refused(self):
        d=self.build()
        d['replay']['decoded_cycles']=6
        with self.assertRaises(ValueError):
            e.validate(d,self.archive,'456','123',self.hour)

    def test_wrong_hour_refused(self):
        with self.assertRaises(ValueError):
            e.validate(self.build(),self.archive,'456','123',self.hour+e.gap.HOUR)

    def test_no_existing_namespace_write(self):
        drive=e.EvidenceDrive(Mock(),'root',e.evidence_name('456','123'))
        with patch.object(drive,'find',return_value={'id':'old'}):
            with self.assertRaises(ValueError):
                drive.make_folder('root',drive.name)
        drive.session.request.assert_not_called()

    def test_only_new_evidence_file(self):
        drive=e.EvidenceDrive(Mock(),'root',e.evidence_name('456','123'))
        drive.folder='new'
        for parent,name in [('root','evidence.json'),('new','snapshot.zip')]:
            with self.assertRaises(ValueError):
                drive.upload(parent,name,b'x','application/json')
        drive.session.request.assert_not_called()


if __name__=='__main__':
    unittest.main()
