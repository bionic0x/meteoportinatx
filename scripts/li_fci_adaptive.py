"""Pure adaptive observation policy: evidence-bound hot cache, never an archive."""
from datetime import datetime, timezone
import re

MAX_AGE=90*60
DOMAINS=('portinatx','pirineo')


def timestamp(value):
    dt=datetime.fromisoformat(value.replace('Z','+00:00'))
    if dt.tzinfo is None or dt.utcoffset().total_seconds()!=0:
        raise ValueError('UTC required')
    return dt.timestamp()


def plan(li,state,now,unstable=False):
    """Unknown LI always requests 10 min. Cached FCI is never a new observation."""
    t=now.astimezone(timezone.utc).timestamp()
    activity=state.get('activity_utc')
    try:
        a=timestamp(activity) if activity else None
        if a is not None and not 0<=t-a<=3600:
            a=None
    except (ValueError,TypeError):
        a=None
    try:
        age=t-timestamp(li['through'])
        counts=[li['counts'][k]['30']['250'] for k in DOMAINS]
        fresh=(li['state']=='FRESH' and type(li['errors']) is int and li['errors']==0 and
               0<=age<=600 and all(type(x) is int and x>=0 for x in counts))
    except (ValueError,TypeError,KeyError):
        fresh=False
        counts=[]
    if unstable or (fresh and any(counts)):
        a=t
    minutes=30 if fresh and a is None and not unstable else 10
    last=state.get('fci')
    reusable=False
    age=None
    try:
        age=t-timestamp(last['sensing_end'])
        reusable=(0<=age<=MAX_AGE and last['verified'] is True and
                  re.fullmatch(r'[0-9a-f]{64}',last['receipt_sha256']) is not None and
                  re.fullmatch(r'[0-9a-f]{64}',last['crop_sha256']) is not None)
    except (ValueError,TypeError,KeyError,AttributeError):
        pass
    due=(not reusable or age is None or age>=minutes*60 or
         (minutes==10 and state.get('minutes')==30))
    return dict(minutes=minutes,due=due,reusable_context=reusable,
                reason='CALM' if minutes==30 else 'ALERT_OR_UNKNOWN',
                activity_utc=datetime.fromtimestamp(a,timezone.utc).isoformat() if a is not None else None,
                cached_age_seconds=age if reusable else None,new_observation=False,
                archive_certified=False,operational=False)
