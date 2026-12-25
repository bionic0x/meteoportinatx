"""ALICE: screen a WGS84 envelope against IDEIB flood polygons.

python scripts/alice_ideib.py WEST SOUTH EAST NORTH
Counts intersecting features, not area, depth or observed flooding.
Zero hits do not establish coverage or absence of risk.
"""
import argparse
import json
from urllib.parse import urlencode
from urllib.request import urlopen

SERVICE = ("https://ideib.caib.es/geoserveis/rest/services/public/"
           "GOIB_Aigua_ZonesInundables_IB/MapServer")
LAYERS = {
    1: ("approved", "preferred_flow"),
    2: ("approved", "T500"),
    27: ("pending", "preferred_flow"),
    32: ("pending", "T500"),
    33: ("potential", "ZPI"),
}


def request(path, **params):
    url = SERVICE + path + "?" + urlencode(dict(params, f="json"))
    with urlopen(url, timeout=30) as response:
        data = json.load(response)
    if "error" in data:
        raise ValueError(data["error"])
    return data


def screen(bounds, fetch=request):
    west, south, east, north = bounds
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("Invalid WGS84 envelope")
    rows = []
    for layer, (status, kind) in LAYERS.items():
        path = f"/{layer}"
        meta = fetch(path)
        if meta.get("geometryType") != "esriGeometryPolygon" or meta.get("id") != layer:
            raise ValueError(f"Unexpected IDEIB layer {layer}")
        result = fetch(
            path + "/query", where="1=1", geometry=",".join(map(str, bounds)),
            geometryType="esriGeometryEnvelope", inSR=4326,
            spatialRel="esriSpatialRelIntersects", returnCountOnly="true",
        )
        count = result.get("count")
        if type(count) is not int or count < 0 or result.get("exceededTransferLimit"):
            raise ValueError(f"Invalid count for layer {layer}")
        rows.append(dict(layer=layer, name=meta["name"], status=status,
                         kind=kind, intersecting_features=count))
    return dict(service=SERVICE, bbox_wgs84=bounds, layers=rows,
                coverage="unverified", use="screening_only")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bounds", nargs=4, type=float)
    print(json.dumps(screen(parser.parse_args().bounds), ensure_ascii=False))
