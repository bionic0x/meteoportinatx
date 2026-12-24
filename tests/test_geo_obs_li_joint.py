import importlib.util
import sys
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
HAS_LIBS = all(importlib.util.find_spec(x) is not None for x in ('numpy','h5py','pyproj'))
if HAS_LIBS:
    import li_v3_joint as j


@unittest.skipUnless(HAS_LIBS,'optional scientific libraries; required in dedicated CI')
class Joint(unittest.TestCase):
    def setUp(self):
        self.hour=j.gap.utc_hour('2026-12-20T14:00:00+00:00')
        self.stop=self.hour+j.gap.HOUR
        self.li={'source':{'query_start':self.hour.isoformat(),'query_end':self.stop.isoformat()}}
        self.fci={'source':{'target_utc':self.stop.isoformat(),
                            'sensing_end':(self.stop-timedelta(seconds=35)).isoformat()}}

    def test_alignment(self):
        self.assertEqual(j.alignment(self.li,self.fci,self.hour),-35)

    def test_stale_scene(self):
        self.fci['source']['sensing_end']=(self.stop-timedelta(seconds=601)).isoformat()
        with self.assertRaises(ValueError):
            j.alignment(self.li,self.fci,self.hour)

    def test_future_scene(self):
        self.fci['source']['sensing_end']=(self.stop+timedelta(seconds=1)).isoformat()
        with self.assertRaises(ValueError):
            j.alignment(self.li,self.fci,self.hour)

    def test_target_identity(self):
        self.fci['source']['target_utc']=self.hour.isoformat()
        with self.assertRaises(ValueError):
            j.alignment(self.li,self.fci,self.hour)

    def test_metadata_refuses_foreign_workflow(self):
        session=Mock()
        response=session.get.return_value
        response.status_code=200
        response.json.return_value=dict(id=123,repository={'full_name':j.REPO},
                                        path='other.yml',run_attempt=1,event='schedule')
        with self.assertRaises(ValueError):
            j.run_info('123',session,None)

    def test_scheduled_write_guard_and_historical_read_compatibility(self):
        meta=dict(event='schedule',head_branch='main',path=j.WORKFLOW,run_attempt=1)
        j.require_scheduled_write(meta)
        for key,value in [('event','pull_request'),('event','workflow_dispatch'),
                          ('head_branch','release/0.8.0-dev'),('run_attempt',2),
                          ('path','other.yml')]:
            with self.assertRaises(ValueError):
                j.require_scheduled_write(dict(meta,**{key:value}))
        session=Mock()
        response=session.get.return_value
        response.status_code=200
        response.json.return_value=dict(id=123,repository={'full_name':j.REPO},
            path=j.WORKFLOW,run_attempt=1,event='pull_request',head_sha='a'*40,
            head_branch='geo-obs-li-v3-drive-reconciliation',
            created_at=self.stop.isoformat(),updated_at=self.stop.isoformat(),
            status='completed',conclusion='success')
        historical=j.run_info('123',session,None)
        self.assertEqual(historical['event'],'pull_request')
        with self.assertRaises(ValueError):
            j.require_scheduled_write(historical)

    def test_workflow_all_live_jobs_schedule_only(self):
        path=Path(__file__).resolve().parents[1]/j.WORKFLOW
        source=path.read_text()
        self.assertNotIn('pull_request',source)
        self.assertEqual(source.count("github.event_name == 'schedule'"),7)
        self.assertEqual(source.count("github.ref == 'refs/heads/main'"),7)
        self.assertEqual(source.count("vars.GEO_OBS_NATIVE_RECURRENCE == 'activo'"),7)
        self.assertEqual(source.count("ref: ${{ github.sha }}"),7)

    def test_select_preceding_fci(self):
        a,b=Mock(),Mock()
        a.sensing_end=self.stop-timedelta(seconds=35)
        b.sensing_end=self.stop+timedelta(seconds=1)
        coll=Mock()
        coll.search.return_value=[a,b]
        self.assertIs(j.fci.select_product(coll,self.stop+timedelta(minutes=8),self.stop),a)

    def test_recurrence_rejects_late_and_duplicates(self):
        start=self.hour
        end=start+timedelta(hours=24)
        rows=[]
        for i in range(24):
            h=start+i*j.gap.HOUR
            t=h+j.gap.HOUR
            rows.append(dict(query_start=h.isoformat(),query_end=t.isoformat(),
                started_utc=t.isoformat(),finished_utc=(t+timedelta(minutes=10)).isoformat(),
                event='schedule',workflow_path=j.WORKFLOW,head_sha='a'*40,run_attempt=1,
                run_id=str(i+1),conclusion='success',native_complete=True,
                independent_restore_verified=True,evidence_readback_verified=True,historical=False))
        now=end+timedelta(hours=1)
        good=j.recurrence.evaluate(start,end,now,rows,j.WORKFLOW,'a'*40)
        self.assertTrue(good['input_acceptance_pass'])
        self.assertFalse(good['recurring_restore_verified'])
        rows[0]['finished_utc']=(start+j.gap.HOUR+timedelta(minutes=16)).isoformat()
        self.assertFalse(j.recurrence.evaluate(start,end,now,rows,j.WORKFLOW,'a'*40)['input_acceptance_pass'])
        rows[1]['run_id']=rows[0]['run_id']
        self.assertLess(j.recurrence.evaluate(start,end,now,rows,j.WORKFLOW,'a'*40)['qualified_hours'],24)


if __name__=='__main__':
    unittest.main()
