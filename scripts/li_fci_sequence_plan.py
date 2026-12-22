"""Bounded 3–6 scene native FCI research selection; no credential handling."""
from datetime import datetime, timedelta, timezone
from itertools import islice
import re
import li_fci_exact_selection as exact

MIN_SCENES=3
MAX_SCENES=6
MAX_RESULTS=12


def ids(run_id,count):
    exact.require(isinstance(run_id,str) and re.fullmatch(r'[0-9]{1,18}',run_id)
                  and type(count) is int and MIN_SCENES<=count<=MAX_SCENES,'bounded sequence identity')
    return [run_id+f'{i:02d}' for i in range(1,count+1)]


def end(product):
    t=product.sensing_end
    exact.require(isinstance(t,datetime),'provider timestamp')
    return t.replace(tzinfo=timezone.utc) if t.tzinfo is None else t.astimezone(timezone.utc)


def windows(names,now):
    exact.require(isinstance(names,(list,tuple)) and MIN_SCENES<=len(names)<=MAX_SCENES
                  and all(isinstance(n,str) for n in names) and len(set(names))==len(names),
                  'distinct ordered native product identities')
    exact.require(now.tzinfo is not None and now.utcoffset()==timedelta(0),'UTC clock')
    intervals=[exact.parse_id(n) for n in names]
    times=[b for _,b in intervals]
    exact.require(times[-1]<=now and all(598<=(b-a).total_seconds()<=602
                  for a,b in zip(times,times[1:])),'sequence must be consecutive and not future')
    return intervals


def select(collection,count,now,requested=None):
    ids('1',count)
    exact.require(now.tzinfo is not None and now.utcoffset()==timedelta(0),'UTC clock')
    if requested is not None:
        intervals=windows(requested,now)
        exact.require(len(intervals)==count,'explicit count mismatch')
        lower=intervals[0][0]-timedelta(seconds=30)
        upper=min(now,intervals[-1][1]+timedelta(seconds=30))
    else:
        lower,upper=now-timedelta(minutes=70),now
    rows=list(islice(collection.search(dtstart=lower,dtend=upper),MAX_RESULTS+1))
    exact.require(len(rows)<=MAX_RESULTS,'bounded FCI catalogue')
    if requested is None:
        eligible=[p for p in rows if lower<=end(p)<=upper]
        exact.require(len({end(p) for p in eligible})==len(eligible),'ambiguous catalogue timestamps')
        selected=sorted(eligible,key=end)[-count:]
        exact.require(len(selected)==count,'incomplete latest sequence')
        names=[str(p) for p in selected]
    else:
        names=list(requested)
        selected=[]
        for name in names:
            matches=[p for p in rows if str(p)==name]
            exact.require(len(matches)==1,'historical scene absent or duplicated')
            selected.append(matches[0])
    validated=windows(names,now)
    exact.require(all(end(p)==b for p,(_,b) in zip(selected,validated)),
                  'native sensing identity mismatch')
    return selected
