import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import li_fci_adaptive as a


class Adaptive(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,21,15,tzinfo=timezone.utc)
        self.li=dict(state='FRESH',errors=0,through=self.now.isoformat(),
                     counts={k:{'30':{'250':0}} for k in a.DOMAINS})
        self.state=dict(minutes=30,fci=dict(sensing_end=(self.now-timedelta(minutes=12)).isoformat(),
                        verified=True,receipt_sha256='a'*64,crop_sha256='b'*64))

    def test_calm_reuse(self):
        r=a.plan(self.li,self.state,self.now)
        self.assertEqual(r['minutes'],30)
        self.assertFalse(r['due'])
        self.assertTrue(r['reusable_context'])
        self.assertFalse(r['new_observation'])

    def test_missing_li_accelerates(self):
        r=a.plan({},self.state,self.now)
        self.assertEqual(r['minutes'],10)
        self.assertTrue(r['due'])

    def test_activity_accelerates(self):
        self.li['counts']['pirineo']['30']['250']=1
        r=a.plan(self.li,self.state,self.now)
        self.assertEqual(r['minutes'],10)
        self.assertTrue(r['due'])

    def test_expired_cache(self):
        self.state['fci']['sensing_end']=(self.now-timedelta(minutes=91)).isoformat()
        r=a.plan(self.li,self.state,self.now)
        self.assertTrue(r['due'])
        self.assertFalse(r['reusable_context'])

    def test_invalid_hash(self):
        self.state['fci']['crop_sha256']='bad'
        self.assertFalse(a.plan(self.li,self.state,self.now)['reusable_context'])


if __name__=='__main__':
    unittest.main()
