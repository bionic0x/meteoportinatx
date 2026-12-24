"""Offline H10 shortwave audit. Never substitute a different day or an S2 proxy."""
from datetime import date
import math


def observed(records,day,zone,*,minimum_samples=10,minimum_fraction=.2,max_spread=.1):
    """Require independent same-day MODIS summaries for the requested region."""
    date.fromisoformat(day)
    out=dict(day=day,zone=zone,operational=False,albedo=None,reason='missing')
    data=records.get(day,{}).get(zone)
    if not data:
        return out
    if data['cells']<=0 or not 0<=data['common']<=data['cells']:
        raise ValueError('invalid common support')
    if data['common']/data['cells']<minimum_fraction:
        return dict(out,reason='coverage')
    values=[]
    for name in ('MOD10A1','MYD10A1'):
        rec=data.get(name,{})
        a=rec.get('albedo')
        if a is None or rec.get('albedo_n',0)<minimum_samples:
            return dict(out,reason='insufficient')
        if not math.isfinite(a) or not .01<=a<=1:
            raise ValueError('physical range')
        values.append(a)
    if abs(values[0]-values[1])>max_spread:
        return dict(out,reason='disagreement')
    return dict(out,reason='regional_sensitivity_only',albedo=sum(values)/2)


def shortwave(record,sw,reference=.8):
    if not math.isfinite(sw) or sw<0 or not 0<=reference<=1:
        raise ValueError('invalid forcing')
    if record.get('reason')!='regional_sensitivity_only':
        return None
    a=record.get('albedo')
    if a is None or not .01<=a<=1:
        raise ValueError('invalid albedo')
    return dict(absorbed=(1-a)*sw,delta=(reference-a)*sw)
