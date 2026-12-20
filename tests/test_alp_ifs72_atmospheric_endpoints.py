import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_ifs72_atmospheric_endpoints import LEADS, INDEX_SHA, PARAMS, CELL, validate, endpoint

class AtmosphericEndpoints(unittest.TestCase):
    def meta(self,param,lead=9):
        code,units,kind,level,_,_=PARAMS[param]
        return dict(shortName=param,paramId=code,centre="ecmf",dataDate=20261218,dataTime=600,
                    typeOfLevel=kind,level=level,stepType="instant",stepUnits=1,
                    startStep=lead,endStep=lead,units=units)
    def fields(self):
        return {k:dict(status="DECODED",decoded=dict(value=v,native_cell=CELL,sha256="a"*64))
                for k,v in zip(PARAMS,(270.,265.,80000.,3.,4.))}
    def test_denominator(self):
        self.assertEqual(len(LEADS)*len(PARAMS),125)
        self.assertEqual(set(INDEX_SHA),set(LEADS[1:]))
    def test_metadata(self):
        for p in PARAMS:
            validate(self.meta(p),p,9)
    def test_wrong_height(self):
        with self.assertRaises(ValueError):
            validate(dict(self.meta("2t"),level=10),"2t",9)
    def test_wrong_cycle(self):
        with self.assertRaises(ValueError):
            validate(dict(self.meta("sp"),dataTime=1200),"sp",9)
    def test_endpoint(self):
        p=endpoint(self.fields())
        self.assertEqual(p["wind_ms"],5.)
        self.assertEqual(p["pressure_hpa"],800.)
        self.assertEqual(p["temporal_support"],"instantaneous_endpoint")
    def test_incomplete(self):
        d=self.fields()
        del d["10u"]
        self.assertIsNone(endpoint(d))
    def test_inconsistent_dewpoint(self):
        d=self.fields()
        d["2d"]["decoded"]["value"]=280.
        with self.assertRaises(ValueError):
            endpoint(d)
