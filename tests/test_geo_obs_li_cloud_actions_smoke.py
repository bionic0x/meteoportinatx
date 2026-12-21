"""Offline exact-stage rehearsal and namespace isolation tests."""
import copy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'scripts'),
              str(Path(__file__).resolve().parents[1]/'src')]
import li_cloud_actions_smoke as smoke
import li_cloud_actions as actions
import li_cloud_store as cloud
import li_cloud_queue as queue
from archive_store import LocalStore
from test_geo_obs_li_cloud_actions import FakeCAS
from test_geo_obs_li_cloud_store import CloudStore


class SmokeTests(unittest.TestCase):
    def test_three_cold_stages_with_immutable_source(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);original=base/'original';original.mkdir()
            folder,r=CloudStore().fixture(original)
            remote=LocalStore(base/'remote');published=cloud.publish(remote,folder)
            scoped=smoke.ScopedStore(remote);backend=FakeCAS()
            with patch.multiple(smoke,START=r['query_start'],RECEIPT=r['receipt_sha256'],
                    MARKER=published['marker_sha256'],SNAPSHOT=published['snapshot_sha256']):
                for stage in range(3):
                    root=base/f'runner-{stage}';root.mkdir()
                    journal=actions.Journal(backend)
                    if stage==0:
                        self.assertEqual(smoke.stage_one(scoped,journal,root),'CHECKPOINT_INTENT_PERSISTED')
                        self.assertEqual(queue.head(scoped),(0,None))
                    elif stage==1:
                        self.assertEqual(smoke.stage_two(remote,scoped,journal,root),
                                         'COLD_CHECKPOINT_RECOVERED_HOUR_INTENT_PERSISTED')
                        self.assertIsNone(scoped.stat(published['marker']))
                    else:
                        def replay(snapshot,expected):
                            self.assertEqual(cloud.digest(snapshot.read_bytes()),expected)
                            return dict(state='STRICT_REPLAY_MATCH',decoded_cycles=7,max_absolute_difference_m=0)
                        self.assertEqual(smoke.stage_three(scoped,journal,root,replay),
                                         'COLD_HOUR_RECOVERED_STRICT_REPLAY_PASS')
                self.assertEqual(queue.head(remote),(0,None))
                self.assertEqual(queue.head(scoped)[0],2)
                self.assertEqual(remote.stat(published['marker'])['sha256'],published['marker_sha256'])
                self.assertEqual(len(list((remote.root/smoke.NAMESPACE/'verifications').glob('*.json'))),1)
                with self.assertRaises(ValueError):smoke.stage_one(scoped,actions.Journal(backend),root)

    def test_namespace_rejects_unscoped_keys(self):
        with tempfile.TemporaryDirectory() as d:
            s=smoke.ScopedStore(LocalStore(Path(d)))
            with self.assertRaises(ValueError):s.put('production/marker',b'no')

if __name__=='__main__':unittest.main()
