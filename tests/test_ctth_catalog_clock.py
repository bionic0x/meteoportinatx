import sys
import unittest
from datetime import timedelta
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import ctth_catalog_clock as c


class Clock(unittest.TestCase):
    def setUp(self):
        self.start=c.utc('2026-10-19T00:00:00Z')
        self.end=self.start+timedelta(minutes=10)
        self.catalog={}
        for k,offset,duration,lag in [('0662',6,557,280),('0681',0,600,650),('0691',9,600,40)]:
            a=self.start+timedelta(seconds=offset)
            b=a+timedelta(seconds=duration)
            self.catalog[k+'.json']=[(k,dict(identifier=k,parentIdentifier='EO:EUM:DAT:'+k,
                date=a.isoformat()+'/'+b.isoformat(),updated=(b+timedelta(seconds=lag)).isoformat()))]

    def test_deadlines(self):
        r=c.align(self.catalog,self.start,self.end)
        d={x['minutes_after_nominal_close']:x for x in r['availability']}
        self.assertEqual(d[5]['by_collection'],{'0662':1,'0681':0,'0691':1})
        self.assertEqual(d[10]['joint'],0)
        self.assertEqual(d[15]['joint'],1)
        self.assertFalse(r['first_availability_verified'])

    def test_missing_is_not_ready(self):
        self.catalog['0681.json']=[]
        r=c.align(self.catalog,self.start,self.end)
        self.assertEqual(r['availability'][-1]['joint'],0)
        self.assertIsNone(r['collections']['0681']['median_seconds'])

    def test_duplicate_slot_rejected(self):
        k='0681'
        _,r=self.catalog[k+'.json'][0]
        self.catalog[k+'.json'].append(('different',dict(r,identifier='different')))
        with self.assertRaises(ValueError):
            c.align(self.catalog,self.start,self.end)

    def test_no_future_catalog_update(self):
        row=dict(slot_end=self.end.isoformat(),catalog_updated=(self.end+timedelta(seconds=650)).isoformat())
        self.assertEqual(c.gate(row,(self.end+timedelta(minutes=10)).isoformat())['state'],
                         'HOLD_NOT_YET_CATALOG_UPDATED')
        r=c.gate(row,(self.end+timedelta(minutes=15)).isoformat())
        self.assertEqual(r['state'],'CATALOG_PROXY_ELIGIBLE')
        self.assertFalse(r['known_at_time_verified'])
        self.assertIsNone(r['selected_correction'])


if __name__=='__main__':
    unittest.main()
