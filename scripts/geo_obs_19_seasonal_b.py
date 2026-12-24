#!/usr/bin/env python3
"""Complementary frozen tranche, selected before observing masks."""
import geo_obs_16_seasonal_native as native

FIRST = native.BATCH
SECOND = (("T31TCH","01"),("T31TDG","04"),("T31TCH","07"),("T31TDG","10"))
assert not set(FIRST) & set(SECOND)
assert set(FIRST) | set(SECOND) == {(t,m) for t in native.BOUNDS for m in ("01","04","07","10")}
native.BATCH = SECOND
native.PREFIX = "geo/runs/s2-seasonal-native-20261220-b"

if __name__ == "__main__":
    raise SystemExit(native.main())
