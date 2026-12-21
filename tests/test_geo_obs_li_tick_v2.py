import json
import os
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

runner=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(runner/'scripts'),str(runner/'src')]
import geo_obs_li_archive as archive
import li_tick_v2 as v

NOW=datetime(2026,12,21,8,8,10,tzinfo=timezone.utc)
ROOT=Path('/private')

def row(h,state):
    start=datetime(2026,12,21,h,tzinfo=timezone.utc)
    return dict(query_start=start.isoformat(),query_end=(start+v.gap.HOUR).isoformat(),state=state,attempts=[])

def plan(*rows): return {'windows':list(rows),'rejected':[]}


def synthetic_snapshot(root, archive):
    import hashlib
    name = 'W_XX-EUMETSAT-Darmstadt,IMG+SAT,MTI1+LI-2-LFL--FD--x-x--ARC-x_C_EUMT_20261220121021_L2PF_OPE_20261220120003_20261220121003_N__O_0073_0000'
    cat=b'synthetic catalogue'; native=b'synthetic native bytes, not a decoded LI product'
    c=root/'fixture-catalogue'; r=root/'fixture-replay'; f=root/(name+'.zip'); z=root/'fixture.zip'
    c.write_bytes(cat); f.write_bytes(native)
    report=dict(catalogue_sha256=archive.sha(cat),catalogue_cycles=1,decoded_cycles=1,sequence_native_complete=True,
                operational=False,ledger_eligible=False,query_start='2026-12-20T12:00:00+00:00',query_end='2026-12-20T13:00:00+00:00',
                catalogue_contiguous=True,catalogue_query_covered=True,products=[dict(product=name,state='NATIVE_DIAGNOSTIC_ONLY',sha256=archive.sha(native),md5=hashlib.md5(native).hexdigest(),bytes=len(native))])
    report['receipt_sha256']=archive.sha(archive.canonical(report));r.write_bytes(archive.canonical(report));archive.capture(c,r,root,z)
    return z

class Tick(unittest.TestCase):
    def test_latest_then_oldest(self):
        a,b,c=row(5,'MISSING_NO_RECEIPT'),row(6,'MISSING_NO_RECEIPT'),row(7,'MISSING_NO_RECEIPT')
        latest,gap=v.latest_and_gap(plan(a,b,c))
        self.assertEqual((latest,gap),(c,a))

    def test_dry_run_no_acquisition_or_writes(self):
        with tempfile.TemporaryDirectory() as d:
            with patch.object(v,'choices',return_value=plan(row(7,'UNKNOWN_OR_NO_DATA'))):
                result=v.cycle(Path(d),runner,archive,clock=lambda:NOW,acquire=lambda *args: self.fail('unexpected acquisition'))
                self.assertFalse(result['executed']);self.assertEqual(list(Path(d).iterdir()),[])

    def test_latest_success_one_backfill(self):
        a,b=row(6,'MISSING_NO_RECEIPT'),row(7,'MISSING_NO_RECEIPT'); c=row(7,v.COMPLETE)
        called=[]
        def acquire(runner,root,row,deadline): called.append(row['query_start']);return {'state':'CHILD_EXITED','exit_code':0}
        with tempfile.TemporaryDirectory() as d,patch.object(v,'choices',side_effect=[plan(a,b),plan(a,c),plan(row(6,v.COMPLETE),c)]):
            result=v.cycle(Path(d),runner,archive,execute=True,clock=lambda:NOW,acquire=acquire)
            self.assertEqual(called,[b['query_start'],a['query_start']]);self.assertEqual(result['state'],'LATEST_LOCAL_COMPLETE');self.assertEqual(len(list((Path(d)/'tick-journal').glob('*.json'))),1)

    def test_failure_blocks_backfill(self):
        a,b=row(6,'MISSING_NO_RECEIPT'),row(7,'MISSING_NO_RECEIPT');called=[]
        def acquire(runner,root,row,deadline): called.append(row);return {'state':'CHILD_EXITED','exit_code':2}
        with tempfile.TemporaryDirectory() as d,patch.object(v,'choices',return_value=plan(a,b)):
            result=v.cycle(Path(d),runner,archive,execute=True,clock=lambda:NOW,acquire=acquire)
            self.assertEqual(called,[b]);self.assertEqual(result['state'],'LATEST_INCOMPLETE')

    def test_no_newer_window_displaced(self):
        a,b,c=row(6,'MISSING_NO_RECEIPT'),row(7,v.COMPLETE),row(8,'MISSING_NO_RECEIPT')
        with tempfile.TemporaryDirectory() as d,patch.object(v,'choices',side_effect=[plan(a,b),plan(b,c),plan(b,c)]):
            r=v.cycle(Path(d),runner,archive,execute=True,clock=lambda:NOW,acquire=lambda *args:self.fail('newer hour must not be displaced'))
            self.assertEqual(r['state'],'LATEST_INCOMPLETE')

    def test_deadline(self):
        self.assertEqual(v.next_tick(NOW).hour,9)
        with patch.object(v.subprocess,'Popen',side_effect=AssertionError('unexpected process')):
            self.assertEqual(v.child(runner,ROOT,row(7,'MISSING_NO_RECEIPT'),NOW+v.timedelta(seconds=100),clock=lambda:NOW)['state'],'DEFERRED_NEAR_NEXT_TICK')

    def test_real_archive_mirror_and_conflict(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'root';dest=Path(d)/'dest';root.mkdir();dest.mkdir();folder=root/('capture-'+'a'*32);folder.mkdir();source=Path(os.environ['LI_TEST_ARCHIVE']) if os.environ.get('LI_TEST_ARCHIVE') else synthetic_snapshot(root,archive);info=archive.verify(source)
            with zipfile.ZipFile(source) as z: rep=json.loads(z.read('replay.json'))
            (folder/'snapshot.zip').write_bytes(source.read_bytes())
            r={k:rep[k] for k in ('query_start','query_end','catalogue_sha256','sequence_native_complete','decoded_cycles','catalogue_cycles','operational','ledger_eligible')};r.update(schema='li-hourly-attempt-v1',state='CAPTURE_RESTORED_COMPLETE',snapshot_sha256=info['archive_sha256'],replay_receipt_sha256=rep['receipt_sha256']);r['receipt_sha256']=archive.sha(archive.canonical(r));(folder/'hourly-receipt.json').write_bytes(archive.canonical(r))
            rows=v.gap.plan(root,v.gap.utc_hour(rep['query_start']),v.gap.utc_hour(rep['query_end']),NOW,archive)['windows'];self.assertEqual(len(v.mirror(root,dest,rows,archive)),1);self.assertEqual(v.mirror(root,dest,rows,archive),[])
            z=dest/folder.name/'snapshot.zip'; z.write_bytes(b'changed')
            with self.assertRaises(ValueError): v.mirror(root,dest,rows,archive)
            self.assertEqual(z.read_bytes(),b'changed')


class Preview(unittest.TestCase):
    def test_preview_preserves_schedule_and_original(self):
        import plistlib
        import li_agent_preview as ap
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); exe=base/'python';exe.touch()
            cfg={'Label':ap.LABEL,'StartCalendarInterval':{'Minute':8},'RunAtLoad':False,'ProgramArguments':[str(exe),str(base/'scripts/geo_obs_li_hourly.py'),str(base/'private'),'--live'],'Umask':63}
            raw=plistlib.dumps(cfg); new=plistlib.loads(ap.preview(raw));self.assertEqual(new['StartCalendarInterval'],cfg['StartCalendarInterval']);self.assertEqual(new['Umask'],63);self.assertEqual(plistlib.loads(raw),cfg);self.assertIn('--execute',new['ProgramArguments'])
            with self.assertRaises(ValueError):ap.preview(raw,base/'private')


class TickV21(unittest.TestCase):
    def test_persistent_queue_retains_old_gap_and_rotates(self):
        import sqlite3
        import li_tick_v21 as w
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'queue.sqlite3'
            db=sqlite3.connect(path); w.init(db)
            a,b,c=row(5,'MISSING_NO_RECEIPT'),row(6,'MISSING_NO_RECEIPT'),row(7,v.COMPLETE)
            w.remember(db,[a,b,c])
            w.mark_attempt(db,a,{'state':'CHILD_EXITED','exit_code':2},NOW)
            db.close()
            db=sqlite3.connect(path)
            w.remember(db,[b,c])
            self.assertEqual(w.due_hours(db,NOW,c['query_start']),[b['query_start']])
            self.assertIn(a['query_start'],w.due_hours(db,NOW+v.timedelta(minutes=16),c['query_start']))
            w.remember(db,[row(5,v.COMPLETE)])
            self.assertNotIn(a['query_start'],w.due_hours(db,NOW+v.timedelta(hours=8),c['query_start']))
            db.close()

    def test_deferred_distinct_from_failed_and_degraded(self):
        import li_tick_v21 as w
        self.assertEqual(w.classify(row(7,'MISSING_NO_RECEIPT'),[dict(role='LATEST',state='DEFERRED_NEAR_NEXT_TICK')]),'LATEST_DEFERRED')
        self.assertEqual(w.classify(row(7,v.COMPLETE),[dict(role='BACKFILL',state='CHILD_EXITED',exit_code=2,verified_complete=False)]),'DEGRADED')
        self.assertEqual(w.classify(row(7,v.COMPLETE),[dict(role='BACKFILL',state='CHILD_EXITED',exit_code=0,verified_complete=False)]),'DEGRADED')
        self.assertEqual(w.classify(row(7,v.COMPLETE),[dict(role='BACKFILL',state='CHILD_EXITED',exit_code=0,verified_complete=True)]),'LATEST_LOCAL_COMPLETE')

    def test_deferred_not_charged_as_retry(self):
        import sqlite3
        import li_tick_v21 as w
        with sqlite3.connect(':memory:') as db:
            w.init(db); a=row(5,'MISSING_NO_RECEIPT');w.remember(db,[a])
            w.mark_attempt(db,a,{'state':'DEFERRED_NEAR_NEXT_TICK'},NOW)
            self.assertEqual(db.execute('SELECT tries,due FROM hours').fetchone(),(0,0.0))


    def test_sync_queue_acknowledges_existing_verified_bytes(self):
        import sqlite3
        import li_tick_v21 as w
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'root';dest=Path(d)/'dest';root.mkdir();dest.mkdir()
            folder=root/('capture-'+'b'*32);folder.mkdir()
            source=synthetic_snapshot(root,archive);info=archive.verify(source)
            with zipfile.ZipFile(source) as z: rep=json.loads(z.read('replay.json'))
            (folder/'snapshot.zip').write_bytes(source.read_bytes())
            r={k:rep[k] for k in ('query_start','query_end','catalogue_sha256','sequence_native_complete','decoded_cycles','catalogue_cycles','operational','ledger_eligible')}
            r.update(schema='li-hourly-attempt-v1',state='CAPTURE_RESTORED_COMPLETE',snapshot_sha256=info['archive_sha256'],replay_receipt_sha256=rep['receipt_sha256'])
            r['receipt_sha256']=archive.sha(archive.canonical(r))
            (folder/'hourly-receipt.json').write_bytes(archive.canonical(r))
            rows=v.gap.plan(root,v.gap.utc_hour(rep['query_start']),v.gap.utc_hour(rep['query_end']),NOW,archive)['windows']
            with sqlite3.connect(':memory:') as db:
                w.init(db);w.remember(db,rows)
                self.assertEqual(len(w.sync_pending(root,dest,db,archive,lambda:NOW)),1)
                self.assertEqual(db.execute('SELECT count(*) FROM mirrored').fetchone()[0],1)
                self.assertEqual(w.sync_pending(root,dest,db,archive,lambda:NOW),[])
                db.execute('DELETE FROM mirrored');db.commit()
                self.assertEqual(w.sync_pending(root,dest,db,archive,lambda:NOW),[])
                self.assertEqual(db.execute('SELECT count(*) FROM mirrored').fetchone()[0],1)


class AgentV21(unittest.TestCase):
    def fixture(self, base):
        import plistlib
        import li_agent_v21 as a
        python=base/'python';python.touch()
        scripts=base/'scripts';scripts.mkdir()
        original=scripts/'geo_obs_li_hourly.py';original.touch()
        script=scripts/'li_tick_v21.py';script.touch()
        root=base/'private';root.mkdir()
        drive=base/'drive';drive.mkdir()
        cfg=dict(Label=a.LABEL,StartCalendarInterval={'Minute':8},RunAtLoad=False,
                 ProgramArguments=[str(python),str(original),str(root),'--live'],Umask=63)
        return cfg,plistlib.dumps(cfg),script,root,drive

    def test_preview_keeps_original_schedule_and_environment(self):
        import plistlib
        import li_agent_v21 as a
        with tempfile.TemporaryDirectory() as d:
            cfg,raw,script,root,drive=self.fixture(Path(d))
            result=plistlib.loads(a.preview(raw,script,drive))
            self.assertEqual(result['Label'],cfg['Label'])
            self.assertEqual(result['StartCalendarInterval'],{'Minute':8})
            self.assertEqual(result['Umask'],63)
            self.assertFalse(result['RunAtLoad'])
            self.assertEqual(result['ProgramArguments'][1],str(script))
            self.assertEqual(plistlib.loads(raw),cfg)
            with self.assertRaises(ValueError): a.preview(raw,script,root)
            cfg['KeepAlive']=True
            with self.assertRaises(ValueError): a.preview(plistlib.dumps(cfg),script,drive)

    def test_idle_guard_refuses_running_and_wrong_minute(self):
        import li_agent_v21 as a
        import subprocess
        t=NOW.replace(minute=20)
        with patch.object(a,'call',return_value=subprocess.CompletedProcess([],0,'state = running\\npid = 123\\n','')):
            with self.assertRaises(ValueError): a.assert_idle('gui/501',t)
        with patch.object(a,'call',return_value=subprocess.CompletedProcess([],0,'state = not running\\n','')):
            a.assert_idle('gui/501',t)
            with self.assertRaises(ValueError): a.assert_idle('gui/501',NOW)

    def test_swap_restores_original_when_bootstrap_fails(self):
        import subprocess
        import li_agent_v21 as a
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);cfg,raw,script,root,drive=self.fixture(base)
            proposed=a.preview(raw,script,drive)
            path=base/'agent.plist';path.write_bytes(raw)
            bootstraps=[]
            def ctl(*args,**kwargs):
                if args[0]=='bootstrap':
                    bootstraps.append(path.read_bytes())
                    if len(bootstraps)==1: raise subprocess.CalledProcessError(1,args)
                return subprocess.CompletedProcess(args,0,'','')
            with patch.object(a.sys,'platform','darwin'),patch.object(a,'assert_idle'),patch.object(a,'call',side_effect=ctl):
                with self.assertRaises(subprocess.CalledProcessError): a.swap(path,raw,proposed,root)
            self.assertEqual(bootstraps,[proposed,raw])
            self.assertEqual(path.read_bytes(),raw)

if __name__=='__main__':unittest.main()
