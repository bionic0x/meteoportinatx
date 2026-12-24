#!/usr/bin/env python3
"""Generate dual-polarization candidates from verified SNAP VV graphs."""
import argparse
import xml.etree.ElementTree as ET
from pathlib import Path

def require(condition, message):
    if not condition:
        raise ValueError(message)

def dual_graph(path, out, rtc):
    tree = ET.parse(path)
    root = tree.getroot()
    nodes = root.findall("node")
    operators = [n.findtext("operator") for n in nodes]
    expected = ["Read","Apply-Orbit-File","ThermalNoiseRemoval","Calibration"]
    if rtc:
        expected.append("Terrain-Flattening")
    expected += ["Terrain-Correction","Subset","Write"]
    require(operators == expected, "Unexpected input graph")
    for op in ("ThermalNoiseRemoval","Calibration"):
        node = next(n for n in nodes if n.findtext("operator")==op)
        p = node.find("parameters/selectedPolarisations")
        require(p is not None and p.text.strip()=="VV", "Not the verified VV graph")
        p.text = "VV,VH"
    cal = next(n for n in nodes if n.findtext("operator")=="Calibration")
    require(cal.findtext("parameters/outputImageScaleInDb")=="false", "Linear power required")
    require(cal.findtext("parameters/outputBetaBand")==str(rtc).lower(), "Unexpected beta output")
    require(cal.findtext("parameters/outputSigmaBand")==str(not rtc).lower(), "Unexpected sigma output")
    orb = next(n for n in nodes if n.findtext("operator")=="Apply-Orbit-File")
    require(orb.findtext("parameters/continueOnFail")=="false", "Orbit failure must stop processing")
    tc = next(n for n in nodes if n.findtext("operator")=="Terrain-Correction")
    require(tc.findtext("parameters/alignToStandardGrid")=="true", "Grid alignment required")
    require(tc.findtext("parameters/nodataValueAtSea")=="false", "Marine coverage required")
    require(tc.findtext("parameters/applyRadiometricNormalization")=="false", "Double normalization prohibited")
    root.set("id", "MeteoPortinatx-SAR-CORE-DUAL-"+("RTC" if rtc else "RD"))
    ET.indent(tree)
    with out.open("xb") as f:
        tree.write(f, encoding="utf-8", xml_declaration=True)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rd", required=True, type=Path)
    parser.add_argument("--rtc", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    dual_graph(args.rd,args.out/"dual_RD.xml",False)
    dual_graph(args.rtc,args.out/"dual_RTC.xml",True)
    print("DUAL_GRAPHS_PREPARED_NOT_EXECUTED")

if __name__ == "__main__":
    main()
