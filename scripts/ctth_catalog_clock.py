"""Retrospective catalogue clock proxy, never proof of live availability."""
from datetime import datetime, timedelta
from statistics import median

COLLECTIONS=('0662','0681','0691')
DELAYS=(0,5,10,15,20,30,60)


def require(ok,msg):
    if not ok:
        raise ValueError(msg)


def utc(value):
    dt=datetime.fromisoformat(value.replace('Z','+00:00'))
    require(dt.utcoffset()==timedelta(0),'UTC required')
    return dt


def align(catalog,start,end):
    require(set(catalog)=={k+'.json' for k in COLLECTIONS},'catalog layout')
    require(start.utcoffset()==end.utcoffset()==timedelta(0) and
            start.minute%10==end.minute%10==0 and
            start.second==end.second==start.microsecond==end.microsecond==0 and
            0<(end-start).total_seconds()<=31*86400,'window bounds')
    count=int((end-start).total_seconds()/600)
    slots=[start+timedelta(minutes=10*i) for i in range(count)]
    sources={}
    for k in COLLECTIONS:
        rows={}
        identities=set()
        records=catalog[k+'.json']
        require(len(records)<=5000,'catalog record cap')
        for product,r in records:
            require(product not in identities and r['identifier']==product and
                    r['parentIdentifier']=='EO:EUM:DAT:'+k,'catalog identity')
            identities.add(product)
            a,b=map(utc,r['date'].split('/'))
            u=utc(r['updated'])
            require(a<b<=u,'catalog chronology')
            slot=a.replace(minute=a.minute//10*10,second=0,microsecond=0)
            if not start<=slot<end:
                continue
            require(slot not in rows,'ambiguous nominal slot')
            offset=(a-slot).total_seconds()
            duration=(b-a).total_seconds()
            require((k=='0662' and 0<=offset<=15 and 540<=duration<=600) or
                    (k=='0681' and offset==0 and duration==600) or
                    (k=='0691' and 0<=offset<=15 and duration==600),'unexpected sensing support')
            rows[slot]=(a,b,u)
        sources[k]=rows
    availability=[]
    for delay in DELAYS:
        counts={k:0 for k in COLLECTIONS}
        joint=0
        for slot in slots:
            deadline=slot+timedelta(minutes=10+delay)
            ready={k:slot in sources[k] and max(sources[k][slot][1:])<=deadline for k in COLLECTIONS}
            for k in COLLECTIONS:
                counts[k]+=int(ready[k])
            joint+=int(all(ready.values()))
        availability.append(dict(minutes_after_nominal_close=delay,by_collection=counts,joint=joint))
    summary={}
    for k,rows in sources.items():
        lags=[(u-b).total_seconds() for a,b,u in rows.values()]
        summary[k]=dict(slots=len(rows),min_seconds=min(lags) if lags else None,
                        median_seconds=median(lags) if lags else None,max_seconds=max(lags) if lags else None)
    return dict(schema='catalog-clock-proxy-v1',state='RETROSPECTIVE_CATALOG_PROXY',
                start=start.isoformat(),end=end.isoformat(),expected_slots=count,
                collections=summary,availability=availability,
                nominal_slot_not_identical_sensing_support=True,
                first_availability_verified=False,ingest_latency_verified=False,
                predictive_skill_verified=False,operational=False)


def gate(row,decision_utc):
    """For replay only: suppress future catalogue versions, not certify known-at-time."""
    decision=utc(decision_utc)
    end=utc(row['slot_end'])
    updated=utc(row['catalog_updated'])
    require(updated>=end,'catalog chronology')
    return dict(state='CATALOG_PROXY_ELIGIBLE' if max(end,updated)<=decision else 'HOLD_NOT_YET_CATALOG_UPDATED',
                decision_utc=decision.isoformat(),catalog_updated=updated.isoformat(),
                first_availability_verified=False,known_at_time_verified=False,
                selected_correction=None,operational=False)
