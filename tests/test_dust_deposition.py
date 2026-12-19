import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from dust_deposition import normalize, diagnose, advance, concentration


class DustContract(unittest.TestCase):
    def interval(self, **kw):
        args=dict(provider="MONARCH",unit="mg/m2",temporal_kind="preceding_3h_accumulation",
                  start_utc="2026-12-19T00:00:00Z",end_utc="2026-12-19T03:00:00Z",
                  cycle_utc="2026-12-19T00:00:00Z",source_cell="native:1",
                  support_id="fixture:1",source_sha256="a"*64,dry=20.,wet=80.)
        return normalize(**(args|kw))

    def test_normalization(self):
        a=self.interval()
        self.assertEqual((a["dry_mg_m2"],a["wet_mg_m2"]),(20.,80.))
        b=self.interval(provider="CAMS",unit="kg/m2/s",temporal_kind="interval_mean_flux",
                        dry=20/10800/1e6,wet=80/10800/1e6)
        self.assertAlmostEqual(b["dry_mg_m2"],20.)
        self.assertAlmostEqual(b["wet_mg_m2"],80.)
        self.assertFalse(b["source_readback_verified"])

    def test_reject_ambiguous_units_and_support(self):
        for kw in (dict(unit="ug/m3"),dict(end_utc="2026-12-19T04:00:00Z"),
                   dict(cycle_utc="2026-12-19T01:00:00Z"),dict(dry=-1.),
                   dict(source_sha256="bad"),dict(start_utc="2026-12-19T00:00:00"),
                   dict(provider="CAMS",unit="kg/m2/s",temporal_kind="instantaneous"),
                   dict(wet=float("nan"))):
            with self.subTest(kw=kw),self.assertRaises(ValueError):
                self.interval(**kw)

    def test_missing_not_zero(self):
        a=self.interval(wet=None)
        self.assertIsNone(a["wet_mg_m2"])
        self.assertEqual(a["status"],"UNKNOWN")
        with self.assertRaises(ValueError):
            advance({},a,dry_allocation={"ground":1.},wet_allocation={"ground":1.})

    def test_phase_support(self):
        a=self.interval()
        p={k:a[k] for k in ("start_utc","end_utc","support_id","source_sha256")}
        for r,s,status in ((1.,0.,"CONDITIONAL_RAIN_DUST"),(0.,1.,"CONDITIONAL_SNOW_DUST"),
                           (1.,1.,"CONDITIONAL_MIXED_PRECIPITATION_DUST"),
                           (0.,0.,"UNRESOLVED_WET_DUST_WITHOUT_MATCHED_PRECIPITATION"),
                           (None,1.,"UNKNOWN_PRECIPITATION_PHASE")):
            d=diagnose(a,p|dict(rain_mm=r,snow_swe_mm=s))
            self.assertEqual(d["status"],status)
            self.assertIsNone(d["snow_dust_mg_m2"])
            self.assertIsNone(d["observed_mud"])
        with self.assertRaises(ValueError):
            diagnose(a,p|dict(support_id="different",rain_mm=1.,snow_swe_mm=0.))

    def test_burial_preserves_old_layer(self):
        a=self.interval()
        initial={"old":10.,"new":0.}
        b=advance(initial,a,dry_allocation={"new":1.},wet_allocation={"new":1.})
        self.assertEqual(b["layers_mg_m2"],{"old":10.,"new":100.})
        self.assertEqual(initial,{"old":10.,"new":0.})
        self.assertEqual(b["mass_residual_mg_m2"],0.)
        self.assertIsNone(b["albedo"])

    def test_remap_and_washout(self):
        b=advance({"top":10.,"base":2.},self.interval(),
                  dry_allocation={"top":1.},wet_allocation={"top":.75,"ground":.25},
                  transfers=[("top","base",20.),("top","runoff",5.),("base","wind",1.)])
        self.assertEqual(b["layers_mg_m2"],{"top":65.,"base":21.})
        self.assertEqual(b["exports_mg_m2"],{"ground":20.,"runoff":5.,"wind":1.})
        self.assertEqual(b["mass_residual_mg_m2"],0.)

    def test_snow_free_ground(self):
        b=advance({},self.interval(),dry_allocation={"ground":1.},wet_allocation={"ground":1.})
        self.assertEqual(b["exports_mg_m2"]["ground"],100.)
        self.assertEqual(b["layers_mg_m2"],{})

    def test_reject_double_count_and_overspend(self):
        a=self.interval()
        for kw in (dict(dry_allocation={"top":1.,"ground":1.}),
                   dict(transfers=[("top","runoff",111.)]),
                   dict(transfers=[("top","base",100.),("base","runoff",5.)]),
                   dict(transfers=[("top","missing",1.)])):
            args=dict(dry_allocation={"top":1.},wet_allocation={"top":1.})
            with self.assertRaises(ValueError):
                advance({"top":10.,"base":0.},a,**(args|kw))

    def test_concentration(self):
        self.assertEqual(concentration(100.,10.),10.)
        self.assertEqual(concentration(100.,5.),20.)
        self.assertIsNone(concentration(100.,0.))

    def test_matched_time_resolution_mass(self):
        a=self.interval()
        whole=advance({"top":0.},a,dry_allocation={"top":1.},wet_allocation={"top":1.})
        # Conditional uniform within the archived interval, not observed substeps.
        for n in (36,90):
            state={"top":0.}
            for _ in range(n):
                b=advance(state,a|dict(dry_mg_m2=20./n,wet_mg_m2=80./n),
                          dry_allocation={"top":1.},wet_allocation={"top":1.})
                state=b["layers_mg_m2"]
            self.assertAlmostEqual(state["top"],whole["layers_mg_m2"]["top"])
