"""Conservative 24-hour recurrence acceptance for independently checked evidence."""
from collections import Counter
from datetime import datetime, timedelta

import li_gap_recovery as gap
import li_drive_reconcile_v3 as v3


def evaluate(start,end,now,rows,workflow_path,head_sha):
    """Rows must be independently sourced scheduler metadata + verified private receipts.
    This pure validator does not authenticate inputs and cannot certify live recurrence alone.
    """
    v3.require(end-start==timedelta(hours=24),'exact 24-hour window')
    v3.require(end+timedelta(minutes=15)<=now,'window not mature')
    expected=[(start+i*gap.HOUR).isoformat() for i in range(24)]
    buckets={k:[] for k in expected}
    ids=Counter(str(r.get('run_id')) for r in rows)
    for r in rows:
        key=r.get('query_start')
        if key in buckets:
            buckets[key].append(r)
    states={}
    for key,records in buckets.items():
        state='MISSING_SCHEDULE_EVIDENCE'
        if len(records)>1:
            state='AMBIGUOUS_MULTIPLE_ATTEMPTS'
        elif records:
            r=records[0]
            try:
                hour=gap.utc_hour(key)
                stop=hour+gap.HOUR
                begun=datetime.fromisoformat(r['started_utc'])
                finished=datetime.fromisoformat(r['finished_utc'])
                valid=(r['event']=='schedule' and r['workflow_path']==workflow_path and
                       r['head_sha']==head_sha and r['run_attempt']==1 and
                       ids[str(r['run_id'])]==1 and
                       gap.utc_hour(r['query_end'])==stop and
                       stop<=begun<=finished<=now and r['conclusion']=='success' and
                       r['native_complete'] is True and r['independent_restore_verified'] is True and
                       r['evidence_readback_verified'] is True and r['historical'] is False)
                state=('ON_TIME' if finished<=stop+timedelta(minutes=15) else 'LATE') if valid else 'UNQUALIFIED'
            except (ValueError,TypeError,KeyError):
                state='UNQUALIFIED'
        states[key]=state
    counts=Counter(states.values())
    return dict(schema='li-v3-recurrence-candidate-v1',expected_hours=24,counts=dict(counts),
                qualified_hours=counts['ON_TIME']+counts['LATE'],on_time_hours=counts['ON_TIME'],
                input_acceptance_pass=counts['ON_TIME']==24,
                scheduler_metadata_independently_authenticated=False,
                recurring_restore_verified=False,operational=False,windows=states)
