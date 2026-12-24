import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_microclimate import column,interpolate,dew,windows,field_state,pressure_gap_reason,vertical_evidence


class TestAlpMicroclimate(unittest.TestCase):
    def test_missing_before_unit_mismatch(self):
        row={"hourly":{"time":[0,1],"t":[None,4]},"hourly_units":{"t":"undefined"}}
        self.assertEqual(field_state(row,"ecmwf_ifs025","t",0,("°C",)),"MISSING_OR_NONFINITE")
        self.assertEqual(field_state(row,"ecmwf_ifs025","t",1,("°C",)),"UNIT_MISMATCH")

    def test_vertical_boundary(self):
        points=[(1500,0,-1,850,"850"),(3000,-10,-12,700,"700")]
        self.assertIsNotNone(interpolate(points,2000))
        points[1]=(3001,-10,-12,700,"700")
        self.assertIsNone(interpolate(points,2000))

    def test_structural_gap_is_diagnostic_only(self):
        points=[(1500,0,-1,850,"850"),(3001,-10,-12,700,"700")]
        row={"hourly":{"time":[0]},"hourly_units":{}}
        self.assertEqual(pressure_gap_reason(row,"ecmwf_ifs025",0,points),
                         "STRUCTURAL_LEVEL_GAP_COMPATIBLE")
        self.assertEqual(pressure_gap_reason(row,"other",0,points),
                         "UNRESOLVED_LEVEL_GAP")
        self.assertIsNone(interpolate(points,2000))
        points[1]=(3000,-10,-12,700,"700")
        self.assertIsNone(pressure_gap_reason(row,"ecmwf_ifs025",0,points))
        self.assertIsNotNone(interpolate(points,2000))

    def test_intermediate_bad_units_not_structural(self):
        points=[(1500,0,-1,850,"850"),(3100,-10,-12,700,"700")]
        row={"hourly":{"time":[0],"temperature_800hPa":[270]},
             "hourly_units":{"temperature_800hPa":"K"}}
        self.assertEqual(pressure_gap_reason(row,"ecmwf_ifs025",0,points),
                         "INTERMEDIATE_FIELD_QC_REJECTED")

    def test_partial_intermediate_not_structural(self):
        points=[(1500,0,-1,850,"850"),(3100,-10,-12,700,"700")]
        row={"hourly":{"time":[0],"temperature_800hPa":[-4]},
             "hourly_units":{"temperature_800hPa":"°C"}}
        self.assertEqual(pressure_gap_reason(row,"ecmwf_ifs025",0,points),
                         "INTERMEDIATE_LEVEL_UNUSABLE")

    def test_vertical_evidence_counts_catalogue_compatible_gap(self):
        hourly={"time":[0]}
        units={}
        for p,h,t in [(850,1500,0),(700,3100,-10)]:
            for name,value,unit in [(f"geopotential_height_{p}hPa",h,"m"),
                                    (f"temperature_{p}hPa",t,"°C"),
                                    (f"relative_humidity_{p}hPa",80,"%")]:
                hourly[name]=[value]
                units[name]=unit
        row={"elevation":1200,"hourly":hourly,"hourly_units":units}
        ev=vertical_evidence(row,"ecmwf_ifs025",[0])
        self.assertEqual(ev["pressure_gap_reasons"],
                         {"STRUCTURAL_LEVEL_GAP_COMPATIBLE":1})
        self.assertEqual(ev["coverage_contract"],"ARCHIVED_SFC_PL_STRICT_1500")
        self.assertIsNone(interpolate(column(row,"ecmwf_ifs025",0),2000))

    def test_inversion(self):
        a=interpolate([(1700,-8,-10,830,"surface"),(2100,-2,-4,790,"800")],1900)
        self.assertAlmostEqual(a["t_c"],-5)
        self.assertAlmostEqual(a["lapse_c_km"],15)
        self.assertLessEqual(a["td_c"],a["tw_c"])
        self.assertLessEqual(a["tw_c"],a["t_c"])

    def test_below_and_above(self):
        p=[(1700,-8,-10,830,"surface"),(2100,-2,-4,790,"800")]
        self.assertIsNone(interpolate(p,1600))
        self.assertIsNone(interpolate(p,2200))

    def test_large_gap(self):
        self.assertIsNone(interpolate([(1500,0,-1,850,"850"),(3500,-10,-12,650,"650")],2000))

    def test_saturated(self):
        self.assertAlmostEqual(dew(-5,100),-5)
        self.assertIsNone(dew(-5,0))

    def test_subsurface_without_surface_temperature(self):
        h={"time":["2026-12-17T10:00"],"geopotential_height_850hPa":[1400],
           "temperature_850hPa":[-3],"relative_humidity_850hPa":[80],
           "geopotential_height_800hPa":[2000],"temperature_800hPa":[-5],"relative_humidity_800hPa":[80]}
        units={k:("m" if k.startswith("geopotential") else "°C" if k.startswith("temperature") else "%") for k in h if k!="time"}
        pts=column({"elevation":1700,"hourly":h,"hourly_units":units},"test",0)
        self.assertEqual(len(pts),1)
        self.assertEqual(pts[0][4],"800")

    def test_units_fail_closed(self):
        h={"time":["2026-12-17T10:00"],"geopotential_height_800hPa":[2000],
           "temperature_800hPa":[-5],"relative_humidity_800hPa":[80]}
        self.assertEqual(column({"elevation":1700,"hourly":h,"hourly_units":{}},"test",0),[])

    def test_unknown_breaks_window(self):
        self.assertEqual(windows(list("abcdefghi"),[True]*4+[False]+[True]*4),
                         [{"start_utc":"a","hours":4},{"start_utc":"f","hours":4}])

    def test_receipt_not_batch_start(self):
        from alp_microclimate import evaluate_record
        meta={"inicializacion_estado":"OK","inicializacion_utc":"2026-12-19T18:00Z",
              "captura_utc":"2026-12-20T02:55Z","descarga_utc":"2026-12-20T03:05Z"}
        row={"elevation":1500,"utc_offset_seconds":0,"hourly":{"time":[
             "2026-12-20T03:00","2026-12-20T04:00"]},"hourly_units":{}}
        rec={"tiempos":meta,"modelo":"test","pista":"perfiles","tipo":"perfil",
             "original":{"json":row},"puntos":[{"id":"masella","cota_proveedor_m":1500}]}
        grid={"masella":[{"altitude_bands_m":[2000]}]}
        station=evaluate_record(rec,grid)["stations"]["masella"]
        self.assertEqual(station["times_utc"],["2026-12-20T04:00:00+00:00"])
        evidence=station["quality"]["input_evidence"]
        self.assertEqual(evidence["hours_excluded_before_receipt"],1)
        self.assertEqual(evidence["rejections_by_band_m"],{"2000":{"NO_USABLE_COLUMN":1}})
        for stamp in (None,"2026-12-20T02:00Z"):
            meta["descarga_utc"]=stamp
            self.assertIsNone(evaluate_record(rec,grid))

    def test_rejection_reasons(self):
        from alp_microclimate import rejection_reason
        pts=[(1400,0,-1,850,"850"),(3000,-10,-11,700,"700")]
        for z,reason in [(1200,"BELOW_LOWEST_LEVEL"),(2000,"GAP_EXCEEDS_LIMIT"),
                         (3100,"ABOVE_HIGHEST_LEVEL")]:
            self.assertIsNone(interpolate(pts,z))
            self.assertEqual(rejection_reason(pts,z),reason)
