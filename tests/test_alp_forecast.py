import sys
import unittest
from datetime import datetime,timezone
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_forecast import axis_at,aligned,ensemble_blocks,has_window,eligible,window_start_in_block,verify_profile_receipts
from unittest.mock import patch

NOW=datetime(2026,12,17,9,10,tzinfo=timezone.utc)


class TestAlpForecast(unittest.TestCase):
    def test_exact_axis(self):
        a=axis_at(NOW)
        self.assertEqual(len(a),240)
        self.assertEqual(a[0],"2026-12-17T10:00:00+00:00")

    def test_missing_tail(self):
        a=axis_at(NOW)
        self.assertEqual(aligned(a[:2],[-2,-3],a)[:3],[-2,-3,None])

    def test_window(self):
        self.assertFalse(has_window([-5,-5,None,-5,-5],-4))
        self.assertTrue(has_window([-5]*4,-4))

    def test_fraction_denominator(self):
        a=axis_at(NOW)
        members={str(i):[-5]*24 if i<5 else [0]*24 for i in range(10)}
        r=ensemble_blocks(a[:24],members,set(members)|{"missing"},a)
        self.assertEqual(r[0]["complete_members"],10)
        self.assertEqual(r[0]["expected_members"],11)
        self.assertEqual(r[0]["fraction_members_with_4h_tw_le_minus4"],0.5)
        self.assertIsNone(r[1]["fraction_members_with_4h_tw_le_minus4"])

    def test_cross_boundary_window(self):
        v=[0]*22+[-5]*4+[0]
        self.assertFalse(has_window(v[:24],-4))
        self.assertTrue(window_start_in_block(v,-4))
        self.assertIsNone(window_start_in_block(v[:24],-4))
        v[-1]=None
        self.assertIsNone(window_start_in_block(v,-4))

    def test_cross_boundary_member_support(self):
        a=axis_at(NOW)
        members={str(i):[0]*22+[-5]*4+[0] for i in range(10)}
        r=ensemble_blocks(a[:27],members,set(members),a)
        self.assertEqual(r[0]["fraction_members_with_4h_tw_le_minus4"],0)
        self.assertEqual(r[0]["fraction_members_with_4h_start_le_minus4"],1)
        self.assertEqual(r[0]["complete_members_27h"],10)
        self.assertIsNone(r[-1]["fraction_members_with_4h_start_le_minus4"])

    def test_profile_receipt(self):
        meta={"inicializacion_estado":"OK","inicializacion_utc":"2026-12-17T00:00Z",
              "captura_utc":"2026-12-17T06:00Z","descarga_utc":"2026-12-17T07:00Z"}
        m={"model":"ifs","cycle":meta["inicializacion_utc"],"captured_at":meta["captura_utc"],"record_sha256":"hash"}
        with patch("alp_forecast.read_records",return_value=[({"modelo":"ifs","tiempos":meta},"hash")]):
            self.assertEqual(verify_profile_receipts({"models":[m]},Path("."),NOW)["models"][0]["downloaded_at"],meta["descarga_utc"])
            with self.assertRaises(ValueError):
                verify_profile_receipts({"models":[{**m,"record_sha256":"bad"}]},Path("."),NOW)
            meta["descarga_utc"]="2026-12-17T10:00Z"
            self.assertEqual(verify_profile_receipts({"models":[m]},Path("."),NOW)["models"],[])

    def test_unverified_cycle(self):
        self.assertFalse(eligible({"inicializacion_estado":"MIXTO"},NOW))

    def test_stale_cycle(self):
        self.assertFalse(eligible({"inicializacion_estado":"OK","inicializacion_utc":"2026-12-15T00:00Z",
                    "captura_utc":"2026-12-17T06:00Z","descarga_utc":"2026-12-17T07:00Z"},NOW))
