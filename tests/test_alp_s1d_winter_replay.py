"""Offline scope and identity tests; no SNAP or satellite retrieval."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import alp_s1d_winter_replay as replay


class WinterReplay(unittest.TestCase):
    def test_graph_hash_and_orbit_policy(self):
        xml = """<graph>
        <node><operator>Apply-Orbit-File</operator><parameters>
        <continueOnFail>false</continueOnFail><orbitType>Sentinel Precise (Auto Download)</orbitType>
        </parameters></node>
        <node><operator>ThermalNoiseRemoval</operator><parameters><selectedPolarisations>VV,VH</selectedPolarisations></parameters></node>
        <node><operator>Calibration</operator><parameters><selectedPolarisations>VV,VH</selectedPolarisations></parameters></node>
        <node><operator>Terrain-Correction</operator><parameters><saveDEM>true</saveDEM>
        <saveLocalIncidenceAngle>true</saveLocalIncidenceAngle><saveLayoverShadowMask>true</saveLayoverShadowMask>
        <alignToStandardGrid>true</alignToStandardGrid></parameters></node></graph>"""
        with tempfile.TemporaryDirectory() as d:
            f = Path(d)/"graph.xml"
            f.write_text(xml)
            with self.assertRaises(ValueError):
                replay.graph(f, "RD")
            with patch.dict(replay.GRAPHS, {"RD": replay.sha(f)}):
                self.assertEqual(replay.graph(f, "RD"), f)
            f.write_text(xml.replace("continueOnFail>false", "continueOnFail>true"))
            with patch.dict(replay.GRAPHS, {"RD": replay.sha(f)}):
                with self.assertRaises(ValueError):
                    replay.graph(f, "RD")

    def test_wrong_archive_rejected_before_extraction(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d)/"wrong.zip"
            f.write_bytes(b"not the frozen archive")
            with self.assertRaises(ValueError):
                replay.unpack(f, Path(d))


if __name__ == "__main__":
    unittest.main()
